import sqlite3
import pandas as pd
import unicodedata

DB = 'cache_sftp.db'
conn = sqlite3.connect(DB)
query = "SELECT caminho, subtipo FROM arquivos LIMIT 50000"
df = pd.read_sql(query, conn)
conn.close()

print('Loaded', len(df), 'rows')

filters = {'subtipo': ['NÃO_PROCESSADO']}
subtipo_filter_raw = filters.get('subtipo')
apply_subtipo_post = False
for v in subtipo_filter_raw:
    if isinstance(v, str) and v.strip():
        vn = unicodedata.normalize('NFKD', v).upper()
        if 'NAO' in vn or 'NÃO' in vn or 'NAO_PROCESSADO' in vn or 'NÃO_PROCESSADO' in vn:
            apply_subtipo_post = True
            break
print('apply_subtipo_post', apply_subtipo_post)

if apply_subtipo_post:
    def _norm(s):
        s = str(s or '')
        s = unicodedata.normalize('NFKD', s).upper()
        return ''.join(ch for ch in s if not unicodedata.combining(ch))
    requested = [str(v) for v in subtipo_filter_raw if str(v).strip()]
    req_norm = set(_norm(r) for r in requested)
    nao_requested = any('NAO' in r and 'PROCESSADO' in r for r in req_norm)
    print('req_norm', req_norm, 'nao_requested', nao_requested)
    mask = pd.Series([False] * len(df))
    for val in df.get('subtipo', pd.Series([''] * len(df))):
        vn = _norm(val)
        if vn in req_norm:
            mask = mask | (df['subtipo'].astype(str).apply(lambda x: _norm(x) == vn))
        if nao_requested and (vn == '' or vn is None):
            mask = mask | (df['subtipo'].astype(str).str.strip() == '')
    print('matched', mask.sum())
    print(df[mask].head())
else:
    print('No post filter applied')
