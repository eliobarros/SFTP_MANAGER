import sqlite3

conn = sqlite3.connect('cache_sftp.db')
cur = conn.cursor()
patterns = [
    ('municipal', "instr(lower(nome), '_municipal_') > 0 OR instr(lower(caminho), '_municipal_') > 0", "instr(lower(nome), '_m_') > 0 OR instr(lower(caminho), '_m_') > 0"),
    ('estadual', "instr(lower(nome), '_uf_') > 0 OR instr(lower(caminho), '_uf_') > 0", "instr(lower(nome), '_estadual_') > 0 OR instr(lower(caminho), '_estadual_') > 0"),
    ('nacional', "instr(lower(nome), '_nacional_') > 0 OR instr(lower(caminho), '_nacional_') > 0", ''),
    ('zona', "instr(lower(nome), '_zona_') > 0 OR instr(lower(caminho), '_zona_') > 0", "instr(lower(nome), '_z_') > 0 OR instr(lower(caminho), '_z_') > 0"),
    ('celula', "instr(lower(nome), '_celula_') > 0 OR instr(lower(caminho), '_celula_') > 0", ''),
]
for name, q1, q2 in patterns:
    query = f"SELECT COUNT(*) FROM arquivos WHERE ({q1}) AND (granularidade IS NULL OR granularidade = '')"
    cur.execute(query)
    c1 = cur.fetchone()[0]
    c2 = 0
    if q2:
        query2 = f"SELECT COUNT(*) FROM arquivos WHERE ({q2}) AND (granularidade IS NULL OR granularidade = '')"
        cur.execute(query2)
        c2 = cur.fetchone()[0]
    print(f"{name}: p1={c1} p2={c2}")

cur.execute('SELECT COUNT(*) FROM arquivos WHERE granularidade IS NULL OR granularidade = ""')
print('missing granularidade total', cur.fetchone()[0])
conn.close()
