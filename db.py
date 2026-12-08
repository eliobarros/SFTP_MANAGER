import sqlite3
from table_classifier import classify_table

DB_FILE = "cache_sftp.db"

def get_conn():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    
    # Otimizações drásticas de Performance para o SQLite
    conn.execute("PRAGMA journal_mode = WAL;")        # Gravação antecipada (Write-Ahead Logging)
    conn.execute("PRAGMA synchronous = NORMAL;")      # Reduz sincronicidade pesada com o disco
    conn.execute("PRAGMA cache_size = -256000;")      # 256MB de cache
    conn.execute("PRAGMA mmap_size = 2147483648;")    # 2GB de Memory-Mapped I/O
    conn.execute("PRAGMA temp_store = MEMORY;")       # Tabelas temporárias na RAM
    
    return conn

def init_db():
    conn = get_conn()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS arquivos (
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
        janela TEXT,
        tipo_tabela TEXT,
        nome_tabela TEXT
    )
    """)
    
    # Migração automática para bases antigas
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(arquivos)")
        columns = [info[1] for info in cursor.fetchall()]
        
        # Novas colunas solicitadas
        if "base" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN base TEXT")
        if "granularidade" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN granularidade TEXT")
        if "janela" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN janela TEXT")
        if "tipo_tabela" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN tipo_tabela TEXT")
        if "nome_tabela" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN nome_tabela TEXT")
            
        # Colunas legadas
        if "data_modificacao" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN data_modificacao TEXT")
        if "status_entrega" not in columns:
            conn.execute("ALTER TABLE arquivos ADD COLUMN status_entrega TEXT")
        conn.commit()
    except Exception:
        pass

    # FTS5 para busca ultra-rápida de indicadores
    conn.execute("""
    CREATE VIRTUAL TABLE IF NOT EXISTS arquivos_fts USING fts5(
        indicadores,
        content='arquivos',
        content_rowid='rowid'
    )
    """)
    
    # Recreate triggers because a legacy table rename can leave their names
    # attached to arquivos_old, where IF NOT EXISTS would not update them.
    conn.execute("DROP TRIGGER IF EXISTS arquivos_ai")
    conn.execute("DROP TRIGGER IF EXISTS arquivos_ad")
    conn.execute("DROP TRIGGER IF EXISTS arquivos_au")
    conn.execute("""
    CREATE TRIGGER arquivos_ai AFTER INSERT ON arquivos BEGIN
        INSERT INTO arquivos_fts(rowid, indicadores) VALUES (new.rowid, new.indicadores);
    END;
    """)
    conn.execute("""
    CREATE TRIGGER arquivos_ad AFTER DELETE ON arquivos BEGIN
        INSERT INTO arquivos_fts(arquivos_fts, rowid, indicadores) VALUES('delete', old.rowid, old.indicadores);
    END;
    """)
    conn.execute("""
    CREATE TRIGGER arquivos_au AFTER UPDATE ON arquivos BEGIN
        INSERT INTO arquivos_fts(arquivos_fts, rowid, indicadores) VALUES('delete', old.rowid, old.indicadores);
        INSERT INTO arquivos_fts(rowid, indicadores) VALUES (new.rowid, new.indicadores);
    END;
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS app_metadata (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """)

    search_indexes = (
        ("idx_search_tipo", "CREATE INDEX idx_search_tipo ON arquivos(tipo)"),
        (
            "idx_tipo_tabela",
            "CREATE INDEX idx_tipo_tabela ON arquivos(tipo_tabela)",
        ),
        (
            "idx_nome_tabela",
            "CREATE INDEX idx_nome_tabela ON arquivos(nome_tabela)",
        ),
        (
            "idx_filtros_classificacao",
            "CREATE INDEX idx_filtros_classificacao "
            "ON arquivos (servico, tipo, subtipo, prestadora, ano, mes)",
        ),
        ("idx_prestadora", "CREATE INDEX idx_prestadora ON arquivos(prestadora)"),
        (
            "idx_prestadora_ano",
            "CREATE INDEX idx_prestadora_ano "
            "ON arquivos (LOWER(prestadora), ano)",
        ),
        ("idx_ano_mes", "CREATE INDEX idx_ano_mes ON arquivos (ano, mes)"),
        ("idx_base_lower", "CREATE INDEX idx_base_lower ON arquivos (LOWER(base))"),
        (
            "idx_granularidade_lower",
            "CREATE INDEX idx_granularidade_lower "
            "ON arquivos (LOWER(granularidade))",
        ),
    )
    for index_name, create_sql in search_indexes:
        existing_index = conn.execute(
            "SELECT tbl_name FROM sqlite_master "
            "WHERE type = 'index' AND name = ?",
            (index_name,),
        ).fetchone()
        if existing_index and existing_index[0] != "arquivos":
            conn.execute(f'DROP INDEX "{index_name}"')
        conn.execute(create_sql.replace("CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ", 1))

    fts_indexed = conn.execute(
        "SELECT 1 FROM app_metadata WHERE key = 'indicadores_fts_v1'"
    ).fetchone()
    if not fts_indexed:
        conn.execute("INSERT INTO arquivos_fts(arquivos_fts) VALUES('rebuild')")
        conn.execute(
            "INSERT INTO app_metadata(key, value) VALUES('indicadores_fts_v1', '1')"
        )

    table_catalog_migrated = conn.execute(
        "SELECT 1 FROM app_metadata WHERE key = 'table_classifier_v1'"
    ).fetchone()
    if not table_catalog_migrated:
        paths = conn.execute("SELECT caminho FROM arquivos").fetchall()
        classified = []
        for (path,) in paths:
            result = classify_table(path, path)
            if result:
                tipo_tabela, nome_tabela = result
                classified.append((tipo_tabela, nome_tabela, path))
        if classified:
            conn.executemany(
                "UPDATE arquivos SET tipo_tabela = ?, nome_tabela = ? "
                "WHERE caminho = ?",
                classified,
            )
        conn.execute(
            "INSERT INTO app_metadata(key, value) "
            "VALUES('table_classifier_v1', '1')"
        )
    
    conn.commit()
    conn.close()
