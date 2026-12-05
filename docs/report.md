**[TÊN TRƯỜNG] [TÊN KHOA / VIỆN]** 

**BÁO CÁO BÀI TẬP LỚN MÔN: XỬ LÝ NGÔN NGỮ TỰ NHIÊN** 

ĐỀ TÀI 

**TRÍCH RÚT THÔNG TIN TỪ TÀI LIỆU → JSON/CSDL** 

Áp dụng cho hoá đơn bán lẻ tiếng Anh (SROIE) và tiếng Việt (MC-OCR), so sánh API mô hình ngôn ngữ lớn với mô hình công khai (public model) 

**Giảng viên hướng dẫn:** [Họ tên giảng viên] **Sinh viên thực hiện:** [Họ tên] – [MSSV] **Lớp:** [Mã lớp] 

[Địa điểm], tháng 11 năm 2026 

1 

# **MỤC LỤC** 

|TÓM TẮT.......................................................................................................................4|
|---|
|CHƯƠNG 1. GIỚI THIỆU.............................................................................................5|
|1.1. Bối cảnh................................................................................................................5<br>|
|1.2. Phát biểu bài toán.................................................................................................5|
|1.3. Mục tiêu và phạm vi.............................................................................................5|
|1.4. Đóng góp chính....................................................................................................6|
|CHƯƠNG 2. CƠ SỞ LÝ THUYẾT................................................................................7|
|2.1. Trích rút thông tin................................................................................................7|
|2.2. Các hướng tiếp cận...............................................................................................7|
|2.3. Học trong ngữ cảnh: zero-shot và few-shot.........................................................7|
|2.4. Đầu ra có cấu trúc (structured output)..................................................................7|
|2.5. Độ đo đánh giá.....................................................................................................8|
|CHƯƠNG 3. DỮ LIỆU..................................................................................................9|
|3.1. SROIE (tiếng Anh)...............................................................................................9|
|3.2. MC-OCR 2021 (tiếng Việt)..................................................................................9|
|3.3. Vấn đề text OCR của MC-OCR và cách giải quyết.............................................9|
|3.4. Lược đồ chung và thống kê..................................................................................9|
|CHƯƠNG 4. PHƯƠNG PHÁP VÀ HỆ THỐNG........................................................11|
|4.1. Kiến trúc tổng thể...............................................................................................11|
|4.2. Các phương pháp so sánh...................................................................................11|
|4.3. Lược đồ JSON....................................................................................................12|
|4.4. Cơ sở dữ liệu SQLite..........................................................................................12|
|CHƯƠNG 5. THỰC NGHIỆM VÀ KẾT QUẢ...........................................................14|
|5.1. Cấu hình thực nghiệm........................................................................................14|
|5.2. Kết quả tổng thể.................................................................................................14|
|5.3. Kết quả theo từng trường...................................................................................15|
|5.4. API so với mô hình công khai............................................................................16|
|5.5. Kiểm định thống kê, Tập con sạch MC-OCR & Đánh giá bộ Validator..........16|
|5.6. Zero-shot so với few-shot...................................................................................17|
|5.7. Tiếng Anh so với tiếng Việt...............................................................................17|
|CHƯƠNG 6. PHÂN TÍCH LỖI....................................................................................18|
|6.1. Các nhóm lỗi chính............................................................................................18|
|6.2. Một lỗi của chính hệ thống đánh giá..................................................................19|
|CHƯƠNG 7. THÁCH THỨC KHI TRIỂN KHAI THỰC TẾ.....................................20|
|CHƯƠNG 8. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN..............................................21|
|8.1. Kết luận..............................................................................................................21|



2 

|8.2. Hướng phát triển.................................................................................................21|
|---|
|TÀI LIỆU THAM KHẢO.............................................................................................22|
|PHỤ LỤC......................................................................................................................23|
|A. System prompt dùng chung cho M1–M4.............................................................23|
|B. Cấu trúc mã nguồn và cách chạy..........................................................................23|



_(Nếu mục lục trống: trong Word nhấn chuột phải vào mục lục → Update Field → Update entire table.)_ 

3 

# **TÓM TẮT** 

Báo cáo trình bày một hệ thống **trích rút thông tin** (Information Extraction – IE) từ văn bản OCR của hoá đơn bán lẻ, chuyển thành **JSON** theo một lược đồ thống nhất gồm bốn trường _seller_ (người bán), _address_ (địa chỉ), _date_ (ngày) và _total_ (tổng tiền), sau đó lưu vào cơ sở dữ liệu **SQLite** . Hệ thống được thử nghiệm trên hai bộ dữ liệu công khai: **SROIE** (hoá đơn tiếng Anh, 347 hoá đơn kiểm thử) và **MC-OCR 2021** (hoá đơn tiếng Việt, 200 hoá đơn kiểm thử). 

Năm phương pháp được so sánh trên cùng một quy trình: (M0) luật/regex làm baseline; (M1, M2) mô hình ngôn ngữ lớn gọi qua **API DeepSeek** ở chế độ zero-shot và few-shot; (M3, M4) **mô hình công khai Qwen2.5** 3B và 7B chạy cục bộ bằng Ollama (CPU laptop và GPU Colab). Mọi mô hình ngôn ngữ dùng chung một prompt và một JSON Schema. 

Kết quả: DeepSeek few-shot đạt Macro-F1 cao nhất trên cả hai bộ (92.0% trên SROIE và 69.6% trên MC-OCR), vượt baseline regex lần lượt 23.2 và 21.1 điểm. Mô hình công khai Qwen2.5-7B đạt 88.4% trên SROIE – gần bằng API zero-shot (88.9%) – trong khi dữ liệu không rời khỏi máy chủ của người dùng. Tiếng Việt khó hơn rõ rệt do lỗi OCR, quy ước gán nhãn và nhiễu nhãn của MC-OCR. Báo cáo cũng phân tích lỗi chi tiết và ghi lại các thách thức thực tế khi dùng API miễn phí (giới hạn lượt gọi/ngày, bộ lọc an toàn, lỗi mạng). 

**Từ khoá:** trích rút thông tin, hoá đơn, OCR, LLM, structured output, JSON Schema, few-shot, Qwen2.5, DeepSeek, SROIE, MC-OCR. 

4 

# **CHƯƠNG 1. GIỚI THIỆU** 

## **1.1. Bối cảnh** 

Trong doanh nghiệp, một lượng lớn thông tin nằm trong tài liệu phi cấu trúc: hoá đơn, biên lai, hợp đồng, CV, công văn… Để máy tính có thể tìm kiếm, thống kê hay đối soát, các thông tin này phải được chuyển sang dạng có cấu trúc như bản ghi trong cơ sở dữ liệu hoặc JSON. Việc nhập liệu thủ công tốn thời gian và dễ sai, vì vậy tự động hoá bằng xử lý ngôn ngữ tự nhiên (NLP) là nhu cầu thực tế, ví dụ trong quản lý chi tiêu, kế toán hoặc hoàn tiền công tác phí. 

