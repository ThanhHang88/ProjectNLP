"""Web Server thuần Python (ThreadingHTTPServer) cho ProjectNLP Web UI tinh gọn.

Chạy: python src/app.py --port 8000
Chỉ bind 127.0.0.1, hỗ trợ Job In-Memory + Polling, bảo vệ benchmark 2 chiều.
"""
import argparse
import csv
import io
import json
import mimetypes
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import (  # noqa: E402
    DB_PATH,
    connect,
    insert_user_document,
    save_extraction,
    save_human_review,
)
from extractors.llm import ConfigurationError, deepseek_ocr, gemini_ocr  # noqa: E402
from schema import FIELDS  # noqa: E402
from service import InputValidationError, extract_with_pipeline  # noqa: E402
from validator import validate_semantics  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_ORIGIN_HOSTS = {"127.0.0.1", "localhost"}

# ThreadPool + Semaphore cho Ollama CPU để tránh nghẽn chéo
EXECUTOR = ThreadPoolExecutor(max_workers=4)
OLLAMA_SEMAPHORE = threading.Semaphore(1)

JOBS_LOCK = threading.Lock()
JOBS = {}  # job_id -> dict


def _is_ollama_method(method):
    return method.startswith("qwen2.5")


def _run_extract_task(job_id, payload, db_path=DB_PATH):
    with JOBS_LOCK:
        JOBS[job_id]["status"] = "running"

    raw_text = payload.get("raw_text", "")
    methods = payload.get("methods") or [payload.get("method", "deepseek-fs")]
    allow_fallback = bool(payload.get("allow_fallback", True))
    allow_repair = bool(payload.get("allow_repair", True))
    is_demo = bool(payload.get("is_demo", False))
    doc_id = payload.get("doc_id")

    results = []
    errors = []

    def _run_one(m):
        sem = OLLAMA_SEMAPHORE if _is_ollama_method(m) else None
        if sem:
            sem.acquire()
        try:
            con = connect(db_path)
            try:
                return extract_with_pipeline(
                    raw_text,
                    method=m,
                    dataset="custom",
                    allow_fallback=allow_fallback,
                    allow_repair=allow_repair,
                    normalize_unicode=True,
                    realtime=True,
                    doc_id=None if is_demo else doc_id,
                    con=None if is_demo else con,
                )
            finally:
                con.close()
        finally:
            if sem:
                sem.release()

    # Chạy song song nếu so sánh 2 nhánh (ví dụ API vs Local)
    futures = {EXECUTOR.submit(_run_one, m): m for m in methods}
    for fut, m in futures.items():
        try:
            res = fut.result()
            results.append(res)
        except InputValidationError as e:
            errors.append({"method": m, "code": e.code, "message": str(e)})
        except Exception as e:
            errors.append({"method": m, "code": type(e).__name__, "message": str(e)})

    with JOBS_LOCK:
        JOBS[job_id]["finished_at"] = time.time()
        if results:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["results"] = results
            JOBS[job_id]["errors"] = errors
        else:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["errors"] = errors


def create_extract_job(payload, db_path=DB_PATH):
    job_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "created_at": time.time(),
            "is_demo": bool(payload.get("is_demo", False)),
            "doc_id": payload.get("doc_id"),
            "results": [],
            "errors": [],
        }
    EXECUTOR.submit(_run_extract_task, job_id, payload, db_path)
    return job_id


def _parse_int_param(params, key, default):
    try:
        return int((params.get(key) or [str(default)])[0])
    except (ValueError, TypeError):
        return default


