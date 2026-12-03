# Kịch bản Demo Hệ thống ProjectNLP (v2)

Tài liệu này tổng hợp các kịch bản demo trực tiếp trên giao diện Web UI (`127.0.0.1:8000`) và dòng lệnh (CLI), phục vụ trình bày tính năng thực tế, kiểm thử chịu lỗi và chứng minh tính toàn vẹn dữ liệu benchmark.

---

## 0. Chuẩn bị trước khi Demo

1. Mở terminal tại thư mục gốc `ProjectNLP/` và khởi chạy Web Server:
   ```powershell
   .\.venv\Scripts\python.exe src/app.py --port 8000
   ```
2. Mở trình duyệt truy cập: `http://127.0.0.1:8000`
3. Tuỳ chọn theo kịch bản:
   - **Nếu demo DeepSeek API:** đảm bảo `.env` có `DEEPSEEK_API_KEY` hợp lệ và có kết nối Internet.
   - **Nếu demo Qwen2.5-3B Local:** đảm bảo Ollama đang chạy (`ollama serve`) và đã tải `qwen2.5:3b`.
   - **Nếu demo nhanh không phụ thuộc mạng/GPU:** chọn phương pháp `regex`.

---

## Kịch bản 1: Demo mẫu Benchmark an toàn (Dry-run)

**Mục tiêu:** Trình diễn khả năng trích rút trên dữ liệu thật (SROIE / MC-OCR) và chứng minh hệ thống bảo vệ tuyệt đối dữ liệu benchmark (`split = 'test'`).

1. Tại **Tab 1 – Trích rút tài liệu mới**, mở dropdown `-- Demo mẫu test (dry-run an toàn) --` và chọn mẫu `sroie/X00016469670 (sroie/en)` (hoặc một mẫu `mcocr/...`).
2. **Quan sát:**
   - Banner xanh xuất hiện: *"Đang ở chế độ Demo Benchmark (Dry-run): kết quả không được ghi đè vào `extractions`."*
   - Ô **Văn bản OCR hoá đơn** tự động điền nội dung hoá đơn mẫu.
3. Chọn phương pháp (`regex` hoặc `deepseek-fs`), bấm **Trích rút thông tin**.
4. **Kết quả kỳ vọng:**
   - Hiển thị 4 trường trích rút (`seller`, `address`, `date`, `total`), badge trạng thái (`VALID`), thông tin chuẩn hoá (`date_iso=2019-01-15`, `total_num=193`, `currency`).
   - Nút lưu bị khoá với nhãn **`Đã khoá lưu (Demo Dry-run)`** (kể cả nếu gọi trực tiếp API `/api/save` cho mẫu `test`, server cũng chặn trả về `HTTP 403`).

---

## Kịch bản 2: Hoá đơn mới, So sánh API vs Local & Human-in-the-loop

**Mục tiêu:** Trình diễn quy trình số hoá hoá đơn mới ngoài thực tế: tự động nhận diện ngôn ngữ, kiểm tra lỗi ngữ nghĩa, sửa tay (Human-in-the-loop) và lưu vào CSDL mà vẫn giữ nguyên bản gốc của mô hình.

### 2A. Mẫu hoá đơn tiếng Việt chuẩn (`VALID`)
1. Bấm **Chuyển sang tài liệu mới** (hoặc **Xoá trắng**). Có thể bấm **Xem trước ảnh (.jpg/.png)** để mở ảnh hoá đơn song song, hoặc **Tải file .txt**.
2. Dán đoạn text sau vào ô **Văn bản OCR hoá đơn**:
   ```text
   SIÊU THỊ MINIMART HÀ NỘI
   123 Lê Lợi, Hoàn Kiếm, Hà Nội
   Ngày: 15/05/2021 14:30
   Tổng cộng: 150.000đ
   ```
3. Chọn chế độ chạy:
   - **So sánh API vs Local (DeepSeek FS vs Qwen2.5-3B)** *(nếu có cả API và Ollama)*, hoặc
   - **Đơn lẻ** → `deepseek-fs` / `regex`.
4. Bấm **Trích rút thông tin** (hệ thống tạo job bất đồng bộ `< 200 ms` và cập nhật qua polling, không treo trình duyệt).
5. **Thao tác Human-in-the-loop:**
   - Sửa tay ô `seller` thành `SIÊU THỊ MINIMART HÀ NỘI (ĐÃ DUYỆT)`.
   - Bấm **Lưu vào CSDL**.
