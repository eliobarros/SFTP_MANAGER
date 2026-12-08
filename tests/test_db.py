import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db


class InitDbTests(unittest.TestCase):
    def test_init_db_rebuilds_existing_indicator_fts_index(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "cache_sftp.db"
            conn = sqlite3.connect(db_path)
            conn.execute("""
                CREATE TABLE arquivos (
                    caminho TEXT PRIMARY KEY,
                    indicadores TEXT,
                    servico TEXT,
                    tipo TEXT,
                    subtipo TEXT,
                    prestadora TEXT,
                    ano TEXT,
                    mes TEXT,
                    base TEXT,
                    granularidade TEXT
                )
            """)
            conn.execute(
                "INSERT INTO arquivos(caminho, indicadores) VALUES(?, ?)",
                (
                    "/claro/historico/smp/2026/1/01/processado/rawdata/"
                    "BASE_PROCESSADA_SMP_IND4aIND7_012026_CLARO.csv.zip",
                    "IND1,IND2",
                ),
            )
            conn.execute("""
                CREATE VIRTUAL TABLE arquivos_fts USING fts5(
                    indicadores,
                    content='arquivos',
                    content_rowid='rowid'
                )
            """)
            conn.execute("CREATE TABLE arquivos_old (indicadores TEXT)")
            conn.execute("CREATE INDEX idx_prestadora ON arquivos_old(indicadores)")
            conn.execute("""
                CREATE TRIGGER arquivos_ai AFTER INSERT ON arquivos_old BEGIN
                    SELECT 1;
                END
            """)
            conn.execute("""
                CREATE TRIGGER arquivos_ad AFTER DELETE ON arquivos_old BEGIN
                    SELECT 1;
                END
            """)
            conn.execute("""
                CREATE TRIGGER arquivos_au AFTER UPDATE ON arquivos_old BEGIN
                    SELECT 1;
                END
            """)
            conn.commit()
            conn.close()

            with patch.object(db, "DB_FILE", str(db_path)):
                db.init_db()
                db.init_db()

            conn = sqlite3.connect(db_path)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM arquivos_fts WHERE indicadores MATCH 'IND1'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger' "
                    "AND tbl_name = 'arquivos'"
                ).fetchone()[0],
                3,
            )
            index_names = {
                row[1]: row[2]
                for row in conn.execute("PRAGMA index_list('arquivos')")
            }
            self.assertEqual(index_names["idx_prestadora"], 0)
            self.assertEqual(index_names["idx_prestadora_ano"], 0)
            self.assertIn("idx_search_tipo", index_names)
            self.assertIn("idx_filtros_classificacao", index_names)
            self.assertIn("idx_ano_mes", index_names)
            self.assertIn("idx_base_lower", index_names)
            self.assertIn("idx_granularidade_lower", index_names)
            self.assertIn("idx_tipo_tabela", index_names)
            self.assertIn("idx_nome_tabela", index_names)
            self.assertEqual(
                conn.execute(
                    "SELECT tipo_tabela, nome_tabela FROM arquivos"
                ).fetchone(),
                ("Processada", "BASE_PROCESSADA_IND4aIND7_SMP"),
            )
            conn.execute(
                "INSERT INTO arquivos(caminho, indicadores) VALUES(?, ?)",
                ("novo.csv", "IND4"),
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM arquivos_fts WHERE indicadores MATCH 'IND4'"
                ).fetchone()[0],
                1,
            )
            conn.close()


if __name__ == "__main__":
    unittest.main()