def query_extractions(con, params, paginate=True):
    """Truy vấn CSDL với bộ lọc, phân trang & thống kê tổng tiền tách riêng theo currency."""
    where = ["1=1"]
    args = []

    seller = (params.get("seller") or [""])[0].strip()
    if seller:
        where.append("COALESCE(e.final_seller, e.seller, '') LIKE ?")
        args.append(f"%{seller}%")

    dataset = (params.get("dataset") or [""])[0].strip()
    if dataset:
        where.append("d.dataset = ?")
        args.append(dataset)

    method = (params.get("method") or [""])[0].strip()
    if method:
        where.append("e.method = ?")
        args.append(method)

    status = (params.get("validation_status") or [""])[0].strip()
    if status:
        where.append("e.validation_status = ?")
        args.append(status)

    currency = (params.get("currency") or [""])[0].strip()
    if currency:
        where.append("e.currency = ?")
        args.append(currency)

    date_from = (params.get("date_from") or [""])[0].strip()
    if date_from:
        where.append("e.date_iso >= ?")
        args.append(date_from)

    date_to = (params.get("date_to") or [""])[0].strip()
    if date_to:
        where.append("e.date_iso <= ?")
        args.append(date_to)

    min_total = (params.get("min_total") or [""])[0].strip()
    if min_total:
        where.append("e.total_num >= ?")
        args.append(float(min_total))

    max_total = (params.get("max_total") or [""])[0].strip()
    if max_total:
        where.append("e.total_num <= ?")
        args.append(float(max_total))

    limit = min(500, max(1, _parse_int_param(params, "limit", 100)))
    page = max(1, _parse_int_param(params, "page", 1))
    where_sql = " AND ".join(where)

    agg = con.execute(
        f"""SELECT COUNT(*) AS cnt, AVG(e.latency_ms) AS avg_lat
            FROM extractions e
            JOIN documents d ON d.id = e.doc_id
            WHERE {where_sql}""",
        args,
    ).fetchone()

    total_count = agg["cnt"]
    total_pages = max(1, (total_count + limit - 1) // limit)
    page = min(page, total_pages)
    offset = (page - 1) * limit

    limit_sql = "LIMIT ? OFFSET ?" if paginate else ""
    row_args = args + ([limit, offset] if paginate else [])

    rows = con.execute(
        f"""SELECT e.id, e.doc_id, d.dataset, d.split, d.lang, e.method,
                   e.seller, e.address, e.date, e.total,
                   e.final_seller, e.final_address, e.final_date, e.final_total, e.reviewed,
                   e.date_iso, e.total_num, e.currency,
                   e.validation_status, e.validation_notes,
                   e.requested_method, e.actual_method, e.fallback_from,
                   e.repaired, e.attempts, e.latency_ms, e.created_at
            FROM extractions e
            JOIN documents d ON d.id = e.doc_id
            WHERE {where_sql}
            ORDER BY e.id DESC
            {limit_sql}""",
        row_args,
    ).fetchall()

    by_currency = con.execute(
        f"""SELECT COALESCE(e.currency, 'UNKNOWN') AS currency,
                   COUNT(*) AS cnt,
                   COALESCE(SUM(e.total_num), 0.0) AS sum_total
            FROM extractions e
            JOIN documents d ON d.id = e.doc_id
            WHERE {where_sql}
            GROUP BY COALESCE(e.currency, 'UNKNOWN')
            ORDER BY cnt DESC""",
        args,
    ).fetchall()

    return {
        "rows": [dict(r) for r in rows],
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total_count,
            "total_pages": total_pages,
        },
        "stats": {
            "count": total_count,
            "avg_latency_ms": round(agg["avg_lat"] or 0, 1),
            "by_currency": [
                {"currency": c["currency"], "count": c["cnt"], "sum_total": round(c["sum_total"], 2)}
                for c in by_currency
            ],
        },
    }


