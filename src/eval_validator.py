"""Đánh giá định lượng bộ Validator trên 2.735 bản ghi benchmark (5 phương pháp M0-M4 x 547 mẫu).

Đối chiếu cảnh báo của Validator (không nhìn gold) với nhãn lỗi thực tế từ analyze.classify()
để đo Precision, Recall và False Alarm Rate (FPR).
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import METHODS, classify  # noqa: E402
from db import connect  # noqa: E402
from schema import FIELDS  # noqa: E402
from validator import validate_semantics  # noqa: E402


def evaluate_validator(fuzzy_threshold=75, include_near_match=False):
    con = connect()
    method_names = [m for _, m, _, _ in METHODS]
    placeholders = ",".join("?" for _ in method_names)
    rows = con.execute(
        f"""SELECT e.id, e.doc_id, e.method, e.valid_json,
                   d.dataset, d.lang, d.raw_text,
                   g.seller AS g_seller, g.address AS g_address, g.date AS g_date, g.total AS g_total,
                   e.seller AS p_seller, e.address AS p_address, e.date AS p_date, e.total AS p_total
            FROM extractions e
            JOIN documents d ON d.id = e.doc_id
            JOIN gold g ON g.doc_id = e.doc_id
            WHERE d.split = 'test' AND e.method IN ({placeholders})""",
        method_names,
    ).fetchall()

    error_types = {"wrong", "partial", "missed"}
    if include_near_match:
        error_types.add("near_match")

    tp = fp = tn = fn = 0
    code_hits = Counter()
    code_total = Counter()
    status_counts = Counter()

    for r in rows:
        fields = {f: r[f"p_{f}"] for f in FIELDS}
        sem = validate_semantics(
            fields,
            raw_text=r["raw_text"],
            lang=r["lang"],
            fuzzy_threshold=fuzzy_threshold,
            valid_json=bool(r["valid_json"]),
        )
        status_counts[sem["validation_status"]] += 1
        flagged = sem["validation_status"] in ("warning", "invalid")

        field_labels = {f: classify(f, r[f"g_{f}"], r[f"p_{f}"]) for f in FIELDS}
        has_real_error = any(lbl in error_types for lbl in field_labels.values())

        if flagged and has_real_error:
            tp += 1
        elif flagged and not has_real_error:
            fp += 1
        elif not flagged and has_real_error:
            fn += 1
        else:
            tn += 1

        for code in sem["validation_notes"]:
            code_total[code] += 1
            if has_real_error:
                code_hits[code] += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    far = fp / (fp + tn) if (fp + tn) else 0.0

    return {
        "n": len(rows),
        "fuzzy_threshold": fuzzy_threshold,
        "status_counts": dict(status_counts),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision * 100, 2),
        "recall": round(recall * 100, 2),
        "f1": round(f1 * 100, 2),
        "false_alarm_rate": round(far * 100, 2),
        "by_code": {
            c: {
                "total": code_total[c],
                "with_real_error": code_hits[c],
                "precision": round(code_hits[c] / code_total[c] * 100, 1) if code_total[c] else 0.0,
            }
            for c in sorted(code_total)
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=int, default=75)
    ap.add_argument("--include-near-match", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    res = evaluate_validator(args.threshold, args.include_near_match)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Đánh giá Validator trên {res['n']} bản ghi (fuzzy_threshold={res['fuzzy_threshold']}):")
        print(f"  Phân bố trạng thái: {res['status_counts']}")
        print(f"  TP={res['tp']}, FP={res['fp']}, TN={res['tn']}, FN={res['fn']}")
        print(
            f"  Precision={res['precision']}% | Recall={res['recall']}% | "
            f"F1={res['f1']}% | False Alarm Rate={res['false_alarm_rate']}%"
        )
        print("  Chi tiết theo mã cảnh báo:")
        for code, info in res["by_code"].items():
            print(f"    - {code:24s}: {info['with_real_error']:>4}/{info['total']:<4} ({info['precision']}%)")
