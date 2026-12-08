import sqlite3
import os
from datetime import datetime

DB_FILE = "cache_sftp.db"


def _classificar_regua_processamento(data_modificacao, ano, mes):
    try:
        if isinstance(data_modificacao, datetime):
            dt = data_modificacao
        else:
            text = str(data_modificacao or "").strip()
            if not text:
                return "Fora Régua"
            try:
                dt = datetime.fromisoformat(text.replace(" ", "T"))
            except ValueError:
                dt = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return "Fora Régua"

    try:
        ano_int = int(ano) if ano not in (None, "") else dt.year
        mes_int = int(mes) if mes not in (None, "") else dt.month
    except (TypeError, ValueError):
        ano_int = dt.year
        mes_int = dt.month

    def add_months(year, month, delta):
        month_index = (year * 12 + (month - 1)) + delta
        return month_index // 12, (month_index % 12) + 1

    threshold1_year, threshold1_month = add_months(ano_int, mes_int, 1)
    threshold2_year, threshold2_month = add_months(ano_int, mes_int, 2)

    dt_date = dt.date()
    if dt_date <= datetime(threshold1_year, threshold1_month, 25).date():
        return "Régua 1"
    if dt_date <= datetime(threshold2_year, threshold2_month, 10).date():
        return "Régua 2"
    return "Fora Régua"


def _classificar_selo_from_path(caminho):
    """Detecta se o arquivo corresponde a um selo (NACIONAL/ESTADUAL/MUNICIPAL)
    com base no nome do arquivo. Retorna a string correspondente ou None.
    """
    try:
        if not caminho:
            return None
        name = os.path.basename(str(caminho)).upper()
    except Exception:
        return None

    if "SELO" in name and "NACIONAL" in name:
        return "SELO NACIONAL"
    if "SELO" in name and "ESTADUAL" in name:
        return "SELO ESTADUAL"
    if "SELO" in name and "MUNICIPAL" in name:
        return "SELO MUNICIPAL"
    return None


