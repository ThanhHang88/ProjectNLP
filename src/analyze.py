"""Tổng hợp kết quả cuối cùng cho báo cáo/slide.

Sinh ra report/results.json (mọi con số dùng trong report & slide) và report/figures/*.png
  python src/analyze.py
"""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import connect  # noqa: E402
from evaluate import (  # noqa: E402
    bootstrap_macro_f1_ci,
    fetch,
    paired_bootstrap_test,
    score,
)
from normalize import NORMALIZERS  # noqa: E402
from schema import FIELDS  # noqa: E402
from validator import validate_date  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report"
FIG = OUT / "figures"

METHODS = [  # (mã, method trong DB, nhãn hiển thị, loại)
    ("M0", "regex", "Regex (luật)", "Baseline"),
    ("M1", "deepseek-zs", "DeepSeek zero-shot", "API"),
    ("M2", "deepseek-fs", "DeepSeek few-shot", "API"),
    ("M3", "qwen2.5-3b", "Qwen2.5-3B (CPU)", "Model public"),
    ("M4", "qwen2.5-7b", "Qwen2.5-7B (Colab GPU)", "Model public"),
]
OPTIONAL_SYMMETRIC_METHODS = [
    ("M3-FS", "qwen2.5-3b-fs", "Qwen2.5-3B few-shot (GPU)", "Model public"),
    ("M4-FS", "qwen2.5-7b-fs", "Qwen2.5-7B few-shot (GPU)", "Model public"),
]
DATASETS = [("sroie", "SROIE (EN)"), ("mcocr", "MC-OCR (VI)")]

SCORING_PROTOCOL = {
    "gold_missing_handling": (
        "Nếu gold rỗng (gold_missing), mẫu không tính vào mẫu số Recall (n_gold). "
        "Tuy nhiên nếu mô hình vẫn dự đoán khác rỗng (p != ''), mẫu bị tính là False Positive "
        "(tăng n_pred mà không tăng tp), làm giảm Precision."
    ),
    "error_labels": {
        "correct": "Sau chuẩn hoá, gold != '' và pred == gold.",
        "near_match": "Chỉ áp dụng cho seller/address: pred != gold nhưng fuzz.ratio(gold, pred) >= 90.",
        "partial": "pred và gold đều khác rỗng, không near_match, và chuỗi này là chuỗi con của chuỗi kia.",
        "wrong": "pred và gold đều khác rỗng nhưng không khớp và không bao hàm nhau.",
        "missed": "gold != '' nhưng mô hình trả về rỗng (bỏ sót).",
        "gold_missing": "gold rỗng nhưng mô hình vẫn trả về giá trị khác rỗng.",
        "both_empty": "Cả gold và pred đều rỗng sau chuẩn hoá.",
    },
}

# Bảng giá tham chiếu DeepSeek-V3 (deepseek-chat) cache-miss: $0.27/1M input, $1.10/1M output
DEEPSEEK_PRICE_IN_PER_M = 0.27
DEEPSEEK_PRICE_OUT_PER_M = 1.10
USD_TO_VND = 25400


def classify(field, g, p):
    """Loại lỗi cho một trường (7 nhãn chuẩn)."""
    gn, pn = NORMALIZERS[field](g), NORMALIZERS[field](p)
    if not gn and not pn:
        return "both_empty"
    if not gn:
        return "gold_missing"      # gold không có nhưng mô hình vẫn trả lời
    if not pn:
        return "missed"            # bỏ sót
    if gn == pn:
        return "correct"
    from rapidfuzz import fuzz
    if field in ("seller", "address") and fuzz.ratio(gn, pn) >= 90:
        return "near_match"        # sai vài ký tự (thường do OCR)
    if gn in pn or pn in gn:
        return "partial"           # thừa/thiếu một phần
    return "wrong"


