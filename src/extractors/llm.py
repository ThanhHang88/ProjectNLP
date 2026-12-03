"""M1–M4: trích rút bằng LLM, gọi trực tiếp qua REST (httpx) — không dùng SDK vì
Smart App Control chặn pydantic_core trên máy này.

- Gemini (API):        https://generativelanguage.googleapis.com
- Ollama (model public, chạy local hoặc trên Colab): http://localhost:11434
Cả hai dùng CHUNG prompt + JSON schema để so sánh công bằng.
"""
import json
import os
import random
import time
from pathlib import Path

import httpx

from schema import FIELDS, INVOICE_SCHEMA
from validator import parse_and_validate_json

_here = Path(__file__).resolve()
ROOT = _here.parents[2] if len(_here.parents) > 2 else _here.parent  # trên Colab file nằm ở /content


class ConfigurationError(RuntimeError):
    """Lỗi cấu hình môi trường / API key trong .env."""


def _is_placeholder(val):
    low = val.strip().lower()
    return (
        not low
        or low in ("sk-...", "changeme", "none", "null")
        or low.startswith("your_")
        or low.startswith("sk-your")
        or "..." in low
    )


def _lookup_env(name):
    """Đọc biến từ os.environ hoặc file .env (trả về None nếu không có)."""
    val = os.environ.get(name)
    if val is not None:
        return val.strip().strip('"').strip("'"), "env"

    env_path = ROOT / ".env"
    if not env_path.exists():
        return None, f"Không tìm thấy file {env_path}. Hãy sao chép .env.example thành .env và điền {name}."

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == name:
            return v.strip().strip('"').strip("'"), "dotenv"

    return None, f"Thiếu {name} trong file {env_path}."


def _env_opt(name, default=None):
    val, _ = _lookup_env(name)
    if val is None or _is_placeholder(val):
        return default
    return val


def _env(name):
    val, source = _lookup_env(name)
    if val is None:
        raise ConfigurationError(source)
    if _is_placeholder(val):
        if source == "env":
            raise ConfigurationError(f"Biến môi trường {name} đang để giá trị mẫu/rỗng. Hãy cập nhật key thật.")
        raise ConfigurationError(f"Key {name} trong .env đang là placeholder/rỗng. Hãy điền API key hợp lệ.")
    return val

SYSTEM_PROMPT = """You are an information extraction system for retail receipts (English or Vietnamese).
Given the OCR text of ONE receipt, return a JSON object with exactly these keys:
- "seller": name of the store/company that issued the receipt (as printed, usually near the top)
- "address": the seller's address (join multiple lines with a space; exclude phone/fax/tax numbers)
- "date": the purchase date (and time if printed on the same line), copied as printed
- "total": the final amount the customer must pay (after tax/discount/rounding), copied as printed, digits and separators only
Rules: copy values from the text, do not translate or reformat; fix nothing except obvious spacing;
use null if a field is not present. Output JSON only."""


def build_user_prompt(text):
    return f"Receipt OCR text:\n<<<\n{text}\n>>>"


# ------------------------------------------------------------------ few-shot
def load_fewshot(dataset, k=2, seed=0, lang=None):
    """Lấy k ví dụ cố định từ tập train của cùng dataset (đủ 4 trường, text không quá dài).

    Nếu dataset == 'custom', tự động chọn tập ví dụ theo lang ('vi' -> mcocr, 'en' -> sroie).
    Fallback đọc từ invoices.db nếu thiếu file .jsonl.
    """
    ds = dataset
    if ds == "custom":
        ds = "mcocr" if lang == "vi" else "sroie"

    path = ROOT / "data" / "processed" / f"{ds}.jsonl"
    pool = []
    if path.exists():
        docs = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        pool = [
            d for d in docs
            if d["split"] == "train" and all(d["gold"].get(f) for f in FIELDS) and len(d["text"]) < 1200
        ]
    else:
        from db import connect
        con = connect()
        rows = con.execute(
            """SELECT d.raw_text, g.seller, g.address, g.date, g.total
               FROM documents d JOIN gold g ON g.doc_id = d.id
               WHERE d.dataset = ? AND d.split = 'train'
                 AND length(d.raw_text) < 1200
                 AND g.seller IS NOT NULL AND g.address IS NOT NULL
                 AND g.date IS NOT NULL AND g.total IS NOT NULL
               ORDER BY d.id""",
            (ds,),
        ).fetchall()
        pool = [
            {
                "text": r["raw_text"],
                "gold": {f: r[f] for f in FIELDS},
            }
            for r in rows
        ]
        con.close()

    if len(pool) < k:
        return pool
    return random.Random(seed).sample(pool, k)


