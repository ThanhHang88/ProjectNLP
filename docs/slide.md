# Cấu trúc & Nội dung chi tiết Slide thuyết trình

**Đề tài:** Trích rút thông tin từ tài liệu → JSON/CSDL (Áp dụng cho hoá đơn bán lẻ tiếng Anh – SROIE & tiếng Việt – MC-OCR)  
**Thời lượng gợi ý:** 10–12 phút (12 slide)

---

## Tổng quan cấu trúc 12 Slide

| STT | Tiêu đề Slide | Mục tiêu chính | Thời lượng |
|---|---|---|---|
| 1 | Trang bìa (Title Slide) | Giới thiệu đề tài, môn học, nhóm/SV thực hiện | 0.5' |
| 2 | Bối cảnh & Bài toán thực tế | Tại sao cần KIE cho hoá đơn? Ứng dụng thực tế | 1.0' |
| 3 | Phát biểu bài toán & Lược đồ JSON | Input/Output, 4 trường chuẩn hoá (`seller`, `address`, `date`, `total`) | 0.5' |
| 4 | Dữ liệu & Thách thức MC-OCR | SROIE (EN) vs MC-OCR (VI), xử lý 49.1% ô rỗng bằng VietOCR | 1.0' |
| 5 | Kiến trúc hệ thống & Quy trình xử lý | Pipeline end-to-end: OCR → Extractor → Validator 3 tầng → SQLite | 1.0' |
| 6 | 5 Phương pháp so sánh (M0–M4) | Regex vs API (DeepSeek ZS/FS) vs Public Model (Qwen2.5-3B/7B) | 1.0' |
| 7 | Kết quả tổng thể & Theo từng trường | Bảng/biểu đồ Macro-F1, Soft F1 trên SROIE & MC-OCR | 1.5' |
| 8 | Đánh đổi: API vs Public Model & Kiểm định thống kê | Chất lượng, độ trễ, chi phí, quyền riêng tư, Bootstrap CI & p-value | 1.5' |
| 9 | Phân tích lỗi & Tập con sạch MC-OCR | Near-match, partial, wrong, nhiễu nhãn MC-OCR (`69.6% → 74.8%`) | 1.0' |
| 10 | Thách thức triển khai & Kiến trúc chịu lỗi | Rate limit, safety filter, DLL block, Repair Retry & Fallback Chain | 1.0' |
| 11 | Demo hệ thống Web UI | OCR ảnh (Vision API), Human-in-the-loop, Tra cứu SQLite, Phân trang & Export | 1.5' |
| 12 | Kết luận & Hướng phát triển | Đóng góp chính, bài học & hướng mở rộng | 0.5' |

---

## Nội dung chi tiết từng Slide

### Slide 1: Trang bìa
- **Nội dung trên slide:**
  - Tên trường / Khoa / Bộ môn
  - **ĐỀ TÀI: TRÍCH RÚT THÔNG TIN TỪ TÀI LIỆU → JSON/CSDL**
  - *Áp dụng cho hoá đơn bán lẻ tiếng Anh (SROIE) và tiếng Việt (MC-OCR), so sánh API LLM với mô hình công khai*
  - GVHD, Sinh viên thực hiện, MSSV, Lớp, Thời gian
- **Gợi ý thiết kế:** Nền tối giản, kèm 1 icon nhỏ minh hoạ luồng `Hoá đơn → JSON → DB`.

---

### Slide 2: Bối cảnh & Ý nghĩa thực tế
- **Nội dung trên slide:**
  - **Vấn đề:** Hoá đơn giấy/ảnh chụp là dữ liệu **phi cấu trúc** (khác bố cục, font, đơn vị tiền, định dạng ngày) → nhập tay tốn thời gian và dễ sai.
  - **Ứng dụng thực tế:**
    - *Kế toán & Hoàn ứng (Expense Management):* Chụp ảnh hoá đơn → tự điền nhà cung cấp, ngày, tổng tiền vào phiếu chi / phần mềm kế toán (CSV/JSON).
    - *Quản lý chi tiêu & Thống kê:* Tổng hợp chi tiêu theo cửa hàng, thời gian, tách riêng theo loại tiền (`VND`, `MYR`).
    - *Kiểm toán & Hậu kiểm (QA):* Tự động gắn cờ hoá đơn bất thường (`WARNING`/`INVALID`) để con người kiểm tra lại.
  - **Câu hỏi nghiên cứu:** Nên chọn **API thương mại** hay **mô hình công khai (chạy cục bộ)** khi cân nhắc độ chính xác, chi phí, tốc độ và bảo mật dữ liệu?
