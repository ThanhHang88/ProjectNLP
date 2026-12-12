# Báo cáo Hiện trạng Dự án: Trích rút thông tin từ tài liệu → JSON/CSDL

## 1. Thông tin chung & Mục tiêu đề tài

- **Tên đề tài (`topic.txt`):** `Trích rút thông tin từ tài liệu → JSON/CSDL ((API / model public))`
- **Bài toán NLP:** Key Information Extraction (KIE) / Slot Filling trên văn bản OCR của hoá đơn bán lẻ song ngữ (tiếng Anh và tiếng Việt), trích xuất 4 trường chuẩn hoá (`seller`, `address`, `date`, `total`) ra JSON hợp lệ và lưu vào cơ sở dữ liệu quan hệ SQLite (`invoices.db`).
- **Mục tiêu cốt lõi:**
  1. Xây dựng quy trình hoàn chỉnh: Dữ liệu ảnh/OCR → Trích rút → Kiểm tra/Chuẩn hoá → Lưu SQLite → Đánh giá định lượng.
  2. So sánh 3 nhóm tiếp cận: **Baseline luật/regex (M0)**, **LLM qua API trả phí (M1, M2 – DeepSeek)**, và **LLM công khai/open-weight chạy cục bộ hoặc Colab (M3, M4 – Qwen2.5 3B/7B)**.
  3. Đánh giá công bằng trên cùng một prompt, cùng một JSON Schema, trên 2 bộ dữ liệu khác ngôn ngữ (**SROIE** tiếng Anh và **MC-OCR 2021** tiếng Việt).
- **Phạm vi hiện tại:**
  - Chỉ xử lý văn bản OCR dạng dòng (không truyền trực tiếp ảnh hoặc toạ độ bounding box vào mô hình trích rút).
  - Không fine-tune lại trọng số LLM (chỉ dùng rule-based và in-context learning: zero-shot / few-shot).
  - Chạy thực nghiệm theo chế độ **batch offline** qua CLI; chưa có giao diện người dùng (UI) cho tài liệu mới.

---

## 2. Kiến trúc hệ thống & Cấu trúc mã nguồn

### 2.1. Luồng xử lý hiện tại

```mermaid
flowchart LR
    A[Dataset Kaggle<br/>SROIE / MC-OCR] --> B[download_data.py<br/>Tải dữ liệu thô]
    B --> C1[SROIE box/*.txt<br/>có sẵn text OCR]
    B --> C2[colab/01_mcocr_ocr.ipynb<br/>VietOCR trên Colab GPU T4]
    C1 --> D[load_data.py<br/>Sắp dòng + gán gold]
    C2 --> D
    D --> E[(data/processed/*.jsonl<br/>+ SQLite: documents, gold)]
    E --> F[run_experiment.py<br/>M0..M3 + API thử nghiệm]
    E --> G[export_for_colab.py<br/>colab/02_qwen7b_extract.ipynb]
    G --> H[import_colab_results.py]
    F --> I[(SQLite: extractions<br/>invoices.db)]
    H --> I
    I --> J[evaluate.py & analyze.py<br/>normalize.py + rapidfuzz]
    J --> K[report/results.json<br/>report/figures/*.png]
```

### 2.2. Bản đồ thư mục và chức năng từng module

