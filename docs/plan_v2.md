# Kế hoạch Cải tiến Dự án v2 (ProjectNLP)

> **Mục tiêu:** Nâng cấp dự án từ một hệ thống thực nghiệm batch offline thành một **hệ thống trích rút thông tin tài liệu → JSON/CSDL hoàn chỉnh**, đảm bảo kiểm tra dữ liệu đa tầng có đánh giá định lượng, cơ chế chịu lỗi/dự phòng minh bạch, CSDL chuẩn hoá sẵn sàng truy vấn, thực nghiệm đối xứng có kiểm định thống kê và giao diện web (UI) tinh gọn cho tài liệu mới.

---

## 1. Nguyên tắc thiết kế & Ràng buộc cốt lõi

1. **Bảo toàn tuyệt đối dữ liệu benchmark hai chiều:**
   - Mọi nâng cấp CSDL đều sao lưu `invoices.db.bak` trước khi chạy và quản lý phiên bản bằng `PRAGMA user_version`.
   - Cô lập **User → Benchmark:** tài liệu mới lưu với `dataset = 'custom'`, `split = 'user'`.
   - Cô lập **Benchmark ← UI Demo:** khi demo các mẫu `split = 'test'` trên UI, hệ thống chạy chế độ **dry-run** (không ghi đè bảng `extractions`), còn chạy CLI benchmark mặc định bật `--no-fallback --no-repair`.
2. **An toàn trước Windows 11 Smart App Control:**
   - Không cài thêm thư viện có extension nhị phân/DLL chưa ký số (như `pydantic_core`, `pyarrow`).
   - Tự viết bộ kiểm tra JSON Schema thuần Python (~30 dòng) thay vì phụ thuộc cứng vào `jsonschema >= 4.18` (vốn kéo theo `rpds-py` viết bằng Rust có rủi ro bị chặn DLL).
3. **Thống nhất định danh & Tương thích ngược:**
   - Giữ nguyên tên method cũ trong DB (`regex`, `deepseek-zs`, `deepseek-fs`, `qwen2.5-3b`, `qwen2.5-7b`) để không làm gãy 2.735 bản ghi thực nghiệm sẵn có; chỉ thêm tên mới cho biến thể mới (`qwen2.5-3b-fs`, `qwen2.5-7b-fs`).
   - Thống nhất tên bảng lỗi là `extraction_errors` và lưu rõ cặp `requested_method` / `actual_method` cùng cờ `repaired`, `attempts`.

---

## 2. Kiến trúc luồng xử lý đề xuất (v2)

```mermaid
flowchart TD
    UI[Web UI tinh gọn - 127.0.0.1<br/>Tab 1: Nhập Text P0 / Ảnh Base64 P1] --> JOB[Job Manager In-Memory<br/>ThreadPool + Polling API]
    JOB --> G1[Tầng 1: Input Validator & Language Detector<br/>Kiểm tra rỗng, ngưỡng token theo method, detect en/vi]
    G1 -->|Hợp lệ| EXT[Extraction Orchestrator<br/>DeepSeek API / Ollama Public / Regex]
    EXT -->|Lỗi mạng / Quota / Timeout| FB[Fallback Chain có kiểm soát<br/>Ghi vết requested_method & actual_method]
    EXT --> G2[Tầng 2: Pure-Python Schema Validator & Repair<br/>Strip fence + Check 4 trường + tối đa 1 Repair Retry]
    FB --> G2
    G2 --> G3[Tầng 3: Semantic Validator & Normalizer<br/>validate_date chặt, parse_amount + currency, fuzzy cross-check]
    G3 --> REV[Hiển thị UI + Human-in-the-loop<br/>Mẫu test: dry-run / Tài liệu mới: sửa tay -> final_*]
    REV --> DB[(SQLite invoices.db - WAL + user_version<br/>documents, gold, extractions, extraction_errors)]
    DB --> SEARCH[Tab 2: Tra cứu SQL & Xuất JSON/CSV<br/>Lọc theo date_iso, total_num, currency, status]
```

---

## 3. Phương án chi tiết theo từng hạng mục

### Hạng mục 1 (P0): Lõi kiểm tra dữ liệu đa tầng (`src/validator.py`)

