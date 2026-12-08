import unittest

import pandas as pd

from dashboard import summarize_search_results


class DashboardDataTests(unittest.TestCase):
    def test_summarizes_search_results(self):
        dataframe = pd.DataFrame([
            {
                "tamanho": 1024,
                "data_modificacao": "2026-02-01 10:00:00",
                "ano": "2026",
                "servico": "SMP",
            },
            {
                "tamanho": 2048,
                "data_modificacao": "2026-03-01 10:00:00",
                "ano": "2026",
                "servico": "SMP",
            },
            {
                "tamanho": 512,
                "data_modificacao": "2025-12-01 10:00:00",
                "ano": "2025",
                "servico": "SCM",
            },
            {
                "tamanho": 0,
                "data_modificacao": None,
                "ano": None,
                "servico": None,
            },
        ])

        data = summarize_search_results(dataframe)

        self.assertEqual(data["total_files"], 4)
        self.assertEqual(data["total_bytes"], 3584)
        self.assertEqual(data["last_modified"], "2026-03-01 10:00:00")
        self.assertEqual(data["by_year"], [
            ("2026", 2),
            ("2025", 1),
            ("Não classificado", 1),
        ])
        self.assertEqual(data["by_service"], [
            ("SMP", 2),
            ("Não classificado", 1),
            ("SCM", 1),
        ])
        self.assertFalse(data["limit_reached"])

    def test_marks_results_at_the_display_limit(self):
        dataframe = pd.DataFrame([{
            "tamanho": 1,
            "data_modificacao": None,
            "ano": "2026",
            "servico": "SCM",
        }])

        data = summarize_search_results(dataframe, limit=1)

        self.assertTrue(data["limit_reached"])

    def test_summarizes_empty_results(self):
        dataframe = pd.DataFrame(
            columns=["tamanho", "data_modificacao", "ano", "servico"]
        )

        data = summarize_search_results(dataframe)

        self.assertEqual(data["total_files"], 0)
        self.assertEqual(data["total_bytes"], 0)
        self.assertIsNone(data["last_modified"])
        self.assertEqual(data["by_year"], [])
        self.assertEqual(data["by_service"], [])
        self.assertFalse(data["limit_reached"])


if __name__ == "__main__":
    unittest.main()
