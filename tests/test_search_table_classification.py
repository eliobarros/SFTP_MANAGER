import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db
import search


class TableClassificationSearchTests(unittest.TestCase):
    def test_filters_and_searches_table_classification(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "cache_sftp.db"
            with patch.object(db, "DB_FILE", str(db_path)):
                db.init_db()

            conn = sqlite3.connect(db_path)
            conn.executemany(
                "INSERT INTO arquivos (caminho, tipo_tabela, nome_tabela) "
                "VALUES (?, ?, ?)",
                [
                    ("/smp/processado/a.zip", "Processada", "BASE_PROCESSADA_A"),
                    ("/smp/agregado/b.zip", "Indicador", "BASE_INDICADOR_B"),
                ],
            )
            conn.commit()
            conn.close()

            with patch.object(search, "DB_FILE", str(db_path)):
                filtered = search.search_files({"tipo_tabela": ["INDICADOR"]})
                text_search = search.search_files(
                    {"busca_livre": "BASE_INDICADOR_B"}
                )

        self.assertEqual(filtered["nome_tabela"].tolist(), ["BASE_INDICADOR_B"])
        self.assertEqual(filtered["tipo_tabela"].tolist(), ["Indicador"])
        self.assertEqual(text_search["nome_tabela"].tolist(), ["BASE_INDICADOR_B"])


if __name__ == "__main__":
    unittest.main()
