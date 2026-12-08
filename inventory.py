import stat
import threading
from queue import Queue, Empty
from db import get_conn
from parser import parse_nome, classify_selo
from table_classifier import classify_table
from sftp_client import SFTPClient
from datetime import datetime

MAX_THREADS = 10
BATCH_SIZE = 2000

def atualizar_status_substituicao(conn, log):
    log("Iniciando otimização da base de dados...")
    try:
        # Garante índices para busca rápida na partição e na busca geral
        log("Criando índices de busca...")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_filtros_classificacao ON arquivos (servico, tipo, subtipo, prestadora, ano, mes)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_servico_tipo ON arquivos (servico, tipo, subtipo)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_prestadora ON arquivos (prestadora)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ano_mes ON arquivos (ano, mes)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_status ON arquivos (status_entrega)")
        
        log("Calculando ranking de arquivos (Original/Substituto/Substituído)...")
        
        # 1. Cria tabela temporária com os resultados calculados para evitar re-processamento
        conn.execute("DROP TABLE IF EXISTS status_temp")
        conn.execute("""
        CREATE TEMP TABLE status_temp AS
        SELECT 
            caminho,
            CASE 
                WHEN total_count = 1 THEN 'original'
                WHEN rank = 1 THEN 'substituto'
                ELSE 'substituído'
            END as status
        FROM (
            SELECT 
                caminho,
                ROW_NUMBER() OVER (
                    -- Agrupa pelo diretório pai + todos os metadados classificadores.
                    -- Arquivos só concorrem entre si se estiverem no mesmo diretório
                    -- e tiverem exatamente as mesmas classificações; a diferença
                    -- permitida é apenas a data/hora de modificação.
                    PARTITION BY
                        SUBSTR(caminho, 1, LENGTH(caminho) - LENGTH(nome) - 1),
                        prestadora, servico, ano, mes, tipo, subtipo,
                        indicadores, base, granularidade, janela,
                        tipo_tabela, nome_tabela
                    ORDER BY data_modificacao DESC, caminho DESC
                ) as rank,
                COUNT(*) OVER (
                    PARTITION BY
                        SUBSTR(caminho, 1, LENGTH(caminho) - LENGTH(nome) - 1),
                        prestadora, servico, ano, mes, tipo, subtipo,
                        indicadores, base, granularidade, janela,
                        tipo_tabela, nome_tabela
                ) as total_count
            FROM arquivos
        )
        """)
        
        log("Indexando resultados temporários...")
        conn.execute("CREATE INDEX idx_status_temp ON status_temp(caminho)")
        
        log("Persistindo classificações no banco de dados...")
        
        # Tenta usar UPDATE FROM (SQLite 3.33+) que é MUITO mais rápido para grandes volumes
        import sqlite3
        try:
            conn.execute("""
            UPDATE arquivos
            SET status_entrega = status_temp.status
            FROM status_temp
            WHERE arquivos.caminho = status_temp.caminho
            """)
        except sqlite3.OperationalError:
            # Fallback para versões mais antigas do SQLite (Python < 3.9 dependendo da build)
            conn.execute("""
            UPDATE arquivos 
            SET status_entrega = (
                SELECT status FROM status_temp WHERE status_temp.caminho = arquivos.caminho
            )
            WHERE EXISTS (SELECT 1 FROM status_temp WHERE status_temp.caminho = arquivos.caminho)
            """)
        
        conn.commit()
        conn.execute("DROP TABLE status_temp")
        log("Lógica de substituição aplicada com sucesso.")
    except Exception as e:
        log(f"Erro ao processar substituições: {e}")
        import traceback
        log(traceback.format_exc())