Sự xuất hiện của các mô hình ngôn ngữ lớn (LLM) làm thay đổi cách giải bài toán này: thay vì huấn luyện một mô hình riêng cho từng loại tài liệu, ta có thể mô tả yêu cầu bằng ngôn ngữ tự nhiên và yêu cầu mô hình trả về JSON. Câu hỏi đặt ra cho người triển khai là nên **gọi API của nhà cung cấp** hay **tự chạy mô hình công khai (public/openweight)** , và mỗi lựa chọn đánh đổi chất lượng, tốc độ, chi phí, quyền riêng tư như thế nào. 

## **1.2. Phát biểu bài toán** 

**Đầu vào:** văn bản OCR của một hoá đơn bán lẻ (tiếng Anh hoặc tiếng Việt), gồm các dòng chữ theo thứ tự từ trên xuống, có thể chứa lỗi nhận dạng ký tự. 

**Đầu ra:** một đối tượng JSON theo lược đồ cố định gồm bốn trường, mỗi trường là chuỗi hoặc `null` nếu không có trong văn bản, và được lưu thành một bản ghi trong cơ sở dữ liệu SQLite: 

```
{ "seller": "MINIMART ANAN",
  "address": "Chợ Sủi Phú Thị Gia Lâm",
  "date": "11/08/2020 08:06",
  "total": "74,000" }
```

## **1.3. Mục tiêu và phạm vi** 

- Xây dựng quy trình đầy đủ: dữ liệu → text OCR → trích rút → kiểm tra JSON → lưu SQLite → đánh giá. 

- Cài đặt và so sánh **API** (DeepSeek) với **mô hình công khai** (Qwen2.5-3B/7B), kèm baseline dựa trên luật. 

- Đánh giá trên **hai ngôn ngữ** (tiếng Anh – SROIE, tiếng Việt – MC-OCR) với cùng lược đồ và cùng độ đo. 

- Phân tích lỗi và rút ra khuyến nghị khi triển khai thực tế. 

Phạm vi: chỉ xử lý **văn bản** OCR (không dùng thông tin bố cục/ảnh làm đầu vào cho mô hình), bốn trường thông tin, không huấn luyện lại (fine-tune) mô hình. Phần 

5 

cứng là laptop ThinkPad T480s (Intel Core i5 thế hệ 8, 16 GB RAM, không có GPU rời) và Google Colab (GPU T4) miễn phí. 

## **1.4. Đóng góp chính** 

- Một lược đồ JSON và một prompt dùng chung cho hai bộ dữ liệu khác ngôn ngữ. 

- Bổ sung text OCR đầy đủ cho MC-OCR bằng VietOCR (dataset trên Kaggle chỉ có text của các trường đã gán nhãn, ~49% ô chữ bị rỗng). 

- Bảng so sánh định lượng 5 phương pháp × 2 bộ dữ liệu × 4 trường, kèm thời gian xử lý, số token và tỉ lệ JSON hợp lệ. 

- Phân loại lỗi và ghi nhận các vấn đề thực tế khi dùng API miễn phí. 

6 

# **CHƯƠNG 2. CƠ SỞ LÝ THUYẾT** 

## **2.1. Trích rút thông tin** 

Trích rút thông tin là nhiệm vụ tự động rút ra dữ liệu có cấu trúc từ văn bản phi cấu trúc. Các bài toán con điển hình gồm: **nhận dạng thực thể có tên** (NER – tìm và phân loại các cụm từ như tên người, tổ chức, ngày tháng, số tiền), **trích rút quan hệ** (quan hệ giữa các thực thể), **trích rút sự kiện** , và **điền khe thông tin** (slot filling) – điền các trường của một biểu mẫu định sẵn. Với tài liệu như hoá đơn, bài toán thường được gọi là **Key Information Extraction (KIE)** : cho trước danh sách khoá (seller, date, total…), tìm giá trị tương ứng. Đề tài này thuộc dạng KIE/slot filling. 

## **2.2. Các hướng tiếp cận** 

**Dựa trên luật (rule-based):** dùng biểu thức chính quy và từ khoá ("TOTAL", "Tổng cộng"…). Ưu điểm là nhanh, dễ giải thích, không cần dữ liệu huấn luyện; nhược điểm là khó bao quát các biến thể định dạng và dễ vỡ khi gặp mẫu mới. 

**Học máy có giám sát:** gán nhãn chuỗi (BIO) với CRF, BiLSTM-CRF, hoặc mô hình Transformer như BERT/PhoBERT; với tài liệu có bố cục, các mô hình đa phương thức như LayoutLM kết hợp vị trí chữ và ảnh. Cách này cho độ chính xác cao nhưng cần dữ liệu gán nhãn và huấn luyện riêng cho từng loại tài liệu. 

**Mô hình ngôn ngữ lớn (LLM):** mô hình được huấn luyện trước trên lượng văn bản rất lớn có khả năng làm theo chỉ dẫn. Ta mô tả các trường cần lấy trong prompt và yêu cầu mô hình sinh JSON. Không cần huấn luyện lại, dễ mở rộng sang trường hoặc loại tài liệu mới, nhưng tốn tài nguyên tính toán và có nguy cơ "bịa" (hallucination). 

## **2.3. Học trong ngữ cảnh: zero-shot và few-shot** 

Với **zero-shot** , mô hình chỉ nhận mô tả nhiệm vụ. Với **few-shot** (in-context learning), prompt có thêm một vài cặp ví dụ (đầu vào → đầu ra mong muốn) để mô hình bắt chước quy ước. Few-shot đặc biệt hữu ích khi bộ dữ liệu có quy ước gán nhãn riêng, ví dụ SROIE không tính mã số đăng ký công ty vào tên người bán. Đổi lại, prompt dài hơn nên tốn token và thời gian hơn. 

## **2.4. Đầu ra có cấu trúc (structured output)** 

Để đầu ra luôn là JSON hợp lệ, có hai cơ chế: (1) **JSON mode** – mô hình được buộc sinh JSON hợp lệ về cú pháp nhưng không bảo đảm đúng các khoá; (2) **ràng buộc theo JSON Schema** (constrained decoding) – bộ giải mã chỉ cho phép các token tạo ra JSON đúng lược đồ. Ollama hỗ trợ cơ chế (2) qua tham số `format` ; API DeepSeek hỗ trợ cơ chế (1). Trong cả hai trường hợp, hệ thống vẫn kiểm tra lại đầu ra trước khi ghi vào cơ sở dữ liệu. 

7 

## **2.5. Độ đo đánh giá** 

Với mỗi trường, giá trị dự đoán và giá trị chuẩn (gold) được **chuẩn hoá** trước khi so sánh: chữ thường, chuẩn Unicode NFC, bỏ dấu câu và khoảng trắng (seller, address); đưa ngày về dạng YYYY-MM-DD; đưa số tiền về số thực (hiểu được cả "12.500đ" và "1,234.50"). Một dự đoán đúng khi trùng khớp hoàn toàn sau chuẩn hoá (exact match). Ta tính: 

