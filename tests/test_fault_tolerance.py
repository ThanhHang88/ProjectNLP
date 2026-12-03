import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from db import connect, insert_user_document  # noqa: E402
from extractors import llm  # noqa: E402
from service import extract_with_pipeline  # noqa: E402


class TestFaultTolerance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = Path(self.tmp.name)
        self.con = connect(self.db_path)
        insert_user_document(
            self.con,
            "custom/ft1",
            "vi",
            "SIÊU THỊ ABC\n123 Lê Lợi\nNgày: 10/10/2021\nTổng cộng: 100.000đ",
        )

    def tearDown(self):
        self.con.close()
        for p in (self.db_path, Path(f"{self.db_path}-wal"), Path(f"{self.db_path}-shm")):
            if p.exists():
                p.unlink()

    def test_env_missing_or_placeholder(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-..."}):
            with self.assertRaises(llm.ConfigurationError):
                llm._env("DEEPSEEK_API_KEY")

    def test_repair_retry_on_invalid_json(self):
        bad_res = {
            "fields": {"seller": None, "address": None, "date": None, "total": None},
            "valid_json": False,
            "schema_error": "thiếu khoá",
            "raw_output": '{"seller": "SIÊU THỊ ABC"}',
            "latency_ms": 100,
            "tokens_in": 50,
            "tokens_out": 10,
            "model_version": "deepseek-chat",
        }
        good_rep = {
            "fields": {"seller": "SIÊU THỊ ABC", "address": "123 Lê Lợi", "date": "10/10/2021", "total": "100.000đ"},
            "valid_json": True,
            "schema_error": None,
            "raw_output": '{"seller": "SIÊU THỊ ABC", "address": "123 Lê Lợi", "date": "10/10/2021", "total": "100.000đ"}',
            "latency_ms": 80,
            "tokens_in": 60,
            "tokens_out": 30,
            "model_version": "deepseek-chat",
        }
        with patch("extractors.llm.deepseek_extract", return_value=bad_res), \
             patch("extractors.llm.repair_json_extract", return_value=good_rep) as mock_rep:
            res = extract_with_pipeline(
                "SIÊU THỊ ABC\n123 Lê Lợi\nNgày: 10/10/2021\nTổng cộng: 100.000đ",
                method="deepseek-zs",
                allow_fallback=False,
                allow_repair=True,
                doc_id="custom/ft1",
                con=self.con,
            )
            mock_rep.assert_called_once()
            self.assertEqual(res["repaired"], 1)
            self.assertEqual(res["attempts"], 2)
            self.assertTrue(res["valid_json"])
            self.assertEqual(res["fields"]["seller"], "SIÊU THỊ ABC")

    def test_fallback_chain_and_error_logging(self):
        # DeepSeek lỗi 402 -> Ollama tắt (ConnectError) -> rơi xuống regex
        with patch("extractors.llm.load_fewshot", return_value=[]), \
             patch("extractors.llm.deepseek_extract", side_effect=RuntimeError("DeepSeek: 402 Insufficient Balance")), \
             patch("extractors.llm.ollama_extract", side_effect=RuntimeError("Không kết nối được Ollama")):
            res = extract_with_pipeline(
                "SIÊU THỊ ABC\n123 Lê Lợi\nNgày: 10/10/2021\nTổng cộng: 100.000đ",
                method="deepseek-fs",
                allow_fallback=True,
                allow_repair=True,
                doc_id="custom/ft1",
                con=self.con,
            )
            self.assertEqual(res["requested_method"], "deepseek-fs")
            self.assertEqual(res["actual_method"], "regex")
            self.assertEqual(res["fallback_from"], "deepseek-fs")

            errs = self.con.execute("SELECT method, error_type FROM extraction_errors ORDER BY id").fetchall()
            self.assertEqual([(e["method"], e["error_type"]) for e in errs], [
                ("deepseek-fs", "RuntimeError"),
                ("qwen2.5-3b", "RuntimeError"),
            ])

    def test_ollama_health_check_connect_error(self):
        with patch("httpx.get", side_effect=httpx.ConnectError("refused")):
            with self.assertRaises(RuntimeError):
                llm.check_ollama_health("http://localhost:11434", "qwen2.5:3b")


if __name__ == "__main__":
    unittest.main()