| Đường dẫn | Vai trò & Chức năng chính | Ghi chú kỹ thuật |
|---|---|---|
| `topic.txt` | Tên chủ đề đồ án | `Trích rút thông tin từ tài liệu → JSON/CSDL ((API / model public))` |
| `README.md` | Hướng dẫn cài đặt, chạy thực nghiệm, xử lý sự cố Windows 11 | Tài liệu hoá lỗi DLL Smart App Control |
| `DATASHEET.md` | Mô tả chi tiết dữ liệu theo chuẩn *Datasheets for Datasets* | Thống kê phân bố, độ phủ nhãn, nhiễu dữ liệu |
| `requirements.txt` | Danh sách thư viện Python (`httpx`, `pandas`, `rapidfuzz`, `matplotlib`, `kaggle`, `six`, `python-pptx`) | Tránh các SDK phụ thuộc `pydantic_core` |
| `.env.example` / `.env` | Khai báo API key (`DEEPSEEK_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`) | Hiện tại `.env` đã cấu hình `DEEPSEEK_API_KEY` |
| `src/download_data.py` | Tải SROIE & MC-OCR từ Kaggle vào `data/raw/` | Gọi `kaggle.cli.main` qua Python để tránh bị chặn `kaggle.exe` |
| `src/load_data.py` | Đọc SROIE (`box/` + `entities/`) và MC-OCR (`mcocr_train_df.csv` + `mcocr_ocr.jsonl`), sắp dòng theo toạ độ `lines_to_text()`, xuất JSONL và nạp SQLite | Tách 200 mẫu test MC-OCR với `SEED = 42` |
| `src/schema.py` | Định nghĩa `FIELDS`, `INVOICE_SCHEMA` (JSON Schema thuần dict) và `parse_invoice()` | Không dùng Pydantic để tránh lỗi Smart App Control |
| `src/normalize.py` | Chuẩn hoá giá trị khi đánh giá: `norm_text()`, `norm_date()`, `parse_amount()`, `norm_total()`, `NORMALIZERS` | Hỗ trợ nhiều định dạng ngày/tiền EN & VI |
| `src/db.py` | Khởi tạo SQLite (`invoices.db`) gồm 3 bảng `documents`, `gold`, `extractions`; cung cấp `connect()`, `insert_document()`, `has_extraction()`, `save_extraction()` | Ràng buộc `UNIQUE(doc_id, method)` phục vụ cache |
| `src/extractors/regex_baseline.py` | **M0:** Bộ trích rút luật + regex (`find_seller`, `find_address`, `find_date`, `find_total`, `extract`) | Chạy offline, ~0 ms/hoá đơn |
| `src/extractors/llm.py` | **M1–M4 + thử nghiệm phụ:** `SYSTEM_PROMPT`, `load_fewshot()`, gọi REST qua `httpx` tới `gemini_extract()`, `groq_extract()`, `deepseek_extract()`, `ollama_extract()` | Có retry/backoff cho API; chưa có retry cho Ollama |
| `src/run_experiment.py` | CLI chạy 1 phương pháp trên 1 dataset/split (`--method`, `--dataset`, `--split`, `--limit`, `--force`) | Có cache bỏ qua `doc_id` đã tồn tại trong DB |
| `src/export_for_colab.py` | Xuất 547 hoá đơn test ra `colab/test_docs.jsonl` | Phục vụ chạy M4 trên Colab GPU |
| `src/import_colab_results.py` | Nhập file JSONL kết quả từ Colab (`colab/qwen2.5-7b_results.jsonl`) vào bảng `extractions` | Commit sau mỗi dòng ghi |
| `src/evaluate.py` | Chấm Precision / Recall / F1 (exact match và soft match `fuzz.ratio >= 90` cho `seller`/`address`), `valid_json %`, latency TB | Đọc trực tiếp từ `invoices.db` |
| `src/analyze.py` | Tổng hợp đầy đủ số liệu ra `report/results.json`, phân loại lỗi (`correct`, `near_match`, `partial`, `wrong`, `missed`, `gold_missing`, `both_empty`) và vẽ 5 biểu đồ trong `report/figures/` | Sinh dữ liệu nguồn cho báo cáo & slide |
| `colab/01_mcocr_ocr.ipynb` | Notebook Colab T4 chạy VietOCR (`vgg_transformer`) đọc lại 40.868 bounding box của 1.151 ảnh MC-OCR | Sinh ra `data/raw/mcocr/mcocr_ocr.jsonl` |
| `colab/02_qwen7b_extract.ipynb` | Notebook Colab T4 cài Ollama, pull `qwen2.5:7b` và chạy trích rút trên `test_docs.jsonl` | Dùng chung `llm.py` và `schema.py` |
| `report/build/` | Script sinh tự động báo cáo Word (`make_report.js`, Node.js) và slide PowerPoint (`make_slides.py`, `template_hust.pptx`) | Đã build sẵn `.docx` và `.pptx` |
| `docs/` | Chứa `BaoCao_TrichRutThongTin_HoaDon.md` (bản Markdown xuất từ Word) và các tài liệu dự án | Tham chiếu báo cáo chính thức |

