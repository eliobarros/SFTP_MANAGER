from db import get_conn, init_db

"""
Migra valores existentes na coluna `selo` para `base='selo'` e
`granularidade` = 'nacional'|'estadual'|'municipal'.
Este script não remove a coluna `selo`; apenas copia os valores.
Execute em ambiente controlado.
"""

if __name__ == '__main__':
    init_db()
    conn = get_conn()
    cur = conn.cursor()

    # Varre a base procurando por ocorrências de 'SELO' no nome ou caminho
    # e define base='selo' + granularidade adequada quando encontrado.
    total_updated = 0

    def _update_for(term, gran):
        pattern_term = f"%{term}%"
        # Atualiza quando o nome ou caminho contenha as palavras-chave
        cur.execute(
            """
            UPDATE arquivos
            SET base = 'selo', granularidade = ?
            WHERE (LOWER(nome) LIKE LOWER(?) OR LOWER(caminho) LIKE LOWER(?))
              AND (base IS NULL OR LOWER(base) != 'selo')
            """,
            (gran, pattern_term, pattern_term)
        )
        conn.commit()
        updated = cur.rowcount
        print(f"Atualizados ({gran}): {updated}")
        return updated

    # Nacional, Estadual, Municipal
    total_updated += _update_for('SELO%NACIONAL', 'nacional')
    total_updated += _update_for('SELO%ESTADUAL', 'estadual')
    total_updated += _update_for('SELO%MUNICIPAL', 'municipal')

    # Também tenta padrões separados caso palavras não estejam juntas (ex: 'SELO' e 'NACIONAL' em partes diferentes)
    for kw, gran in [('NACIONAL','nacional'), ('ESTADUAL','estadual'), ('MUNICIPAL','municipal')]:
        cur.execute(
            """
            UPDATE arquivos
            SET base = 'selo', granularidade = ?
            WHERE ((LOWER(nome) LIKE LOWER('%selo%') AND LOWER(nome) LIKE LOWER(?))
                   OR (LOWER(caminho) LIKE LOWER('%selo%') AND LOWER(caminho) LIKE LOWER(?)))
              AND (base IS NULL OR LOWER(base) != 'selo')
            """,
            (gran, f"%{kw}%", f"%{kw}%")
        )
        conn.commit()
        updated = cur.rowcount
        total_updated += updated
        print(f"Atualizados (separado {kw}): {updated}")

    print(f"Total atualizado: {total_updated}")
    conn.close()