- **Precision** = số dự đoán đúng / số dự đoán khác rỗng; 

- **Recall** = số dự đoán đúng / số giá trị gold khác rỗng; 

- **F1** = 2·P·R / (P + R); **Macro-F1** là trung bình F1 của bốn trường. 

Ngoài ra, **soft F1** chấp nhận seller/address có độ tương đồng chuỗi (rapidfuzz ratio) ≥ 90% – phản ánh các trường hợp chỉ sai vài ký tự do OCR. Các chỉ số phụ gồm tỉ lệ JSON hợp lệ, thời gian xử lý trung vị mỗi hoá đơn và số token. 

8 

# **CHƯƠNG 3. DỮ LIỆU** 

## **3.1. SROIE (tiếng Anh)** 

SROIE (Scanned Receipts OCR and Information Extraction) là bộ dữ liệu của cuộc thi ICDAR 2019 gồm ảnh hoá đơn bán lẻ ở Malaysia. Mỗi hoá đơn có file vị trí và nội dung từng dòng chữ (đã được kiểm tra thủ công) và file nhãn JSON cho bốn trường company, address, date, total. Chúng tôi dùng bản trên Kaggle ( `urbikn/sroiedatasetv2` ) với 626 hoá đơn train và 347 hoá đơn test. 

## **3.2. MC-OCR 2021 (tiếng Việt)** 

MC-OCR là bộ dữ liệu của cuộc thi RIVF 2021 gồm ảnh chụp hoá đơn bán lẻ tại Việt Nam (siêu thị, cửa hàng tiện lợi, quán cà phê…), gán nhãn bốn trường SELLER, ADDRESS, TIMESTAMP, TOTAL_COST. Chúng tôi dùng bản trên Kaggle ( `domixi1989/vietnamese-receipts-mc-ocr-2021` ). Tập test công khai của cuộc thi không có nhãn, vì vậy tập train có nhãn (1.155 ảnh) được chia ngẫu nhiên (seed 42) thành 200 hoá đơn test và phần còn lại làm nguồn ví dụ few-shot. 

## **3.3. Vấn đề text OCR của MC-OCR và cách giải quyết** 

Khác với SROIE, MC-OCR **không cung cấp text OCR đầy đủ** cho từng hoá đơn. Kiểm tra cho thấy: file CSV chỉ chứa text của các trường đáp án (dùng làm đầu vào sẽ "lộ đáp án"); file `kie_data` có đủ vị trí các ô chữ nhưng **49,1% ô có nội dung rỗng** , và tỉ lệ rỗng ở chính các ô cần trích rất cao (TIMESTAMP 37%, TOTAL_COST 38%, ADDRESS 61%, SELLER 32%). 

Giải pháp: giữ nguyên **vị trí các ô chữ** do dataset cung cấp, cắt ảnh theo từng ô và dùng **VietOCR** (mô hình công khai VGG-Transformer cho tiếng Việt) để nhận dạng lại **toàn bộ** các ô, chạy trên GPU của Google Colab. Các dòng được sắp xếp theo toạ độ (trên → dưới, trái → phải) để tạo văn bản đầu vào. Vì vậy text MC-OCR là **text OCR máy** có lỗi thật (sai dấu, nhầm "0"/"B"…), trong khi text SROIE gần như sạch – đây là một nguyên nhân quan trọng của chênh lệch kết quả giữa hai bộ. 

## **3.4. Lược đồ chung và thống kê** 

Hai bộ dữ liệu có cùng bốn trường nên có thể dùng chung lược đồ: company/SELLER → `seller` , address/ADDRESS → `address` , date/TIMESTAMP → `date` , total/TOTAL_COST → `total` . Với MC-OCR, nhãn TOTAL_COST gồm cả chữ "Tổng tiền:" lẫn con số; chúng tôi chỉ giữ phần là số tiền. Bảng 3.1 tóm tắt thống kê. 

9 

|**Thuộc tính**|**SROIE**|**MC-OCR**|
|---|---|---|
|Ngôn ngữ|Tiếng Anh (Malaysia)|Tiếng Việt|
|Tổng số hoá đơn dùng|973|1151|
|Tập train / test|626 / 347 (chia sẵn)|951 / 200 (tự chia, seed 42)|
|Số từ TB / hoá đơn|115.2|99.8|
|Số dòng TB / hoá đơn|31.3|23.2|
|Nguồn text OCR|Có sẵn (đã được người kiểm<br>tra)|Tự chạy VietOCR trên Colab|
|Tập test có nhãn đủ 4 trường|347/347|seller 183, address 183, date 189,<br>total 170 / 200|



_Bảng 3.1. Thống kê hai bộ dữ liệu sau tiền xử lý_ 

Lưu ý về chất lượng nhãn: nhãn SROIE đã được sửa lỗi OCR (ví dụ text OCR "SDN BND" nhưng nhãn là "SDN BHD"), nên kể cả khi chép đúng nguyên văn từ text vẫn có thể bị chấm sai; trước khi chạy mô hình, giá trị gold xuất hiện nguyên văn trong text ở 98% (seller), 86% (address), 99% (date) và 99,8% (total) số hoá đơn. Nhãn MCOCR có quy ước riêng (ví dụ hoá đơn VinMart được gán seller là "VinCommerce") và có một phần nhãn nhiễu (xem Chương 6). 

10 

# **CHƯƠNG 4. PHƯƠNG PHÁP VÀ HỆ THỐNG** 

## **4.1. Kiến trúc tổng thể** 

Hệ thống được viết bằng Python, gồm các module: đọc và chuẩn hoá dữ liệu ( `load_data.py` ), các bộ trích rút ( `extractors/` ), chuẩn hoá giá trị ( `normalize.py` ), cơ sở dữ liệu ( `db.py` ), chạy thí nghiệm ( `run_experiment.py` ) và đánh giá ( `evaluate.py` , `analyze.py` ). Hình 4.1 mô tả luồng xử lý. 



<!-- Start of picture text -->
Anh hoa don >| Text OCR >| Trich rat >| Kiém tra JSON, >| SQLite > Banh gid<br>(SROIE/ Mc-ocR) (c6 sn / VietOCR) Mo-Ma + chun hoa invoices.db PUR/FA<br>‘API: DeepSeek (M1, M2)<br>Model pubic:Baseline:Gwen2.5Regex38/78 (MO)(M3, M4)<br><!-- End of picture text -->

_Hình 4.1. Quy trình trích rút thông tin từ hoá đơn vào cơ sở dữ liệu_ 

## **4.2. Các phương pháp so sánh** 

|**Mã**|**Phương pháp**|**Loại**|**Chạy ở đâu**|**Ràng buộc đầu**<br>**ra**|
|---|---|---|---|---|
|M0|Regex + heuristic|Baseline (luật)|Laptop|–|
|M1|DeepSeek (deepseek-chat),<br>zero-shot|API trả phí|Máy chủ DeepSeek|JSON mode|
|M2|DeepSeek, few-shot (2 ví dụ)|API trả phí|Máy chủ DeepSeek|JSON mode|
|M3|Qwen2.5-3B-Instruct (Q4)|Model public|Laptop, CPU<br>(Ollama)|JSON Schema|
|M4|Qwen2.5-7B-Instruct (Q4)|Model public|Colab GPU T4<br>(Ollama)|JSON Schema|



