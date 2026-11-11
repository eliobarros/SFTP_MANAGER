import sqlite3

conn = sqlite3.connect('cache_sftp.db')
cur = conn.cursor()

query = '''
SELECT COUNT(*)
FROM arquivos
WHERE LOWER(granularidade) = 'municipal'
  AND (LOWER(nome) LIKE '%_uf_%' OR LOWER(caminho) LIKE '%_uf_%' OR LOWER(nome) LIKE '%_estadual_%' OR LOWER(caminho) LIKE '%_estadual_%')
'''
cur.execute(query)
print('misclassified municipal as estadual count:', cur.fetchone()[0])

query = '''
SELECT COUNT(*)
FROM arquivos
WHERE LOWER(granularidade) = 'municipal'
  AND (LOWER(nome) LIKE '%_m_%' OR LOWER(caminho) LIKE '%_m_%')
'''
cur.execute(query)
print('municipal by _m_ count:', cur.fetchone()[0])

query = '''
SELECT COUNT(*)
FROM arquivos
WHERE LOWER(granularidade) = 'municipal'
  AND (LOWER(nome) LIKE '%_municipal_%' OR LOWER(caminho) LIKE '%_municipal_%')
'''
cur.execute(query)
print('municipal by _municipal_ count:', cur.fetchone()[0])

conn.close()