def fewshot_messages(examples):
    msgs = []
    for ex in examples:
        msgs.append(("user", build_user_prompt(ex["text"])))
        msgs.append(("assistant", json.dumps({f: ex["gold"][f] for f in FIELDS}, ensure_ascii=False)))
    return msgs


# ------------------------------------------------------------------ Gemini
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
THINKING_LEVEL = os.environ.get("GEMINI_THINKING", "minimal")
GEMINI_MIN_GAP = float(os.environ.get("GEMINI_MIN_GAP", "4"))  # giây giữa 2 request


def _api_key():
    return _env("GEMINI_API_KEY")


def gemini_extract(text, model="gemini-3.5-flash", fewshot=None, max_retries=6):
    contents = []
    for role, msg in fewshot_messages(fewshot or []):
        contents.append({"role": "user" if role == "user" else "model", "parts": [{"text": msg}]})
    contents.append({"role": "user", "parts": [{"text": build_user_prompt(text)}]})
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseJsonSchema": INVOICE_SCHEMA,
            # Gemini 3.x mặc định "suy nghĩ" -> tốn token/thời gian; bài toán trích rút không cần nhiều
            "thinkingConfig": {"thinkingLevel": THINKING_LEVEL},
        },
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": _api_key()}
    t0 = time.perf_counter()
    time.sleep(GEMINI_MIN_GAP)  # giãn cách để không vượt giới hạn số request/phút
    for attempt in range(max_retries):
        try:
            r = httpx.post(GEMINI_URL.format(model=model), json=body, headers=headers, timeout=120)
        except httpx.TransportError as e:  # rớt mạng / SSL EOF / connection reset -> thử lại
            wait = min(60, 5 * 2 ** attempt)
            print(f"    Gemini lỗi mạng ({type(e).__name__}), đợi {wait}s ...")
            time.sleep(wait)
            continue
        if r.status_code in (429, 500, 503):  # quá tải / hết quota theo phút -> đợi rồi thử lại
            wait = min(60, 5 * 2 ** attempt)
            print(f"    Gemini {r.status_code}, đợi {wait}s ...")
            time.sleep(wait)
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:300]}")
        data = r.json()
        usage = data.get("usageMetadata", {})
        if not data.get("candidates"):
            # bị bộ lọc an toàn chặn (vd. PROHIBITED_CONTENT) -> ghi nhận là không trích được
            reason = data.get("promptFeedback", {}).get("blockReason", "NO_CANDIDATES")
            return {
                "fields": {f: None for f in FIELDS}, "valid_json": False, "raw_output": f"BLOCKED: {reason}",
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                "tokens_in": usage.get("promptTokenCount"), "tokens_out": 0,
                "model_version": data.get("modelVersion", model),
            }
        raw = "".join(p.get("text", "") for p in data["candidates"][0]["content"].get("parts", []))
        fields, valid, schema_err = parse_and_validate_json(raw)
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": usage.get("promptTokenCount"),
            "tokens_out": (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0),
            "model_version": data.get("modelVersion", model),
        }
    raise RuntimeError(f"Gemini thất bại sau {max_retries} lần thử")


OCR_PROMPT = (
    "Transcribe ALL visible text on this receipt image verbatim, "
    "preserving line breaks and reading order (top to bottom, left to right). "
    "Do not translate, summarize, or add commentary. Output plain text only."
)