def search_files(filters, limit=50000):
    import pandas as pd
    import unicodedata
    conn = sqlite3.connect(f"file:{DB_FILE}?mode=ro", uri=True)
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA cache_size = -128000;") 
    conn.execute("PRAGMA mmap_size = 2147483648;") # 2GB MMAP
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA query_only = TRUE;")

    query = "SELECT a.caminho, a.servico, a.tipo, a.subtipo, a.indicadores, a.ano, a.mes, a.data_modificacao, a.status_entrega, a.base, a.granularidade, a.janela, a.tipo_tabela, a.nome_tabela, a.tamanho FROM arquivos a"
    params = []

    indicador = filters.get("indicador")
    if indicador:
        query += " JOIN arquivos_fts f ON a.rowid = f.rowid"
        # Sintaxe FTS5 para OR: 'IND1 OR IND2'
        if isinstance(indicador, list):
            match_expr = " OR ".join(indicador)
        else:
            match_expr = indicador
            
        query += " WHERE f.indicadores MATCH ?"
        params.append(match_expr)
    else:
        query += " WHERE 1=1"

    def add_filter(field, values, lowercase=False, normalize=False):
        nonlocal query, params
        if values:
            if normalize:
                normalized_values = []
                for value in values:
                    if value is None:
                        normalized_values.append(None)
                    else:
                        normalized_values.append(str(value).strip().lower())
                query += f" AND LOWER(a.{field}) IN ({','.join('?'*len(normalized_values))})"
                params.extend(normalized_values)
            elif lowercase:
                query += f" AND LOWER(a.{field}) IN ({','.join('?'*len(values))})"
                params.extend([str(v).lower() for v in values])
            else:
                query += f" AND a.{field} IN ({','.join('?'*len(values))})"
                params.extend(values)

    add_filter("servico", filters.get("servico"))
    add_filter("tipo", filters.get("tipo"))
    add_filter("tipo_tabela", filters.get("tipo_tabela"), lowercase=True)
    # Tratamento especial para subtipo: se usuário escolher 'NÃO_PROCESSADO' (ou variantes),
    # muitos registros podem ter subtipo vazio no banco; nesse caso aplicamos filtro pós-query.
    subtipo_filter_raw = filters.get("subtipo")
    apply_subtipo_post = False
    if subtipo_filter_raw:
        for v in subtipo_filter_raw:
            if isinstance(v, str) and v.strip():
                vn = unicodedata.normalize('NFKD', v).upper()
                vn = ''.join(ch for ch in vn if not unicodedata.combining(ch))
                # procura por 'NAO' e 'PROCESSADO' na string normalizada
                if 'NAO' in vn and 'PROCESSADO' in vn:
                    apply_subtipo_post = True
                    break
    if not apply_subtipo_post:
        add_filter("subtipo", subtipo_filter_raw)
    add_filter("prestadora", filters.get("prestadora"), lowercase=True)
    add_filter("ano", filters.get("ano"))
    add_filter("mes", filters.get("mes"))

    add_filter("granularidade", filters.get("granularidade"), normalize=True)
    add_filter("janela", filters.get("janela"))

    # Base filter handling: use SQL for exact base values and known SELo combinations
    base_filter_raw = filters.get("base") or []
    base_unknown = False
    if base_filter_raw:
        base_conditions = []
        base_values = []
        for v in base_filter_raw:
            if not isinstance(v, str):
                base_unknown = True
                continue
            val = v.strip().lower()
            if val in {"agregada", "indicador", "indice", "processada", "selo"}:
                base_values.append(val)
            elif val == "selo nacional":
                base_conditions.append("(LOWER(a.base) = 'selo' AND LOWER(a.granularidade) = 'nacional')")
            elif val == "selo estadual":
                base_conditions.append("(LOWER(a.base) = 'selo' AND LOWER(a.granularidade) = 'estadual')")
            elif val == "selo municipal":
                base_conditions.append("(LOWER(a.base) = 'selo' AND LOWER(a.granularidade) = 'municipal')")
            else:
                base_unknown = True

        if base_values:
            base_conditions.append("LOWER(a.base) IN (" + ",".join("?" * len(base_values)) + ")")
            params.extend(base_values)

        if base_conditions and not base_unknown:
            query += " AND (" + " OR ".join(base_conditions) + ")"

    busca_livre = filters.get("busca_livre", "").strip()
    if busca_livre:
        termo = f"%{busca_livre}%"
        campos_texto = [
            "a.caminho", "a.nome", "a.servico", "a.tipo", "a.subtipo",
            "a.prestadora", "a.indicadores", "a.ano", "a.mes",
            "a.status_entrega", "a.base", "a.granularidade", "a.janela",
            "a.tipo_tabela", "a.nome_tabela"
        ]
        cond = " OR ".join(f"{c} LIKE ?" for c in campos_texto)
        query += f" AND ({cond})"
        params.extend([termo] * len(campos_texto))

    base_filter_raw = filters.get("base") or []
    has_selo_in_filter = any(isinstance(v, str) and v.strip().lower().startswith("selo") for v in base_filter_raw)
    # Evita LIMIT quando precisamos fazer uma varredura completa para filtros derivados
    full_scan_required = has_selo_in_filter and any(
        isinstance(v, str) and v.strip().lower() not in {"selo", "selo nacional", "selo estadual", "selo municipal"}
        for v in base_filter_raw
    ) or apply_subtipo_post
    if not full_scan_required:
        query += " LIMIT ?"
        params.append(limit)

    df = pd.read_sql(query, conn, params=params)
    conn.close()

    if not df.empty:
        df["status_entrega"] = [
            _classificar_regua_processamento(data_modificacao, ano, mes)
            for data_modificacao, ano, mes in zip(
                df["data_modificacao"], df["ano"], df["mes"]
            )
        ]

        # Deriva campo `selo` a partir de `base` e `granularidade` quando aplicável;
        # caso contrário tenta detectar a partir do nome do arquivo
        def _derive_selo(base, granularidade, caminho):
            b = str(base or "").strip().lower()
            g = str(granularidade or "").strip().lower()
            if b == "selo":
                return f"SELO {g.upper()}" if g else "SELO"
            return _classificar_selo_from_path(caminho) or ""

        df["selo"] = [
            _derive_selo(base, granularidade, caminho)
            for base, granularidade, caminho in zip(
                df["base"], df["granularidade"], df["caminho"]
            )
        ]

        # Aplica filtro de status (se selecionado)
        status_filter = filters.get("status_entrega")
        if status_filter:
            selected = {str(v).strip().lower() for v in status_filter if str(v).strip()}
            df = df[df["status_entrega"].astype(str).str.strip().str.lower().isin(selected)]

        # Aplica filtro de base, incluindo opções derivadas (SELO ...)
        base_filter = filters.get("base")
        if base_filter:
            base_vals = [str(v).strip() for v in base_filter if str(v).strip()]
            base_vals_norm = [v.lower() for v in base_vals]

            selo_vals = [v for v in base_vals_norm if v.startswith("selo")]
            other_vals = [v for v in base_vals_norm if not v.startswith("selo")]

            base_is_selo = 'selo' in base_vals_norm

            mask = None
            if other_vals:
                mask = df["base"].astype(str).str.strip().str.lower().isin(other_vals)

            if base_is_selo:
                selo_base_mask = df["base"].astype(str).str.strip().str.lower() == 'selo'
                mask = selo_base_mask if mask is None else (mask | selo_base_mask)

            if selo_vals:
                selo_mask = df["selo"].astype(str).str.strip().str.lower().isin(selo_vals)
                mask = selo_mask if mask is None else (mask | selo_mask)

            if mask is not None:
                df = df[mask]

        # Aplica filtro de subtipo pós-query quando necessário
        if subtipo_filter_raw and apply_subtipo_post:
            # Normaliza subtipo do DB e os valores desejados
            def _norm(s):
                s = str(s or "")
                s = unicodedata.normalize('NFKD', s).upper()
                return ''.join(ch for ch in s if not unicodedata.combining(ch))

            requested = [str(v) for v in subtipo_filter_raw if str(v).strip()]
            req_norm = set(_norm(r) for r in requested)

            # Se usuário pediu 'NAO...PROCESSADO', aceitamos subtipo vazio também
            nao_requested = any('NAO' in r and 'PROCESSADO' in r for r in req_norm)

            # Função que detecta se no caminho existe um segmento 'NAO_PROCESSADO' (normalizado)
            def path_has_nao_processado(caminho):
                try:
                    p = str(caminho or '').replace('\\', '/').upper()
                    parts = [unicodedata.normalize('NFKD', seg).upper() for seg in p.split('/') if seg]
                    # Normaliza cada segmento removendo acentos e trocando espaços/hífens por underscore
                    norm_parts = []
                    for s in parts:
                        s2 = ''.join(ch for ch in s if not unicodedata.combining(ch))
                        s2 = s2.replace(' ', '_').replace('-', '_')
                        # remove non-alphanumeric/underscore
                        s2 = ''.join(ch for ch in s2 if (ch.isalnum() or ch == '_'))
                        norm_parts.append(s2)
                    return any(seg == 'NAO_PROCESSADO' for seg in norm_parts)
                except Exception:
                    return False

            mask = pd.Series([False] * len(df))
            subtipo_series = df.get('subtipo', pd.Series([''] * len(df))).astype(str)
            for req in req_norm:
                # marca linhas cujo subtipo normalizado bate com o pedido
                mask = mask | subtipo_series.apply(lambda x, r=req: _norm(x) == r)

            if nao_requested:
                # também marca caminhos onde exista pasta 'nao_processado'
                mask = mask | df['caminho'].apply(lambda c: path_has_nao_processado(c))

            df = df[mask.values]

    return df