---

## 3. Môi trường thực thi hiện có trên máy

Qua kiểm tra thực tế trên workspace `d:\CODE\NLP\ProjectNLP` (Windows 11):
- **Virtual environment (`.venv`):** Python **3.12.3** đã cài sẵn đầy đủ thư viện trong `requirements.txt` cùng các gói bổ trợ như `jsonschema 4.26.0`, `httpx 0.29.0`, `pandas 3.1.2`, `RapidFuzz 3.14.6`, `matplotlib 3.11.2`, `pillow 13.0.0`, `python-dotenv 1.2.4`, `python-pptx 1.0.2`. *(Lưu ý: Python hệ thống ở `C:\msys64\ucrt64\bin\python.exe` là 3.12.9 và chưa cài thư viện dự án — cần chạy bằng `.venv\Scripts\python.exe`.)*
- **Ollama cục bộ:** Đã cài `ollama.exe` và đã tải sẵn model `qwen2.5:3b` (~1.9 GB).
- **Node.js:** Đã cài `node.exe` (phục vụ `report/build/make_report.js`).
- **OCR cục bộ:** **Chưa cài Tesseract** hoặc thư viện OCR local trong `.venv`.
- **Biến môi trường (`.env`):** Đã cấu hình `DEEPSEEK_API_KEY`; `GEMINI_API_KEY` và `GROQ_API_KEY` hiện đang để trống.
- **Ràng buộc hệ điều hành:** Máy bật **Windows Smart App Control**, chặn các thư viện có DLL chưa ký số như `pydantic_core` — đây là lý do toàn bộ phần gọi LLM của dự án dùng `httpx` REST thuần và `schema.py` dùng `dict` thuần.

---

## 4. Dữ liệu & Tiền xử lý

### 4.1. Thống kê hai bộ dữ liệu (`data/processed/*.jsonl` & `invoices.db`)

| Thuộc tính | SROIE (ICDAR 2019) | MC-OCR 2021 (RIVF 2021) |
|---|---|---|
| **Ngôn ngữ** | Tiếng Anh (`en`, hoá đơn Malaysia) | Tiếng Việt (`vi`, ảnh chụp điện thoại) |
| **Nguồn Kaggle** | `urbikn/sroie-datasetv2` | `domixi1989/vietnamese-receipts-mc-ocr-2021` |
| **Tổng số hoá đơn** | 973 | 1.151 (loại 4 ảnh thiếu box từ 1.155 ảnh gốc) |
| **Chia tập (Train / Test)** | **626 / 347** (theo cuộc thi) | **951 / 200** (tự chia ngẫu nhiên `seed=42`) |
| **Độ dài TB (từ / dòng)** | 115,2 từ · 31,3 dòng | 99,8 từ · 23,2 dòng |
| **Nguồn text OCR** | Có sẵn trong `box/*.txt` (đã qua người kiểm tra) | **Tự sinh bằng VietOCR** (`vgg_transformer`) trên 40.868 box |
| **Độ phủ nhãn tập test** | 347/347 đủ cả 4 trường (100%) | `seller`: 183, `address`: 183, `date`: 189, `total`: 170 (/200) |

### 4.2. Đặc thù và nhiễu dữ liệu đã ghi nhận
- **SROIE:** Nhãn gốc đã được sửa lỗi OCR (ví dụ text ghi `SDN BND` nhưng nhãn là `SDN BHD`), dẫn đến tỉ lệ giá trị gold xuất hiện nguyên văn trong text OCR là: `seller` 98%, `address` 86%, `date` 99%, `total` 99,8%.
- **MC-OCR:**
  - Bản Kaggle thiếu ~49,1% nội dung text trong `kie_data` (nhất là các ô cần trích: `ADDRESS` rỗng 61%, `TOTAL_COST` 38%, `TIMESTAMP` 37%, `SELLER` 32%), đã được giải quyết triệt để bằng notebook `01_mcocr_ocr.ipynb` (còn 2/40.868 ô rỗng).
  - Phân bố người bán bị lệch nặng (~50% tập trung vào `VinCommerce` [314] và `MINIMART ANAN` [267]), theo quy ước gán nhãn riêng (hoá đơn VinMart → nhãn `VinCommerce`) và có nhiễu nhãn (ngày sai kiểu `13/88/2020`, `19/09/20199`, `TIMESTAMP` chứa chuỗi `Tổng tiền 236,990`, hoặc `TOTAL_COST` lấy nhầm tiền khách đưa).

