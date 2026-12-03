"""SQLite: lưu tài liệu, nhãn gốc (gold), kết quả trích rút và log lỗi."""
import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "invoices.db"
CURRENT_SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,      -- vd: sroie/X51005200931
    dataset     TEXT NOT NULL,         -- sroie | mcocr | custom
    lang        TEXT NOT NULL,         -- en | vi
    split       TEXT NOT NULL,         -- train | dev | test | user
    image_path  TEXT,
    raw_text    TEXT NOT NULL,
    source_type TEXT DEFAULT 'dataset',
    ocr_engine  TEXT DEFAULT 'dataset',
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS gold (
    doc_id  TEXT PRIMARY KEY REFERENCES documents(id),
    seller  TEXT, address TEXT, date TEXT, total TEXT
);
CREATE TABLE IF NOT EXISTS extractions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id            TEXT NOT NULL REFERENCES documents(id),
    method            TEXT NOT NULL,      -- regex | deepseek-zs | deepseek-fs | qwen2.5-3b | qwen2.5-7b ...
    model_version     TEXT,               -- phiên bản model thực tế mà API trả về
    seller            TEXT,
    address           TEXT,
    date              TEXT,
    total             TEXT,
    raw_output        TEXT,
    valid_json        INTEGER,
    latency_ms        INTEGER,
    tokens_in         INTEGER,
    tokens_out        INTEGER,
    created_at        TEXT DEFAULT CURRENT_TIMESTAMP,
    date_iso          TEXT,
    total_num         REAL,
    currency          TEXT DEFAULT 'UNKNOWN',
    validation_status TEXT DEFAULT 'unchecked',
    validation_notes  TEXT,
    requested_method  TEXT,
    actual_method     TEXT,
    fallback_from     TEXT,
    repaired          INTEGER DEFAULT 0,
    attempts          INTEGER DEFAULT 1,
    final_seller      TEXT,
    final_address     TEXT,
    final_date        TEXT,
    final_total       TEXT,
    reviewed          INTEGER DEFAULT 0,
    UNIQUE (doc_id, method)
);
CREATE TABLE IF NOT EXISTS extraction_errors (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id        TEXT NOT NULL REFERENCES documents(id),
    method        TEXT NOT NULL,
    error_type    TEXT NOT NULL,
    error_message TEXT,
    attempt_count INTEGER DEFAULT 1,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

_DOCUMENT_ALTERS = [
    ("source_type", "TEXT DEFAULT 'dataset'"),
    ("ocr_engine", "TEXT DEFAULT 'dataset'"),
    ("created_at", "TEXT"),
]

_EXTRACTION_ALTERS = [
    ("date_iso", "TEXT"),
    ("total_num", "REAL"),
    ("currency", "TEXT DEFAULT 'UNKNOWN'"),
    ("validation_status", "TEXT DEFAULT 'unchecked'"),
    ("validation_notes", "TEXT"),
    ("requested_method", "TEXT"),
    ("actual_method", "TEXT"),
    ("fallback_from", "TEXT"),
    ("repaired", "INTEGER DEFAULT 0"),
    ("attempts", "INTEGER DEFAULT 1"),
    ("final_seller", "TEXT"),
    ("final_address", "TEXT"),
    ("final_date", "TEXT"),
    ("final_total", "TEXT"),
    ("reviewed", "INTEGER DEFAULT 0"),
]

_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_docs_dataset_split ON documents(dataset, split)",
    "CREATE INDEX IF NOT EXISTS idx_ext_method ON extractions(method)",
    "CREATE INDEX IF NOT EXISTS idx_ext_date_iso ON extractions(date_iso)",
    "CREATE INDEX IF NOT EXISTS idx_ext_total_num ON extractions(total_num)",
    "CREATE INDEX IF NOT EXISTS idx_ext_currency ON extractions(currency)",
    "CREATE INDEX IF NOT EXISTS idx_ext_status ON extractions(validation_status)",
]


