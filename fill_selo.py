"""Script one-off para popular a coluna `selo` na tabela `arquivos`.
Roda pela tabela, calcula o selo a partir do caminho usando `parser.classify_selo`
e atualiza apenas registros onde `selo` é NULL ou vazio.
"""
import sqlite3
from parser import classify_selo
from db import DB_FILE, get_conn, init_db

BATCH = 1000

def fill_selo():
    # Garante que o esquema está atualizado (cria coluna selo se necessário)
    init_db()
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM arquivos WHERE COALESCE(selo,'') = ''")
    remaining = cur.fetchone()[0]
    print(f"Registros pendentes para selo: {remaining}")

    offset = 0
    while True:
        rows = cur.execute("SELECT caminho FROM arquivos WHERE COALESCE(selo,'') = '' LIMIT ? OFFSET ?", (BATCH, offset)).fetchall()
        if not rows:
            break
        updates = []
        for (caminho,) in rows:
            selo = classify_selo(caminho) or ''
            updates.append((selo, caminho))
        cur.executemany("UPDATE arquivos SET selo = ? WHERE caminho = ?", updates)
        conn.commit()
        offset += BATCH
        print(f"Atualizados {min(offset, remaining)} / {remaining}")

    conn.close()
    print("Preenchimento de selo concluído.")

if __name__ == '__main__':
    fill_selo()
