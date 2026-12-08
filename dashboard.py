def summarize_search_results(dataframe, limit=50000):
    import pandas as pd

    def grouped_counts(column):
        values = dataframe[column].fillna("").astype(str).str.strip()
        values = values.mask(values == "", "Não classificado")
        counts = values.value_counts()
        return [(label, int(count)) for label, count in counts.items()]

    sizes = pd.to_numeric(dataframe["tamanho"], errors="coerce").fillna(0)
    modifications = dataframe["data_modificacao"].dropna().astype(str)
    last_modified = modifications.max() if not modifications.empty else None

    by_year = grouped_counts("ano")
    by_year.sort(
        key=lambda item: (
            0 if item[0].isdigit() and len(item[0]) == 4 else 1,
            -int(item[0]) if item[0].isdigit() and len(item[0]) == 4 else item[0],
        )
    )

    by_service = grouped_counts("servico")
    by_service.sort(key=lambda item: (-item[1], item[0]))

    return {
        "total_files": len(dataframe),
        "total_bytes": int(sizes.sum()),
        "last_modified": last_modified,
        "by_year": by_year[:8],
        "by_service": by_service[:6],
        "limit_reached": len(dataframe) >= limit,
    }