def gemini_ocr(image_base64, mime_type="image/jpeg", model=None, timeout_s=45):
    """Đọc văn bản OCR từ ảnh hoá đơn (base64 hoặc data URL) bằng Gemini Vision API."""
    if not image_base64 or not isinstance(image_base64, str):
        raise ValueError("Thiếu dữ liệu ảnh base64.")

    raw_b64 = image_base64.strip()
    if raw_b64.startswith("data:") and ";base64," in raw_b64:
        header, raw_b64 = raw_b64.split(";base64,", 1)
        detected_mime = header[5:].strip()
        if detected_mime:
            mime_type = detected_mime

    model_name = model or _env_opt("GEMINI_OCR_MODEL", "gemini-3.5-flash-lite")
    api_key = _api_key()
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": raw_b64}},
                    {"text": OCR_PROMPT},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": 4096,
            "thinkingConfig": {"thinkingLevel": THINKING_LEVEL},
        },
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    t0 = time.perf_counter()
    try:
        r = httpx.post(GEMINI_URL.format(model=model_name), json=body, headers=headers, timeout=timeout_s)
    except httpx.TransportError as e:
        raise RuntimeError(f"Lỗi kết nối Gemini Vision ({type(e).__name__}): {e}") from e

    if r.status_code >= 400:
        raise RuntimeError(f"Gemini Vision {r.status_code}: {r.text[:300]}")

    data = r.json()
    if not data.get("candidates"):
        reason = data.get("promptFeedback", {}).get("blockReason", "NO_CANDIDATES")
        raise RuntimeError(f"Gemini Vision không trả về kết quả ({reason}).")

    text = "".join(p.get("text", "") for p in data["candidates"][0]["content"].get("parts", [])).strip()
    return {
        "text": text,
        "model_version": data.get("modelVersion", model_name),
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


# ------------------------------------------------------------------ Groq (API, OpenAI-compatible)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _parse_reset(s):
    """'1m26.4s' / '8.8s' / '120ms' -> giây."""
    if not s:
        return None
    import re
    total = 0.0
    for val, unit in re.findall(r"([\d.]+)(ms|m|s|h)", s):
        total += float(val) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total


def groq_extract(text, model="openai/gpt-oss-120b", fewshot=None, max_retries=8):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for role, msg in fewshot_messages(fewshot or []):
        messages.append({"role": role, "content": msg})
    messages.append({"role": "user", "content": build_user_prompt(text)})
    body = {
        "model": model, "messages": messages, "temperature": 0, "seed": 0,
        "max_completion_tokens": 800,
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "invoice", "strict": True, "schema": dict(INVOICE_SCHEMA, additionalProperties=False)}},
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    headers = {"Authorization": f"Bearer {_env('GROQ_API_KEY')}"}
    t0 = time.perf_counter()
    for attempt in range(max_retries):
        try:
            r = httpx.post(GROQ_URL, json=body, headers=headers, timeout=120)
        except httpx.TransportError as e:
            wait = min(60, 5 * 2 ** attempt)
            print(f"    Groq lỗi mạng ({type(e).__name__}), đợi {wait}s ...")
            time.sleep(wait)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if "requests per day" in r.text.lower() or "(rpd)" in r.text.lower():
                raise RuntimeError("Groq: hết quota lượt gọi trong ngày")
            wait = float(r.headers.get("retry-after") or 0) or _parse_reset(
                r.headers.get("x-ratelimit-reset-tokens")) or 10
            time.sleep(min(90, wait + 0.5))
            continue
        if r.status_code >= 400:
            # vd. lỗi json_validate_failed: mô hình không sinh được JSON đúng schema
            return {"fields": {f: None for f in FIELDS}, "valid_json": False,
                    "raw_output": f"ERROR {r.status_code}: {r.text[:500]}",
                    "latency_ms": int((time.perf_counter() - t0) * 1000), "model_version": model}
        # chủ động giãn nhịp theo quota token/phút còn lại
        remaining = int(r.headers.get("x-ratelimit-remaining-tokens", "9999") or 9999)
        if remaining < 3000:
            time.sleep(min(60, (_parse_reset(r.headers.get("x-ratelimit-reset-tokens")) or 5) + 0.5))
        data = r.json()
        raw = data["choices"][0]["message"].get("content") or ""
        fields, valid, schema_err = parse_and_validate_json(raw)
        usage = data.get("usage", {})
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int(usage.get("total_time", 0) * 1000) or int((time.perf_counter() - t0) * 1000),
            "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
            "model_version": data.get("model", model),
        }
    raise RuntimeError(f"Groq thất bại sau {max_retries} lần thử")