def _summarize_group(rs):
    s, ss = score(rs), score(rs, soft=True)
    lat = [r["latency_ms"] for r in rs if r["latency_ms"] is not None]
    ci_lo, ci_hi = bootstrap_macro_f1_ci(rs, n_boot=1000, seed=42)
    return {
        "n": len(rs),
        "f1": {f: round(s[f][2] * 100, 1) for f in FIELDS},
        "precision": {f: round(s[f][0] * 100, 1) for f in FIELDS},
        "recall": {f: round(s[f][1] * 100, 1) for f in FIELDS},
        "macro_f1": round(sum(v[2] for v in s.values()) / 4 * 100, 1),
        "ci95_macro_f1": [ci_lo, ci_hi],
        "soft_macro_f1": round(sum(v[2] for v in ss.values()) / 4 * 100, 1),
        "soft_f1": {f: round(ss[f][2] * 100, 1) for f in FIELDS},
        "valid_json": round(100 * sum(r["valid_json"] for r in rs) / len(rs), 1),
        "latency_ms_median": int(statistics.median(lat)) if lat else 0,
        "latency_ms_mean": int(statistics.mean(lat)) if lat else 0,
    }


def _analyze_mcocr_clean_and_stores(con, groups, active_methods):
    """Phân tích tập con 'sạch' MC-OCR và mức độ tập trung của 2 chuỗi cửa hàng lớn."""
    gold_rows = con.execute(
        """SELECT d.id, g.seller, g.address, g.date, g.total
           FROM documents d JOIN gold g ON g.doc_id = d.id
           WHERE d.dataset = 'mcocr' AND d.split = 'test'"""
    ).fetchall()

    clean_ids = set()
    missing_gold = 0
    invalid_date = 0
    store_group = {}
    for r in gold_rows:
        has_all = all(r[f] and str(r[f]).strip() for f in FIELDS)
        _, date_ok, _ = validate_date(r["date"])
        if not has_all:
            missing_gold += 1
        if not date_ok:
            invalid_date += 1
        if has_all and date_ok:
            clean_ids.add(r["id"])

        seller_low = (r["seller"] or "").lower()
        if "vincommerce" in seller_low or "vinmart" in seller_low:
            store_group[r["id"]] = "VinCommerce"
        elif "anan" in seller_low:
            store_group[r["id"]] = "MINIMART ANAN"
        else:
            store_group[r["id"]] = "Other"

    clean_by_method = {}
    for _, m, _, _ in active_methods:
        rs = [r for r in groups.get(("mcocr", m), []) if r["doc_id"] in clean_ids]
        if rs:
            s = score(rs)
            clean_by_method[m] = {
                "n": len(rs),
                "f1": {f: round(s[f][2] * 100, 1) for f in FIELDS},
                "macro_f1": round(sum(v[2] for v in s.values()) / 4 * 100, 1),
            }

    store_counts = dict(Counter(store_group.values()))
    store_perf = {}
    for m in ("deepseek-fs", "qwen2.5-7b"):
        rs = groups.get(("mcocr", m), [])
        if not rs:
            continue
        store_perf[m] = {}
        for grp in ("VinCommerce", "MINIMART ANAN", "Other"):
            sub = [r for r in rs if store_group.get(r["doc_id"]) == grp]
            if sub:
                s = score(sub)
                store_perf[m][grp] = {
                    "n": len(sub),
                    "macro_f1": round(sum(v[2] for v in s.values()) / 4 * 100, 1),
                }

    return {
        "n_full": len(gold_rows),
        "n_clean": len(clean_ids),
        "excluded_missing_gold": missing_gold,
        "excluded_invalid_gold_date": invalid_date,
        "by_method": clean_by_method,
        "store_counts": store_counts,
        "store_macro_f1": store_perf,
    }


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    con = connect()
    rows = fetch(con, None, "test")
    groups = {}
    for r in rows:
        groups.setdefault((r["dataset"], r["method"]), []).append(r)

    active_methods = list(METHODS)
    for item in OPTIONAL_SYMMETRIC_METHODS:
        m = item[1]
        if any((ds, m) in groups for ds, _ in DATASETS):
            active_methods.append(item)

    res = {
        "scoring_protocol": SCORING_PROTOCOL,
        "methods": [],
        "datasets": {},
        "paired_tests": {},
        "errors": {},
        "examples": {},
    }
    for code, m, label, kind in active_methods:
        res["methods"].append({"code": code, "method": m, "label": label, "kind": kind})

    for ds, ds_label in DATASETS:
        dres = {"label": ds_label, "by_method": {}}
        for code, m, label, kind in active_methods:
            rs = groups.get((ds, m), [])
            if not rs:
                continue
            dres["by_method"][m] = _summarize_group(rs)
            cnt = {f: Counter(classify(f, r[f"g_{f}"], r[f"p_{f}"]) for r in rs) for f in FIELDS}
            res["errors"].setdefault(ds, {})[m] = {f: dict(c) for f, c in cnt.items()}
        res["datasets"][ds] = dres

        # Kiểm định cặp các mô hình chủ chốt
        pairs = [
            ("deepseek-zs", "qwen2.5-7b"),
            ("deepseek-fs", "deepseek-zs"),
            ("qwen2.5-7b", "qwen2.5-3b"),
            ("deepseek-fs", "qwen2.5-7b"),
            ("deepseek-fs", "qwen2.5-7b-fs"),
            ("qwen2.5-7b-fs", "qwen2.5-7b"),
        ]
        ds_tests = {}
        for ma, mb in pairs:
            ra, rb = groups.get((ds, ma), []), groups.get((ds, mb), [])
            if ra and rb:
                ds_tests[f"{ma}__vs__{mb}"] = paired_bootstrap_test(ra, rb, n_boot=2000, seed=42)
        res["paired_tests"][ds] = ds_tests

    # Token & quy đổi chi phí thực tế (USD & VNĐ trên 1.000 hoá đơn)
    tok = {}
    cost = {}
    for _, m, _, _ in active_methods:
        if m == "regex":
            continue
        t = con.execute(
            "SELECT count(*), avg(tokens_in), avg(tokens_out), sum(tokens_in), sum(tokens_out) "
            "FROM extractions e JOIN documents d ON d.id=e.doc_id WHERE d.split='test' AND method=?",
            (m,),
        ).fetchone()
        if t[0]:
            avg_in = round(t[1] or 0)
            avg_out = round(t[2] or 0)
            tok[m] = {
                "n": t[0],
                "avg_in": avg_in,
                "avg_out": avg_out,
                "sum_in": t[3] or 0,
                "sum_out": t[4] or 0,
            }
            if m.startswith("deepseek"):
                usd_1k = (avg_in * 1000 / 1_000_000) * DEEPSEEK_PRICE_IN_PER_M + (
                    avg_out * 1000 / 1_000_000
                ) * DEEPSEEK_PRICE_OUT_PER_M
                cost[m] = {
                    "avg_tokens_in": avg_in,
                    "avg_tokens_out": avg_out,
                    "usd_per_1000_docs": round(usd_1k, 4),
                    "vnd_per_1000_docs": int(round(usd_1k * USD_TO_VND)),
                    "rates": {
                        "usd_per_1m_in": DEEPSEEK_PRICE_IN_PER_M,
                        "usd_per_1m_out": DEEPSEEK_PRICE_OUT_PER_M,
                        "usd_to_vnd": USD_TO_VND,
                    },
                }
    res["tokens"] = tok
    res["cost_analysis"] = cost

    # Ví dụ lỗi tiêu biểu cho cả M0-M4 (tối đa 30 ví dụ / method)
    ex = []
    method_list = [m for _, m, _, _ in active_methods]
    placeholders = ",".join("?" for _ in method_list)
    cols = ", ".join(f"g.{f} AS g_{f}, e.{f} AS p_{f}" for f in FIELDS)
    q = f"""SELECT e.doc_id, e.method, {cols}
            FROM extractions e JOIN gold g ON g.doc_id=e.doc_id
            JOIN documents d ON d.id=e.doc_id
            WHERE d.split='test' AND e.method IN ({placeholders})
            ORDER BY e.method, e.doc_id"""
    per_method_count = Counter()
    for r in con.execute(q, method_list):
        if per_method_count[r["method"]] >= 30:
            continue
        for f in FIELDS:
            c = classify(f, r[f"g_{f}"], r[f"p_{f}"])
            if c in ("wrong", "partial", "near_match", "missed"):
                ex.append({
                    "doc": r["doc_id"],
                    "method": r["method"],
                    "field": f,
                    "type": c,
                    "gold": r[f"g_{f}"],
                    "pred": r[f"p_{f}"],
                })
                per_method_count[r["method"]] += 1
                break
    res["examples"] = ex

    # Thống kê dataset
    st = {}
    for ds, _ in DATASETS:
        rs = con.execute("SELECT split, raw_text FROM documents WHERE dataset=?", (ds,)).fetchall()
        lens = [len(r["raw_text"].split()) for r in rs]
        lines = [len(r["raw_text"].splitlines()) for r in rs]
        gold = con.execute(
            f"SELECT {', '.join(FIELDS)} FROM gold g JOIN documents d ON d.id=g.doc_id "
            "WHERE d.dataset=? AND d.split='test'",
            (ds,),
        ).fetchall()
        st[ds] = {
            "n_total": len(rs),
            "n_train": sum(r["split"] == "train" for r in rs),
            "n_test": sum(r["split"] == "test" for r in rs),
            "avg_words": round(statistics.mean(lens), 1),
            "avg_lines": round(statistics.mean(lines), 1),
            "gold_coverage_test": {f: sum(1 for g in gold if g[f]) for f in FIELDS},
        }
    res["dataset_stats"] = st

    # Phân tích tập con sạch MC-OCR & độ tập trung cửa hàng
    res["mcocr_clean_analysis"] = _analyze_mcocr_clean_and_stores(con, groups, active_methods)

    # Đối chiếu thử nghiệm phụ (API miễn phí)
    side = {}
    for m in ("gemini-zs", "gptoss120b-zs"):
        rs = groups.get(("sroie", m), [])
        total_in_db = con.execute("SELECT count(*) FROM extractions WHERE method=?", (m,)).fetchone()[0]
        if rs:
            s = score(rs)
            entry = {
                "n_sroie_test": len(rs),
                "total_rows_in_db": total_in_db,
                "macro_f1": round(sum(v[2] for v in s.values()) / 4 * 100, 1),
                "blocked": con.execute(
                    "SELECT count(*) FROM extractions WHERE method=? AND raw_output LIKE 'BLOCKED%'", (m,)
                ).fetchone()[0],
            }
            if m == "gemini-zs":
                common_ids = {r["doc_id"] for r in rs}
                comp = {}
                for ref_m in ("gemini-zs", "deepseek-zs", "deepseek-fs"):
                    ref_rs = [r for r in groups.get(("sroie", ref_m), []) if r["doc_id"] in common_ids]
                    if ref_rs:
                        rs_score = score(ref_rs)
                        comp[ref_m] = {
                            "n": len(ref_rs),
                            "f1": {f: round(rs_score[f][2] * 100, 1) for f in FIELDS},
                            "macro_f1": round(sum(v[2] for v in rs_score.values()) / 4 * 100, 1),
                        }
                entry["common_41_comparison"] = comp
            side[m] = entry
    res["side_experiments"] = side

    (OUT / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    make_figures(res)
    print_summary(res)


def make_figures(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "Arial", "font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False})
    colors = ["#9AA5B1", "#0F766E", "#14B8A6", "#B45309", "#F59E0B"]
    ms = [m for _, m, _, _ in METHODS]
    labels = [lab for _, _, lab, _ in METHODS]

    # Hình 1: Macro F1 theo phương pháp × dataset
    fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=200)
    w = 0.16
    for i, m in enumerate(ms):
        vals = [res["datasets"][ds]["by_method"].get(m, {}).get("macro_f1", 0) for ds, _ in DATASETS]
        xs = [j + (i - 2) * w for j in range(len(DATASETS))]
        bars = ax.bar(xs, vals, w * 0.92, label=labels[i], color=colors[i])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.1f}", ha="center", fontsize=7.5)
    ax.set_xticks(range(len(DATASETS)), [lab for _, lab in DATASETS])
    ax.set_ylabel("Macro F1 (%)")
    ax.set_ylim(0, 105)
    ax.legend(ncol=3, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(FIG / "fig_macro_f1.png")
    plt.close(fig)

    # Hình 2: F1 theo trường cho từng dataset
    for ds, ds_label in DATASETS:
        fig, ax = plt.subplots(figsize=(7.5, 3.4), dpi=200)
        for i, m in enumerate(ms):
            d = res["datasets"][ds]["by_method"].get(m)
            if not d:
                continue
            vals = [d["f1"][f] for f in FIELDS]
            xs = [j + (i - 2) * w for j in range(4)]
            ax.bar(xs, vals, w * 0.92, label=labels[i], color=colors[i])
        ax.set_xticks(range(4), ["seller", "address", "date", "total"])
        ax.set_ylabel("F1 (%)")
        ax.set_ylim(0, 105)
        ax.set_title(ds_label, fontsize=11, loc="left")
        ax.legend(ncol=5, fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
        fig.tight_layout()
        fig.savefig(FIG / f"fig_fields_{ds}.png")
        plt.close(fig)

    # Hình 3: Chất lượng vs tốc độ
    fig, ax = plt.subplots(figsize=(6.5, 3.6), dpi=200)
    for i, m in enumerate(ms[1:], 1):
        for ds, ds_label in DATASETS:
            d = res["datasets"][ds]["by_method"].get(m)
            if not d:
                continue
            ax.scatter(d["latency_ms_median"] / 1000, d["macro_f1"], s=70, color=colors[i],
                       marker="o" if ds == "sroie" else "s", zorder=3)
            left = m == "deepseek-zs"
            ax.annotate(f"{labels[i].split(' (')[0]} · {ds_label.split(' ')[0]}",
                        (d["latency_ms_median"] / 1000, d["macro_f1"]), fontsize=7,
                        xytext=(-8, -3) if left else (8, 2), textcoords="offset points",
                        ha="right" if left else "left")
    ax.set_xscale("log")
    ax.set_xlim(0.15, 60)
    ax.set_xlabel("Thời gian xử lý trung vị / hoá đơn (giây, thang log)")
    ax.set_ylabel("Macro F1 (%)")
    ax.grid(alpha=0.3)
    ax.text(0.99, 0.98, "● SROIE   ■ MC-OCR", transform=ax.transAxes, ha="right", va="top", fontsize=8, color="#555")
    fig.tight_layout()
    fig.savefig(FIG / "fig_speed_quality.png")
    plt.close(fig)

    # Hình 0: sơ đồ pipeline
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(8, 2.6), dpi=200)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 32)
    ax.axis("off")
    steps = [
        ("Ảnh hoá đơn\n(SROIE / MC-OCR)", "#E5E7EB"),
        ("Text OCR\n(có sẵn / VietOCR)", "#E5E7EB"),
        ("Trích rút\nM0–M4", "#CCFBF1"),
        ("Kiểm tra JSON\n+ chuẩn hoá", "#FEF3C7"),
        ("SQLite\ninvoices.db", "#FEF3C7"),
        ("Đánh giá\nP / R / F1", "#E5E7EB"),
    ]
    bw, gap, y = 14.2, 2.8, 12
    for k, (txt, col) in enumerate(steps):
        x = 1 + k * (bw + gap)
        ax.add_patch(FancyBboxPatch((x, y), bw, 12, boxstyle="round,pad=0.4,rounding_size=1.5",
                                    fc=col, ec="#374151", lw=0.8))
        ax.text(x + bw / 2, y + 6, txt, ha="center", va="center", fontsize=7.5)
        if k < len(steps) - 1:
            ax.annotate("", xy=(x + bw + gap - 0.3, y + 6), xytext=(x + bw + 0.5, y + 6),
                        arrowprops=dict(arrowstyle="->", color="#374151", lw=0.9))
    x2 = 1 + 2 * (bw + gap)
    ax.text(x2 + bw / 2, 6.5, "API: DeepSeek (M1, M2)\nModel public: Qwen2.5 3B/7B (M3, M4)\nBaseline: Regex (M0)",
            ha="center", va="center", fontsize=6.8, color="#374151")
    fig.tight_layout()
    fig.savefig(FIG / "fig_pipeline.png")
    plt.close(fig)


def print_summary(res):
    for ds, d in res["datasets"].items():
        print(f"\n== {d['label']}")
        for m, v in d["by_method"].items():
            print(
                f"  {m:13} n={v['n']:3}  macro={v['macro_f1']} (CI95={v['ci95_macro_f1']})  "
                f"soft={v['soft_macro_f1']}  json={v['valid_json']}  med_ms={v['latency_ms_median']}"
            )
    print("\n== Kiểm định cặp (Paired Bootstrap & McNemar)")
    for ds, tests in res["paired_tests"].items():
        print(f"  [{ds}]")
        for pair, t in tests.items():
            print(
                f"    {pair:30}: diff={t['diff_macro_f1']:+.2f}%, "
                f"p_boot={t['p_value_bootstrap']:.4f}, p_mcnemar={t['mcnemar_p']:.4f}"
            )
    print("\n== Tập con sạch MC-OCR:", res["mcocr_clean_analysis"]["n_clean"], "/", res["mcocr_clean_analysis"]["n_full"])
    print("== Chi phí 1000 hoá đơn:", res["cost_analysis"])
    print("== Thử nghiệm phụ:", res["side_experiments"])


if __name__ == "__main__":
    main()