---

## 5. Lược đồ JSON, Prompt & Cơ sở dữ liệu

### 5.1. Lược đồ JSON chung (`src/schema.py`)
4 trường bắt buộc (`required`), mỗi trường kiểu `["string", "null"]`:
- `seller`: Tên cửa hàng / công ty bán hàng.
- `address`: Địa chỉ người bán (nối nhiều dòng bằng dấu cách, bỏ SĐT/fax/MST).
- `date`: Ngày (và giờ nếu in cùng dòng), giữ nguyên như bản in trên hoá đơn.
- `total`: Tổng tiền phải trả cuối cùng, giữ nguyên như bản in (chữ số và dấu phân cách).

### 5.2. Prompt & Few-shot (`src/extractors/llm.py`)
- Dùng **chung 1 `SYSTEM_PROMPT`** bằng tiếng Anh cho cả SROIE và MC-OCR, yêu cầu trích xuất nguyên văn, không dịch, không tự đổi định dạng, trả `null` nếu không có và chỉ xuất JSON.
- `temperature = 0` trên mọi API/Ollama; `max_tokens = 600` (DeepSeek), `num_ctx = 4096` (Ollama).
- **Few-shot (`load_fewshot`):** Chọn cố định `k=2` ví dụ (`seed=0`) từ tập `train` cùng `dataset`, thoả mãn có đủ cả 4 trường `gold` và `len(text) < 1200`, truyền vào hội thoại dưới dạng 2 cặp lượt `user` → `assistant`.

### 5.3. Lược đồ SQLite (`invoices.db`, 3 bảng)
- **`documents`:** `id (PK)`, `dataset`, `lang`, `split`, `image_path`, `raw_text` — hiện có **2.124** bản ghi (`sroie`: 626 train + 347 test; `mcocr`: 951 train + 200 test).
- **`gold`:** `doc_id (PK, FK → documents.id)`, `seller`, `address`, `date`, `total`.
- **`extractions`:** `id (PK)`, `doc_id (FK)`, `method`, `model_version`, `seller`, `address`, `date`, `total`, `raw_output`, `valid_json`, `latency_ms`, `tokens_in`, `tokens_out`, `created_at`, với ràng buộc `UNIQUE(doc_id, method)`.
- **Tổng số bản ghi trong `extractions` hiện tại:**
  - **5 phương pháp chính** (đủ 547/547 mẫu test, **100% `valid_json = 1`**): `regex`, `deepseek-zs` (`model_version = deepseek-flash`), `deepseek-fs` (`deepseek-flash`), `qwen2.5-3b` (`qwen2.5:3b`), `qwen2.5-7b` (`qwen2.5:7b`).
  - **3 thử nghiệm phụ** (bị dừng do giới hạn gói miễn phí/safety filter): `gemini-zs` (41 bản ghi, 40 hợp lệ / 1 bị chặn bởi `PROHIBITED_CONTENT`, `model_version = gemini-3.6-flash`), `gptoss120b-zs` (350 bản ghi, 350 hợp lệ, `openai/gpt-oss-120b`), `gptoss120b-fs` (2 bản ghi, 2 hợp lệ).

---

## 6. Kết quả thực nghiệm & Phân tích lỗi (từ `report/results.json`)

### 6.1. Bảng kết quả tổng hợp trên 547 hoá đơn test

