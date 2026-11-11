import sqlite3
import unicodedata

filters = {'subtipo':['NÃO_PROCESSADO']}
limit=200

query = "SELECT a.caminho, a.servico, a.tipo, a.subtipo, a.indicadores, a.ano, a.mes, a.data_modificacao, a.status_entrega, a.base, a.selo, a.granularidade, a.janela, a.tamanho FROM arquivos a"
params = []

indicador = filters.get('indicador')
if indicador:
    query += " JOIN arquivos_fts f ON a.rowid = f.rowid"
    if isinstance(indicador, list):
        match_expr = " OR ".join(indicador)
    else:
        match_expr = indicador
    query += " WHERE f.indicadores MATCH ?"
    params.append(match_expr)
else:
    query += " WHERE 1=1"

# add_filter implementation
def add_filter(field, values, lowercase=False, normalize=False):
    global query, params
    if values:
        if normalize:
            normalized_values = []
            for value in values:
                if value is None:
                    normalized_values.append(None)
                else:
                    normalized_values.append(str(value).strip().lower())
            query += f" AND LOWER(a.{field}) IN ({','.join('?'*len(normalized_values))})"
            params.extend(normalized_values)
        elif lowercase:
            query += f" AND LOWER(a.{field}) IN ({','.join('?'*len(values))})"
            params.extend([str(v).lower() for v in values])
        else:
            query += f" AND a.{field} IN ({','.join('?'*len(values))})"
            params.extend(values)

# apply logic for subtipo
subtipo_filter_raw = filters.get('subtipo')
apply_subtipo_post = False
if subtipo_filter_raw:
    for v in subtipo_filter_raw:
        if isinstance(v, str) and v.strip():
            vn = unicodedata.normalize('NFKD', v).upper()
            if 'NAO' in vn or 'NÃO' in vn or 'NAO_PROCESSADO' in vn or 'NÃO_PROCESSADO' in vn:
                apply_subtipo_post = True
                break
if not apply_subtipo_post:
    add_filter('subtipo', subtipo_filter_raw)

# other filters absent
base_filter_raw = filters.get('base') or []
has_selo_in_filter = any(isinstance(v, str) and v.strip().lower().startswith('selo') for v in base_filter_raw)
if not has_selo_in_filter:
    query += ' LIMIT ?'
    params.append(limit)

print('QUERY:\n', query)
print('PARAMS:', params)

# execute
import pandas as pd
conn = sqlite3.connect('cache_sftp.db')
try:
    df = pd.read_sql(query, conn, params=params)
    print('ROWS', len(df))
except Exception as e:
    print('ERROR', e)
finally:
    conn.close()