def export_all(chunk_callback=None, chunk_size=50_000):
    """
    Lê toda a tabela `arquivos` em chunks e chama chunk_callback(df_chunk, offset, total)
    para cada lote. Se chunk_callback for None, retorna um DataFrame único (uso interno).
    Inclui todos os campos + tamanho_kb calculado.
    """
    import pandas as pd

    conn = sqlite3.connect(f"file:{DB_FILE}?mode=ro", uri=True)
    conn.execute("PRAGMA busy_timeout = 10000;")
    conn.execute("PRAGMA cache_size = -128000;")
    conn.execute("PRAGMA mmap_size = 2147483648;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA query_only = TRUE;")

    total_row = conn.execute("SELECT COUNT(*) FROM arquivos").fetchone()
    total = total_row[0] if total_row else 0

    QUERY = """
        SELECT
            caminho,
            nome,
            servico,
            tipo,
            subtipo,
            prestadora,
            indicadores,
            ano,
            mes,
            ROUND(CAST(tamanho AS REAL) / 1024.0, 2) AS tamanho_kb,
            data_modificacao,
            status_entrega,
            base,
            granularidade,
            janela,
            tipo_tabela,
            nome_tabela
        FROM arquivos
        ORDER BY caminho
        LIMIT ? OFFSET ?
    """

    if chunk_callback is None:
        # Retorno simples (bases pequenas)
        chunks = []
        offset = 0
        while True:
            df = pd.read_sql(QUERY, conn, params=[chunk_size, offset])
            if df.empty:
                break
            chunks.append(df)
            offset += chunk_size
        conn.close()
        return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()

    offset = 0
    while True:
        df = pd.read_sql(QUERY, conn, params=[chunk_size, offset])
        if df.empty:
            break
        chunk_callback(df, offset, total)
        offset += chunk_size

    conn.close()


def get_type_consolidation():
    """
    Agrupa todos os arquivos por tipo, contando a quantidade e somando os tamanhos em bytes.
    Retorna uma lista de tuplas (tipo, quantidade, tamanho_bytes).
    """
    conn = sqlite3.connect(f"file:{DB_FILE}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = TRUE;")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            COALESCE(tipo, 'NÃO CLASSIFICADO') as tipo_formatado,
            COUNT(*),
            SUM(tamanho)
        FROM arquivos
        GROUP BY tipo
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows
