"""Đánh giá: Precision / Recall / F1 theo từng trường (exact match sau chuẩn hoá),
thêm F1 'mềm' (rapidfuzz >= 0.9) cho seller/address, tỉ lệ JSON hợp lệ, latency,
Bootstrap CI 95% và kiểm định cặp (Paired Bootstrap & McNemar).

Giao thức chấm điểm (Scoring Protocol):
- Với mỗi trường f trong (seller, address, date, total), chuẩn hoá gold (g) và pred (p) qua NORMALIZERS[f].
- n_gold += bool(g): nếu gold rỗng (gold_missing), mẫu không tính vào mẫu số Recall.
- n_pred += bool(p): nếu gold rỗng nhưng model vẫn dự đoán p != "", mẫu bị tính là False Positive
  (tăng n_pred mà không tăng tp, làm giảm Precision).
- tp += (g == p) khi cả g và p đều khác rỗng (hoặc fuzz.ratio(g, p) >= 90 nếu soft=True cho seller/address).

Dùng:  python src/evaluate.py                # tất cả method, mọi dataset (split test)
       python src/evaluate.py --dataset mcocr
       python src/evaluate.py --ci           # kèm Bootstrap CI 95% cho Macro-F1
"""
import argparse
import random
import sys
from pathlib import Path

from rapidfuzz import fuzz

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connect  # noqa: E402
from normalize import NORMALIZERS  # noqa: E402
from schema import FIELDS  # noqa: E402


def score(rows, soft=False):
    res = {}
    for f in FIELDS:
        tp = n_pred = n_gold = 0
        for r in rows:
            g, p = NORMALIZERS[f](r[f"g_{f}"]), NORMALIZERS[f](r[f"p_{f}"])
            n_gold += bool(g)
            n_pred += bool(p)
            if g and p:
                ok = (g == p) or (soft and f in ("seller", "address") and fuzz.ratio(g, p) >= 90)
                tp += ok
        prec = tp / n_pred if n_pred else 0.0
        rec = tp / n_gold if n_gold else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        res[f] = (prec, rec, f1)
    return res


def macro_f1(rows, soft=False):
    s = score(rows, soft=soft)
    return sum(v[2] for v in s.values()) / len(FIELDS)


def _precompute_flags(rows, soft=False):
    """Tiền chuẩn hoá (has_gold, has_pred, is_tp) cho từng (row, field) để tăng tốc bootstrap."""
    pre = []
    for r in rows:
        item = []
        for f in FIELDS:
            g = NORMALIZERS[f](r[f"g_{f}"])
            p = NORMALIZERS[f](r[f"p_{f}"])
            hg = bool(g)
            hp = bool(p)
            ok = hg and hp and (
                (g == p) or (soft and f in ("seller", "address") and fuzz.ratio(g, p) >= 90)
            )
            item.append((hg, hp, int(ok)))
        pre.append(item)
    return pre


def _macro_f1_from_pre(pre, idxs):
    total_f1 = 0.0
    for fi in range(len(FIELDS)):
        tp = n_pred = n_gold = 0
        for idx in idxs:
            hg, hp, ok = pre[idx][fi]
            n_gold += hg
            n_pred += hp
            tp += ok
        prec = tp / n_pred if n_pred else 0.0
        rec = tp / n_gold if n_gold else 0.0
        total_f1 += (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return total_f1 / len(FIELDS)


def bootstrap_macro_f1_ci(rows, n_boot=1000, seed=42, soft=False):
    """Tính khoảng tin cậy Bootstrap 95% (percentile) cho Macro-F1 (%)."""
    if not rows:
        return (0.0, 0.0)
    pre = _precompute_flags(rows, soft=soft)
    rng = random.Random(seed)
    n = len(pre)
    vals = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        vals.append(_macro_f1_from_pre(pre, idxs) * 100)
    vals.sort()
    lo = vals[int(0.025 * n_boot)]
    hi = vals[min(n_boot - 1, int(0.975 * n_boot))]
    return (round(lo, 1), round(hi, 1))


def paired_bootstrap_test(rows_a, rows_b, n_boot=2000, seed=42, soft=False):
    """Kiểm định cặp Paired Bootstrap (two-sided) cho chênh lệch Macro-F1(A) - Macro-F1(B).

    Cũng tính thêm McNemar chi-square (với hiệu chỉnh liên tục) trên tiêu chí đúng cả 4 trường.
    """
    map_a = {r["doc_id"]: r for r in rows_a}
    map_b = {r["doc_id"]: r for r in rows_b}
    common_ids = sorted(set(map_a) & set(map_b))
    if not common_ids:
        return {"n_common": 0, "diff_macro_f1": 0.0, "p_value_bootstrap": 1.0, "mcnemar_p": 1.0}

    pa = [map_a[i] for i in common_ids]
    pb = [map_b[i] for i in common_ids]
    pre_a = _precompute_flags(pa, soft=soft)
    pre_b = _precompute_flags(pb, soft=soft)
    all_idxs = list(range(len(common_ids)))
    obs_a = _macro_f1_from_pre(pre_a, all_idxs) * 100
    obs_b = _macro_f1_from_pre(pre_b, all_idxs) * 100
    obs_diff = obs_a - obs_b

    rng = random.Random(seed)
    n = len(common_ids)
    extreme = 0
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        d = (_macro_f1_from_pre(pre_a, idxs) - _macro_f1_from_pre(pre_b, idxs)) * 100
        if abs(d - obs_diff) >= abs(obs_diff):
            extreme += 1
    p_boot = extreme / n_boot

    # McNemar trên exact-match cả 4 trường ở mức tài liệu
    def _all_ok(r):
        return all(
            NORMALIZERS[f](r[f"g_{f}"]) == NORMALIZERS[f](r[f"p_{f}"])
            for f in FIELDS
        )

    b_only = c_only = 0
    for ra, rb in zip(pa, pb):
        ok_a, ok_b = _all_ok(ra), _all_ok(rb)
        if ok_a and not ok_b:
            b_only += 1
        elif ok_b and not ok_a:
            c_only += 1

    import math
    if b_only + c_only == 0:
        mcnemar_p = 1.0
    else:
        chi2 = (abs(b_only - c_only) - 1) ** 2 / (b_only + c_only)
        mcnemar_p = math.erfc(math.sqrt(chi2 / 2.0))

    return {
        "n_common": n,
        "macro_f1_a": round(obs_a, 1),
        "macro_f1_b": round(obs_b, 1),
        "diff_macro_f1": round(obs_diff, 2),
        "p_value_bootstrap": round(p_boot, 4),
        "mcnemar_a_only": b_only,
        "mcnemar_b_only": c_only,
        "mcnemar_p": round(mcnemar_p, 4),
    }


def fetch(con, dataset, split):
    q = f"""
    SELECT e.doc_id, e.method, d.dataset, e.valid_json, e.latency_ms,
           {", ".join(f"g.{f} AS g_{f}, e.{f} AS p_{f}" for f in FIELDS)}
    FROM extractions e JOIN documents d ON d.id = e.doc_id JOIN gold g ON g.doc_id = e.doc_id
    WHERE d.split = ? {"AND d.dataset = ?" if dataset else ""}
    """
    return con.execute(q, (split, dataset) if dataset else (split,)).fetchall()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset")
    ap.add_argument("--split", default="test")
    ap.add_argument("--ci", action="store_true", help="Hiển thị thêm Bootstrap CI 95% cho Macro-F1")
    args = ap.parse_args()

    rows = fetch(connect(), args.dataset, args.split)
    groups = {}
    for r in rows:
        groups.setdefault((r["dataset"], r["method"]), []).append(r)

    hdr = f"{'dataset':7} {'method':14} {'n':>4} " + " ".join(f"{f:>8}" for f in FIELDS) + \
          f" {'macroF1':>8} {'softF1':>7} {'json%':>6} {'ms/doc':>7}"
    if args.ci:
        hdr += f" {'CI95%':>13}"
    print(hdr)
    print("-" * len(hdr))
    for (ds, m), rs in sorted(groups.items()):
        s, ss = score(rs), score(rs, soft=True)
        macro = sum(v[2] for v in s.values()) / len(FIELDS)
        soft = sum(v[2] for v in ss.values()) / len(FIELDS)
        js = 100 * sum(r["valid_json"] for r in rs) / len(rs)
        lat = [r["latency_ms"] for r in rs if r["latency_ms"] is not None]
        lat = sum(lat) / len(lat) if lat else 0
        line = (
            f"{ds:7} {m:14} {len(rs):>4} " + " ".join(f"{s[f][2]*100:8.1f}" for f in FIELDS) +
            f" {macro*100:8.1f} {soft*100:7.1f} {js:6.1f} {lat:7.0f}"
        )
        if args.ci:
            lo, hi = bootstrap_macro_f1_ci(rs, n_boot=1000)
            line += f" [{lo:4.1f}, {hi:4.1f}]"
        print(line)
    print("\n(Số trong cột trường = F1 % exact-match sau chuẩn hoá; softF1 cho seller/address chấp nhận fuzzy ≥ 90)")


if __name__ == "__main__":
    main()