def _existing_columns(con, table):
    return {row[1] for row in con.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate_db(con):
    """Nâng cấp schema CSDL theo phiên bản (idempotent, bảo toàn 100% dữ liệu cũ)."""
    con.executescript(SCHEMA)

    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version < CURRENT_SCHEMA_VERSION:
        doc_cols = _existing_columns(con, "documents")
        for col, col_def in _DOCUMENT_ALTERS:
            if col not in doc_cols:
                con.execute(f"ALTER TABLE documents ADD COLUMN {col} {col_def}")

        ext_cols = _existing_columns(con, "extractions")
        for col, col_def in _EXTRACTION_ALTERS:
            if col not in ext_cols:
                con.execute(f"ALTER TABLE extractions ADD COLUMN {col} {col_def}")

        for idx_sql in _INDEXES:
            con.execute(idx_sql)

        con.execute(f"PRAGMA user_version = {CURRENT_SCHEMA_VERSION}")
        con.commit()
    else:
        for idx_sql in _INDEXES:
            con.execute(idx_sql)

    fk_errors = con.execute("PRAGMA foreign_key_check").fetchall()
    if fk_errors:
        raise sqlite3.IntegrityError(f"Phát hiện lỗi toàn vẹn khoá ngoại: {len(fk_errors)} dòng")
    con.execute("PRAGMA foreign_keys = ON")


def connect(path=DB_PATH):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA busy_timeout = 5000")
    migrate_db(con)
    return con


def document_exists(con, doc_id):
    return con.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone() is not None


def insert_document(con, doc):
    con.execute(
        """INSERT INTO documents (id, dataset, lang, split, image_path, raw_text, source_type, ocr_engine)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
               dataset=excluded.dataset,
               lang=excluded.lang,
               split=excluded.split,
               image_path=excluded.image_path,
               raw_text=excluded.raw_text,
               source_type=excluded.source_type,
               ocr_engine=excluded.ocr_engine""",
        (
            doc["id"],
            doc["dataset"],
            doc["lang"],
            doc["split"],
            doc.get("image_path"),
            doc["text"],
            doc.get("source_type", "dataset"),
            doc.get("ocr_engine", "dataset"),
        ),
    )
    g = doc.get("gold")
    if g is not None:
        con.execute(
            """INSERT INTO gold (doc_id, seller, address, date, total)
               VALUES (?,?,?,?,?)
               ON CONFLICT(doc_id) DO UPDATE SET
                   seller=excluded.seller,
                   address=excluded.address,
                   date=excluded.date,
                   total=excluded.total""",
            (doc["id"], g.get("seller"), g.get("address"), g.get("date"), g.get("total")),
        )


def insert_user_document(con, doc_id, lang, raw_text, source_type="upload_text", ocr_engine="manual", image_path=None):
    """Lưu tài liệu mới từ người dùng với dataset='custom', split='user'."""
    con.execute(
        """INSERT INTO documents (id, dataset, lang, split, image_path, raw_text, source_type, ocr_engine)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
               lang=excluded.lang,
               image_path=excluded.image_path,
               raw_text=excluded.raw_text,
               source_type=excluded.source_type,
               ocr_engine=excluded.ocr_engine""",
        (doc_id, "custom", lang, "user", image_path, raw_text, source_type, ocr_engine),
    )
    con.commit()


def has_extraction(con, doc_id, method):
    return con.execute(
        "SELECT 1 FROM extractions WHERE doc_id=? AND method=?", (doc_id, method)
    ).fetchone() is not None


def save_extraction(
    con,
    doc_id,
    method,
    fields,
    raw_output=None,
    valid_json=True,
    latency_ms=None,
    tokens_in=None,
    tokens_out=None,
    model_version=None,
    date_iso=None,
    total_num=None,
    currency="UNKNOWN",
    validation_status="unchecked",
    validation_notes=None,
    requested_method=None,
    actual_method=None,
    fallback_from=None,
    repaired=0,
    attempts=1,
):
    notes_str = (
        json.dumps(validation_notes, ensure_ascii=False)
        if isinstance(validation_notes, (list, dict))
        else validation_notes
    )
    raw_str = (
        raw_output
        if isinstance(raw_output, (str, type(None)))
        else json.dumps(raw_output, ensure_ascii=False)
    )
    con.execute(
        """INSERT INTO extractions (
               doc_id, method, model_version, seller, address, date, total,
               raw_output, valid_json, latency_ms, tokens_in, tokens_out,
               date_iso, total_num, currency, validation_status, validation_notes,
               requested_method, actual_method, fallback_from, repaired, attempts
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(doc_id, method) DO UPDATE SET
               model_version=excluded.model_version,
               seller=excluded.seller,
               address=excluded.address,
               date=excluded.date,
               total=excluded.total,
               raw_output=excluded.raw_output,
               valid_json=excluded.valid_json,
               latency_ms=excluded.latency_ms,
               tokens_in=excluded.tokens_in,
               tokens_out=excluded.tokens_out,
               date_iso=excluded.date_iso,
               total_num=excluded.total_num,
               currency=excluded.currency,
               validation_status=excluded.validation_status,
               validation_notes=excluded.validation_notes,
               requested_method=excluded.requested_method,
               actual_method=excluded.actual_method,
               fallback_from=excluded.fallback_from,
               repaired=excluded.repaired,
               attempts=excluded.attempts""",
        (
            doc_id,
            method,
            model_version,
            fields.get("seller"),
            fields.get("address"),
            fields.get("date"),
            fields.get("total"),
            raw_str,
            int(bool(valid_json)),
            latency_ms,
            tokens_in,
            tokens_out,
            date_iso,
            total_num,
            currency or "UNKNOWN",
            validation_status or "unchecked",
            notes_str,
            requested_method or method,
            actual_method or method,
            fallback_from,
            int(bool(repaired)),
            int(attempts or 1),
        ),
    )
    con.commit()


def save_human_review(con, doc_id, method, final_fields):
    """Lưu kết quả người dùng chỉnh sửa vào final_* mà không ghi đè đầu ra gốc của model."""
    cur = con.execute(
        """UPDATE extractions
           SET final_seller=?, final_address=?, final_date=?, final_total=?, reviewed=1
           WHERE doc_id=? AND method=?""",
        (
            final_fields.get("seller"),
            final_fields.get("address"),
            final_fields.get("date"),
            final_fields.get("total"),
            doc_id,
            method,
        ),
    )
    con.commit()
    return cur.rowcount > 0


def log_extraction_error(con, doc_id, method, error_type, error_message, attempt_count=1):
    con.execute(
        """INSERT INTO extraction_errors (doc_id, method, error_type, error_message, attempt_count)
           VALUES (?,?,?,?,?)""",
        (doc_id, method, error_type, str(error_message)[:1000] if error_message else None, int(attempt_count)),
    )
    con.commit()
