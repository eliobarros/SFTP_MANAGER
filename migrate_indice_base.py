"""
Migração: base = 'indice' para arquivos cujo nome contém '_INDICES_'
Execute uma única vez: python migrate_indice_base.py
"""
import sqlite3
import os
import sys

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache_sftp.db")

if not os.path.exists(DB_FILE):
    print(f"[ERRO] Banco não encontrado: {DB_FILE}")
    sys.exit(1)

conn = sqlite3.connect(DB_FILE)
conn.execute("PRAGMA journal_mode = WAL;")
conn.execute("PRAGMA synchronous = NORMAL;")

# Conta quantos registros serão afetados
cur = conn.cursor()
cur.execute("""
    SELECT COUNT(*) FROM arquivos
    WHERE UPPER(nome) LIKE '%_INDICES_%'
      AND (base IS NULL OR LOWER(base) != 'indice')
""")
total = cur.fetchone()[0]
print(f"Registros a atualizar: {total:,}".replace(",", "."))

if total == 0:
    print("Nada a fazer.")
    conn.close()
    sys.exit(0)

# Aplica o UPDATE
cur.execute("""
    UPDATE arquivos
    SET base = 'indice'
    WHERE UPPER(nome) LIKE '%_INDICES_%'
      AND (base IS NULL OR LOWER(base) != 'indice')
""")
conn.commit()
print(f"Atualizado: {cur.rowcount:,} registros com base='indice'.".replace(",", "."))

conn.close()
print("Concluído.")
