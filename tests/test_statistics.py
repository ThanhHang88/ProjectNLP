import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from evaluate import bootstrap_macro_f1_ci, paired_bootstrap_test  # noqa: E402


class TestStatistics(unittest.TestCase):
    def _make_rows(self, correct_flags):
        rows = []
        for idx, ok in enumerate(correct_flags):
            rows.append({
                "doc_id": f"doc/{idx}",
                "g_seller": "ABC",
                "p_seller": "ABC" if ok else "XYZ",
                "g_address": "123 St",
                "p_address": "123 St",
                "g_date": "01/01/2020",
                "p_date": "01/01/2020",
                "g_total": "10.00",
                "p_total": "10.00",
            })
        return rows

    def test_bootstrap_ci_bounds(self):
        rows = self._make_rows([True] * 8 + [False] * 2)
        lo, hi = bootstrap_macro_f1_ci(rows, n_boot=200, seed=42)
        self.assertLessEqual(lo, hi)
        self.assertGreaterEqual(lo, 0.0)
        self.assertLessEqual(hi, 100.0)

    def test_paired_bootstrap_significant_and_identical(self):
        rows_a = self._make_rows([True] * 20)
        rows_b = self._make_rows([False] * 20)
        res = paired_bootstrap_test(rows_a, rows_b, n_boot=200, seed=42)
        self.assertGreater(res["diff_macro_f1"], 0)
        self.assertLess(res["p_value_bootstrap"], 0.05)
        self.assertLess(res["mcnemar_p"], 0.05)

        res_same = paired_bootstrap_test(rows_a, rows_a, n_boot=200, seed=42)
        self.assertEqual(res_same["diff_macro_f1"], 0.0)
        self.assertEqual(res_same["mcnemar_p"], 1.0)


if __name__ == "__main__":
    unittest.main()
