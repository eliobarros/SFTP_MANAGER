import sqlite3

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
        janela TEXT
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
    fts_indexed = conn.execute(
        "SELECT 1 FROM app_metadata WHERE key = 'indicadores_fts_v1'"
    ).fetchone()
    if not fts_indexed:
        conn.execute("INSERT INTO arquivos_fts(arquivos_fts) VALUES('rebuild')")
        conn.execute(
            "INSERT INTO app_metadata(key, value) VALUES('indicadores_fts_v1', '1')"
        )
    
    conn.commit()
    conn.close()
