import sqlite3
import os

DB = os.path.join(os.path.dirname(__file__), '..', 'cache_sftp.db')
DB = os.path.normpath(DB)
conn = sqlite3.connect(DB)
c = conn.cursor()
print('Distinct subtipo (top 200 by count):')
for s, cnt in c.execute("SELECT COALESCE(subtipo,'') as s, COUNT(*) FROM arquivos GROUP BY s ORDER BY COUNT(*) DESC LIMIT 200"):
    print(repr(s), cnt)

print('\nSamples where subtipo contains variant of NAO (case-insensitive):')
for row in c.execute("SELECT caminho, subtipo FROM arquivos WHERE lower(COALESCE(subtipo,'')) LIKE '%nao%' OR lower(COALESCE(subtipo,'')) LIKE '%nao%' OR lower(COALESCE(subtipo,'')) LIKE '%n%o%' LIMIT 50"):
    print(row)

# Specific exact matches
print('\nExact matches for common forms:')
for form in ["NÃO_PROCESSADO","NÃO PROCESSADO","NAO_PROCESSADO","NAO PROCESSADO","NÃO_PROCESSADO".upper()]:
    rows = c.execute("SELECT COUNT(*) FROM arquivos WHERE COALESCE(subtipo,'') = ?", (form,)).fetchone()[0]
    print(form, rows)

conn.close()
print('\nDone')
