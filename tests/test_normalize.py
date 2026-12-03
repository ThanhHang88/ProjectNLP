import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from normalize import norm_date, norm_text, norm_total, parse_amount  # noqa: E402


class TestNormalize(unittest.TestCase):
    def test_norm_text(self):
        self.assertEqual(norm_text("Cửa Hàng ABC!"), "cửahàngabc")
        self.assertEqual(norm_text(None), "")

    def test_norm_date(self):
        self.assertEqual(norm_date("25 Dec 2018"), "2018-12-25")
        self.assertEqual(norm_date("12/03/2021 14:30"), "2021-03-12")
        self.assertEqual(norm_date("Ngày 5 tháng 4 năm 2020"), "2020-04-05")
        self.assertEqual(norm_date("2019-08-01"), "2019-08-01")

    def test_parse_amount_and_norm_total(self):
        self.assertEqual(parse_amount("12.500đ"), 12500.0)
        self.assertEqual(parse_amount("RM 1,234.50"), 1234.5)
        self.assertEqual(parse_amount("9.00"), 9.0)
        self.assertIsNone(parse_amount("không có số"))
        self.assertEqual(norm_total("12.500đ"), "12500.00")
        self.assertEqual(norm_total(None), "")


if __name__ == "__main__":
    unittest.main()