| Phương pháp | Mã | SROIE Macro-F1 (%) | SROIE Soft-F1 (%) | MC-OCR Macro-F1 (%) | MC-OCR Soft-F1 (%) | Latency trung vị (SROIE / MC-OCR) |
|---|---|---|---|---|---|---|
| Regex + heuristic | M0 | 68.8 | 72.9 | 48.5 | 51.5 | ~0 ms / ~0 ms |
| DeepSeek zero-shot | M1 | 88.9 | 90.5 | 64.9 | 74.4 | 978 ms / 866 ms |
| **DeepSeek few-shot** | **M2** | **92.0** | **93.9** | **69.6** | **76.6** | 1.036 ms / 976 ms |
| Qwen2.5-3B (CPU) | M3 | 81.1 | 86.5 | 56.3 | 65.4 | 23.086 ms / 23.782 ms |
| Qwen2.5-7B (GPU T4) | M4 | 88.4 | 91.1 | 61.8 | 70.3 | 3.740 ms / 2.708 ms |

### 6.2. F1 chi tiết theo từng trường (%)

| Phương pháp | SROIE: `seller` / `address` / `date` / `total` | MC-OCR: `seller` / `address` / `date` / `total` |
|---|---|---|
| M0 (`regex`) | 64.0 / 56.5 / 90.3 / 64.4 | 41.3 / 1.6 / 79.3 / 72.0 |
| M1 (`deepseek-zs`) | 70.0 / **88.8** / **99.1** / 97.8 | 65.3 / 21.9 / 88.3 / 84.1 |
| M2 (`deepseek-fs`) | **81.8** / 88.5 / **99.1** / **98.6** | **72.0** / **30.1** / **91.4** / **84.9** |
| M3 (`qwen2.5-3b`) | 65.7 / 68.9 / **99.1** / 90.6 | 44.9 / 20.1 / 86.8 / 73.4 |
| M4 (`qwen2.5-7b`) | 71.8 / 86.2 / 98.6 / 97.0 | 52.7 / 21.9 / 88.5 / 84.1 |

### 6.3. Thống kê Token tiêu thụ (547 hoá đơn test)

| Phương pháp | TB Token vào / ra | Tổng Token vào / ra |
|---|---|---|
| `deepseek-zs` | 516 / 72 | 282.397 / 39.411 |
| `deepseek-fs` | 1.518 / 71 | 830.441 / 38.963 |
| `qwen2.5-3b` | 546 / 94 | 298.614 / 51.340 |
| `qwen2.5-7b` | 546 / 89 | 298.614 / 48.894 |

### 6.4. Tóm tắt phân tích lỗi (`analyze.py`)
- **SROIE (`deepseek-fs`):** Lỗi chủ yếu là `partial` ở `seller` (44 lỗi – mô hình giữ mã số đăng ký công ty trong ngoặc) và `near_match` ở `address` (22 lỗi – chênh dấu cách/ký tự OCR). `date` chỉ sai 3/347, `total` chỉ sai 5/347.
- **MC-OCR (`deepseek-fs`):** `address` yếu nhất (F1 exact 30.1%, nhưng Soft-F1 đạt 54.1% vì có tới 44 ca `near_match` sai dấu tiếng Việt do VietOCR); `wrong` ở `address` là 60 ca (khác quy ước lấy tên chi nhánh/tiền tố); đồng thời `gold_missing` chiếm đáng kể (`seller`: 12, `total`: 19).
- **Thử nghiệm phụ (`side_experiments`):** `gemini-zs` đạt Macro-F1 **89.5%** trên 41 mẫu SROIE (1 mẫu bị chặn `PROHIBITED_CONTENT`), bị giới hạn 20 req/ngày ở gói free; `gptoss120b-zs` trên Groq đạt **86.9%** trên 347 mẫu SROIE (dừng do giới hạn 200k token/ngày).

---

## 7. Hiện trạng Kiểm tra dữ liệu, Chịu lỗi & Mức độ hoàn thiện

### 7.1. Cơ chế kiểm tra dữ liệu (Validation)
- **Đã có:**
  - Ép kiểu ở tầng sinh của model: Ollama (`format: INVOICE_SCHEMA`), Groq (`strict: True`), Gemini (`responseJsonSchema`), DeepSeek (`json_object`).
  - `parse_invoice()` kiểm tra `json.loads()` ra `dict`, chuẩn hoá chuỗi rỗng/`"null"` về `None`.
  - `normalize.py` chuẩn hoá text, ngày và số tiền khi chấm điểm.
