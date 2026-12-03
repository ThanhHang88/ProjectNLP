"""Lõi kiểm tra dữ liệu đa tầng (thuần Python, tách biệt với logic chấm điểm benchmark).

Tầng 1: Input Validation & Language Detection (trước khi gọi Extractor)
Tầng 2: Syntax & Pure-Python Schema Validation (ngay sau raw_output, không dùng rpds-py)
Tầng 3: Semantic Validation & Fuzzy Cross-check (trước khi lưu DB)
"""
import datetime
import json
import re
import unicodedata

from rapidfuzz import fuzz

from normalize import MONTHS, norm_text, parse_amount
from schema import FIELDS

METHOD_MAX_CHARS = {
    "qwen2.5-3b": 9000,
    "qwen2.5-7b": 9000,
    "qwen2.5-3b-fs": 6000,
    "qwen2.5-7b-fs": 6000,
    "deepseek-zs": 15000,
    "deepseek-fs": 15000,
    "gemini-zs": 15000,
    "gemini-fs": 15000,
    "gptoss120b-zs": 12000,
    "gptoss120b-fs": 10000,
    "regex": 50000,
}
DEFAULT_MAX_CHARS = 15000

_VI_CHARS = set(
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩị"
    "òóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
    "ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊ"
    "ÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
)
_VI_KEYWORDS = (
    "hóa đơn", "hoá đơn", "tổng cộng", "địa chỉ", "thanh toán",
    "thành tiền", "tiền mặt", "phiếu", "cửa hàng", "siêu thị", "cảm ơn",
)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

INVALID_SEVERITY_CODES = {
    "INVALID_JSON",
    "ALL_FIELDS_NULL",
    "INVALID_DATE",
    "INVALID_TOTAL_OCR",
    "NEGATIVE_TOTAL",
}


def strip_accents(s):
    """Bỏ dấu tiếng Việt và đưa về chữ thường để so khớp mờ."""
    if not s:
        return ""
    s = str(s).replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").lower()


def detect_language(raw_text):
    """Nhận diện 'vi' hoặc 'en' dựa trên mật độ ký tự tiếng Việt và từ khoá hoá đơn."""
    if not raw_text:
        return "en"
    vi_count = sum(1 for ch in raw_text if ch in _VI_CHARS)
    alpha_count = sum(1 for ch in raw_text if ch.isalpha())
    if alpha_count > 0 and (vi_count / alpha_count) >= 0.03:
        return "vi"
    if vi_count >= 3:
        return "vi"
    low = raw_text.lower()
    if any(kw in low for kw in _VI_KEYWORDS):
        return "vi"
    return "en"


def validate_input(raw_text, method=None, normalize_unicode=False):
    """Tầng 1: Kiểm tra đầu vào trước khi gọi Extractor.

    Trả về (ok, cleaned_text, error_code, error_message).
    """
    if raw_text is None or not isinstance(raw_text, str):
        return False, "", "EMPTY_INPUT", "Văn bản đầu vào bị rỗng hoặc không phải chuỗi."

    text = raw_text
    if normalize_unicode:
        text = unicodedata.normalize("NFC", text)
        text = _CONTROL_RE.sub("", text)

    stripped = text.strip()
    if len(stripped) < 10:
        return False, stripped, "INPUT_TOO_SHORT", "Văn bản hoá đơn quá ngắn (cần tối thiểu 10 ký tự)."

    if not any(ch.isalnum() for ch in stripped):
        return False, stripped, "NO_ALNUM", "Văn bản không chứa ký tự chữ hoặc số hợp lệ."

    max_chars = METHOD_MAX_CHARS.get(method, DEFAULT_MAX_CHARS)
    if len(stripped) > max_chars:
        return (
            False,
            stripped,
            "INPUT_TOO_LONG",
            f"Văn bản dài {len(stripped)} ký tự, vượt giới hạn {max_chars} ký tự của phương pháp {method or 'mặc định'}.",
        )

    return True, text, None, None


def _extract_json_candidate(raw_output):
    """Tách chuỗi JSON từ markdown code fence hoặc khối {...} ngoài cùng."""
    s = raw_output.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
    if fence:
        s = fence.group(1).strip()
    if not (s.startswith("{") and s.endswith("}")):
        start = s.find("{")
        end = s.rfind("}")
        if start != -1 and end > start:
            s = s[start : end + 1]
    return s


def parse_and_validate_json(raw_output):
    """Tầng 2: Kiểm tra cú pháp JSON & Schema thuần Python (không dùng rpds-py).

    Trả về (fields, valid_json, error_message).
    """
    empty = {f: None for f in FIELDS}
    if isinstance(raw_output, dict):
        data = raw_output
    elif isinstance(raw_output, str) and raw_output.strip():
        candidate = _extract_json_candidate(raw_output)
        try:
            data = json.loads(candidate)
        except Exception as e:
            return empty, False, f"JSON không hợp lệ: {e}"
    else:
        return empty, False, "Đầu ra rỗng hoặc sai kiểu."

    if not isinstance(data, dict):
        return empty, False, "JSON gốc phải là object (dict)."

    expected_keys = set(FIELDS)
    actual_keys = set(data.keys())
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        extra = sorted(actual_keys - expected_keys)
        parts = []
        if missing:
            parts.append(f"thiếu khoá {missing}")
        if extra:
            parts.append(f"thừa khoá {extra}")
        return empty, False, "Sai cấu trúc khoá: " + ", ".join(parts)

    out = {}
    for f in FIELDS:
        val = data[f]
        if val is not None and not isinstance(val, str):
            return empty, False, f"Trường '{f}' phải là string hoặc null, nhận {type(val).__name__}."
        out[f] = None if val in (None, "", "null") else val.strip() or None

    return out, True, None


