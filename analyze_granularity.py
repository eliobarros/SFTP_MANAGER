import sqlite3

conn = sqlite3.connect('cache_sftp.db')
cur = conn.cursor()

print('Total rows:')
cur.execute('SELECT COUNT(*) FROM arquivos')
print(cur.fetchone()[0])

print('\nGranularity counts:')
cur.execute('SELECT COALESCE(LOWER(granularidade), "<empty>"), COUNT(*) FROM arquivos GROUP BY LOWER(granularidade) ORDER BY 2 DESC')
for row in cur.fetchall():
    print(row)

patterns = [
    ('municipal', ['%_municipal_%', '%_m_%']),
    ('estadual', ['%_uf_%', '%_estadual_%']),
    ('nacional', ['%_nacional_%']),
    ('zona', ['%_zona_%', '%_z_%']),
    ('celula', ['%_celula_%']),
]

print('\nMissing granularidade matches:')
for name, pats in patterns:
    for pat in pats:
        cur.execute("SELECT COUNT(*) FROM arquivos WHERE (LOWER(nome) LIKE ? OR LOWER(caminho) LIKE ?) AND (granularidade IS NULL OR granularidade = '')", (pat, pat))
        print(name, pat, cur.fetchone()[0])

print('\nSelo base counts:')
cur.execute("SELECT COUNT(*) FROM arquivos WHERE LOWER(base)='selo'")
print(cur.fetchone()[0])

print('\nMissing granularidade with base=selo:')
cur.execute("SELECT COUNT(*) FROM arquivos WHERE LOWER(base)='selo' AND (granularidade IS NULL OR granularidade = '')")
print(cur.fetchone()[0])

conn.close()
