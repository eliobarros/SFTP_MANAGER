import sqlite3

"""
Reclassifica o campo `granularidade` de toda a tabela `arquivos` conforme as regras atuais.
Padrões aplicados em ordem de prioridade:
- estadual: _UF_ ou _ESTADUAL_
- municipal: _MUNICIPAL_ ou _M_
- nacional: _NACIONAL_
- zona: _ZONA_ ou _Z_
- celula: _CELULA_

O script substitui o valor armazenado em todos os registros para a classificação correta
baseada no nome e no caminho do arquivo.
"""

SQL_UPDATE = """
UPDATE arquivos
SET granularidade = CASE
    WHEN (
        instr(lower(nome), '_uf_') > 0 OR instr(lower(caminho), '_uf_') > 0 OR
        instr(lower(nome), '_estadual_') > 0 OR instr(lower(caminho), '_estadual_') > 0 OR
        (instr(lower(nome), 'selo') > 0 AND instr(lower(nome), 'estadual') > 0)
    ) THEN 'estadual'
    WHEN (
        instr(lower(nome), '_municipal_') > 0 OR instr(lower(caminho), '_municipal_') > 0 OR
        instr(lower(nome), '_m_') > 0 OR instr(lower(caminho), '_m_') > 0 OR
        (instr(lower(nome), 'selo') > 0 AND instr(lower(nome), 'municipal') > 0)
    ) THEN 'municipal'
    WHEN (
        instr(lower(nome), '_nacional_') > 0 OR instr(lower(caminho), '_nacional_') > 0 OR
        (instr(lower(nome), 'selo') > 0 AND instr(lower(nome), 'nacional') > 0)
    ) THEN 'nacional'
    WHEN (
        instr(lower(nome), '_zona_') > 0 OR instr(lower(caminho), '_zona_') > 0 OR
        instr(lower(nome), '_z_') > 0 OR instr(lower(caminho), '_z_') > 0
    ) THEN 'zona'
    WHEN (
        instr(lower(nome), '_celula_') > 0 OR instr(lower(caminho), '_celula_') > 0
    ) THEN 'celula'
    ELSE NULL
END
"""

if __name__ == '__main__':
    conn = sqlite3.connect('cache_sftp.db')
    cur = conn.cursor()

    cur.execute(SQL_UPDATE)
    updated = cur.rowcount
    conn.commit()

    print('Registros atualizados:', updated)

    print('\nContagem final por granularidade:')
    cur.execute("SELECT COALESCE(LOWER(granularidade), '<empty>'), COUNT(*) FROM arquivos GROUP BY LOWER(granularidade) ORDER BY COUNT(*) DESC")
    for row in cur.fetchall():
        print(row)

    print('\nRegistros sem granularidade após reclassificação:')
    cur.execute("SELECT COUNT(*) FROM arquivos WHERE granularidade IS NULL OR granularidade = ''")
    print(cur.fetchone()[0])

    conn.close()