def run_inventory(cfg, root_path, log, cancel_flag, metrics, start_timestamp=0.0):

    conn = get_conn()
    queue = Queue()
    db_queue = Queue()
    queue.put(root_path)

    # --- THREAD DO BANCO DE DADOS (CONSUMIDOR) ---
    def db_writer():
        batch = []
        
        while not cancel_flag["cancel"]:
            try:
                # Timeout baixo para a thread não ficar travada ao cancelar
                item = db_queue.get(timeout=0.5)
                if item == "STOP":
                    break
                batch.append(item)
            except Empty:
                pass
            
            # Se encheu o lote ou se a fila está vazia (evita deixar restos na memória)
            if len(batch) >= BATCH_SIZE or (len(batch) > 0 and db_queue.empty()):
                try:
                    conn.executemany("""
                    INSERT OR REPLACE INTO arquivos 
                    (caminho, nome, servico, tipo, subtipo, prestadora, indicadores, base, granularidade, janela, ano, mes, tamanho, data_modificacao, tipo_tabela, nome_tabela)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, batch)
                    conn.commit()
                except Exception as e:
                    log(f"Erro no Banco de Dados: {e}")
                finally:
                    batch.clear()
                    
        # Ao cancelar, salva o que restou no batch antes de desligar
        if batch:
            try:
                conn.executemany("""
                INSERT OR REPLACE INTO arquivos 
                (caminho, nome, servico, tipo, subtipo, prestadora, indicadores, base, granularidade, janela, ano, mes, tamanho, data_modificacao, tipo_tabela, nome_tabela)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, batch)
                conn.commit()
            except Exception:
                pass

    writer_thread = threading.Thread(target=db_writer)
    writer_thread.start()


    # --- THREADS DO SFTP (PRODUTORES) ---
    def worker():
        client = SFTPClient(cfg)
        try:
            client.connect()
        except Exception as e:
            log(f"Erro de conexão na thread: {e}")
            return

        while not cancel_flag["cancel"]:
            try:
                # O timeout de 2s define quando o worker assume que a fila principal esvaziou
                path = queue.get(timeout=2)
            except Empty:
                break

            try:
                items = client.listdir(path)

                for item in items:
                    metrics.add()
                    full_path = f"{path.rstrip('/')}/{item.filename}"

                    if stat.S_ISDIR(item.st_mode):
                        # Pula diretórios que explícitamente tem anos menores que o ano de início
                        if start_timestamp > 0:
                            start_year = datetime.fromtimestamp(start_timestamp).year
                            if item.filename.isdigit() and len(item.filename) == 4:
                                if int(item.filename) < start_year:
                                    continue
                        queue.put(full_path)
                    else:
                        # Pula arquivos com data de modificação anterior ao solicitado
                        if item.st_mtime < start_timestamp:
                            continue

                        servico, tipo, subtipo, prestadora, indicadores, ano, mes, base, gran, janela = parse_nome(item.filename, full_path)
                        table_classification = classify_table(item.filename, full_path)
                        tipo_tabela, nome_tabela = table_classification or (None, None)
                        selo = classify_selo(full_path)

                        # Se for um selo, representamos como base='selo' e granularidade apropriada
                        if isinstance(selo, str) and selo.strip():
                            s = selo.strip().upper()
                            base = 'selo'
                            if 'NACIONAL' in s:
                                gran = 'nacional'
                            elif 'ESTADUAL' in s:
                                gran = 'estadual'
                            elif 'MUNICIPAL' in s:
                                gran = 'municipal'

                        mtime_str = datetime.fromtimestamp(item.st_mtime).strftime("%Y-%m-%d %H:%M:%S")

                        # Envia os dados para a fila do banco ao invés de salvar diretamente
                        db_queue.put((
                            full_path,
                            item.filename,
                            servico,
                            tipo,
                            subtipo,
                            prestadora,
                            indicadores,
                            base,
                            gran,
                            janela,
                            ano,
                            mes,
                            item.st_size,
                            mtime_str,
                            tipo_tabela,
                            nome_tabela
                        ))

            except Exception as e:
                log(f"Erro ao ler diretório {path}: {e}")

            finally:
                queue.task_done()

        client.close()

    # Inicializa as threads
    threads = []
    for _ in range(MAX_THREADS):
        t = threading.Thread(target=worker)
        t.start()
        threads.append(t)

    # Espera até os workers acabarem ou serem cancelados
    for t in threads:
        t.join()

    # Sinaliza e espera o DB Writer terminar de gravar a fila pendente
    cancel_flag["cancel"] = True
    db_queue.put("STOP")
    writer_thread.join()

    # Aplica a lógica de substituição ao final de tudo
    atualizar_status_substituicao(conn, log)

    conn.close()

    log("Inventário finalizado com sucesso!")