def validate_date(date_str):
    """Tầng 3: Kiểm tra ngày lịch thực tế bằng datetime.date (tách riêng với norm_date).

    Trả về (date_iso, is_valid, error_code).
    """
    if not date_str or not str(date_str).strip():
        return None, True, None

    s = unicodedata.normalize("NFC", str(date_str).strip())

    def _make_iso(y, mo, d):
        if not (1990 <= y <= 2035):
            return None
        try:
            dt = datetime.date(y, mo, d)
            return dt.isoformat()
        except ValueError:
            return None

    def _year(y_str):
        return int(y_str) + 2000 if len(y_str) == 2 else int(y_str)

    # 1. Số dạng dd/mm/yyyy, yyyy-mm-dd, dd/mm/yy
    patterns = [
        (r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})(?!\d)", "dmy"),
        (r"(?<!\d)(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?!\d)", "ymd"),
        (r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2})(?!\d)", "dmy"),
    ]
    matched_pattern = False
    for pat, order in patterns:
        for m in re.finditer(pat, s):
            matched_pattern = True
            a, b, c = m.groups()
            y, mo, d = (_year(c), int(b), int(a)) if order == "dmy" else (int(a), int(b), int(c))
            iso = _make_iso(y, mo, d)
            if iso:
                return iso, True, None

    # 2. 25 Dec 2018 / 25-DEC-18
    for m in re.finditer(r"(?<!\d)(\d{1,2})[\s./-]*([A-Za-z]{3})[A-Za-z]*[\s.,/-]*(\d{2,4})(?!\d)", s):
        matched_pattern = True
        d, mo_str, y = m.groups()
        mo = MONTHS.get(mo_str.lower())
        if mo:
            iso = _make_iso(_year(y), mo, int(d))
            if iso:
                return iso, True, None

    # 3. Ngày 12 tháng 3 năm 2021
    m = re.search(r"(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", s, re.I)
    if m:
        matched_pattern = True
        iso = _make_iso(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if iso:
            return iso, True, None

    # Có chuỗi ngày hoặc có số nhưng không tạo thành ngày hợp lệ -> INVALID_DATE
    if matched_pattern or re.search(r"\d", s):
        return None, False, "INVALID_DATE"
    return None, False, "INVALID_DATE"


def parse_amount_with_currency(total_str, lang="en", raw_text=None):
    """Tầng 3: Tách số tiền, suy ra tiền tệ (MYR/VND/UNKNOWN) và bắt lỗi OCR lẫn chữ cái.

    Trả về (total_num, currency, error_code).
    """
    combined = f"{total_str or ''} {raw_text or ''}"
    currency = "UNKNOWN"
    if re.search(r"\b(RM|MYR)\b", total_str or "", re.I):
        currency = "MYR"
    elif re.search(r"(VND|VNĐ|₫|\bđ\b|\bd\b(?=\s*$))", total_str or "", re.I):
        currency = "VND"
    elif re.search(r"\b(RM|MYR)\b", combined, re.I):
        currency = "MYR"
    elif re.search(r"(VND|VNĐ|₫)", combined, re.I) or lang == "vi":
        currency = "VND"

    if not total_str or not str(total_str).strip():
        return None, currency, None

    s = str(total_str).strip()
    # Loại bỏ ký hiệu tiền tệ phổ biến trước khi kiểm tra chữ cái lẫn trong số (vd: "B.119.014")
    cleaned = re.sub(r"\b(RM|MYR|VND|VNĐ|USD|SGD)\b", "", s, flags=re.I)
    cleaned = re.sub(r"[đ₫$€£,\.\s\-+]", "", cleaned)
    if cleaned and any(ch.isalpha() for ch in cleaned):
        return None, currency, "INVALID_TOTAL_OCR"

    if s.startswith("-"):
        val = parse_amount(s)
        if val is not None:
            return -abs(val), currency, "NEGATIVE_TOTAL"

    val = parse_amount(s)
    if val is None:
        return None, currency, "INVALID_TOTAL_OCR"
    if val < 0:
        return val, currency, "NEGATIVE_TOTAL"
    return val, currency, None


def _digits_only(s):
    return re.sub(r"\D", "", str(s or ""))


def validate_semantics(fields, raw_text=None, lang="en", fuzzy_threshold=75, valid_json=True):
    """Tầng 3: Kiểm tra ngữ nghĩa, ngày, tiền tệ và đối chiếu chống hallucination.

    Trả về dict chứa: date_iso, total_num, currency, validation_status, validation_notes.
    """
    notes = []
    if not valid_json:
        notes.append("INVALID_JSON")

    seller = fields.get("seller")
    address = fields.get("address")
    date_val = fields.get("date")
    total_val = fields.get("total")

    if not any([seller, address, date_val, total_val]):
        notes.append("ALL_FIELDS_NULL")

    if seller and address and norm_text(seller) and norm_text(seller) == norm_text(address):
        notes.append("SELLER_EQUALS_ADDRESS")

    date_iso, date_ok, date_err = validate_date(date_val)
    if not date_ok and date_err:
        notes.append(date_err)

    total_num, currency, total_err = parse_amount_with_currency(total_val, lang=lang, raw_text=raw_text)
    if total_err:
        notes.append(total_err)

    # Đối chiếu chống hallucination với raw_text
    if raw_text:
        raw_norm = strip_accents(raw_text)
        raw_digits = _digits_only(raw_text)

        if seller:
            s_norm = strip_accents(seller)
            if len(s_norm) >= 3 and fuzz.partial_ratio(s_norm, raw_norm) < fuzzy_threshold:
                notes.append("SELLER_NOT_IN_TEXT")

        if address:
            a_norm = strip_accents(address)
            if len(a_norm) >= 5 and fuzz.partial_ratio(a_norm, raw_norm) < fuzzy_threshold:
                notes.append("ADDRESS_NOT_IN_TEXT")

        if date_val:
            d_digits = _digits_only(date_val)
            if len(d_digits) >= 4 and d_digits not in raw_digits:
                # Thử kiểm tra từng phần số của ngày (ngày/tháng/năm)
                parts = re.findall(r"\d+", str(date_val))
                if not (parts and all(p in raw_text for p in parts[:3])):
                    notes.append("DATE_NOT_IN_TEXT")

        if total_val and total_num is not None:
            t_digits = _digits_only(total_val)
            if len(t_digits) >= 2 and t_digits not in raw_digits:
                int_digits = str(int(total_num))
                if int_digits not in raw_digits:
                    notes.append("TOTAL_NOT_IN_TEXT")

    # Loại trùng lặp nhưng giữ thứ tự
    notes = list(dict.fromkeys(notes))

    if any(code in INVALID_SEVERITY_CODES for code in notes):
        status = "invalid"
    elif notes:
        status = "warning"
    else:
        status = "valid"

    return {
        "date_iso": date_iso,
        "total_num": total_num,
        "currency": currency,
        "validation_status": status,
        "validation_notes": notes,
    }
