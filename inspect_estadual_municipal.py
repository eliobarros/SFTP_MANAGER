import sqlite3

conn = sqlite3.connect('cache_sftp.db')
cur = conn.cursor()
query = '''
SELECT caminho, nome, base, granularidade
FROM arquivos
WHERE LOWER(granularidade) = 'municipal'
  AND (LOWER(nome) LIKE '%_uf_%' OR LOWER(caminho) LIKE '%_uf_%' OR LOWER(nome) LIKE '%_estadual_%' OR LOWER(caminho) LIKE '%_estadual_%')
LIMIT 50
'''
cur.execute(query)
rows = cur.fetchall()
print('count', len(rows))
for r in rows:
    print(r)

cur.execute("SELECT COUNT(*) FROM arquivos WHERE LOWER(granularidade)='municipal' AND (LOWER(nome) LIKE '%_uf_%' OR LOWER(caminho) LIKE '%_uf_%' OR LOWER(nome) LIKE '%_estadual_%' OR LOWER(caminho) LIKE '%_estadual_%')")
print('total count', cur.fetchone()[0])
conn.close()