Xây dựng module `src/validator.py` thuần Python, tách biệt hoàn toàn với logic chấm điểm benchmark cũ:

| Tầng kiểm tra | Vị trí & Hàm chính | Nội dung kiểm tra cụ thể | Hành động khi vi phạm |
|---|---|---|---|
| **Tầng 1: Input Validation & Ngôn ngữ** | Trước khi gọi Extractor (`validate_input`, `detect_language`) | - Kiểm tra `raw_text` khác `None`, sau `strip()` có $\ge 10$ ký tự và có ký tự chữ/số.<br>- **Ngưỡng độ dài theo ngân sách token của từng method** (không dùng cứng 15.000 ký tự để tránh tràn `num_ctx = 4096` của Ollama làm mất `SYSTEM_PROMPT`):<br>  - Ollama zero-shot: tối đa ~9.000 ký tự.<br>  - Ollama few-shot: tối đa ~6.000 ký tự (vì few-shot chiếm sẵn ~1.000 token).<br>  - DeepSeek API: tối đa ~15.000 ký tự.<br>- Chuẩn hoá Unicode `NFC` và loại ký tự điều khiển (`\x00`..`\x08`) **chỉ áp dụng cho luồng tài liệu mới/UI** (hoặc kiểm chứng không làm đổi kết quả benchmark).<br>- `detect_language(raw_text)`: nhận diện `vi` / `en` bằng mật độ ký tự có dấu tiếng Việt kết hợp từ khoá hoá đơn (`HÓA ĐƠN`, `TỔNG CỘNG`, `ĐỊA CHỈ`, `THANH TOÁN`). | Trả lỗi đầu vào rõ ràng ngay, không gọi API tốn tiền; ghi log nếu chạy batch. |
| **Tầng 2: Syntax & Pure-Python Schema** | Ngay sau `raw_output` (`parse_and_validate_json`) | - Tách JSON từ markdown code fence (`` ```json ... ``` ``) hoặc khối `{...}` ngoài cùng.<br>- Kiểm tra chặt bằng **hàm thuần Python** (không phụ thuộc `rpds-py`, không làm thay đổi `INVOICE_SCHEMA` gốc truyền cho Ollama):<br>  - Phải là `dict`.<br>  - Tập key phải khớp đúng 4 trường (`seller`, `address`, `date`, `total`) — tương đương `additionalProperties: false`.<br>  - Giá trị mỗi trường phải là `str` hoặc `None` (từ chối `dict`, `list`, `bool`, `int`/`float` chưa ép chuẩn hoặc cảnh báo kiểu). | Đánh dấu `valid_json = 0` và kích hoạt **Repair Retry** (tối đa 1 lần) nếu cờ `--no-repair` không bật. |
| **Tầng 3: Semantic & Fuzzy Cross-check** | Trước khi lưu DB (`validate_semantics`) | - **Ngày lịch (`validate_date`):** Viết hàm **tách riêng** khỏi `norm_date()` của `evaluate.py`, dùng `datetime.date(y, mo, d)` để bắt ngày bất hợp lệ như `30/02/2020`, `13/88/2020` → cảnh báo `INVALID_DATE`.<br>- **Tiền & Tiền tệ (`parse_amount_with_currency`):** Suy ra `currency` (`MYR`, `VND`, `UNKNOWN`) từ `lang` và ký hiệu tiền tệ (`RM`, `VND`, `đ`, `₫`); kiểm tra `total_num >= 0`, bắt lỗi OCR lẫn chữ cái (`"B.119.014"`).<br>- **Logic trường:** Cảnh báo `ALL_FIELDS_NULL` nếu cả 4 trường rỗng, hoặc `SELLER_EQUALS_ADDRESS`.<br>- **Chống Hallucination (Fuzzy Cross-check):** Không so khớp cứng vì `address` SROIE chỉ xuất hiện nguyên văn 86% và MC-OCR hay sai dấu tiếng Việt. Chuẩn hoá bỏ dấu + so khớp `rapidfuzz.fuzz.partial_ratio` với `raw_text` cho `seller`/`address` (ngưỡng khởi tạo $\ge 75$, hiệu chỉnh trên dữ liệu thật) và so khớp chuỗi chữ số cho `date`/`total`. | Gán `validation_status` (`valid` / `warning` / `invalid`) và lưu danh sách mã cảnh báo vào `validation_notes` (JSON array). |
| **Đánh giá chính Validator** | Script `src/eval_validator.py` | Chạy `validator.py` lên toàn bộ $5 \times 547 = 2.735$ bản ghi `extractions` sẵn có, đối chiếu với nhãn lỗi từ `analyze.py` để đo tỉ lệ bắt đúng lỗi thật (Precision/Recall của cảnh báo) và tỉ lệ cảnh báo giả (False Alarm Rate). | Dùng kết quả này để hiệu chỉnh ngưỡng fuzzy match và đưa thành 1 mục định lượng trong báo cáo. |