- **Còn thiếu / Rủi ro:**
  1. `parse_invoice()` **chưa gọi `jsonschema.validate()`** (dù gói `jsonschema` đã được cài trong `.venv`). Nếu DeepSeek trả thừa/thiếu key, hoặc giá trị là `dict`/`list`, hàm vẫn ép `str(v)` và ghi nhận `valid_json = 1`.
  2. Chưa có **kiểm tra ngữ nghĩa (semantic check)** trước khi lưu DB (ví dụ `total` có đọc được số không âm không, `date` có hợp lệ thực sự theo lịch hay không — `norm_date()` hiện dùng `1 <= d <= 31` nên chưa loại ngày như `30/02`).
  3. Chưa kiểm tra **đầu vào** (`raw_text` rỗng, ký tự lỗi, quá ngắn/quá dài) trước khi gọi API tốn tiền.
  4. SQLite tắt `PRAGMA foreign_keys` (`0`), dùng `INSERT OR REPLACE` làm đổi khoá `id` khi ghi đè, và không lưu cột chuẩn hoá (`date_iso`, `total_num`) nên khó truy vấn SQL thực tế.

### 7.2. Cơ chế chịu lỗi (Fault Tolerance)
- **Đã có:**
  - Retry + exponential backoff cho lỗi mạng `httpx.TransportError` và HTTP `429/500/502/503` ở các hàm API (`gemini_extract`, `groq_extract`, `deepseek_extract`).
  - Bắt `402 Insufficient Balance` (DeepSeek), `RPD limit` (Groq), `PROHIBITED_CONTENT` (Gemini).
  - Cache/Resume ở `run_experiment.py` và `colab/02_qwen7b_extract.ipynb`.
- **Còn thiếu / Điểm dễ vỡ:**
  1. `ollama_extract()` **không có try/except hay retry**; nếu Ollama chưa bật hoặc timeout 600s là văng lỗi ngay.
  2. `_api_key()` và `_env()` trong `llm.py` **crash (`FileNotFoundError`)** nếu máy chưa có file `.env` và chưa kiểm tra key placeholder `"sk-..."`.
  3. Lỗi trong `run_experiment.py` chỉ in ra console, **không lưu vào DB/log**, nên không phân biệt được bản ghi "chưa chạy" với "đã chạy nhưng lỗi".
  4. **Không có fallback giữa các phương pháp** (API lỗi → chuyển sang Ollama local / Regex) và **không có cơ chế tự sửa JSON (repair retry)** khi model sinh sai schema.
  5. **Chưa có bộ test tự động** (`tests/`) cho `normalize.py`, `schema.py`, `db.py`, `regex_baseline.py`.

### 7.3. Đối chiếu đồng bộ với báo cáo gốc (`BaoCao_TrichRutThongTin_HoaDon.md`)
- Toàn bộ kiến trúc, dữ liệu, 5 phương pháp M0–M4 và số liệu kết quả khớp gần như tuyệt đối với báo cáo.
- Các điểm nhỏ cần cập nhật lại trong báo cáo gốc:
  - Trang bìa còn placeholder (`[TÊN TRƯỜNG]`, `[Họ tên giảng viên]`, `[Họ tên] – [MSSV]`) và Bảng 5.3 còn `[điền chi phí thực tế từ trang Usage của DeepSeek]`.
  - Phụ lục B ghi tên thư mục `NLP_FN/` (thực tế là `ProjectNLP/`) và thiếu liệt kê `download_data.py`, `export_for_colab.py`, `import_colab_results.py`.
  - Mục 5.1 ghi `Python 3.14` trong khi môi trường thực tế hiện chạy `Python 3.12.3`.
  - Model public (`qwen2.5-3b`, `qwen2.5-7b`) chưa chạy chế độ few-shot nên phép so sánh với `deepseek-fs` chưa hoàn toàn đối xứng.