_Bảng 4.1. Năm phương pháp trong thực nghiệm_ 

### **_M0 – Baseline dựa trên luật_** 

Ngày: biểu thức chính quy cho các dạng dd/mm/yyyy, yyyy-mm-dd, "25 Dec 2018". Tổng tiền: duyệt từ cuối hoá đơn lên, tìm dòng chứa từ khoá theo thứ tự ưu tiên ("ROUNDED TOTAL", "GRAND TOTAL", "TOTAL"; "Tổng cộng", "Thanh toán", "Tổng tiền"…), bỏ qua "SUBTOTAL"/"Tạm tính", lấy số cuối cùng. Người bán: dòng đầu chứa từ gợi ý (SDN BHD, CÔNG TY, SIÊU THỊ…) hoặc dòng đầu có đủ chữ cái. Địa chỉ: các dòng ngay sau tên người bán có chứa số hoặc từ chỉ địa chỉ (JALAN, ĐƯỜNG, PHƯỜNG…), dừng khi gặp TEL/GST/MST. 

11 

### **_M1–M4 – Mô hình ngôn ngữ_** 

Tất cả các mô hình ngôn ngữ dùng **cùng một system prompt** (Phụ lục A), cùng định dạng đầu vào và cùng lược đồ JSON; nhiệt độ (temperature) = 0 để kết quả ổn định. Few-shot (M2) thêm 2 hoá đơn mẫu lấy cố định từ tập train của cùng bộ dữ liệu (có đủ 4 trường, độ dài < 1.200 ký tự) dưới dạng các lượt hội thoại người dùng → trợ lý. 

**API (M1, M2):** gọi REST tới `api.deepseek.com` (chuẩn OpenAI) với `response_format = json_object` . **Model public (M3, M4):** chạy bằng **Ollama** với tham số `format` là JSON Schema, nên bộ giải mã chỉ sinh JSON đúng lược đồ. M3 chạy trên CPU của laptop; M4 chạy trên GPU T4 của Colab với đúng file prompt đó ( `llm.py` ) rồi nhập kết quả về cơ sở dữ liệu. 

## **4.3. Lược đồ JSON** 

```
{ "type": "object",
  "properties": {
    "seller":  {"type": ["string","null"], "description": "Tên cửa hàng /
công ty bán hàng"},
    "address": {"type": ["string","null"], "description": "Địa chỉ người
bán"},
    "date":    {"type": ["string","null"], "description": "Ngày (và giờ) in
trên hoá đơn"},
    "total":   {"type": ["string","null"], "description": "Tổng tiền phải
trả"} },
  "required": ["seller","address","date","total"] }
```

Các trường được giữ ở dạng chuỗi "như in trên hoá đơn" để tránh mô hình tự đổi định dạng; việc chuẩn hoá ngày/tiền được thực hiện bằng code ( `normalize.py` ), giúp kết quả nhất quán và kiểm soát được. Đầu ra của mô hình được kiểm tra: phải là JSON object, các khoá thiếu hoặc rỗng được chuyển thành `null` ; nếu không phân tích được, bản ghi được đánh dấu `valid_json = 0` . 

## **4.4. Cơ sở dữ liệu SQLite** 

Cơ sở dữ liệu `invoices.db` (chế độ WAL, có đánh chỉ mục cho `dataset/split`, `method`, `date_iso`, `total_num`, `currency`, `validation_status`) gồm **4 bảng**. Mọi phương pháp ghi vào cùng bảng `extractions`, nên việc đánh giá chỉ là một câu lệnh JOIN với bảng `gold`. Ràng buộc `UNIQUE(doc_id, method)` cho phép chạy lại thí nghiệm mà không gọi lại API cho các hoá đơn đã xử lý (cache), rất quan trọng khi bị gián đoạn mạng hoặc giới hạn lượt gọi. Ngoài ra, hệ thống còn lưu các trường chuẩn hoá (`date_iso`, `total_num`, `currency`), trạng thái kiểm tra (`validation_status`), thông tin sửa tay của người dùng (`final_*`, `reviewed`) và log lỗi vào bảng `extraction_errors`. 

```
-- Ví dụ truy vấn: các hoá đơn > 500.000đ của một cửa hàng, theo kết quả
DeepSeek few-shot
```

> `SELECT d.id, e.seller, e.date, e.total FROM extractions e JOIN documents d ON d.id = e.doc_id` 

```
WHERE e.method = 'deepseek-fs' AND d.dataset = 'mcocr' AND e.seller LIKE
'%Co.op%';
```

12 

|**Bảng**|**Các cột chính**|**Ý nghĩa**|
|---|---|---|
|documents|id, dataset, lang, split, image_path, raw_text|Hoá đơn và text OCR đầu vào|
|gold|doc_id, seller, address, date, total|Nhãn chuẩn của bộ dữ liệu|
|extractions|doc_id, method, model_version, seller,<br>address, date, total, final_*, reviewed,<br>date_iso, total_num, currency, validation_status,<br>raw_output, valid_json, latency_ms, tokens_in, tokens_out|Kết quả trích rút, bản sửa tay,<br>giá trị chuẩn hoá, chi phí và độ trễ|
|extraction_errors|doc_id, requested_method, actual_method,<br>error_type, error_message, created_at|Nhật ký lỗi & fallback khi gọi mô hình|



_Bảng 4.2. Lược đồ cơ sở dữ liệu_ 

13 

# **CHƯƠNG 5. THỰC NGHIỆM VÀ KẾT QUẢ** 

## **5.1. Cấu hình thực nghiệm** 

- Laptop: ThinkPad T480s, Intel Core i5 thế hệ 8, 16 GB RAM, không GPU rời, Windows 11; Python 3.12.3; Ollama 0.40 (Qwen2.5-3B bản lượng tử hoá Q4_K_M, khoảng 1,9 GB). 

- Google Colab: GPU T4 cho VietOCR (OCR MC-OCR) và Qwen2.5-7B (Q4, khoảng 4,7 GB). 

- API: DeepSeek `deepseek-chat` (API trả về phiên bản `deepseek-flash` ), temperature 0, max_tokens 600. 

- Tập test: 347 hoá đơn SROIE và 200 hoá đơn MC-OCR; mọi phương pháp chạy trên toàn bộ tập test. 

## **5.2. Kết quả tổng thể** 

Bảng 5.1 và 5.2 trình bày F1 (%) theo từng trường, Macro-F1 và soft Macro-F1; giá trị tốt nhất mỗi cột được in đậm. Hình 5.1 so sánh Macro-F1 giữa các phương pháp. 

