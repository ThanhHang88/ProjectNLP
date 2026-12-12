"""Orchestrator trích rút tài liệu: kết nối Tầng 1-3 Validator, Repair Retry và Fallback Chain."""
import time

from db import log_extraction_error
from extractors import llm, regex_baseline
from validator import detect_language, validate_input, validate_semantics

LLM_METHODS = {
    # method         : (backend,   model,                   few-shot?)
    "gemini-zs":       ("gemini",  "gemini-3.5-flash",      False),
    "gemini-fs":       ("gemini",  "gemini-3.5-flash",      True),
    "gemini-lite-zs":  ("gemini",  "gemini-3.5-flash-lite", False),
    "gptoss120b-zs":   ("groq",    "openai/gpt-oss-120b",   False),
    "gptoss120b-fs":   ("groq",    "openai/gpt-oss-120b",   True),
    "deepseek-zs":     ("deepseek","deepseek-chat",         False),
    "deepseek-fs":     ("deepseek","deepseek-chat",         True),
    "qwen2.5-3b":      ("ollama",  "qwen2.5:3b",            False),
    "qwen2.5-3b-fs":   ("ollama",  "qwen2.5:3b",            True),
    "qwen2.5-7b":      ("ollama",  "qwen2.5:7b",            False),
    "qwen2.5-7b-fs":   ("ollama",  "qwen2.5:7b",            True),
}

FALLBACK_CHAINS = {
    "deepseek-fs": ["qwen2.5-3b", "regex"],
    "deepseek-zs": ["qwen2.5-3b", "regex"],
    "gemini-zs": ["qwen2.5-3b", "regex"],
    "gemini-fs": ["qwen2.5-3b", "regex"],
    "qwen2.5-3b": ["regex"],
    "qwen2.5-3b-fs": ["regex"],
    "qwen2.5-7b": ["regex"],
    "qwen2.5-7b-fs": ["regex"],
}


class InputValidationError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _run_single_method(method, text, lang, dataset, realtime=False):
    if method == "regex":
        t0 = time.perf_counter()
        out = regex_baseline.extract(text, lang)
        return {
            "fields": out,
            "valid_json": True,
            "schema_error": None,
            "raw_output": None,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens_in": None,
            "tokens_out": None,
            "model_version": "regex-v1",
            "backend": "regex",
            "model": "regex",
            "shots": None,
        }

    if method not in LLM_METHODS:
        raise ValueError(f"Chưa cài method: {method}")

    backend, model, use_fs = LLM_METHODS[method]
    shots = llm.load_fewshot(dataset, lang=lang) if use_fs else None

    if backend == "deepseek":
        res = llm.deepseek_extract(
            text,
            model=model,
            fewshot=shots,
            max_retries=2 if realtime else 6,
            timeout_s=15 if realtime else 180,
        )
    elif backend == "ollama":
        res = llm.ollama_extract(
            text,
            model=model,
            fewshot=shots,
            timeout_s=45 if realtime else 600,
            max_retries=1 if realtime else 2,
        )
    elif backend == "gemini":
        res = llm.gemini_extract(text, model=model, fewshot=shots)
    elif backend == "groq":
        res = llm.groq_extract(text, model=model, fewshot=shots)
    else:
        raise ValueError(f"Backend không hợp lệ: {backend}")

    res["backend"] = backend
    res["model"] = model
    res["shots"] = shots
    return res


def extract_with_pipeline(
    raw_text,
    method,
    dataset="custom",
    lang=None,
    allow_fallback=True,
    allow_repair=True,
    normalize_unicode=True,
    realtime=True,
    doc_id=None,
    con=None,
):
    """Chạy pipeline đầy đủ: Tầng 1 -> Extractor -> Repair -> Fallback -> Tầng 3."""
    detected_lang = lang or detect_language(raw_text)

    ok, cleaned_text, err_code, err_msg = validate_input(
        raw_text, method=method, normalize_unicode=normalize_unicode
    )
    if not ok:
        raise InputValidationError(err_code, err_msg)

    candidates = [method] + (FALLBACK_CHAINS.get(method, []) if allow_fallback else [])
    last_error = None
    attempts = 0
    repaired = 0
    fallback_from = None
    actual_method = method
    result = None

    for idx, cand in enumerate(candidates):
        if idx > 0:
            # Kiểm tra lại giới hạn đầu vào cho phương pháp dự phòng
            ok_fb, cleaned_fb, _, _ = validate_input(
                cleaned_text, method=cand, normalize_unicode=False
            )
            if not ok_fb:
                continue
            cleaned_text = cleaned_fb
            fallback_from = method

        attempts += 1
        try:
            res = _run_single_method(cand, cleaned_text, detected_lang, dataset, realtime=realtime)
            actual_method = cand

            # Tầng 2 + Self-Correction Retry (tối đa 1 lần)
            if (
                not res.get("valid_json", True)
                and allow_repair
                and res.get("backend") in ("deepseek", "ollama")
            ):
                attempts += 1
                try:
                    rep = llm.repair_json_extract(
                        res["backend"],
                        cleaned_text,
                        res.get("raw_output"),
                        res.get("schema_error") or "JSON không hợp lệ",
                        model=res.get("model"),
                        timeout_s=15 if res["backend"] == "deepseek" else 45,
                    )
                    repaired = 1
                    res["fields"] = rep["fields"]
                    res["valid_json"] = rep["valid_json"]
                    res["raw_output"] = rep["raw_output"]
                    res["latency_ms"] = (res.get("latency_ms") or 0) + (rep.get("latency_ms") or 0)
                    if rep.get("tokens_in") is not None:
                        res["tokens_in"] = (res.get("tokens_in") or 0) + rep["tokens_in"]
                    if rep.get("tokens_out") is not None:
                        res["tokens_out"] = (res.get("tokens_out") or 0) + rep["tokens_out"]
                except Exception as rep_err:
                    if con is not None and doc_id is not None:
                        log_extraction_error(
                            con, doc_id, f"{cand}:repair", type(rep_err).__name__, str(rep_err), attempts
                        )

            result = res
            break
        except Exception as e:
            last_error = e
            if con is not None and doc_id is not None:
                log_extraction_error(con, doc_id, cand, type(e).__name__, str(e), attempts)
            if not allow_fallback:
                raise

    if result is None:
        raise RuntimeError(f"Mọi phương pháp đều thất bại cho {method}: {last_error}")

    sem = validate_semantics(
        result["fields"],
        raw_text=cleaned_text,
        lang=detected_lang,
        valid_json=result.get("valid_json", True),
    )

    return {
        "fields": result["fields"],
        "raw_output": result.get("raw_output"),
        "valid_json": result.get("valid_json", True),
        "latency_ms": result.get("latency_ms"),
        "tokens_in": result.get("tokens_in"),
        "tokens_out": result.get("tokens_out"),
        "model_version": result.get("model_version"),
        "lang": detected_lang,
        "requested_method": method,
        "actual_method": actual_method,
        "fallback_from": fallback_from,
        "repaired": repaired,
        "attempts": attempts,
        **sem,
    }
