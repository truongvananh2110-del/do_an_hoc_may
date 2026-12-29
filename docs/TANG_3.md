# Hai tầng chính và kiểm tra sâu tự động

Nhập URL và nhấn **Phân tích URL**. Chế độ **Tự động** chạy mô hình URL, đọc HTML và dùng Stacking trong bước tổng hợp điểm. Tầng 3 chỉ chạy khi có HTML và gặp ít nhất một trong các tình huống sau.

- Hai điểm URL và web nằm ở hai phía ngưỡng nguy cơ cao (được nạp động từ `outputs/clean_eval/summary.json`, mặc định 47%, đợt huấn luyện mới nhất là 64%).
- Tiêu đề hoặc tên miền có dấu hiệu mạo danh thương hiệu.
- Trang có ô nhập hoặc yêu cầu liên quan đến mật khẩu, OTP hay thông tin thẻ.
- Điểm tổng hợp từ 35% đến dưới ngưỡng nguy cơ cao, hoặc có cảnh báo bảo mật cần xem xét.

Chế độ tự động dựng lại bản HTML ngoại tuyến, chạy JavaScript nội tuyến và bỏ qua tài nguyên cần tải thêm. Ứng dụng hiển thị lý do kiểm tra sâu và hai điểm trước, sau trên cùng phản hồi. Nếu điểm tổng hợp thấp nhưng điểm URL hoặc điểm web vượt ngưỡng, kết quả vẫn là **Cần kiểm tra thêm**.

Để đối chiếu, chọn **Chỉ URL** để bỏ qua truy cập website, **Chỉ hai tầng** để bỏ qua dựng trang hoặc **Luôn kiểm tra sâu** để dựng mọi trang có HTML hợp lệ và tải thêm tài nguyên cùng nguồn. Mỗi lần phân tích web sẽ yêu cầu lại trang. Nội dung có thể thay đổi giữa các lần.

## Chạy trên máy đã có môi trường gốc

Trong PowerShell tại thư mục dự án, dùng các lệnh sau nếu cần thiết lập trên máy khác.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B scripts/setup_layer3.py
.\.venv\Scripts\python.exe -B -m unittest -v
.\.venv\Scripts\python.exe -B -m streamlit run app.py --server.address=127.0.0.1
~~~

Dùng Chrome hoặc Edge đã cài. Nếu thiếu cả hai, cài Chromium bằng lệnh dưới đây.

~~~powershell
.\.venv\Scripts\python.exe -m playwright install chromium
~~~

Tệp setup tải phiên bản cố định của [MiniLM đa ngôn ngữ](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) ở dạng ONNX và kiểm tra SHA-256. Thư mục models/minilm không đưa vào Git. Văn bản được xử lý tại máy.

## Phạm vi

