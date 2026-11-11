import sqlite3, unicodedata
conn = sqlite3.connect('cache_sftp.db')
c = conn.cursor()
count=0
sample=[]
for row in c.execute("SELECT caminho FROM arquivos"):
    caminho=row[0]
    if not caminho: continue
    p = caminho.replace('\\\\','/').replace('\\','/').upper()
    parts = [unicodedata.normalize('NFKD', seg).upper() for seg in p.split('/') if seg]
    norm_parts=[]
    for s in parts:
        s2=''.join(ch for ch in s if not unicodedata.combining(ch))
        s2=s2.replace(' ', '_').replace('-', '_')
        s2=''.join(ch for ch in s2 if (ch.isalnum() or ch=='_'))
        norm_parts.append(s2)
    if any(seg=='NAO_PROCESSADO' for seg in norm_parts):
        count+=1
        if len(sample)<10:
            sample.append((caminho,norm_parts))
print('found',count)
for s in sample:
    print(s[0])
conn.close()