|**Phương pháp**|**seller**|**address**|**date**|**total**|**Macro-F1**|**Soft**<br>**Macro-F1**|
|---|---|---|---|---|---|---|
|M0. Regex (luật)|64.0|56.5|90.3|64.4|68.8|72.9|
|M1. DeepSeek zero-shot|70.0|**88.8**|**99.1**|97.8|88.9|90.5|
|M2. DeepSeek few-shot|**81.8**|88.5|**99.1**|**98.6**|**92.0**|**93.9**|
|M3. Qwen2.5-3B (CPU)|65.7|68.9|**99.1**|90.6|81.1|86.5|
|M4. Qwen2.5-7B (Colab<br>GPU)|71.8|86.2|98.6|97.0|88.4|91.1|



_Bảng 5.1. Kết quả trên SROIE (tiếng Anh, 347 hoá đơn test)_ 

|**Phương pháp**|**seller**|**address**|**date**|**total**|**Macro-F1**|**Soft**<br>**Macro-F1**|
|---|---|---|---|---|---|---|
|M0. Regex (luật)|41.3|1.6|79.3|72.0|48.5|51.5|
|M1. DeepSeek zero-shot|65.3|21.9|88.3|84.1|64.9|74.4|
|M2. DeepSeek few-shot|**72.0**|**30.1**|**91.4**|**84.9**|**69.6**|**76.6**|
|M3. Qwen2.5-3B (CPU)|44.9|20.1|86.8|73.4|56.3|65.4|
|M4. Qwen2.5-7B (Colab<br>GPU)|52.7|21.9|88.5|84.1|61.8|70.3|



_Bảng 5.2. Kết quả trên MC-OCR (tiếng Việt, 200 hoá đơn test)_ 

14 



<!-- Start of picture text -->
100<br>—_— 88.4<br>80 814<br>_ 688 69.6<br>= ee) 618<br>~ 60 56.3<br>i<br>° 48.5<br>8<br>Ss 40<br>20<br>0<br>SROIE (EN) MC-OCR (VI)<br>mmm Regex (luat) mmm DeepSeek few-shot mim Qwen2.5-7B (Colab GPU)<br>MME DeepSeek zero-shot Ml Qwen2.5-3B (CPU)<br><!-- End of picture text -->

_Hình 5.1. Macro-F1 của 5 phương pháp trên hai bộ dữ liệu_ 

**Nhận xét chung.** Mọi phương pháp dùng LLM đều vượt baseline regex trên cả hai bộ. Trên SROIE, DeepSeek few-shot đạt 92.0%, cao hơn regex 23.2 điểm; cải thiện lớn nhất ở _total_ (64.4% → 98.6%) và _address_ (56.5% → 88.5%) – hai trường mà luật cứng khó xử lý vì nhiều biến thể (nhiều dòng TOTAL, địa chỉ trải trên nhiều dòng). Trường _date_ dễ nhất: các LLM đều đạt khoảng 99% trên SROIE. 

## **5.3. Kết quả theo từng trường** 



<!-- Start of picture text -->
SROIE (EN)<br>100<br>80<br>Si 60<br>i<br>40<br>20<br>0<br>seller address date total<br>mmm Regex (luat) mM DeepSeek zero-shot mm DeepSeck fow-shot lM Qwen2.5-3B (CPU) mmm Qwen2.5-7B (Colab GPU)<br><!-- End of picture text -->

_Hình 5.2. F1 theo trường trên SROIE_ 

15 



<!-- Start of picture text -->
MC-OCR (VI)<br>100<br>80<br>Si 60<br>i<br>40<br>20<br>0<br>seller address date total<br>mmm Regex (luat) mM DeepSeek zero-shot mm DeepSeck fow-shot lM Qwen2.5-3B (CPU) mmm Qwen2.5-7B (Colab GPU)<br><!-- End of picture text -->

_Hình 5.3. F1 theo trường trên MC-OCR_ 

Trên MC-OCR, _date_ (91.4%) và _total_ (84.9%) vẫn khá tốt, nhưng _address_ rất thấp với mọi phương pháp (tối đa 30.1%). Soft F1 của address cao hơn nhiều (DeepSeek fewshot: 54.1%), cho thấy một phần đáng kể lỗi (44 trường hợp với DeepSeek few-shot) chỉ là **sai vài ký tự do OCR** ("Cảm Phà" thay vì "Cẩm Phả"); phần còn lại chủ yếu do khác quy ước gán nhãn (nhãn gộp cả tên chi nhánh, tiền tố "Đc:") hoặc chọn thiếu/thừa dòng địa chỉ. 

## **5.4. API so với mô hình công khai** 

|**Tiêu chí**|**M1/M2 DeepSeek (API)**|**M3 Qwen2.5-3B**<br>**(CPU)**|**M4 Qwen2.5-7B**<br>**(GPU)**|
|---|---|---|---|
|Macro-F1 SROIE|88.9 / 92.0|81.1|88.4|
|Macro-F1 MC-OCR|64.9 / 69.6|56.3|61.8|
|Thời gian trung vị /<br>hoá đơn|~1.0 s|~23 s|~3.7 s|
|Token vào / ra TB|516 / 72 (zero-shot); 1518 /<br>71 (few-shot)|546 / 94|546 / 89|
|JSON hợp lệ|100%|100%|100%|
|Chi phí|Trả theo token (~$0.22 / 5.550 VNĐ cho 1.000 hoá đơn zero-shot; ~$0.49 / 12.394 VNĐ cho 1.000 hoá đơn few-shot; tổng ~$0.39 cho 1.094 lần gọi)|Miễn phí (điện năng,<br>laptop)|Miễn phí (Colab)|
|Quyền riêng tư|Hoá đơn gửi ra máy chủ bên<br>thứ ba|Dữ liệu ở trên máy|Dữ liệu ở trên máy chủ<br>tự quản lý|
|Phụ thuộc|Mạng, số dư tài khoản, chính<br>sách nhà cung cấp|Phần cứng cục bộ|Cần GPU|



_Bảng 5.3. So sánh API và mô hình công khai_

## **5.5. Kiểm định thống kê, Tập con sạch MC-OCR & Đánh giá bộ Validator**

