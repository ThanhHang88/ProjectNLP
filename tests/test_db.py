import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from db import (  # noqa: E402
    connect,
    insert_document,
    insert_user_document,
    migrate_db,
    save_extraction,
    save_human_review,
)


class TestDB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = Path(self.tmp.name)
        self.con = connect(self.db_path)

    def tearDown(self):
        self.con.close()
        for p in (self.db_path, Path(f"{self.db_path}-wal"), Path(f"{self.db_path}-shm")):
            if p.exists():
                p.unlink()

    def test_migration_idempotent_and_version(self):
        ver = self.con.execute("PRAGMA user_version").fetchone()[0]
        self.assertGreaterEqual(ver, 1)
        # Chạy migrate_db lần 2 không lỗi
        migrate_db(self.con)
        fk = self.con.execute("PRAGMA foreign_key_check").fetchall()
        self.assertEqual(fk, [])

    def test_upsert_preserves_id_and_human_review(self):
        insert_user_document(self.con, "custom/doc1", "vi", "Hoá đơn test 123456")
        save_extraction(
            self.con,
            "custom/doc1",
            "deepseek-fs",
            {"seller": "Cửa hàng A", "address": "123 ABC", "date": "01/01/2022", "total": "50.000"},
            date_iso="2022-01-01",
            total_num=50000.0,
            currency="VND",
            validation_status="valid",
        )
        row1 = self.con.execute(
            "SELECT id, seller FROM extractions WHERE doc_id='custom/doc1' AND method='deepseek-fs'"
        ).fetchone()
        save_human_review(
            self.con,
            "custom/doc1",
            "deepseek-fs",
            {"seller": "Cửa hàng A (Đã sửa)", "address": "123 ABC", "date": "01/01/2022", "total": "50.000"},
        )
        # UPSERT lại cùng doc_id, method phải giữ nguyên id và final_*
        save_extraction(
            self.con,
            "custom/doc1",
            "deepseek-fs",
            {"seller": "Cửa hàng A mới", "address": "123 ABC", "date": "01/01/2022", "total": "50.000"},
        )
        row2 = self.con.execute(
            "SELECT id, seller, final_seller, reviewed FROM extractions WHERE doc_id='custom/doc1' AND method='deepseek-fs'"
        ).fetchone()
        self.assertEqual(row1["id"], row2["id"])
        self.assertEqual(row2["seller"], "Cửa hàng A mới")
        self.assertEqual(row2["final_seller"], "Cửa hàng A (Đã sửa)")
        self.assertEqual(row2["reviewed"], 1)

    def test_user_split_isolated_from_test(self):
        insert_document(
            self.con,
            {
                "id": "sroie/test1",
                "dataset": "sroie",
                "lang": "en",
                "split": "test",
                "text": "TAX INVOICE TEST 12345",
                "gold": {"seller": "A", "address": "B", "date": "01/01/2020", "total": "10.00"},
            },
        )
        insert_user_document(self.con, "custom/u1", "vi", "Hoá đơn user 123456")
        test_docs = self.con.execute("SELECT id FROM documents WHERE split='test'").fetchall()
        self.assertEqual([r["id"] for r in test_docs], ["sroie/test1"])


if __name__ == "__main__":
    unittest.main()