# ------------------------------------------------------------------ DeepSeek (API trả phí hoặc proxy OpenAI-compatible như 9router)
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


def _deepseek_config(model=None):
    url = _env_opt("DEEPSEEK_URL", DEEPSEEK_URL).rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"
    if model and model != "deepseek-chat":
        resolved_model = model
    else:
        resolved_model = _env_opt("DEEPSEEK_MODEL") or model or "deepseek-chat"
    return url, resolved_model


def deepseek_ocr(image_base64, mime_type="image/jpeg", model=None, timeout_s=45):
    """Đọc văn bản OCR từ ảnh hoá đơn bằng DeepSeek / OpenAI-compatible Vision API."""
    if not image_base64 or not isinstance(image_base64, str):
        raise ValueError("Thiếu dữ liệu ảnh base64.")

    data_url = image_base64.strip()
    if not data_url.startswith("data:"):
        data_url = f"data:{mime_type};base64,{data_url}"

    url, resolved_model = _deepseek_config(model or _env_opt("DEEPSEEK_OCR_MODEL"))
    body = {
        "model": resolved_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 4096,
    }
    headers = {"Authorization": f"Bearer {_env('DEEPSEEK_API_KEY')}"}
    t0 = time.perf_counter()
    try:
        r = httpx.post(url, json=body, headers=headers, timeout=timeout_s)
    except httpx.TransportError as e:
        raise RuntimeError(f"Lỗi kết nối DeepSeek Vision ({type(e).__name__}): {e}") from e

    if r.status_code == 402:
        raise RuntimeError("DeepSeek: tài khoản hết tiền (402 Insufficient Balance)")
    if r.status_code >= 400:
        raise RuntimeError(f"DeepSeek Vision {r.status_code}: {r.text[:300]}")

    data = r.json()
    text = (data["choices"][0]["message"].get("content") or "").strip()
    return {
        "text": text,
        "model_version": data.get("model", resolved_model),
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }


def deepseek_extract(text, model="deepseek-chat", fewshot=None, max_retries=6, timeout_s=180):
    """DeepSeek chỉ hỗ trợ JSON mode (json_object), không ép theo schema như Groq/Ollama,
    nên prompt phải mô tả rõ các khoá; parse_and_validate_json() kiểm tra lại đầu ra."""
    url, resolved_model = _deepseek_config(model)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for role, msg in fewshot_messages(fewshot or []):
        messages.append({"role": role, "content": msg})
    messages.append({"role": "user", "content": build_user_prompt(text)})
    body = {
        "model": resolved_model, "messages": messages, "temperature": 0, "max_tokens": 600,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {_env('DEEPSEEK_API_KEY')}"}
    t0 = time.perf_counter()
    for attempt in range(max_retries):
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=timeout_s)
        except httpx.TransportError as e:
            wait = min(60, 5 * 2 ** attempt)
            print(f"    DeepSeek lỗi mạng ({type(e).__name__}), đợi {wait}s ...")
            time.sleep(wait)
            continue
        if r.status_code == 402:
            raise RuntimeError("DeepSeek: tài khoản hết tiền (402 Insufficient Balance)")
        if r.status_code in (429, 500, 502, 503):
            wait = min(60, 5 * 2 ** attempt)
            print(f"    DeepSeek {r.status_code}, đợi {wait}s ...")
            time.sleep(wait)
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"DeepSeek {r.status_code}: {r.text[:300]}")
        data = r.json()
        raw = data["choices"][0]["message"].get("content") or ""
        fields, valid, schema_err = parse_and_validate_json(raw)
        usage = data.get("usage", {})
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
            "model_version": data.get("model", model),
        }
    raise RuntimeError(f"DeepSeek thất bại sau {max_retries} lần thử")