---

### Hạng mục 2 (P0): Cơ chế chịu lỗi & Phục hồi (`Fault Tolerance & Fallback`)

1. **Khắc phục điểm dễ crash trong `src/extractors/llm.py`:**
   - `_env()`: kiểm tra `(ROOT / ".env").exists()`, bỏ qua comment `#`, kiểm tra placeholder (`"sk-..."`, chuỗi rỗng), ném `ConfigurationError` có hướng dẫn cụ thể.
   - `ollama_extract()`:
     - Thêm `check_ollama_health(host, model)` gọi `GET /api/tags` với timeout 2s để phát hiện sớm Ollama chưa bật hoặc thiếu model.
     - Bọc `try/except` và thêm retry (tối đa 2 lần) cho lỗi tạm thời (`httpx.ReadTimeout`, `RemoteProtocolError`), tách riêng lỗi không retry (`ConnectError`, `404 Model Not Found`).
     - Hỗ trợ tham số `timeout_s` linh hoạt (batch CLI: 600s; luồng realtime UI: 45s cho Ollama, 15s cho DeepSeek API).
2. **Self-Correction Retry (Tự sửa JSON lỗi):**
   - Khi `parse_and_validate_json()` báo lỗi schema/JSON và không bật `--no-repair`, gửi tối đa **1 request sửa lỗi** kèm thông báo lỗi cụ thể; ghi nhận `repaired = 1` và tổng số lần gọi `attempts`.
3. **Fallback Chain có kiểm soát (chỉ bật cho luồng realtime/UI):**
   - Nhánh API: `deepseek-fs` / `deepseek-zs` $\rightarrow$ (lỗi mạng, 402, 429, timeout) $\rightarrow$ `qwen2.5-3b` (Ollama local) $\rightarrow$ `regex`.
   - Nhánh Local: `qwen2.5-3b` $\rightarrow$ (Ollama tắt/timeout) $\rightarrow$ `regex`.
   - Luôn ghi đủ `requested_method`, `actual_method`, `fallback_from` (nếu có fallback).
   - **Quy tắc bảo vệ benchmark:** `run_experiment.py` mặc định chạy với `--no-fallback --no-repair` để không làm sai lệch số liệu học thuật.
4. **Ghi vết lỗi vào CSDL (`extraction_errors`):**
   - Tạo bảng `extraction_errors(id, doc_id, method, error_type, error_message, attempt_count, created_at)` và bổ sung cờ `--retry-failed` trong `run_experiment.py`.
5. **Few-shot an toàn cho tài liệu mới (`load_fewshot`):**
   - Nếu `dataset == 'custom'`, tự động lấy 2 ví dụ chuẩn theo kết quả `detect_language()` (`en` $\rightarrow$ `sroie` train; `vi` $\rightarrow$ `mcocr` train), có fallback đọc từ bảng `documents` + `gold` trong `invoices.db` nếu thiếu file `.jsonl`.

---

### Hạng mục 3 (P0): Chuẩn hoá & Nâng cấp CSDL (`invoices.db` Migration)

Viết hàm `migrate_db(con)` chạy tự động trong `db.connect()`, quản lý bằng `PRAGMA user_version` (idempotent, bảo toàn 100% dữ liệu cũ):

1. **Toàn vẹn & Đồng thời (Concurrency):**
   - Chạy `PRAGMA foreign_key_check` trước khi bật `PRAGMA foreign_keys = ON`.
   - Bật `PRAGMA journal_mode = WAL` và `PRAGMA busy_timeout = 5000`.
   - Thay `INSERT OR REPLACE` bằng `INSERT ... ON CONFLICT(doc_id, method) DO UPDATE` để giữ nguyên `id` và metadata.
   - Kiểm tra `doc_id` tồn tại trước khi chèn trong `import_colab_results.py`.
2. **Nâng cấp bảng `documents`:**
   - Thêm `source_type TEXT DEFAULT 'dataset'` (`dataset` | `upload_text` | `upload_image`).
   - Thêm `ocr_engine TEXT DEFAULT 'dataset'` (`dataset` | `vietocr` | `manual` | `vision_api`).
   - Thêm `created_at TEXT DEFAULT CURRENT_TIMESTAMP`.
3. **Nâng cấp bảng `extractions`:**
   - Chuẩn hoá truy vấn: `date_iso TEXT`, `total_num REAL`, `currency TEXT DEFAULT 'UNKNOWN'`.
   - Trạng thái kiểm tra: `validation_status TEXT DEFAULT 'unchecked'` (`unchecked` | `valid` | `warning` | `invalid`), `validation_notes TEXT`.
   - Truy vết chịu lỗi: `requested_method TEXT`, `actual_method TEXT`, `fallback_from TEXT`, `repaired INTEGER DEFAULT 0`, `attempts INTEGER DEFAULT 1`.
   - **Human-in-the-loop (bảo toàn bản gốc của model):** Thêm `final_seller TEXT`, `final_address TEXT`, `final_date TEXT`, `final_total TEXT`, `reviewed INTEGER DEFAULT 0`. Khi người dùng sửa tay trên UI, chỉ cập nhật các cột `final_*` và `reviewed = 1`, giữ nguyên 4 cột đầu ra gốc của model.
4. **Index & Backfill (`src/backfill_normalized.py`):**
   - Tạo index: `idx_docs_dataset_split`, `idx_ext_method`, `idx_ext_date_iso`, `idx_ext_total_num`, `idx_ext_currency`, `idx_ext_status`.
   - Chạy script backfill một lần để điền `date_iso`, `total_num`, `currency`, `validation_status`, `validation_notes` cho toàn bộ 2.735 bản ghi cũ (không thay đổi 4 cột giá trị gốc).

---

### Hạng mục 4 (P0/P1 – Chạy song song sớm): Thực nghiệm đối xứng & Nâng chuẩn thống kê

Đưa lên chạy song song ngay từ đầu (không đợi đến cuối dự án do phụ thuộc hạn mức GPU Colab T4):

1. **Thực nghiệm đối xứng trên cùng phần cứng Colab GPU T4:**
   - Cập nhật `colab/02_qwen7b_extract.ipynb` hỗ trợ tham số `--model` và `--fewshot`.
   - Chạy trên GPU T4:
     - `qwen2.5-3b-fs` và `qwen2.5-7b-fs` (few-shot) để so sánh công bằng với `deepseek-fs`.
     - Chạy đo lại độ trễ của `qwen2.5-3b` (zero-shot) trên cùng GPU T4 (hoặc lưu riêng benchmark latency) để so sánh tốc độ công bằng với `qwen2.5-7b`.
2. **Nâng cấp `src/evaluate.py` và `src/analyze.py`:**
   - **Bootstrap CI 95% & Kiểm định cặp (Paired Bootstrap / McNemar):** Tính khoảng tin cậy và kiểm định ý nghĩa thống kê cho các cặp sát điểm (đặc biệt M1 `88,9%` vs M4 `88,4%` trên SROIE).
   - **Định nghĩa tường minh giao thức chấm:** Ghi rõ trong code & báo cáo cách xử lý `gold_missing` trong P/R/F1 và định nghĩa chính xác 7 nhãn lỗi (`correct`, `near_match`, `partial`, `wrong`, `missed`, `gold_missing`, `both_empty`).
   - **Mở rộng phân tích lỗi:** Chạy bảng phân loại lỗi cho cả M0, M3, M4 (không chỉ M2) và trích xuất thêm ví dụ định tính.
   - **Phân tích tập con "sạch" MC-OCR:** Báo cáo thêm F1 trên tập con loại trừ các nhãn nhiễu rõ ràng (ngày bất hợp lệ, thiếu nhãn) và phân tích ảnh hưởng của 2 nhóm cửa hàng chiếm ~50% (`VinCommerce`, `MINIMART ANAN`).
   - **Đối chiếu thử nghiệm phụ:** Làm rõ sai khác 350 vs 347 bản ghi `gptoss120b-zs`; so sánh `gemini-zs` với M1/M2 trên cùng tập 41 `doc_id`.
   - **Quy đổi chi phí thực tế:** Tính bảng chi phí USD/VNĐ trên 1.000 hoá đơn từ lượng token của `deepseek-zs` và `deepseek-fs`.

---

### Hạng mục 5 (P1): Web UI tinh gọn cho tài liệu mới (`src/app.py`, `src/service.py`)

Xây dựng Web Server thuần Python (`http.server.ThreadingHTTPServer`) phục vụ giao diện HTML/CSS/JS nhẹ, **cắt bỏ Tab 3 (Dashboard)** vì báo cáo và slide đã có sẵn biểu đồ từ `analyze.py`:

1. **Kiến trúc Server & Bảo mật tối thiểu:**
   - Chỉ bind `127.0.0.1` (localhost), kiểm tra header `Origin`, giới hạn kích thước body/upload $\le 5\text{ MB}$, chống Path Traversal khi phục vụ file tĩnh.
   - Escape toàn bộ HTML (dùng `textContent`, không dùng `innerHTML`) khi hiển thị `raw_text` OCR để tránh XSS.
   - API key giữ hoàn toàn ở phía server; mỗi thread mở connection SQLite riêng; đặt trần chi phí/độ dài token cho mỗi request.
   - **Job In-Memory + Polling:** Vì Ollama CPU mất ~23 giây/hoá đơn (và có thể lâu hơn nếu fallback/so sánh), mọi tác vụ trích rút chạy qua `ThreadPoolExecutor` (semaphore = 1 cho Ollama CPU để tránh nghẽn chéo), trả về `job_id` ngay lập tức và frontend poll `GET /api/jobs/<id>` để hiển thị tiến trình và tránh timeout HTTP.
2. **Tab 1 – Trích rút tài liệu mới (Single Document Pipeline):**
   - **Đầu vào:** Nhập/dán text OCR hoặc tải file `.txt` (**P0**). Tải ảnh `.jpg`/`.png` gửi dạng base64 trong payload JSON để xem trước song song với khung nhập/sửa text OCR (**P1**, không phụ thuộc Vision LLM nặng trên CPU; chỉ bật tuỳ chọn Vision API nếu người dùng tự cấu hình key).
   - **Demo mẫu benchmark an toàn:** Cho phép chọn nhanh mẫu từ tập `test` để demo, nhưng **bắt buộc chạy chế độ dry-run** (hiển thị kết quả + cảnh báo, khoá nút ghi đè vào `extractions` của mẫu `test`).
   - **Tuỳ chọn chạy:** Chọn đơn lẻ (`deepseek-zs`, `deepseek-fs`, `qwen2.5-3b`, `regex`) hoặc chế độ **So sánh API vs Model Public** (chạy song song 2 nhánh); công tắc bật/tắt Fallback và tự động chọn few-shot theo ngôn ngữ.
   - **Human-in-the-loop:** Hiển thị JSON gốc, giá trị chuẩn hoá (`date_iso`, `total_num`, `currency`), trạng thái validation và cảnh báo; cho phép chỉnh sửa 4 trường trước khi lưu vào `final_*` (`reviewed = 1`) với `dataset = 'custom'`, `split = 'user'`.
3. **Tab 2 – Tra cứu & Quản lý CSDL (`invoices.db`):**
   - Tìm kiếm theo `seller`, lọc theo `dataset`, `method`, `validation_status`, `currency`, khoảng ngày (`date_iso`), khoảng tiền (`total_num`).
   - Thống kê nhanh `COUNT`, `AVG(latency_ms)` và **`SUM(total_num)` nhóm riêng theo từng `currency`** (không cộng gộp MYR với VND).
   - Xuất kết quả lọc ra `.json` hoặc `.csv`.

---

### Hạng mục 6 (P1): Kiểm thử tự động, Đóng gói & Đồng bộ Báo cáo

1. **Bộ kiểm thử tự động (`tests/` bằng `unittest` chuẩn Python, viết song song từng Phase):**
   - `tests/test_normalize.py`: kiểm tra `norm_date`, `parse_amount`, giữ nguyên hành vi chấm điểm cũ.
   - `tests/test_validator.py`: kiểm tra ngưỡng token theo method, `detect_language`, validator thuần Python (bắt thiếu/thừa key, sai kiểu), `validate_date` (`30/02/2020`, `13/88/2020`), `currency`, fuzzy cross-check.
   - `tests/test_db.py`: kiểm tra `migrate_db` idempotent với `PRAGMA user_version`, `foreign_key_check`, `UPSERT`, lưu `final_*`, cô lập `split = 'user'` và dry-run.
   - `tests/test_fault_tolerance.py`: mock lỗi 402/429/timeout/Ollama tắt/thiếu `.env`/JSON hỏng để kiểm tra retry, repair retry, fallback chain và ghi bảng `extraction_errors`.
2. **Đóng gói & Tái lập môi trường:**
   - Cập nhật `requirements.txt` đầy đủ và ghim phiên bản các gói thực dùng (`httpx`, `pandas`, `rapidfuzz`, `matplotlib`, `kaggle`, `six`, `python-pptx`, `pillow`, `python-dotenv`).
   - Kiểm tra `.gitignore` đảm bảo `.env` và `invoices.db.bak` không bị đưa lên git/nộp kèm.
3. **Đồng bộ Báo cáo chính thức (`BaoCao_TrichRutThongTin_HoaDon.md` & `report/build/`):**
   - Điền toàn bộ placeholder (tác giả, GVHD, chi phí thực tế DeepSeek), sửa Python 3.14 $\rightarrow$ 3.12.3, sửa `NLP_FN/` $\rightarrow$ `ProjectNLP/`, bổ sung 3 script còn thiếu (`download_data.py`, `export_for_colab.py`, `import_colab_results.py`) vào Phụ lục B.
   - Đồng nhất định dạng số thập phân trên toàn báo cáo; ghi rõ cấu hình CPU/RAM máy cục bộ, mức lượng tử hoá Qwen, ngày chạy API và tên model chính xác.
   - Bổ sung mục *Giới hạn nghiên cứu* (OCR dùng bounding box có sẵn nên kết quả là cận trên, không phải end-to-end từ ảnh thô; lưu ý quyền riêng tư dữ liệu khi gửi hoá đơn ra API ngoài).
   - Bổ sung kết quả đánh giá định lượng bộ Validator trên 2.735 bản ghi, bảng Bootstrap CI 95%, kết quả `qwen2.5-7b-fs` và mô tả kiến trúc Web UI / Fault Tolerance.

---

### Hạng mục 7 (P2 – Mở rộng nâng cao nếu còn thời gian)

1. **Trích rút danh sách mặt hàng (`items`) $\rightarrow$ CSDL quan hệ 1-nhiều:** Thêm bảng `invoice_items(id, extraction_id, name, qty, unit_price, line_total)` và kiểm tra chéo số học $|\sum \text{line\_total} - \text{total\_num}| \le \epsilon$.
2. **Dynamic Few-shot Retrieval:** Chọn 2 ví dụ tương đồng nhất từ tập train bằng TF-IDF ký tự n-gram thay vì chọn cố định `seed = 0`.

---

## 4. Lộ trình triển khai & Tiêu chí hoàn thành định lượng