- **Gợi ý thiết kế:** 3 thẻ card (Kế toán – Chi tiêu – Hậu kiểm) + 1 hộp câu hỏi nghiên cứu ở dưới.

---

### Slide 3: Phát biểu bài toán & Lược đồ JSON
- **Nội dung trên slide:**
  - **Đầu vào:** Văn bản OCR của 1 hoá đơn bán lẻ (tiếng Anh hoặc tiếng Việt), hoặc ảnh chụp qua Vision OCR.
  - **Đầu ra:** JSON cố định 4 trường (`seller`, `address`, `date`, `total`) hoặc `null`, lưu vào SQLite (`invoices.db`).
  - **Ví dụ minh hoạ (1 cột trái là OCR thô, 1 cột phải là JSON chuẩn):**
    ```json
    {
      "seller": "MINIMART ANAN",
      "address": "Chợ Sủi Phú Thị Gia Lâm",
      "date": "11/08/2020 08:06",
      "total": "74,000"
    }
    ```
  - **Nguyên tắc thiết kế:** Giữ nguyên chuỗi như in trên hoá đơn để LLM không tự sửa sai; việc chuẩn hoá (`date_iso`, `total_num`, `currency`) thực hiện bằng code (`normalize.py`).
- **Gợi ý thiết kế:** Bố cục 2 cột: Trái = ảnh/text hoá đơn mẫu; Phải = JSON output + mũi tên xuống icon SQLite.

---

### Slide 4: Dữ liệu thực nghiệm & Xử lý thiếu text MC-OCR
- **Nội dung trên slide:**
  - **Bảng so sánh 2 bộ dữ liệu:**
    | Thuộc tính | SROIE (Tiếng Anh) | MC-OCR 2021 (Tiếng Việt) |
    |---|---|---|
    | Nguồn | ICDAR 2019 (Malaysia) | RIVF 2021 (Việt Nam) |
    | Train / Test | 626 / 347 | 951 / 200 (seed 42) |
    | Nguồn text OCR | Có sẵn (đã kiểm tra) | **Tự chạy VietOCR trên Colab GPU** |
  - **Vấn đề lớn của MC-OCR:** Dataset gốc có **49.1% ô chữ bị rỗng** (riêng `ADDRESS` rỗng 61%, `TOTAL_COST` rỗng 38%).
  - **Giải pháp:** Giữ bounding box của dataset, cắt ảnh từng ô và nhận dạng lại bằng **VietOCR (VGG-Transformer)** → phản ánh lỗi OCR máy thực tế.
- **Gợi ý thiết kế:** Bảng so sánh + minh hoạ 1 ảnh hoá đơn MC-OCR với các bounding box được VietOCR đọc lại.

---

### Slide 5: Kiến trúc hệ thống & Validator đa tầng
- **Nội dung trên slide:**
  - **Luồng xử lý tổng thể:**  
    `Ảnh / Text OCR` → `Bộ trích rút (M0–M4)` → `Validator 3 tầng` → `Chuẩn hoá & SQLite (4 bảng)` → `Đánh giá / Web UI`
  - **Kiểm tra dữ liệu đa tầng (`validator.py`):**
    1. *Đầu vào:* Ngân sách token theo mô hình + nhận diện ngôn ngữ (`vi`/`en`).
    2. *Schema thuần Python:* Đảm bảo 100% đúng cấu trúc JSON (tránh lỗi Windows Smart App Control chặn DLL).
    3. *Ngữ nghĩa:* Kiểm tra ngày hợp lệ (`datetime.date`), tách tiền tệ (`VND`/`MYR`), đối chiếu mờ `rapidfuzz` chống hallucination.
  - **Độ chính xác bộ Validator (2.735 bản ghi):** Precision **76.53%**, False Alarm Rate **3.71%** (các luật `ADDRESS_NOT_IN_TEXT`, `SELLER_NOT_IN_TEXT` đạt 100%, `INVALID_DATE` đạt 97.9%).
- **Gợi ý thiết kế:** Sơ đồ khối ngang 5 bước (dùng màu phân biệt tầng Extractor, Validator, Storage).

---