# ------------------------------------------------------------------ Ollama
def check_ollama_health(host=None, model=None, timeout_s=2.0):
    """Kiểm tra nhanh Ollama đang chạy và có sẵn model hay không (timeout 2s)."""
    host = (host or os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434")).rstrip("/")
    try:
        r = httpx.get(f"{host}/api/tags", timeout=timeout_s)
        r.raise_for_status()
    except httpx.ConnectError as e:
        raise RuntimeError(f"Không kết nối được Ollama tại {host}. Hãy đảm bảo Ollama đang chạy.") from e
    except httpx.HTTPError as e:
        raise RuntimeError(f"Ollama health check thất bại ({type(e).__name__}): {e}") from e

    if model:
        models = [m.get("name", "") for m in r.json().get("models", [])]
        if model not in models and f"{model}:latest" not in models:
            raise RuntimeError(f"Ollama thiếu model '{model}'. Các model hiện có: {models}")
    return True


def ollama_extract(text, model="qwen2.5:3b", fewshot=None, host=None, timeout_s=600, max_retries=2):
    host = (host or os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434")).rstrip("/")
    check_ollama_health(host=host, model=model, timeout_s=2.0)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for role, msg in fewshot_messages(fewshot or []):
        messages.append({"role": role, "content": msg})
    messages.append({"role": "user", "content": build_user_prompt(text)})
    body = {
        "model": model, "messages": messages, "stream": False,
        "format": INVOICE_SCHEMA,
        "options": {"temperature": 0, "num_ctx": 4096, "seed": 0},
    }
    t0 = time.perf_counter()
    for attempt in range(max_retries + 1):
        try:
            r = httpx.post(f"{host}/api/chat", json=body, timeout=timeout_s)
        except httpx.ConnectError as e:
            raise RuntimeError(f"Ollama mất kết nối tại {host}: {e}") from e
        except (httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
            if attempt < max_retries:
                time.sleep(min(5, 1 + attempt))
                continue
            raise RuntimeError(f"Ollama timeout/lỗi truyền tải sau {attempt + 1} lần thử: {e}") from e

        if r.status_code == 404:
            raise RuntimeError(f"Ollama 404 Model Not Found: '{model}'")
        r.raise_for_status()
        data = r.json()
        raw = data["message"]["content"]
        fields, valid, schema_err = parse_and_validate_json(raw)
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": data.get("prompt_eval_count"), "tokens_out": data.get("eval_count"),
            "model_version": model,
        }


def repair_json_extract(backend, text, raw_output, error_msg, model=None, fewshot=None, host=None, timeout_s=None):
    """Gửi tối đa 1 request tự sửa lỗi JSON/schema kèm thông báo lỗi cụ thể."""
    repair_prompt = (
        f"Your previous JSON output was invalid ({error_msg}).\n"
        f"Previous output:\n{raw_output}\n\n"
        "Return ONLY a valid JSON object with exact keys: "
        '"seller", "address", "date", "total" (each value must be string or null).'
    )
    if backend == "deepseek":
        url, resolved_model = _deepseek_config(model)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(text)},
            {"role": "assistant", "content": str(raw_output or "")},
            {"role": "user", "content": repair_prompt},
        ]
        body = {
            "model": resolved_model, "messages": messages, "temperature": 0, "max_tokens": 600,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {_env('DEEPSEEK_API_KEY')}"}
        t0 = time.perf_counter()
        r = httpx.post(url, json=body, headers=headers, timeout=timeout_s or 15)
        r.raise_for_status()
        data = r.json()
        raw = data["choices"][0]["message"].get("content") or ""
        fields, valid, schema_err = parse_and_validate_json(raw)
        usage = data.get("usage", {})
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
            "model_version": data.get("model", model),
        }

    if backend == "ollama":
        host = (host or os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434")).rstrip("/")
        model = model or "qwen2.5:3b"
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(text)},
            {"role": "assistant", "content": str(raw_output or "")},
            {"role": "user", "content": repair_prompt},
        ]
        body = {
            "model": model, "messages": messages, "stream": False,
            "format": INVOICE_SCHEMA,
            "options": {"temperature": 0, "num_ctx": 4096, "seed": 0},
        }
        t0 = time.perf_counter()
        r = httpx.post(f"{host}/api/chat", json=body, timeout=timeout_s or 45)
        r.raise_for_status()
        data = r.json()
        raw = data["message"]["content"]
        fields, valid, schema_err = parse_and_validate_json(raw)
        return {
            "fields": fields, "valid_json": valid, "schema_error": schema_err, "raw_output": raw,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": data.get("prompt_eval_count"), "tokens_out": data.get("eval_count"),
            "model_version": model,
        }

    raise ValueError(f"Chưa hỗ trợ repair cho backend: {backend}")