- **Bootstrap CI 95% & Kiểm định cặp (Paired Bootstrap 2.000 lần / McNemar):** Trên SROIE, cặp sát điểm `deepseek-zs` (88.9%, CI95 [87.2, 90.5]) và `qwen2.5-7b` (88.4%, CI95 [86.7, 89.9]) có chênh lệch `+0.58%` với `p_boot = 0.3600` (`p_mcnemar = 0.3711`) — tức **chưa có sự khác biệt có ý nghĩa thống kê**. Ngược lại, lợi ích của few-shot (`deepseek-fs` vs `deepseek-zs`: `+3.06%` SROIE, `+4.69%` MC-OCR) và kích thước mô hình (`qwen2.5-7b` vs `qwen2.5-3b`: `+7.28%` SROIE, `+5.53%` MC-OCR) đều đạt ý nghĩa thống kê (`p_boot < 0.001`).
- **Tập con "sạch" MC-OCR (147/200 mẫu):** Sau khi loại 49 mẫu thiếu nhãn gold và 5 mẫu có ngày gold bất hợp lệ, Macro-F1 của `deepseek-fs` tăng từ `69.6%` lên **`74.8%`** (`date` đạt `97.6%`, `total` đạt `91.2%`); `qwen2.5-7b` tăng từ `61.8%` lên **`66.8%`**. Hai chuỗi cửa hàng lớn là `VinCommerce` (63/200) và `MINIMART ANAN` (53/200) chiếm **58%** tập test (`deepseek-fs` đạt `92.0%` trên `MINIMART ANAN`, `65.9%` trên `VinCommerce` và `56.7%` trên nhóm `Other`).
- **Đánh giá định lượng bộ Validator đa tầng (`eval_validator.py` trên 2.735 bản ghi M0–M4):** Phát hiện 213 bản ghi có cảnh báo/lỗi (`invalid`: 177, `warning`: 36), đạt **Precision = 76.53%**, **False Alarm Rate = 3.71%**, **Recall = 11.74%**. Các luật bắt lỗi đặc thù như `ADDRESS_NOT_IN_TEXT` (24/24 – 100%), `SELLER_NOT_IN_TEXT` (3/3 – 100%) và `INVALID_DATE` (95/97 – 97.9%) đạt độ chính xác rất cao. 

16 



<!-- Start of picture text -->
@ DeerSeek few-shot  SROIE *SROIE = MC-OCR<br>90 DeepSeek zero-shot -SROIE @ @ 0725-78 -SROIE<br>85<br>Qwen2.5-38 -SROIE<br>= 80 e<br>2<br>i 75<br>2<br>8<br>$70 a DeepSeek few-shot  MC-OCR<br>65 + DeepSeck zero-shot-MC-OCR fl<br>a Qwen2.5-78 -MC-OCR<br>60<br>55 Qwen2.5-38 -MC-OCR<br>Ld<br>10° 10'<br>Thoi gian xr ly trung vi / hoa don (giay, thang log)<br><!-- End of picture text -->

_Hình 5.4. Đánh đổi giữa chất lượng (Macro-F1) và thời gian xử lý_ 

API cho chất lượng cao nhất và nhanh nhất (khoảng 1 giây/hoá đơn), không cần phần cứng mạnh. Mô hình công khai 7B trên GPU đạt chất lượng **gần bằng API zeroshot** trên SROIE (88.4% so với 88.9%) và giữ dữ liệu trong hạ tầng của người dùng – phù hợp với hoá đơn chứa thông tin nhạy cảm. Mô hình 3B chạy được trên laptop không GPU nhưng chậm (~23 giây/hoá đơn) và kém hơn rõ rệt ở seller/address. Nhờ ràng buộc theo JSON Schema (Ollama) và JSON mode (DeepSeek), **100% đầu ra là JSON hợp lệ** ở mọi mô hình. 

## **5.6. Zero-shot so với few-shot** 

Thêm hai ví dụ (few-shot) tăng Macro-F1 của DeepSeek từ 88.9% lên 92.0% (SROIE) và từ 64.9% lên 69.6% (MC-OCR). Mức tăng tập trung ở _seller_ : SROIE 70.0% → 81.8%, MC-OCR 65.3% → 72.0%. Lý do: ví dụ giúp mô hình học **quy ước gán nhãn** của từng bộ dữ liệu (SROIE bỏ mã số đăng ký công ty như "(519537-X)"; MCOCR dùng tên pháp nhân). Chi phí là số token đầu vào tăng khoảng 2.9 lần (516 → 1518 token/hoá đơn). 

## **5.7. Tiếng Anh so với tiếng Việt** 

Cùng một phương pháp, kết quả trên MC-OCR thấp hơn SROIE khoảng 20–27 điểm Macro-F1. Nguyên nhân chính không nằm ở khả năng hiểu tiếng Việt của mô hình mà ở **dữ liệu** : (1) text MC-OCR là OCR máy, có lỗi dấu và ký tự, trong khi so sánh exact match đòi hỏi khớp từng ký tự với nhãn đã được người sửa; (2) quy ước gán nhãn đặc thù (VinCommerce, gộp chữ logo vào tên); (3) nhiễu nhãn (Chương 6); (4) ảnh chụp bằng điện thoại, nghiêng, mờ. Soft Macro-F1 thu hẹp khoảng cách (DeepSeek few-shot: 76.6% so với 93.9%). 

17 

**CHƯƠNG 6. PHÂN TÍCH LỖI** 

Mỗi dự đoán sai được phân vào một trong các loại: **near-match** (seller/address giống ≥ 90%, chỉ sai vài ký tự), **partial** (dự đoán chứa gold hoặc ngược lại – thừa/thiếu một phần), **wrong** (sai hẳn), **missed** (bỏ sót – trả null dù có gold). Bảng 6.1 thống kê cho hai mô hình tốt nhất mỗi nhóm. 

|**Mô hình · bộ dữ liệu**|**seller**|**address**|**date**|**total**|
|---|---|---|---|---|
|DeepSeek few-shot · SROIE|4 / 44 / 15 / 0|22 / 18 / 0 / 0|0 / 1 / 2 / 0|0 / 0 / 5 / 0|
|Qwen2.5-7B · SROIE|14 / 63 / 21 / 0|24 / 20 / 4 / 0|0 / 1 / 4 / 0|0 / 0 / 10 / 1|
|DeepSeek few-shot · MC-OCR|8 / 11 / 28 / 0|44 / 21 / 60 / 3|0 / 1 / 12 / 1|0 / 3 / 14 / 1|
|Qwen2.5-7B · MC-OCR|10 / 40 / 32 / 0|52 / 3 / 83 / 5|0 / 1 / 17 / 1|0 / 3 / 15 / 1|



_Bảng 6.1. Số lỗi theo loại: near-match / partial / wrong / missed_ 

## **6.1. Các nhóm lỗi chính** 

**(a) Khác quy ước gán nhãn (partial).** Lỗi phổ biến nhất ở seller trên SROIE: mô hình chép cả mã số đăng ký, ví dụ dự đoán "99 SPEED MART S/B (519537-X)" trong khi nhãn là "99 SPEED MART S/B". Few-shot giảm đáng kể lỗi này. Ở address, nhãn đôi khi gồm cả dòng tên chi nhánh, đôi khi không. 

**(b) Lỗi OCR (near-match).** Trên MC-OCR, nhiều địa chỉ chỉ sai dấu: "Chợ Sủi Phù Thị" thay vì "Chợ Sủi Phú Thị", "TP Cẩm Hà" thay vì "TP Cẩm Phả". Số tiền cũng bị ảnh hưởng: một hoá đơn có text OCR ghi "22.000" ở cả ba dòng tổng/tiền khách trả/tiền mặt trong khi nhãn là "222.000"; nhãn "B.119.014" (ký tự B do OCR) so với dự đoán "3.119.014". 

