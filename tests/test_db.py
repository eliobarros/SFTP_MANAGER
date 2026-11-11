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
                    indicadores TEXT
                )
            """)
            conn.execute(
                "INSERT INTO arquivos(caminho, indicadores) VALUES(?, ?)",
                ("arquivo.csv", "IND1,IND2"),
            )
            conn.execute("""
                CREATE VIRTUAL TABLE arquivos_fts USING fts5(
                    indicadores,
                    content='arquivos',
                    content_rowid='rowid'
                )
            """)
            conn.execute("CREATE TABLE arquivos_old (indicadores TEXT)")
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
