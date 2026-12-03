import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from validator import (  # noqa: E402
    detect_language,
    parse_amount_with_currency,
    parse_and_validate_json,
    validate_date,
    validate_input,
    validate_semantics,
)


class TestValidator(unittest.TestCase):
    def test_validate_input_and_method_limits(self):
        ok, _, code, _ = validate_input("   ", method="deepseek-zs")
        self.assertFalse(ok)
        self.assertEqual(code, "INPUT_TOO_SHORT")

        ok, _, code, _ = validate_input("----------!!!!", method="deepseek-zs")
        self.assertFalse(ok)
        self.assertEqual(code, "NO_ALNUM")

        text_7000 = "A" * 7000
        ok_fs, _, code_fs, _ = validate_input(text_7000, method="qwen2.5-3b-fs")
        self.assertFalse(ok_fs)
        self.assertEqual(code_fs, "INPUT_TOO_LONG")

        ok_zs, _, _, _ = validate_input(text_7000, method="qwen2.5-3b")
        self.assertTrue(ok_zs)

        ok_nfc, cleaned, _, _ = validate_input("Hoá đơn\x00\x07 siêu thị ABC", normalize_unicode=True)
        self.assertTrue(ok_nfc)
        self.assertNotIn("\x00", cleaned)

    def test_detect_language(self):
        self.assertEqual(detect_language("HÓA ĐƠN BÁN LẺ\nCửa hàng Tiện Lợi\nTổng cộng: 50.000đ"), "vi")
        self.assertEqual(detect_language("TAX INVOICE\nSUNWAY TRADING SDN BHD\nTOTAL RM 25.00"), "en")

    def test_parse_and_validate_json(self):
        raw_fence = '```json\n{"seller": "ABC", "address": "123 St", "date": "01/01/2020", "total": "10.00"}\n```'
        fields, valid, err = parse_and_validate_json(raw_fence)
        self.assertTrue(valid)
        self.assertIsNone(err)
        self.assertEqual(fields["seller"], "ABC")

        # Thiếu key
        _, valid, err = parse_and_validate_json('{"seller": "ABC", "address": "123"}')
        self.assertFalse(valid)
        self.assertIn("thiếu khoá", err)

        # Thừa key
        _, valid, err = parse_and_validate_json(
            '{"seller": "A", "address": "B", "date": "1/1/2020", "total": "10", "extra": "x"}'
        )
        self.assertFalse(valid)
        self.assertIn("thừa khoá", err)

        # Sai kiểu (list/int)
        _, valid, err = parse_and_validate_json(
            '{"seller": ["A"], "address": null, "date": null, "total": null}'
        )
        self.assertFalse(valid)
        self.assertIn("phải là string hoặc null", err)

    def test_validate_date_strict(self):
        iso, ok, _ = validate_date("29/02/2020")
        self.assertTrue(ok)
        self.assertEqual(iso, "2020-02-29")

        iso, ok, code = validate_date("30/02/2020")
        self.assertFalse(ok)
        self.assertIsNone(iso)
        self.assertEqual(code, "INVALID_DATE")

        iso, ok, code = validate_date("13/88/2020")
        self.assertFalse(ok)
        self.assertEqual(code, "INVALID_DATE")

    def test_amount_and_currency(self):
        val, cur, err = parse_amount_with_currency("RM 45.90", lang="en")
        self.assertEqual(val, 45.9)
        self.assertEqual(cur, "MYR")
        self.assertIsNone(err)

        val, cur, err = parse_amount_with_currency("119.000đ", lang="vi")
        self.assertEqual(val, 119000.0)
        self.assertEqual(cur, "VND")
        self.assertIsNone(err)

        val, _, err = parse_amount_with_currency("B.119.014", lang="vi")
        self.assertIsNone(val)
        self.assertEqual(err, "INVALID_TOTAL_OCR")

    def test_validate_semantics_checks(self):
        raw = "SIÊU THỊ MINIMART\n123 Lê Lợi, Hà Nội\nNgày: 15/05/2021\nTổng cộng: 150.000đ"
        sem = validate_semantics(
            {"seller": "SIÊU THỊ MINIMART", "address": "123 Lê Lợi, Hà Nội", "date": "15/05/2021", "total": "150.000đ"},
            raw_text=raw,
            lang="vi",
        )
        self.assertEqual(sem["validation_status"], "valid")
        self.assertEqual(sem["date_iso"], "2021-05-15")
        self.assertEqual(sem["total_num"], 150000.0)
        self.assertEqual(sem["currency"], "VND")

        # Hallucination check
        sem_hal = validate_semantics(
            {"seller": "CỬA HÀNG MA", "address": "999 Đường Không Có", "date": "15/05/2021", "total": "150.000đ"},
            raw_text=raw,
            lang="vi",
        )
        self.assertEqual(sem_hal["validation_status"], "warning")
        self.assertIn("SELLER_NOT_IN_TEXT", sem_hal["validation_notes"])
        self.assertIn("ADDRESS_NOT_IN_TEXT", sem_hal["validation_notes"])


if __name__ == "__main__":
    unittest.main()
