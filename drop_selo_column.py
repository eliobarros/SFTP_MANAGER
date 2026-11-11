from db import get_conn

"""
Rebuilds the `arquivos` table without the `selo` column.
Workflow:
 - makes a backup by renaming existing `arquivos` to `arquivos_old`
 - creates a new `arquivos` table without `selo`
 - copies data (mapping columns)
 - recreates FTS table and triggers
 - drops the old table

Run only after making a DB backup externally if desired.
"""

SQL_CREATE_NEW = '''
CREATE TABLE arquivos (
    caminho TEXT PRIMARY KEY,
    nome TEXT,
    servico TEXT,
    tipo TEXT,
    subtipo TEXT,
    prestadora TEXT,
    indicadores TEXT,
    ano TEXT,
    mes TEXT,
    tamanho INTEGER,
    data_modificacao TEXT,
    status_entrega TEXT,
    base TEXT,
    granularidade TEXT,
    janela TEXT
)
'''

SQL_CREATE_FTS = '''
CREATE VIRTUAL TABLE IF NOT EXISTS arquivos_fts USING fts5(
    indicadores,
    content='arquivos',
    content_rowid='rowid'
)
'''

TRIGGER_AI = '''
CREATE TRIGGER arquivos_ai AFTER INSERT ON arquivos BEGIN
    INSERT INTO arquivos_fts(rowid, indicadores) VALUES (new.rowid, new.indicadores);
END;
'''
TRIGGER_AD = '''
CREATE TRIGGER arquivos_ad AFTER DELETE ON arquivos BEGIN
    INSERT INTO arquivos_fts(arquivos_fts, rowid, indicadores) VALUES('delete', old.rowid, old.indicadores);
END;
'''
TRIGGER_AU = '''
CREATE TRIGGER arquivos_au AFTER UPDATE ON arquivos BEGIN
    INSERT INTO arquivos_fts(arquivos_fts, rowid, indicadores) VALUES('delete', old.rowid, old.indicadores);
    INSERT INTO arquivos_fts(rowid, indicadores) VALUES (new.rowid, new.indicadores);
END;
'''

if __name__ == '__main__':
    conn = get_conn()
    cur = conn.cursor()

    # Check if selo column exists
    cur.execute("PRAGMA table_info(arquivos)")
    cols = [r[1] for r in cur.fetchall()]
    if 'selo' not in cols:
        print('Não há coluna `selo` na tabela — nada a fazer.')
        conn.close()
        exit(0)

    print('Iniciando rebuild para remover coluna `selo`...')

    try:
        # 1) rename current tables
        cur.execute("ALTER TABLE arquivos RENAME TO arquivos_old")

        # 2) create new table
        cur.executescript(SQL_CREATE_NEW)

        # 3) copy data mapping (exclude selo)
        # build column list intersection
        old_cols = cols
        new_cols = ['caminho','nome','servico','tipo','subtipo','prestadora','indicadores','ano','mes','tamanho','data_modificacao','status_entrega','base','granularidade','janela']
        select_cols = ','.join(new_cols)
        cur.execute(f"INSERT INTO arquivos ({','.join(new_cols)}) SELECT {select_cols} FROM arquivos_old")

        # 4) recreate FTS and triggers
        # Drop existing triggers/fts if present (from previous schema)
        try:
            cur.execute("DROP TRIGGER IF EXISTS arquivos_ai")
        except Exception:
            pass
        try:
            cur.execute("DROP TRIGGER IF EXISTS arquivos_ad")
        except Exception:
            pass
        try:
            cur.execute("DROP TRIGGER IF EXISTS arquivos_au")
        except Exception:
            pass
        try:
            cur.execute("DROP TABLE IF EXISTS arquivos_fts")
        except Exception:
            pass

        cur.executescript(SQL_CREATE_FTS)
        # Attempt to populate FTS
        try:
            cur.execute("INSERT INTO arquivos_fts(arquivos_fts) VALUES('rebuild')")
        except Exception:
            pass

        cur.executescript(TRIGGER_AI)
        cur.executescript(TRIGGER_AD)
        cur.executescript(TRIGGER_AU)

        conn.commit()

        # 5) drop old table
        cur.execute("DROP TABLE IF EXISTS arquivos_old")
        conn.commit()

        # 6) VACUUM
        try:
            cur.execute("VACUUM")
        except Exception:
            pass

        print('Rebuild concluído com sucesso. A coluna `selo` foi removida do esquema.')
    except Exception as e:
        print('Erro durante rebuild:', e)
        conn.rollback()
    finally:
        conn.close()
