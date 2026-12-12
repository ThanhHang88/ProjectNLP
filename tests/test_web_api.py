import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from app import create_server  # noqa: E402
from db import connect, insert_document  # noqa: E402


class TestWebAPI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = Path(self.tmp.name)
        con = connect(self.db_path)
        insert_document(
            con,
            {
                "id": "sroie/X0001",
                "dataset": "sroie",
                "lang": "en",
                "split": "test",
                "text": "SUNWAY TRADING\n123 Jalan Test\n01/02/2020\nTOTAL RM 20.00",
                "gold": {"seller": "SUNWAY TRADING", "address": "123 Jalan Test", "date": "01/02/2020", "total": "20.00"},
            },
        )
        con.commit()
        con.close()

        self.server = create_server("127.0.0.1", 0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = httpx.Client(base_url=self.base, timeout=5)
        # Warm up 1 GET so TCP/client init không tính vào thời gian tạo job
        self.client.get("/api/health")

    def tearDown(self):
        self.client.close()
        self.server.shutdown()
        self.server.server_close()
        for p in (self.db_path, Path(f"{self.db_path}-wal"), Path(f"{self.db_path}-shm")):
            if p.exists():
                try:
                    p.unlink()
                except PermissionError:
                    pass

    def _poll_job(self, job_id):
        for _ in range(50):
            r = self.client.get(f"/api/jobs/{job_id}")
            data = r.json()
            if data["status"] in ("done", "failed"):
                return data
            time.sleep(0.05)
        self.fail("Job did not finish in time")

    def test_scenario_a_new_doc_human_in_loop_and_search(self):
        raw = "SIÊU THỊ MINIMART\n123 Lê Lợi, Hà Nội\nNgày: 15/05/2021\nTổng cộng: 150.000đ"
        mock_ds = {
            "fields": {"seller": "SIÊU THỊ MINI", "address": "123 Lê Lợi, Hà Nội", "date": "15/05/2021", "total": "150.000đ"},
            "valid_json": True,
            "schema_error": None,
            "raw_output": "{}",
            "latency_ms": 120,
            "tokens_in": 100,
            "tokens_out": 30,
            "model_version": "deepseek-chat",
        }
        with patch("extractors.llm.load_fewshot", return_value=[]), \
             patch("extractors.llm.deepseek_extract", return_value=mock_ds):
            t0 = time.perf_counter()
            r = self.client.post(
                "/api/extract",
                json={"raw_text": raw, "methods": ["deepseek-fs"], "allow_fallback": True},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            self.assertEqual(r.status_code, 202)
            self.assertLess(elapsed_ms, 200)
            job = self._poll_job(r.json()["job_id"])
            self.assertEqual(job["status"], "done")
            res = job["results"][0]

        # Lưu với sửa tay ở seller
        save_r = httpx.post(
            f"{self.base}/api/save",
            json={
                "raw_text": raw,
                "lang": "vi",
                "method": "deepseek-fs",
                "fields": res["fields"],
                "final_fields": {**res["fields"], "seller": "SIÊU THỊ MINIMART"},
                "valid_json": True,
                "latency_ms": 120,
            },
            timeout=5,
        )
        self.assertEqual(save_r.status_code, 200)
        saved = save_r.json()
        self.assertTrue(saved["reviewed"])

        # Tra cứu ở Tab 2 theo date_iso & currency
        q = httpx.get(f"{self.base}/api/extractions?dataset=custom&currency=VND&date_from=2021-05-01", timeout=5)
        self.assertEqual(q.status_code, 200)
        rows = q.json()["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["seller"], "SIÊU THỊ MINI")
        self.assertEqual(rows[0]["final_seller"], "SIÊU THỊ MINIMART")
        self.assertEqual(rows[0]["reviewed"], 1)
        self.assertEqual(rows[0]["split"], "user")

    def test_scenario_b_fallback_on_error(self):
        raw = "SIÊU THỊ ABC\n123 Lê Lợi\nNgày: 10/10/2021\nTổng cộng: 100.000đ"
        with patch("extractors.llm.load_fewshot", return_value=[]), \
             patch("extractors.llm.deepseek_extract", side_effect=RuntimeError("402")), \
             patch("extractors.llm.ollama_extract", side_effect=RuntimeError("Ollama down")):
            r = httpx.post(
                f"{self.base}/api/extract",
                json={"raw_text": raw, "methods": ["deepseek-fs"], "allow_fallback": True},
                timeout=5,
            )
            self.assertEqual(r.status_code, 202)
            job = self._poll_job(r.json()["job_id"])
            self.assertEqual(job["status"], "done")
            res = job["results"][0]
            self.assertEqual(res["requested_method"], "deepseek-fs")
            self.assertEqual(res["actual_method"], "regex")
            self.assertEqual(res["fallback_from"], "deepseek-fs")

    def test_scenario_d_benchmark_demo_dry_run_and_save_blocked(self):
        # Kiểm tra load mẫu có dấu '/' được encode thành %2F
        r_sample = self.client.get("/api/samples/sroie%2FX0001")
        self.assertEqual(r_sample.status_code, 200)
        self.assertEqual(r_sample.json()["id"], "sroie/X0001")

        # Cố tình gọi /api/save với doc_id thuộc split='test' phải bị chặn 403
        save_r = httpx.post(
            f"{self.base}/api/save",
            json={
                "doc_id": "sroie/X0001",
                "raw_text": "SUNWAY TRADING 12345",
                "method": "regex",
                "fields": {"seller": "X", "address": "Y", "date": "01/02/2020", "total": "20.00"},
            },
            timeout=5,
        )
        self.assertEqual(save_r.status_code, 403)

    def test_security_origin_and_path_traversal(self):
        r_fav = self.client.get("/favicon.ico")
        self.assertEqual(r_fav.status_code, 204)
        r_origin = httpx.post(
            f"{self.base}/api/extract",
            headers={"Origin": "https://evil.example.com"},
            json={"raw_text": "1234567890"},
            timeout=5,
        )
        self.assertEqual(r_origin.status_code, 403)

        r_trav = httpx.get(f"{self.base}/../db.py", timeout=5)
        self.assertIn(r_trav.status_code, (403, 404))

        r_home = httpx.get(f"{self.base}/", timeout=5)
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("ProjectNLP", r_home.text)

    def test_ocr_endpoint_gemini_vision(self):
        r_bad = httpx.post(f"{self.base}/api/ocr", json={"image_base64": ""}, timeout=5)
        self.assertEqual(r_bad.status_code, 400)

        mock_ocr = {"text": "MINIMART\nTong cong: 50.000d", "model_version": "gemini-2.5-flash", "latency_ms": 320}
        with patch("app.gemini_ocr", return_value=mock_ocr):
            r_ok = httpx.post(
                f"{self.base}/api/ocr",
                json={"image_base64": "data:image/png;base64,iVBORw0KGgo=", "provider": "gemini"},
                timeout=5,
            )
            self.assertEqual(r_ok.status_code, 200)
            data = r_ok.json()
            self.assertEqual(data["text"], "MINIMART\nTong cong: 50.000d")
            self.assertEqual(data["engine"], "vision_api")
            self.assertEqual(data["provider"], "gemini")

        mock_ds_ocr = {"text": "VINMART\nTong: 99.000", "model_version": "deepseek-vl2", "latency_ms": 410}
        with patch("app.deepseek_ocr", return_value=mock_ds_ocr):
            r_ds = httpx.post(
                f"{self.base}/api/ocr",
                json={"image_base64": "data:image/png;base64,iVBORw0KGgo=", "provider": "deepseek"},
                timeout=5,
            )
            self.assertEqual(r_ds.status_code, 200)
            self.assertEqual(r_ds.json()["provider"], "deepseek")
            self.assertEqual(r_ds.json()["text"], "VINMART\nTong: 99.000")

    def test_extractions_pagination_and_export(self):
        for i in range(5):
            r = httpx.post(
                f"{self.base}/api/save",
                json={
                    "raw_text": f"SHOP {i}\n01/01/2024\n10.000d",
                    "lang": "vi",
                    "method": "regex",
                    "fields": {"seller": f"SHOP {i}", "address": "", "date": "01/01/2024", "total": "10.000d"},
                    "valid_json": True,
                    "latency_ms": 10 + i,
                },
                timeout=5,
            )
            self.assertEqual(r.status_code, 200)

        p1 = httpx.get(f"{self.base}/api/extractions?limit=2&page=1", timeout=5).json()
        p2 = httpx.get(f"{self.base}/api/extractions?limit=2&page=2", timeout=5).json()
        p3 = httpx.get(f"{self.base}/api/extractions?limit=2&page=3", timeout=5).json()
        p99 = httpx.get(f"{self.base}/api/extractions?limit=2&page=99", timeout=5).json()

        self.assertEqual(p1["pagination"], {"page": 1, "limit": 2, "total": 5, "total_pages": 3})
        self.assertEqual(len(p1["rows"]), 2)
        self.assertEqual(len(p2["rows"]), 2)
        self.assertEqual(len(p3["rows"]), 1)
        self.assertEqual(p99["pagination"]["page"], 3)
        self.assertEqual(len(p99["rows"]), 1)

        all_ids = [r["id"] for r in p1["rows"] + p2["rows"] + p3["rows"]]
        self.assertEqual(len(set(all_ids)), 5)

        exp = httpx.get(f"{self.base}/api/export?format=json&limit=2", timeout=5)
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(len(exp.json()), 5)


if __name__ == "__main__":
    unittest.main()