class InvoiceHandler(BaseHTTPRequestHandler):
    server_version = "ProjectNLP-HTTP/2.0"

    def log_message(self, format, *args):
        pass

    def _check_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        return parsed.hostname in ALLOWED_ORIGIN_HOSTS

    def _send_json(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY_BYTES:
            raise ValueError(f"Payload vượt quá giới hạn {MAX_BODY_BYTES // (1024 * 1024)} MB.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, rel_path):
        rel = rel_path.lstrip("/") or "index.html"
        target = (WEB_DIR / rel).resolve()
        try:
            target.relative_to(WEB_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        db_path = getattr(self.server, "db_path", DB_PATH)

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/api/health":
            return self._send_json({"ok": True})

        if path.startswith("/api/jobs/"):
            job_id = path.split("/api/jobs/", 1)[1].strip("/")
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job:
                return self._send_json({"error": "Không tìm thấy job"}, status=HTTPStatus.NOT_FOUND)
            return self._send_json(job)

        if path == "/api/samples":
            con = connect(db_path)
            try:
                sroie = con.execute(
                    "SELECT id, dataset, lang FROM documents WHERE dataset='sroie' AND split='test' ORDER BY id LIMIT 10"
                ).fetchall()
                mcocr = con.execute(
                    "SELECT id, dataset, lang FROM documents WHERE dataset='mcocr' AND split='test' ORDER BY id LIMIT 10"
                ).fetchall()
                return self._send_json({"samples": [dict(r) for r in list(sroie) + list(mcocr)]})
            finally:
                con.close()

        if path.startswith("/api/samples/"):
            doc_id = unquote(path.split("/api/samples/", 1)[1])
            con = connect(db_path)
            try:
                row = con.execute(
                    """SELECT d.id, d.dataset, d.lang, d.split, d.raw_text,
                              g.seller, g.address, g.date, g.total
                       FROM documents d LEFT JOIN gold g ON g.doc_id = d.id
                       WHERE d.id = ?""",
                    (doc_id,),
                ).fetchone()
                if not row:
                    return self._send_json({"error": "Không tìm thấy mẫu"}, status=HTTPStatus.NOT_FOUND)
                return self._send_json(dict(row))
            finally:
                con.close()

        if path == "/api/extractions":
            con = connect(db_path)
            try:
                return self._send_json(query_extractions(con, params))
            finally:
                con.close()

        if path == "/api/export":
            fmt = (params.get("format") or ["json"])[0].lower()
            con = connect(db_path)
            try:
                data = query_extractions(con, params, paginate=False)["rows"]
            finally:
                con.close()
            if fmt == "csv":
                buf = io.StringIO()
                cols = [
                    "id", "doc_id", "dataset", "split", "method",
                    "seller", "address", "date", "total",
                    "final_seller", "final_address", "final_date", "final_total", "reviewed",
                    "date_iso", "total_num", "currency", "validation_status", "latency_ms",
                ]
                writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(data)
                out = buf.getvalue().encode("utf-8-sig")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="invoices_export.csv"')
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            out = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="invoices_export.json"')
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return

        if not path.startswith("/api/"):
            return self._serve_static(path)

        return self._send_json({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self._check_origin():
            return self._send_json({"error": "Origin không hợp lệ"}, status=HTTPStatus.FORBIDDEN)

        parsed = urlparse(self.path)
        path = parsed.path
        db_path = getattr(self.server, "db_path", DB_PATH)

        try:
            payload = self._read_json_body()
        except ValueError as e:
            return self._send_json({"error": str(e)}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        except Exception as e:
            return self._send_json({"error": f"JSON không hợp lệ: {e}"}, status=HTTPStatus.BAD_REQUEST)

        if path == "/api/ocr":
            image_b64 = payload.get("image_base64") or ""
            provider = (payload.get("provider") or "gemini").strip().lower()
            if not image_b64.strip():
                return self._send_json(
                    {"error": "Thiếu dữ liệu ảnh (image_base64)."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            if provider not in ("gemini", "deepseek"):
                return self._send_json(
                    {"error": f"OCR provider không hỗ trợ: {provider}"},
                    status=HTTPStatus.BAD_REQUEST,
                )
            try:
                res = deepseek_ocr(image_b64) if provider == "deepseek" else gemini_ocr(image_b64)
            except ConfigurationError as e:
                return self._send_json({"error": str(e)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as e:
                return self._send_json({"error": str(e)}, status=HTTPStatus.BAD_GATEWAY)
            return self._send_json(
                {
                    "text": res["text"],
                    "model_version": res["model_version"],
                    "latency_ms": res["latency_ms"],
                    "engine": "vision_api",
                    "provider": provider,
                }
            )

        if path == "/api/extract":
            raw_text = payload.get("raw_text", "")
            if not raw_text or len(raw_text.strip()) < 10:
                return self._send_json(
                    {"error": "Văn bản hoá đơn cần tối thiểu 10 ký tự."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            job_id = create_extract_job(payload, db_path=db_path)
            return self._send_json({"job_id": job_id, "status": "queued"}, status=HTTPStatus.ACCEPTED)

        if path == "/api/save":
            # Bảo vệ benchmark chiều Benchmark <- UI Demo
            doc_id = (payload.get("doc_id") or "").strip()
            con = connect(db_path)
            try:
                if doc_id:
                    existing = con.execute(
                        "SELECT split FROM documents WHERE id = ?", (doc_id,)
                    ).fetchone()
                    if existing and existing["split"] != "user":
                        return self._send_json(
                            {"error": "Không được phép ghi đè mẫu benchmark (split != 'user')."},
                            status=HTTPStatus.FORBIDDEN,
                        )
                else:
                    doc_id = f"custom/{uuid.uuid4().hex[:10]}"

                raw_text = payload.get("raw_text", "")
                lang = payload.get("lang") or "vi"
                source_type = payload.get("source_type") or "upload_text"
                ocr_engine = payload.get("ocr_engine") or "manual"
                insert_user_document(
                    con,
                    doc_id=doc_id,
                    lang=lang,
                    raw_text=raw_text,
                    source_type=source_type,
                    ocr_engine=ocr_engine,
                )

                method = payload.get("method") or "deepseek-fs"
                orig_fields = payload.get("fields") or {}
                final_fields = payload.get("final_fields")

                # Re-validate trên final_fields nếu người dùng đã sửa tay
                active_fields = final_fields if final_fields else orig_fields
                sem = validate_semantics(
                    active_fields,
                    raw_text=raw_text,
                    lang=lang,
                    valid_json=bool(payload.get("valid_json", True)),
                )

                save_extraction(
                    con,
                    doc_id=doc_id,
                    method=method,
                    fields={f: orig_fields.get(f) for f in FIELDS},
                    raw_output=payload.get("raw_output"),
                    valid_json=bool(payload.get("valid_json", True)),
                    latency_ms=payload.get("latency_ms"),
                    tokens_in=payload.get("tokens_in"),
                    tokens_out=payload.get("tokens_out"),
                    model_version=payload.get("model_version"),
                    date_iso=sem["date_iso"],
                    total_num=sem["total_num"],
                    currency=sem["currency"],
                    validation_status=sem["validation_status"],
                    validation_notes=sem["validation_notes"],
                    requested_method=payload.get("requested_method") or method,
                    actual_method=payload.get("actual_method") or method,
                    fallback_from=payload.get("fallback_from"),
                    repaired=payload.get("repaired", 0),
                    attempts=payload.get("attempts", 1),
                )

                reviewed = False
                if final_fields and any(
                    (final_fields.get(f) or "") != (orig_fields.get(f) or "") for f in FIELDS
                ):
                    save_human_review(con, doc_id, method, {f: final_fields.get(f) for f in FIELDS})
                    reviewed = True

                return self._send_json(
                    {
                        "ok": True,
                        "doc_id": doc_id,
                        "method": method,
                        "reviewed": reviewed,
                        "validation_status": sem["validation_status"],
                    }
                )
            finally:
                con.close()

        return self._send_json({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)


def create_server(host="127.0.0.1", port=8000, db_path=DB_PATH):
    srv = ThreadingHTTPServer((host, port), InvoiceHandler)
    srv.db_path = db_path
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    srv = create_server("127.0.0.1", args.port)
    print(f"ProjectNLP Web UI đang chạy tại http://127.0.0.1:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng server.")
        srv.server_close()


if __name__ == "__main__":
    main()
