"""Backfill date_iso, total_num, currency, validation_status, validation_notes cho dữ liệu cũ.

Không làm thay đổi 4 cột đầu ra gốc (seller, address, date, total) của các bản ghi benchmark.
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connect  # noqa: E402
from schema import FIELDS  # noqa: E402
from validator import validate_semantics  # noqa: E402


def backfill(con=None):
    close_after = con is None
    con = con or connect()
    rows = con.execute(
        """SELECT e.id, e.method, e.seller, e.address, e.date, e.total, e.valid_json,
                  e.requested_method, e.actual_method, d.lang, d.raw_text
           FROM extractions e
           JOIN documents d ON d.id = e.doc_id"""
    ).fetchall()

    counts = Counter()
    updates = []
    for r in rows:
        fields = {f: r[f] for f in FIELDS}
        sem = validate_semantics(
            fields,
            raw_text=r["raw_text"],
            lang=r["lang"],
            valid_json=bool(r["valid_json"]),
        )
        counts[sem["validation_status"]] += 1
        updates.append((
            sem["date_iso"],
            sem["total_num"],
            sem["currency"],
            sem["validation_status"],
            json.dumps(sem["validation_notes"], ensure_ascii=False),
            r["requested_method"] or r["method"],
            r["actual_method"] or r["method"],
            r["id"],
        ))

    con.executemany(
        """UPDATE extractions
           SET date_iso=?, total_num=?, currency=?,
               validation_status=?, validation_notes=?,
               requested_method=?, actual_method=?
           WHERE id=?""",
        updates,
    )
    con.commit()
    if close_after:
        con.close()
    return len(updates), dict(counts)


if __name__ == "__main__":
    n, stats = backfill()
    print(f"Đã backfill {n} bản ghi extractions: {stats}")