6. **Kết quả kỳ vọng:**
   - Thông báo `Đã lưu (custom/..., đã duyệt sửa tay)`.
   - Tài liệu được lưu với `dataset = 'custom'`, `split = 'user'`; kết quả gốc của mô hình giữ nguyên, phần chỉnh sửa lưu riêng ở `final_seller` với `reviewed = 1`.

### 2B. Mẫu cố tình gây lỗi dữ liệu (`INVALID` / `WARNING`)
1. Dán đoạn text có lỗi ngày lịch bất hợp lệ (`30/02/2021`) và lỗi OCR lẫn chữ cái trong số tiền (`B.150.000đ`):
   ```text
   CỬA HÀNG TẠP HOÁ ABC
   45 Giải Phóng, Hà Nội
   Ngày: 30/02/2021
   Tổng thanh toán: B.150.000đ
   ```
2. Bấm **Trích rút thông tin**.
3. **Kết quả kỳ vọng:** Bộ Validator Tầng 3 gắn badge **`INVALID`** kèm danh sách mã cảnh báo `INVALID_DATE`, `INVALID_TOTAL_OCR` để nhân viên kế toán kiểm tra và sửa lại trước khi lưu.

---

## Kịch bản 3: Cơ chế chịu lỗi & Fallback tự động (Fault Tolerance)

**Mục tiêu:** Chứng minh hệ thống không bị sập khi mất kết nối API hoặc dịch vụ Ollama local chưa bật.

1. Bật công tắc **Bật Fallback tự động (API → Qwen-3B → Regex)** và **Tự sửa JSON lỗi**.
2. Tạm tắt Ollama (hoặc dùng API key không hợp lệ trong môi trường test), chọn phương pháp `deepseek-fs` (hoặc `qwen2.5-3b`).
3. Dán hoá đơn hợp lệ ở Kịch bản 2A và bấm **Trích rút thông tin**.
4. **Kết quả kỳ vọng:**
   - Hệ thống không crash, tự động chuyển xuống phương pháp dự phòng (`qwen2.5-3b` hoặc `regex`).
   - Thẻ kết quả hiển thị badge **`Fallback → regex`** (ghi rõ `requested_method` vs `actual_method` và `fallback_from`).
   - Lỗi của bước thất bại được ghi nhận vào bảng `extraction_errors` trong `invoices.db`.

---

## Kịch bản 4: Tra cứu CSDL, Thống kê đa tiền tệ & Xuất file (Tab 2)

**Mục tiêu:** Trình diễn khả năng quản lý, đối soát tài chính và xuất dữ liệu sang Excel/ERP.

1. Chuyển sang **Tab 2 – Tra cứu & Quản lý CSDL**.
2. Thử các bộ lọc:
   - Chọn `dataset = custom (người dùng)` → bấm **Lọc dữ liệu** → thấy ngay hoá đơn vừa lưu ở Kịch bản 2 có dấu `✓` (đã duyệt sửa tay).
   - Chọn `validation_status = invalid` → xem các hoá đơn bị cảnh báo ngày/tiền trên toàn bộ dữ liệu.
   - Lọc theo khoảng ngày (`date_iso`), khoảng tiền (`total_num`), hoặc loại tiền tệ (`VND` / `MYR`).
3. **Quan sát thanh thống kê:** Hiển thị tổng số bản ghi, độ trễ trung bình và **`SUM(total_num)` tách riêng theo từng `currency`** (không cộng gộp `VND` với `MYR`).
4. Bấm **Xuất JSON** hoặc **Xuất CSV** để tải file kết quả lọc về máy.

---

## Kịch bản 5: Kiểm chứng nhanh bằng CLI (Dành cho đánh giá kỹ thuật)

Chạy các lệnh sau để kiểm chứng nhanh độ chính xác benchmark, hiệu quả bộ Validator và bộ test tự động:

```powershell
# 1. Bảng điểm P/R/F1 kèm Bootstrap CI 95% (xác nhận số liệu benchmark giữ nguyên 100%)
.\.venv\Scripts\python.exe src/evaluate.py --ci

# 2. Đánh giá định lượng bộ Validator trên 2.735 bản ghi M0–M4 (Precision, Recall, False Alarm Rate)
.\.venv\Scripts\python.exe src/eval_validator.py

# 3. Chạy toàn bộ 22 test tự động (Validator, DB Migration, Fault Tolerance, Statistics, Web API E2E)
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
