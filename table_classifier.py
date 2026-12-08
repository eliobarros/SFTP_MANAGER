import json
import re
import unicodedata
from pathlib import Path


_CATALOG_PATH = Path(__file__).with_name("table_catalog.json")
with _CATALOG_PATH.open(encoding="utf-8") as catalog_file:
    _CATALOG = json.load(catalog_file)

TABLE_TYPES = tuple(dict.fromkeys(item["tipo"] for item in _CATALOG))

_FILENAME_PLACEHOLDERS = {
    "MMAAAA": r"\d{6}",
    "PRESTADORA": r"[^/]+",
    "SERVICO": r"[^/]+",
    "AAAA": r"\d{4}",
    "Sx": r"S[A-Z0-9]+",
    "Vxx": r"V[A-Z0-9]+",
    "MM": r"\d{2}",
}

_PATH_PLACEHOLDERS = {
    "PRESTADORA": r"[^/]+",
    "ANO": r"\d{4}",
    "SEMESTRE": r"[^/]+",
    "MES": r"[^/]+",
    "SERVICO": r"[^/]+",
    "MULTIPLO": r"(?:MULTIPLO|MULITPLO)",
    "MULITPLO": r"(?:MULTIPLO|MULITPLO)",
}


def _normalize(value):
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).upper()


def _filename_regex(mask):
    pattern = re.escape(_normalize(mask))
    for placeholder, expression in sorted(
        _FILENAME_PLACEHOLDERS.items(), key=lambda item: len(item[0]), reverse=True
    ):
        pattern = pattern.replace(
            re.escape(_normalize(placeholder)), f"(?:{expression})"
        )
    return re.compile(f"^{pattern}$")


def _path_regex(template):
    parts = [
        _normalize(part)
        for part in str(template).replace("\\", "/").split("/")
        if part
    ]
    pattern_parts = [
        _PATH_PLACEHOLDERS.get(part, re.escape(part))
        for part in parts
    ]
    return re.compile(r"(?:^|/)" + "/".join(pattern_parts) + r"(?:/|$)")


_RULES = tuple(
    (
        item["tipo"],
        item["nome_tabela"],
        _filename_regex(item["mascara_nome"]),
        _path_regex(item["local"]),
    )
    for item in _CATALOG
)


def classify_table(file_name, path):
    """Return the catalog's (type, table name) for a matching SFTP file."""
    basename = str(file_name or "").replace("\\", "/").rsplit("/", 1)[-1]
    normalized_name = _normalize(basename)
    normalized_path = _normalize(str(path or "").replace("\\", "/"))

    matches = [
        (table_type, table_name)
        for table_type, table_name, name_pattern, path_pattern in _RULES
        if name_pattern.fullmatch(normalized_name)
        and path_pattern.search(normalized_path)
    ]
    return matches[0] if len(matches) == 1 else None