### Slide 6: 5 Phương pháp so sánh (M0–M4)
- **Nội dung trên slide:**
  - **M0 – Regex + Heuristic:** Luật từ khoá + biểu thức chính quy (Baseline, chạy CPU).
  - **M1 – DeepSeek zero-shot:** API `deepseek-chat`, `JSON mode`, chỉ dùng system prompt chung.
  - **M2 – DeepSeek few-shot:** API `deepseek-chat`, thêm **2 ví dụ mẫu** từ tập train cùng bộ dữ liệu.
  - **M3 – Qwen2.5-3B-Instruct (Q4):** Mô hình công khai chạy cục bộ trên **CPU laptop** qua Ollama (`JSON Schema` constrained decoding).
  - **M4 – Qwen2.5-7B-Instruct (Q4):** Mô hình công khai chạy trên **Colab GPU T4** qua Ollama (`JSON Schema`).
  - *Tất cả M1–M4 dùng chung 1 system prompt, `temperature = 0`.*
- **Gợi ý thiết kế:** Bảng 5 dòng gọn, gắn badge phân loại (`Luật`, `API trả phí`, `Open-weight Local`).

---

### Slide 7: Kết quả thực nghiệm (SROIE & MC-OCR)
- **Nội dung trên slide:**
  - **Bảng Macro-F1 (%) & Soft Macro-F1 (%):**
    | Phương pháp | SROIE (Macro-F1 / Soft) | MC-OCR (Macro-F1 / Soft) |
    |---|---|---|
    | M0. Regex | 68.8 / 72.9 | 48.5 / 51.5 |
    | M1. DeepSeek zero-shot | 88.9 / 90.5 | 64.9 / 74.4 |
    | **M2. DeepSeek few-shot** | **92.0 / 93.9** | **69.6 / 76.6** |
    | M3. Qwen2.5-3B (CPU) | 81.1 / 86.5 | 56.3 / 65.4 |
    | M4. Qwen2.5-7B (GPU) | 88.4 / 91.1 | 61.8 / 70.3 |
  - **Điểm nổi bật:**
    - Mọi LLM đều vượt trội Regex (+23.2 điểm trên SROIE, +21.1 điểm trên MC-OCR).
    - **100% đầu ra là JSON hợp lệ** ở tất cả mô hình.
    - Few-shot giúp tăng mạnh trường `seller` (SROIE: `70.0% → 81.8%`; MC-OCR: `65.3% → 72.0%`) vì học được quy ước gán nhãn.
- **Gợi ý thiết kế:** Đặt biểu đồ cột nhóm (từ `Hình 5.1` / `5.2` / `5.3` trong báo cáo) cạnh bảng tóm tắt.

---

### Slide 8: Đánh đổi API vs Public Model & Kiểm định thống kê
- **Nội dung trên slide:**
  - **So sánh đa chiều:**
    - *DeepSeek API (M1/M2):* Nhanh nhất (~1.0s/hoá đơn), chính xác nhất, chi phí thấp (~$0.22–$0.49 / 1.000 hoá đơn), nhưng **dữ liệu rời máy chủ** & phụ thuộc mạng/quota.
    - *Qwen2.5-7B (M4, GPU):* Đạt **88.4%** trên SROIE — **tương đương API zero-shot (88.9%)** (~3.7s/hoá đơn), **bảo mật tuyệt đối** dữ liệu nội bộ.
    - *Qwen2.5-3B (M3, CPU):* Chạy được không cần GPU nhưng chậm (~23s/hoá đơn).
  - **Kiểm định thống kê (Bootstrap 2.000 lần & McNemar):**
    - `DeepSeek-ZS` vs `Qwen2.5-7B` trên SROIE: chênh `+0.58%` (`p = 0.36`) → **khác biệt không có ý nghĩa thống kê**.
    - Lợi ích của `few-shot` và nâng cấp `3B → 7B`: đều có ý nghĩa thống kê (`p < 0.001`).
- **Gợi ý thiết kế:** Biểu đồ scatter `Thời gian (log) vs Macro-F1` (`Hình 5.4`) bên trái + 3 gạch đầu dòng kết luận bên phải.

---

### Slide 9: Phân tích lỗi & Tập con sạch MC-OCR
- **Nội dung trên slide:**
  - **4 nhóm lỗi chính:**
    1. *Near-match (sai dấu/ký tự OCR):* `"TP Cẩm Hà"` thay vì `"TP Cẩm Phả"` — đặc biệt phổ biến ở `address` trên MC-OCR (44 ca với DeepSeek-FS).
    2. *Partial (quy ước gán nhãn):* Chép thừa mã đăng ký công ty trên SROIE (`"(519537-X)"`) hoặc tên chi nhánh.
    3. *Nhập nhằng con số:* Nhầm giữa `TOTAL` và `CASH` (tiền khách đưa).
    4. *Nhiễu nhãn dataset MC-OCR:* Ngày bất hợp lệ (`13/88/2020`), thiếu nhãn (`gold_missing`).
  - **Đánh giá trên tập con "sạch" MC-OCR (147/200 mẫu):**
    - Loại bỏ 49 mẫu thiếu nhãn & 5 mẫu ngày lỗi → Macro-F1 của `DeepSeek-FS` tăng **`69.6% → 74.8%`** (`date` đạt `97.6%`, `total` đạt `91.2%`); `Qwen2.5-7B` tăng **`61.8% → 66.8%`**.