**(c) Nhập nhằng giữa các con số tiền.** Hoá đơn có nhiều con số: tổng trước/sau làm tròn, tiền khách đưa, tiền thối. Ví dụ hoá đơn SROIE có "TOTAL RM42.88" và "CASH RM42.90": mô hình chọn nhầm số tiền mặt khách đưa (42.90) thay vì tổng (42.88). 

**(d) Quy ước tên pháp nhân.** Hoá đơn VinMart in tên chi nhánh ("VM+ QNH 88 Trần Phú") nhưng nhãn là "VinCommerce"; KFC được gán "Cty LD TNHH KFC Viet Nam". Mô hình chỉ đoán đúng khi tên này xuất hiện trong text hoặc được học qua ví dụ few-shot. 

**(e) Nhiễu nhãn của dataset.** Một số nhãn MC-OCR sai: TIMESTAMP là "Tổng tiền 236,990", ngày "13/88/2020" hoặc "19/09/20199"; một hoá đơn có "Tổng cộng: 74,000" và "Tiền khách trả: VND 200,000" nhưng nhãn TOTAL_COST lại là 200,000 (mô hình trả lời 74,000 – đúng). Ở các trường hợp này mô hình trả lời đúng ngày thực trên hoá đơn nhưng vẫn bị chấm sai. Ngoài ra ~8–15% hoá đơn test MC-OCR thiếu nhãn cho một số trường (cột gold_missing trong `results.json` ). 

18 

## **6.2. Một lỗi của chính hệ thống đánh giá** 

Trong quá trình phân tích, chúng tôi phát hiện hàm chuẩn hoá ngày ban đầu hiểu nhầm chuỗi "11/08/2020-21-19" thành năm 2020, tháng 21 và bắt nhầm phần giờ trong "21:05:55 - 14/08/2020". Sau khi sửa (chỉ chấp nhận ngày hợp lệ, ưu tiên năm 4 chữ số), toàn bộ phương pháp được chấm lại. Điều này cho thấy với bài toán trích rút, **bước chuẩn hoá và đánh giá cũng cần được kiểm thử cẩn thận** như chính mô hình. 

19 

# **CHƯƠNG 7. THÁCH THỨC KHI TRIỂN KHAI THỰC TẾ** 

Ngoài độ chính xác, quá trình thực nghiệm gặp nhiều vấn đề thực tế có giá trị tham khảo khi chọn giữa API và mô hình công khai: 

|**Vấn đề**|**Hiện tượng**|**Cách xử lý**|
|---|---|---|
|Giới hạn gói miễn phí<br>Gemini|Gemini 3.5 Flash chỉ cho 20 lần<br>gọi/ngày (lỗi 429<br>GenerateRequestsPerDay)|Dừng sau 41 hoá đơn (Macro-F1<br>89.5% trên mẫu nhỏ); chuyển nhà<br>cung cấp|
|Bộ lọc an toàn|Gemini chặn 1 hoá đơn SROIE bình<br>thường với lý do<br>PROHIBITED_CONTENT|Ghi nhận là "không trích được" thay<br>vì để chương trình lỗi|
|Giới hạn token/ngày<br>của Groq|GPT-OSS-120B miễn phí: 200.000<br>token/ngày → chỉ ~300 hoá đơn/ngày|Hoàn thành SROIE zero-shot<br>(Macro-F1 86.9%), dừng phần còn lại|
|Mạng không ổn định|Lỗi SSL EOF, connection reset khi gọi<br>API hàng loạt|Tự động thử lại với thời gian chờ<br>tăng dần (exponential backoff)|
|Bảo mật Windows|Smart App Control chặn DLL của<br>pydantic_core (và SDK phụ thuộc)|Gọi REST trực tiếp bằng httpx thay<br>cho SDK|
|Thiếu text OCR (MC-<br>OCR)|49% ô chữ rỗng trong dataset|Chạy VietOCR trên Colab (Chương<br>3)|
|Tài nguyên cục bộ|Qwen-3B trên CPU ~23 giây/hoá đơn,<br>máy nóng|Chạy nền có cache/resume; mô hình<br>7B chuyển sang Colab|



_Bảng 7.1. Các vấn đề gặp phải và cách xử lý_ 

Bài học: với API, chi phí thực sự không chỉ là tiền token mà còn là **giới hạn lượt gọi, chính sách nội dung và sự phụ thuộc vào nhà cung cấp** ; hệ thống cần có cơ chế cache, thử lại và ghi nhận lỗi rõ ràng. Với mô hình công khai, chi phí là **phần cứng và thời gian** , đổi lại toàn quyền kiểm soát dữ liệu và kết quả lặp lại được.

## **7.2. Kiến trúc chịu lỗi, Kiểm tra dữ liệu & Web UI (v2)**

- **Kiểm tra dữ liệu đa tầng (`src/validator.py`):** Kiểm tra đầu vào theo ngân sách token từng mô hình + nhận diện ngôn ngữ (`vi`/`en`); kiểm tra schema thuần Python (không phụ thuộc `rpds-py` để tránh bị Windows 11 Smart App Control chặn DLL); kiểm tra ngữ nghĩa (`datetime.date` bắt ngày bất hợp lệ, tách tiền tệ `VND`/`MYR`, đối chiếu mờ `rapidfuzz` chống hallucination).
- **Cơ chế chịu lỗi & Fallback (`src/extractors/llm.py`, `src/service.py`):** Kiểm tra `.env`, `check_ollama_health()` (timeout 2s), retry lỗi mạng tạm thời, tự sửa JSON lỗi tối đa 1 lần (`repair_json_extract`), và chuỗi Fallback có kiểm soát (`DeepSeek API` → `Qwen2.5-3B` → `Regex`) cho luồng realtime UI; mọi lỗi ghi vào bảng `extraction_errors`.
- **Web UI tinh gọn (`src/app.py`, `src/web/`):** Server thuần Python chỉ bind `127.0.0.1`, xử lý bất đồng bộ qua `ThreadPoolExecutor` + Polling (`/api/jobs/<id>`), hỗ trợ OCR ảnh trực tiếp qua Vision API (`/api/ocr` với Gemini Vision / DeepSeek), Human-in-the-loop (lưu bản sửa tay vào `final_*` với `reviewed = 1`), tra cứu SQL có phân trang (`page`/`limit`, tuỳ chọn `20/50/100` dòng/trang) kèm thống kê tách tổng tiền theo từng `currency`, xuất toàn bộ kết quả khớp bộ lọc ra JSON/CSV (`/api/export`) và bảo toàn benchmark hai chiều (`split = 'user'` và chế độ dry-run cho mẫu `test`).

## **7.3. Giới hạn nghiên cứu**

