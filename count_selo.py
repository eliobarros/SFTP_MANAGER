import sqlite3

c = sqlite3.connect('cache_sftp.db')
cur = c.cursor()
cur.execute("SELECT COUNT(*) FROM arquivos WHERE LOWER(base)='selo'")
print('base selo total:', cur.fetchone()[0])
for g in ['nacional','estadual','municipal']:
    cur.execute('SELECT COUNT(*) FROM arquivos WHERE LOWER(base)=? AND LOWER(granularidade)=?', ('selo', g))
    print(g, cur.fetchone()[0])
c.close()