- **Gợi ý thiết kế:** Chia 2 cột: Trái = 4 nhóm lỗi kèm ví dụ ngắn; Phải = Hộp nhấn mạnh `69.6% → 74.8%` trên tập sạch.

---

### Slide 10: Thách thức triển khai thực tế & Kiến trúc chịu lỗi
- **Nội dung trên slide:**
  - **Sự cố thực tế khi chạy API & Cục bộ:**
    - *Quota & Rate Limit:* Gemini free 20 req/ngày (429), Groq 200k token/ngày.
    - *Bộ lọc an toàn:* Chặn nhầm hoá đơn bình thường (`PROHIBITED_CONTENT`).
    - *Mạng & Bảo mật OS:* SSL EOF khi gọi hàng loạt; Windows Smart App Control chặn DLL của `pydantic_core`.
  - **Giải pháp kỹ thuật đã cài đặt:**
    - Gọi REST trực tiếp (`httpx`), Exponential Backoff khi lỗi mạng, cache SQLite theo `UNIQUE(doc_id, method)`.
    - **Repair Retry** (tự sửa JSON lỗi tối đa 1 lần) + **Fallback Chain** cho luồng realtime: `DeepSeek API → Qwen2.5-3B → Regex`, ghi nhật ký vào `extraction_errors`.
- **Gợi ý thiết kế:** Sơ đồ luồng Fallback (`DeepSeek → Qwen2.5-3B → Regex`) + bảng tóm tắt Sự cố → Giải pháp.

---

### Slide 11: Demo Hệ thống Web UI
- **Nội dung trên slide:**
  - **Kiến trúc Web (`src/app.py` + `src/web/`):** Server thuần Python (`127.0.0.1`), xử lý bất đồng bộ (`ThreadPoolExecutor` + Job Polling), bảo toàn dữ liệu benchmark (`split = 'user'`, chế độ dry-run cho tập `test`).
  - **2 Tab chức năng chính:**
    1. *Tab 1 – Trích xuất & Kiểm định:* Tải ảnh (OCR qua Gemini/DeepSeek Vision) hoặc dán text, chạy song song nhiều method, sửa tay **Human-in-the-loop** (`reviewed = 1`).
    2. *Tab 2 – Tra cứu & Quản lý CSDL:* Lọc đa tiêu chí (`Seller`, `Dataset`, `Method`, `Trạng thái`, `Tiền tệ`, `Ngày`, `Khoảng tiền`), **thống kê động tách theo từng loại tiền**, **phân trang (`20/50/100`)**, xuất toàn bộ kết quả lọc ra **JSON / CSV**.
- **Gợi ý thiết kế:** Chụp 2 ảnh màn hình thật của Web UI (Tab 1 & Tab 2) đặt cạnh nhau, khoanh vùng các điểm nhấn (Vision OCR, Fallback badge, Stats theo currency, Phân trang).

---

### Slide 12: Kết luận & Hướng phát triển
- **Nội dung trên slide:**
  - **Kết luận:**
    - Hoàn thiện pipeline `OCR → Trích rút → Validator → SQLite → Web UI` (kiểm chứng với 24 unit tests).
    - `DeepSeek few-shot` đạt **92.0%** (SROIE) và **69.6%** (MC-OCR; **74.8%** trên tập sạch).
    - `Qwen2.5-7B` đạt **88.4%** trên SROIE — lựa chọn tối ưu khi cần bảo mật dữ liệu nội bộ.
  - **Hướng phát triển:**
    - Nâng cấp OCR / Multimodal đọc trực tiếp ảnh kèm thông tin bố cục (LayoutLM / LoRA fine-tune Qwen).
    - Mở rộng lược đồ sang chi tiết từng dòng mặt hàng (*line items*, thuế, MST) và kiểm tra chéo tổng tiền.
    - Triển khai đa người dùng, phân quyền và tích hợp API trực tiếp vào hệ thống kế toán/ERP.
- **Gợi ý thiết kế:** 2 cột cân đối (Kết luận đạt được | Hướng phát triển) + lời cảm ơn & Q&A.