| Giai đoạn | Hạng mục & Đầu ra chính | Ước lượng công sức | Tiêu chí hoàn thành định lượng (Definition of Done) |
|---|---|---|---|
| **Phase 1 (P0): Lõi Validation, DB, Fault Tolerance & Test lõi** | `src/validator.py`, `src/db.py`, `src/extractors/llm.py`, `src/service.py`, `src/backfill_normalized.py`, `src/eval_validator.py`, `tests/test_*.py` | ~3–4 ngày | - `python -m unittest discover -s tests -v` pass **100%**.<br>- `evaluate.py` trên 547 mẫu `test` khớp **100%** Macro-F1 cũ.<br>- `eval_validator.py` xuất được bảng Precision/Recall & False Alarm Rate trên **2.735/2.735** bản ghi.<br>- `PRAGMA foreign_key_check` trả 0 dòng lỗi; `PRAGMA user_version >= 1`. |
| **Phase 2 (P0/P1 song song): Thực nghiệm đối xứng & Thống kê** | Cập nhật `colab/02_qwen7b_extract.ipynb`, `src/run_experiment.py`, `src/evaluate.py`, `src/analyze.py` | ~2 ngày (chạy song song GPU Colab) | - Có đủ **547/547** kết quả cho `qwen2.5-7b-fs` (và `qwen2.5-3b-fs` nếu đủ quota T4).<br>- `report/results.json` có đủ Bootstrap CI 95%, p-value kiểm định cặp, bảng lỗi cho M0–M4 và bảng đối chiếu 41 mẫu Gemini. |
| **Phase 3 (P1): Web UI tinh gọn** | `src/app.py`, `src/web/` (`index.html`, `app.js`, `styles.css`) | ~2–3 ngày | - Khởi động `python src/app.py` không lỗi DLL trên Windows 11.<br>- Pass toàn bộ 4 kịch bản kiểm chứng E2E (A, B, C, D).<br>- Thời gian phản hồi tạo job $< 200\text{ ms}$; không treo trình duyệt khi chạy Ollama CPU ~23s. |
| **Phase 4 (P1): Đồng bộ Báo cáo & Đóng gói** | `requirements.txt`, `.gitignore`, `docs/`, `report/build/`, `README.md` | ~1–2 ngày | - 0 placeholder còn sót trong báo cáo.<br>- Cài mới vào `.venv` sạch từ `requirements.txt` chạy pass toàn bộ test.<br>- Không có file `.env` trong `git status`. |

---

## 5. Kế hoạch kiểm chứng (Verification Plan)

1. **Kiểm chứng bảo toàn benchmark & DB:**
   - Sao lưu `invoices.db` $\rightarrow$ `invoices.db.bak` trước khi migrate.
   - Sau Phase 1 và Phase 3, chạy `.venv\Scripts\python.exe src/evaluate.py` và xác nhận toàn bộ Macro-F1 của M0–M4 trên 347 mẫu SROIE và 200 mẫu MC-OCR **giữ nguyên 100%**.
2. **Kiểm chứng tự động (Unit & Fault-Tolerance Tests):**
   - Chạy `.venv\Scripts\python.exe -m unittest discover -s tests -v` — yêu cầu 100% pass.
3. **Kiểm chứng định lượng Validator:**
   - Chạy `.venv\Scripts\python.exe src/eval_validator.py` để xác nhận tỉ lệ cảnh báo giả ở mức chấp nhận được trước khi chốt ngưỡng fuzzy match cho UI.
4. **Kiểm chứng End-to-End qua Web UI (4 kịch bản):**
   - **Kịch bản A (Tài liệu mới & Human-in-the-loop):** Dán hoá đơn tiếng Việt mới $\rightarrow$ chạy chế độ so sánh `deepseek-fs` vs `qwen2.5-3b` qua polling $\rightarrow$ xem cảnh báo validation $\rightarrow$ sửa tay 1 trường $\rightarrow$ lưu vào DB $\rightarrow$ xác nhận bản gốc của model giữ nguyên, bản sửa lưu ở `final_*` với `reviewed = 1`, và tra cứu được ở Tab 2 theo `date_iso`, `total_num`, `currency`.
   - **Kịch bản B (Chịu lỗi & Fallback):** Tắt Ollama hoặc cấu hình API key sai khi bật fallback $\rightarrow$ xác nhận hệ thống không crash, tự chuyển xuống phương pháp dự phòng và ghi rõ `requested_method`, `actual_method`, `fallback_from`.
   - **Kịch bản C (Cô lập chiều User $\rightarrow$ Benchmark):** Xác nhận tài liệu mới có `split = 'user'` không làm thay đổi số lượng 347/200 mẫu khi chạy `evaluate.py`.
   - **Kịch bản D (Cô lập chiều Benchmark $\leftarrow$ UI Demo):** Mở một mẫu `split = 'test'` trên Tab 1 để demo $\rightarrow$ xác nhận UI chạy dry-run, không cho ghi đè bảng `extractions`, và hash/số liệu benchmark trong `invoices.db` giữ nguyên không đổi.