- Tầng 2 giới hạn dữ liệu đọc và HTML sau giải nén ở 512.000 byte, hỗ trợ gzip và deflate. Chỉ chế độ **Luôn kiểm tra sâu** tải thêm tối đa 3 tệp CSS, 3 script và 6 hình ảnh cùng nguồn HTTPS cổng 443, tối đa 480.000 byte mỗi tệp. Trình duyệt tạm chạy với Chromium sandbox, chặn service worker và dùng bản sao ngoại tuyến. Mã trang không được phép gửi biểu mẫu. Xem [Playwright BrowserType](https://playwright.dev/python/docs/api/class-browsertype) và [Network](https://playwright.dev/python/docs/network).
- Ảnh chụp giới hạn ở khung 1280 × 800. Trang cần API, tài nguyên bên thứ ba, đăng nhập, cuộn hoặc thao tác có thể hiển thị thiếu. Chỉ dùng thử cục bộ với trang công khai đã biết hoặc mẫu mô phỏng. Đây không phải máy ảo cách ly cho mã độc. Không nhập URL riêng tư hoặc chứa token.
- Thư viện so hình bằng chữ ký nhị phân của vùng logo & bố cục trong `models/brand_signatures.json` đã được mở rộng lên **14 thương hiệu** (ngân hàng & ví Việt Nam: Vietcombank, BIDV, VietinBank, ACB, VPBank, MoMo, ZaloPay, VNPay; công nghệ quốc tế: Google, GitHub, Python, Microsoft, Apple, PyPI). Có thể cập nhật lại bằng `scripts/build_brand_signatures.py`. Không khớp mẫu không chứng minh trang an toàn.
- Chế độ Tự động có Tầng 3 nay có bộ benchmark định lượng độc lập tại `scripts/eval_layer3_benchmark.py` (xuất `outputs/clean_eval/layer3_benchmark.json` và `.csv`, hiển thị tại Tab 6 của `app.py`), bao phủ các kịch bản lành tính, cảnh báo an toàn, trang phishing dựng DOM trễ (`setTimeout > 550ms`), JS Prototype Pollution và ô mật khẩu dạng `type="text"`.
- Hệ thống bổ sung vòng lặp phản hồi Active Learning (`src/feedback_pipeline.py` & `scripts/retrain_with_feedback.py`): nhãn người dùng gửi từ Web UI đi vào trạng thái `pending`, chỉ các nhãn được duyệt (`approved`) mới đưa vào tái huấn luyện. Mọi tệp `.joblib` được ký kiểm tra toàn vẹn SHA-256 qua `models/model_manifest.json` trước khi giải tuần tự.
- Bản v4 đọc tối đa 64.000 ký tự hiển thị. MiniLM so sánh tối đa 64 đoạn với các câu về xác minh gấp và câu đối chứng. Khi văn bản dài hơn, chương trình ưu tiên đoạn có tín hiệu và lấy mẫu trải đều toàn trang. Luật tìm yêu cầu OTP kèm đe dọa chạy trên toàn bộ phần văn bản đã đọc. Mô hình không đọc chữ trong ảnh. Điểm cảnh báo không phải xác suất xác minh danh tính.
- Tầng 2 và 3 dùng danh sách hậu tố công cộng đi kèm publicsuffixlist. Việc gửi tới tên miền con cùng miền đăng ký không tự kích hoạt cảnh báo gửi ra ngoài. Trình phân tích tĩnh nhận ra một số mẫu fetch, XMLHttpRequest và sendBeacon với địa chỉ đích trực tiếp và dấu hiệu gửi dữ liệu biểu mẫu. Các địa chỉ tạo động có thể bị bỏ sót.
- Không đọc được HTML thì kết quả web là **Chưa xác minh**. Khi Tầng 3 được gọi nhưng bản dựng lỗi, trống hoặc bị chặn, ứng dụng giữ điểm hai tầng và chuyển mức thấp sang **Cần kiểm tra thêm**. Khi thiếu MiniLM, biểu mẫu và hình ảnh vẫn có thể nâng cảnh báo.
- Lệnh dưới đây huấn luyện lại bộ tổng hợp riêng từ dự đoán ngoài mẫu đã lưu, giới hạn các dòng có mã HTTP 2xx và HTML dương. Chạy lại sau khi cập nhật mô hình gốc và bảng OOF để tránh dùng trọng số cũ.

~~~powershell
.\.venv\Scripts\python.exe -B scripts/train_layer3.py
~~~

Bộ tổng hợp dùng điểm URL, điểm web và điểm luật. Các tín hiệu hình ảnh và ngữ nghĩa được kết hợp theo quy tắc trong src/layer3.py vì dữ liệu gốc không có ảnh và nội dung văn bản. Không dùng chỉ số chẩn đoán của scripts/train_layer3.py làm độ chính xác toàn hệ thống. Cần tập kiểm thử độc lập có nhãn, ảnh, nội dung và host mới để đo thay đổi tỷ lệ báo nhầm và bỏ sót.

## Báo cáo v3 và v4

Tệp scripts/build_report.py dùng python-docx và tệp Word hiện có trong docs/ làm mẫu. Script cập nhật cả hai báo cáo trong docs/ từ bộ kết quả paired_static trong outputs/clean_eval. Hai tệp live_ood_v3_matched.csv và live_ood_verified.csv dùng cùng mã mẫu. Đối chiếu dựa trên HTML tĩnh, không chạy tầng 3 và không lưu liên kết phishing trực tiếp. Chạy lại toàn bộ scripts/train_and_eval.py sẽ tạo đợt đánh giá khác, không tái tạo được phản hồi web cũ.
