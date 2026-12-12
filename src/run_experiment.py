"""Chạy một phương pháp trích rút trên một dataset/split và lưu kết quả vào SQLite.

Ví dụ:
  python src/run_experiment.py --method regex --dataset sroie
  python src/run_experiment.py --method deepseek-fs --dataset mcocr --limit 20
  python src/run_experiment.py --method qwen2.5-3b-fs --dataset sroie --retry-failed
Mặc định chạy với --no-fallback --no-repair để bảo toàn số liệu benchmark.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connect, has_extraction, log_extraction_error, save_extraction  # noqa: E402
from service import LLM_METHODS, extract_with_pipeline  # noqa: E402


def get_extractor(method, dataset=None):
    """Giữ hàm tương thích ngược nếu script ngoài import get_extractor."""
    return lambda doc: extract_with_pipeline(
        doc["raw_text"],
        method=method,
        dataset=dataset or "custom",
        lang=doc["lang"],
        allow_fallback=False,
        allow_repair=False,
        normalize_unicode=False,
        realtime=False,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", required=True)
    ap.add_argument("--dataset", required=True, choices=["sroie", "mcocr"])
    ap.add_argument("--split", default="test")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--retry-failed", action="store_true", help="Chỉ chạy lại các doc từng ghi lỗi trong extraction_errors")
    ap.add_argument("--fallback", dest="fallback", action="store_true", default=False)
    ap.add_argument("--no-fallback", dest="fallback", action="store_false")
    ap.add_argument("--repair", dest="repair", action="store_true", default=False)
    ap.add_argument("--no-repair", dest="repair", action="store_false")
    args = ap.parse_args()

    if args.method != "regex" and args.method not in LLM_METHODS:
        raise ValueError(f"Chưa cài method: {args.method}")

    con = connect()
    if args.retry_failed:
        docs = con.execute(
            """SELECT DISTINCT d.id, d.lang, d.raw_text
               FROM documents d
               JOIN extraction_errors e ON e.doc_id = d.id
               WHERE d.dataset=? AND d.split=? AND e.method=?
               ORDER BY d.id""",
            (args.dataset, args.split, args.method),
        ).fetchall()
    else:
        docs = con.execute(
            "SELECT id, lang, raw_text FROM documents WHERE dataset=? AND split=? ORDER BY id",
            (args.dataset, args.split),
        ).fetchall()

    if args.limit:
        docs = docs[: args.limit]

    done = skipped = failed = 0
    for i, doc in enumerate(docs, 1):
        if not args.force and not args.retry_failed and has_extraction(con, doc["id"], args.method):
            skipped += 1
            continue
        try:
            r = extract_with_pipeline(
                doc["raw_text"],
                method=args.method,
                dataset=args.dataset,
                lang=doc["lang"],
                allow_fallback=args.fallback,
                allow_repair=args.repair,
                normalize_unicode=False,
                realtime=False,
                doc_id=doc["id"],
                con=con,
            )
            save_extraction(
                con,
                doc["id"],
                args.method,
                r["fields"],
                raw_output=r.get("raw_output"),
                valid_json=r.get("valid_json", True),
                latency_ms=r.get("latency_ms"),
                tokens_in=r.get("tokens_in"),
                tokens_out=r.get("tokens_out"),
                model_version=r.get("model_version"),
                date_iso=r.get("date_iso"),
                total_num=r.get("total_num"),
                currency=r.get("currency", "UNKNOWN"),
                validation_status=r.get("validation_status", "unchecked"),
                validation_notes=r.get("validation_notes"),
                requested_method=r.get("requested_method"),
                actual_method=r.get("actual_method"),
                fallback_from=r.get("fallback_from"),
                repaired=r.get("repaired", 0),
                attempts=r.get("attempts", 1),
            )
            done += 1
        except Exception as e:
            failed += 1
            log_extraction_error(con, doc["id"], args.method, type(e).__name__, str(e))
            print(f"  [lỗi] {doc['id']}: {e}")
        if i % 25 == 0:
            print(f"  {i}/{len(docs)}")
    print(f"[{args.method}/{args.dataset}/{args.split}] mới: {done}, bỏ qua (đã có): {skipped}, lỗi: {failed}")


if __name__ == "__main__":
    main()
