import csv
import os
import tempfile
import unittest
import zipfile

from merger import process_merge


class ProcessMergeTests(unittest.TestCase):
    def _make_zip(self, directory, filename, csv_name, contents):
        zip_path = os.path.join(directory, filename)
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(csv_name, contents)
        return zip_path

    def test_merges_matching_headers_and_separates_different_layouts(self):
        with tempfile.TemporaryDirectory() as directory:
            same_layout_a = self._make_zip(
                directory, "smp_a.zip", "smp_a.csv", "id;valor\n1;A\n"
            )
            same_layout_b = self._make_zip(
                directory, "smp_b.zip", "smp_b.csv", "id;valor\n2;B\n"
            )
            other_layout = self._make_zip(
                directory, "scm.zip", "scm.csv", "id;descricao\n3;C\n"
            )
            items = [
                {
                    "local_path": path,
                    "caminho_sftp": path,
                    "indicadores": None,
                    "tipo": "PROCESSADO",
                    "subtipo": "RAWDATA",
                }
                for path in (same_layout_a, same_layout_b, other_layout)
            ]
            logs = []

            process_merge(items, directory, logs.append)

            outputs = [
                name
                for name in os.listdir(directory)
                if name.startswith("UNIFICADO_SEM_IND_PROCESSADO_RAWDATA")
                and name.upper().endswith(".CSV")
            ]
            self.assertEqual(len(outputs), 2)

            output_rows = {}
            for name in outputs:
                with open(os.path.join(directory, name), encoding="utf-8", newline="") as file:
                    output_rows[name] = list(csv.reader(file, delimiter=";"))

            merged_same_layout = next(
                rows for rows in output_rows.values() if rows[0][:2] == ["id", "valor"]
            )
            separate_layout = next(
                rows for rows in output_rows.values() if rows[0][:2] == ["id", "descricao"]
            )
            self.assertEqual(merged_same_layout[1][:-1], ["1", "A"])
            self.assertEqual(merged_same_layout[2][:-1], ["2", "B"])
            self.assertEqual(separate_layout[1][:-1], ["3", "C"])
            self.assertTrue(any("2 arquivo(s)" in message for message in logs))
            self.assertTrue(any("1 arquivo(s)" in message for message in logs))

    def test_header_field_order_must_match(self):
        with tempfile.TemporaryDirectory() as directory:
            first = self._make_zip(
                directory, "first.zip", "first.csv", "id;valor\n1;A\n"
            )
            reordered = self._make_zip(
                directory, "reordered.zip", "reordered.csv", "valor;id\nB;2\n"
            )
            items = [
                {
                    "local_path": path,
                    "indicadores": "IND1",
                    "tipo": "PROCESSADO",
                    "subtipo": "RAWDATA",
                }
                for path in (first, reordered)
            ]

            process_merge(items, directory, lambda _message: None)

            outputs = [
                name
                for name in os.listdir(directory)
                if name.startswith("UNIFICADO_IND1_PROCESSADO_RAWDATA")
                and name.upper().endswith(".CSV")
            ]
            self.assertEqual(len(outputs), 2)


if __name__ == "__main__":
    unittest.main()