- **Cận trên từ OCR có sẵn:** Tập MC-OCR sử dụng vùng bounding box văn bản đã được khoanh sẵn trước khi chạy VietOCR, nên kết quả phản ánh **cận trên** của pipeline trích rút chứ chưa phải hệ thống end-to-end từ ảnh thô hoàn toàn.
- **Quyền riêng tư dữ liệu:** Khi gửi hoá đơn thực tế ra API bên thứ ba (DeepSeek/Gemini), dữ liệu tài chính rời khỏi hạ tầng nội bộ; các doanh nghiệp nhạy cảm về dữ liệu nên ưu tiên mô hình công khai cục bộ (`Qwen2.5`) hoặc ẩn danh hoá trước khi gọi API. 

20 

# **CHƯƠNG 8. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN** 

## **8.1. Kết luận** 

- Đã xây dựng hoàn chỉnh quy trình trích rút thông tin hoá đơn → JSON → SQLite và đánh giá 5 phương pháp trên 547 hoá đơn test thuộc hai ngôn ngữ. 

- LLM vượt trội so với luật: DeepSeek few-shot đạt Macro-F1 92.0% (SROIE) và 69.6% (MC-OCR), so với 68.8% và 48.5% của regex. 

- Mô hình công khai Qwen2.5-7B đạt 88.4% trên SROIE – gần bằng API zeroshot – và là lựa chọn tốt khi cần giữ dữ liệu nội bộ; bản 3B chạy được trên laptop nhưng chậm và kém hơn. 

- Few-shot cải thiện rõ ở trường phụ thuộc quy ước gán nhãn (seller). Ràng buộc đầu ra bằng JSON Schema/JSON mode cho 100% JSON hợp lệ. 

- Chất lượng OCR và chất lượng nhãn là yếu tố giới hạn chính đối với tiếng Việt. 

## **8.2. Hướng phát triển** 

- Cải thiện OCR tiếng Việt (mô hình nhận dạng tốt hơn, sửa lỗi chính tả sau OCR) hoặc dùng mô hình đa phương thức đọc trực tiếp ảnh hoá đơn. 

- Bổ sung thông tin bố cục (toạ độ dòng chữ) vào prompt hoặc dùng LayoutLM/LayoutXLM; tinh chỉnh (fine-tune LoRA) Qwen trên tập train MCOCR. 

- Mở rộng lược đồ: danh sách mặt hàng, số lượng, đơn giá, thuế, mã số thuế; kiểm tra chéo (tổng các dòng = tổng tiền). 

- Chọn ví dụ few-shot động theo độ tương đồng (retrieval), tự đánh giá độ tin cậy để chuyển các trường hợp khó cho người kiểm tra. 

- Mở rộng giao diện web hiện có sang triển khai đa người dùng, phân quyền/xác thực tài khoản và tích hợp API trực tiếp vào phần mềm kế toán/ERP. 

21 

# **TÀI LIỆU THAM KHẢO** 

- **[1]** Z. Huang, K. Chen, J. He, X. Bai, D. Karatzas, S. Lu, C. V. Jawahar, "ICDAR2019 Competition on Scanned Receipt OCR and Information Extraction," Proc. ICDAR, 2019. 

- **[2]** X.-S. Vu et al., "MC-OCR Challenge: Mobile-Captured Image Document Recognition for Vietnamese Receipts," Proc. RIVF, 2021. 

- **[3]** Y. Xu, M. Li, L. Cui, S. Huang, F. Wei, M. Zhou, "LayoutLM: Pre-training of Text and Layout for Document Image Understanding," Proc. KDD, 2020. 

- **[4]** T. Brown et al., "Language Models are Few-Shot Learners," NeurIPS, 2020. 

- **[5]** Qwen Team, "Qwen2.5 Technical Report," arXiv:2412.15115, 2024. 

- **[6]** DeepSeek-AI, "DeepSeek-V3 Technical Report," arXiv:2412.19437, 2024. 

- **[7]** D. Q. Nguyen, A. T. Nguyen, "PhoBERT: Pre-trained language models for Vietnamese," Findings of EMNLP, 2020. 

- **[8]** Q. Pham, "VietOCR – Nhận dạng tiếng Việt sử dụng Transformer và AttentionOCR," GitHub: pbcquoc/vietocr. 

- **[9]** Ollama – chạy mô hình ngôn ngữ cục bộ, https://ollama.com; tài liệu Structured Outputs. 

- **[10]** D. Jurafsky, J. H. Martin, Speech and Language Processing (3rd ed. draft), chương Information Extraction. 

22 

# **PHỤ LỤC** 

## **A. System prompt dùng chung cho M1–M4** 

```
You are an information extraction system for retail receipts (English or
Vietnamese).
```

```
Given the OCR text of ONE receipt, return a JSON object with exactly these
keys:
```

```
- "seller": name of the store/company that issued the receipt (as printed,
usually near the top)
- "address": the seller's address (join multiple lines with a space; exclude
phone/fax/tax numbers)
- "date": the purchase date (and time if printed on the same line), copied
as printed
- "total": the final amount the customer must pay (after
tax/discount/rounding), copied as printed, digits and separators only
Rules: copy values from the text, do not translate or reformat; fix nothing
except obvious spacing;
```

```
use null if a field is not present. Output JSON only.
```

Đầu vào người dùng có dạng `Receipt OCR text: <<< … >>>` . Với few-shot, 2 hoá đơn mẫu và JSON đáp án của chúng được chèn trước dưới dạng các lượt hội thoại. 

## **B. Cấu trúc mã nguồn và cách chạy** 

```
ProjectNLP/
├── colab/01_mcocr_ocr.ipynb        # OCR MC-OCR bằng VietOCR (Colab GPU)
├── colab/02_qwen7b_extract.ipynb   # Qwen2.5 3B/7B zero-shot & few-shot (Colab GPU)
├── src/download_data.py            # tải dataset SROIE/MC-OCR từ Kaggle
├── src/load_data.py                # đọc SROIE/MC-OCR → JSONL + SQLite
├── src/schema.py                   # JSON Schema + kiểm tra đầu ra
├── src/normalize.py                # chuẩn hoá ngày/tiền/chuỗi
├── src/validator.py                # lõi kiểm tra dữ liệu 3 tầng thuần Python
├── src/service.py                  # orchestrator + Repair Retry + Fallback Chain
├── src/app.py, src/web/            # Web UI tinh gọn (127.0.0.1, Job polling)
├── src/extractors/regex_baseline.py, llm.py
├── src/run_experiment.py           # chạy 1 phương pháp, lưu SQLite (mặc định --no-fallback --no-repair)
├── src/export_for_colab.py, import_colab_results.py
├── src/backfill_normalized.py, eval_validator.py
├── src/evaluate.py, analyze.py     # P/R/F1, Bootstrap CI 95%, Paired Bootstrap/McNemar, biểu đồ
├── tests/                          # bộ kiểm thử tự động unittest (24 tests)
└── invoices.db                     # cơ sở dữ liệu kết quả (WAL + user_version)
python src/download_data.py
python src/load_data.py
python src/run_experiment.py --method deepseek-fs --dataset mcocr
python src/evaluate.py --ci
python src/eval_validator.py
python -m unittest discover -s tests -v
python src/app.py --port 8000
```

23 

