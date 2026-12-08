import json
import unittest
from pathlib import Path

from table_classifier import TABLE_TYPES, classify_table


class TableClassifierTests(unittest.TestCase):
    def test_classifies_every_catalog_mask(self):
        catalog_path = Path(__file__).parents[1] / "table_catalog.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

        for rule in catalog:
            with self.subTest(mask=rule["mascara_nome"]):
                filename = rule["mascara_nome"]
                for placeholder, value in (
                    ("MMAAAA", "012026"),
                    ("PRESTADORA", "CLARO"),
                    ("SERVIÇO", "SCM"),
                    ("AAAA", "2026"),
                    ("Sx", "S2"),
                    ("Vxx", "V01"),
                    ("_MM_", "_01_"),
                ):
                    filename = filename.replace(placeholder, value)

                path = rule["local"]
                for placeholder, value in (
                    ("prestadora", "claro"),
                    ("ano", "2026"),
                    ("semestre", "1"),
                    ("mês", "01"),
                    ("SERVIÇO", "scm"),
                    ("mulitplo", "multiplo"),
                ):
                    path = path.replace(placeholder, value)
                path = f"{path}{filename}"

                self.assertEqual(
                    classify_table(filename, path),
                    (rule["tipo"], rule["nome_tabela"]),
                )

    def test_returns_none_for_unknown_file(self):
        self.assertIsNone(
            classify_table(
                "arquivo_desconhecido.csv.zip",
                "/claro/historico/smp/2026/1/01/processado/rawdata/",
            )
        )

    def test_exposes_only_catalog_types(self):
        self.assertEqual(
            TABLE_TYPES,
            ("Processada", "Agregada", "Indicador", "Indices_Selos"),
        )


if __name__ == "__main__":
    unittest.main()
