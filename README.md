# Phần mềm thi Python qua mạng LAN

## Dấu hiệu cần xác minh

Trang giáo viên có huy hiệu và cột **Cần xác minh**, cùng mục lịch sử lọc theo sinh viên. Nút **Lịch sử** mở các lần dán mã và thay đổi lớn giữa hai bản lưu; **Xem trước/sau** hiển thị hai bản mã để đối chiếu. Ngưỡng đánh dấu là đồng thời ít nhất 600 ký tự và 15 dòng được dán hoặc nằm trong phạm vi mã thay đổi giữa hai bản lưu. Một lần dán có thể được ghi nhận ở cả nguồn trình duyệt và nguồn máy chủ, nên số bản ghi không phải số hành vi độc lập.

Thay đổi bản lưu lấy trực tiếp từ các lần lưu được máy chủ chấp nhận. Thông tin dán do trình duyệt báo, có thể thiếu/bị sửa và không xác minh nguồn nội dung. Dữ liệu chỉ liên quan ô mã của bài thi; không kiểm tra ứng dụng khác, tab khác hoặc clipboard ngoài thao tác dán vào bài. Không gửi mã sang dịch vụ nhận diện AI bên ngoài.

Máy sinh viên và giáo viên cần tải lại trang để nhận bản mới. Lịch sử không truy ngược các thao tác trước khi bật tính năng. Thời điểm hiển thị là lúc máy chủ nhận, có thể trễ khi mất mạng. Trình duyệt giữ tối đa 10 sự kiện dán chưa gửi, thử gửi lại mỗi 5 giây; dữ liệu có thể thiếu nếu trình duyệt chặn lưu, xóa dữ liệu trang, hàng đợi đầy hoặc bài đã khóa. Chức năng lưu bài chạy độc lập với việc gửi sự kiện.

Các dấu hiệu không xác định tác giả AI, không chấm xác suất dùng AI và không tự trừ điểm. Viết trong IDE rồi dán vẫn là quy trình được phép. Giáo viên kết hợp lịch sử, cảnh báo mã giống nhau và yêu cầu sinh viên giải thích/sửa một phần chương trình để xác minh. Sao lưu toàn bộ database, gồm bảng `activity_events`, để giữ bằng chứng trước/sau.

## Cảnh báo mã giống nhau và đối chiếu trước/sau

Trang giáo viên có huy hiệu cảnh báo, cột **Mã giống nhau** và mục **Cảnh báo mã giống nhau**, tự cập nhật mỗi 4 giây. Bấm **Đối chiếu mã** để xem hai phiên bản cạnh nhau, họ tên/MSSV, mức giống và thời điểm máy chủ ghi nhận. Có thể mở bài hiện tại của từng sinh viên từ màn hình đối chiếu.

Hệ thống so sánh Câu 1 với Câu 1, Câu 2 với Câu 2 giữa các sinh viên, kể cả khác mã đề. Phát hiện mã trùng, khác chú thích/khoảng trắng, trùng chuỗi token sau khi chuẩn hóa tên định danh; mã gần giống có ngưỡng 90% độ trùng nhóm token. Bỏ qua đoạn dưới 25 token hoặc dưới 3 dòng mã. Mức giống phản ánh cách so sánh mã, không phải xác suất gian lận; lời giải đơn giản hoặc cùng khuôn mẫu vẫn có thể trùng tự nhiên. Giáo viên đối chiếu trước khi kết luận hoặc điều chỉnh điểm.

Lịch sử bắt đầu từ khi bật tính năng này: mỗi phiên bản mã khác được máy chủ chấp nhận sẽ được lưu cùng thời điểm ghi nhận. Lưu lại cùng một phiên bản không thay đổi mốc đầu tiên. Mã trùng trong lịch sử vẫn được tìm thấy khi bài hiện tại đã sửa/xóa; bằng chứng gần giống đã phát hiện khi mở trang giáo viên cũng được giữ lại. Nút đối chiếu hiển thị đúng phiên bản gây cảnh báo, không thay thế bằng bài hiện tại.

Những bài có sẵn khi bật theo dõi được đánh dấu **Chưa xác định trước/sau**. Thứ tự máy chủ nhận mã không chứng minh tác giả gốc hoặc chiều sao chép, nhất là khi sinh viên viết ngoài trình duyệt hoặc gửi trễ do mất mạng. Sao lưu toàn bộ database để giữ cả `code_history` và `similarity_alerts` cùng bài làm.

## Kiểm tra điểm và giữ bài khi tải lại

Trang **Quản lý bài thi** trên máy giáo viên có cột **Điểm dự kiến trước nộp**, cập nhật mỗi 4 giây. Cột này hiển thị điểm kiểm tra gần nhất, thời điểm kiểm tra và trạng thái mã có còn khớp với bài đang lưu. Bấm **Chi tiết** để xem tiêu chí của lần kiểm tra đó. Sinh viên chỉ lưu mã nhưng chưa bấm kiểm tra sẽ hiển thị **Chưa kiểm tra điểm**. Điểm dự kiến được hiển thị riêng với điểm chấm sau nộp và điểm xác nhận.

Trong lúc làm bài, bấm **Kiểm tra mã & điểm** để lưu mã và xem tổng điểm dự kiến, điểm Câu 1/Câu 2 và từng tiêu chí đạt/chưa đạt. Kiểm tra không nộp hoặc khóa bài. Chờ tối thiểu 20 giây giữa hai lượt. Docker Desktop và image `thi-python-grader:local` phải hoạt động; cài image bằng `CAI_BO_CHAM.bat` nếu chưa có.

Bài được tự lưu lên máy chủ mỗi 2 giây và giữ bản nháp ngay khi nhập trên trình duyệt. Tải lại trang sẽ khôi phục phiên thi, mã của cả hai câu, JSON và lần kiểm tra gần nhất; thời hạn thi giữ nguyên. Sau khi sửa mã, điểm cũ được đánh dấu cần kiểm tra lại. Khi mất mạng, bản nháp được giữ để gửi lại lúc kết nối phục hồi.

Để khôi phục, dùng cùng trình duyệt và đúng địa chỉ trang đã mở (ví dụ luôn dùng `http://192.168.120.99:8080`). Không xóa dữ liệu trang hoặc dùng chế độ riêng tư. Bản nháp/phiên trên trình duyệt không tự chuyển giữa localhost, IP khác hoặc máy khác.

## MySQL và Laragon

Ứng dụng đã được cấu hình dùng MySQL `127.0.0.1:3306`, database `thi_python_lan`, user `root`, mật khẩu trống theo cài đặt Laragon trên máy này. Mở Laragon, bật MySQL, rồi chạy `KHOI_DONG.bat`. Trang giảng viên: http://127.0.0.1:8080/teacher. Xem dữ liệu trong bảng `attempts` bằng HeidiSQL của Laragon.

Thông số kết nối nằm trong `database.json`. Sau khi đổi mật khẩu/cổng, sửa file này và khởi động lại ứng dụng. Laragon cung cấp MySQL; máy chủ Python vẫn chạy bằng file BAT.

Khi chuyển máy, sao chép `database.example.json` thành `database.json`, sửa thông số và cài thư viện bằng `python -m pip install --target .vendor -r requirements.txt`. Tạo database `thi_python_lan` với charset `utf8mb4`; bảng được tạo tự động khi khởi động.

Để chuyển dữ liệu SQLite cũ, tắt ứng dụng rồi chạy `python migrate_mysql.py` khi bảng MySQL còn trống. Công cụ giữ nguyên SQLite gốc và từ chối sao chép vào bảng đã có dữ liệu. Muốn dùng lại SQLite, đặt `database.json` thành `{"backend": "sqlite"}` rồi khởi động lại. Hai cơ sở dữ liệu không tự đồng bộ.

**Sao lưu:** Khi dùng MySQL, xuất database bằng HeidiSQL; thư mục `data` chỉ chứa SQLite cũ. Cho ca thi mới, tạo database MySQL mới và đổi tên trong cấu hình. Hướng dẫn SQLite bên dưới chỉ áp dụng khi chọn backend SQLite.

## Chuẩn bị trên máy giảng viên (Windows)
1. Giải nén toàn bộ thư mục vào ổ đĩa máy giảng viên (không chạy trực tiếp trong ZIP).
2. Cài Python 3.10 trở lên, Docker Desktop với backend Linux/WSL2. Mở Docker Desktop và chờ khởi động.
3. Bấm đúp **CAI_BO_CHAM.bat**. Lần đầu phải có Internet để tải image Python; sau đó chấm offline. Đảm bảo thông báo thành công.
4. Bấm đúp **KHOI_DONG.bat**. Cho phép Python qua Windows Firewall **chỉ mạng riêng (Private)** nếu được hỏi. Không tắt cửa sổ dòng lệnh trong khi thi.
5. Trình duyệt máy giảng viên tự mở http://127.0.0.1:8080/teacher. Chép địa chỉ LAN hiển thị gửi sinh viên. Máy sinh viên nối cùng mạng LAN, không cần cài Docker hay Python để dùng giao diện; nếu muốn viết code bên ngoài thì cài Python/trình soạn thảo riêng.
   
## Sinh viên
Nhập họ tên, MSSV, chọn một trong PY01–PY04; đồng hồ 120 phút bắt đầu khi nhấn xác nhận. Đề không đổi sau khi bắt đầu. Dán code vào bai1.py và bai2.py, có thể dán JSON kèm theo. Nút kiểm tra chạy kiểm thử và trả điểm dự kiến; tối thiểu 20 giây giữa các lượt kiểm thử. Nút nộp khóa bài. Khi hết giờ, máy chủ khóa và chấm bản đã lưu gần nhất, kể cả tab đã đóng. Tự lưu mỗi 2 giây khi có thay đổi và giữ nháp trên trình duyệt khi mất mạng; không đóng tab khi còn nội dung chưa lưu. Không xóa dữ liệu trình duyệt hoặc dùng máy khác giữa giờ thi. MSSV mỗi người một lượt thi. 

## Giảng viên
Chỉ truy cập trang quản lý trên **máy giảng viên** bằng localhost/127.0.0.1. Danh sách cập nhật 4 giây một lần. Mở chi tiết để đọc toàn bộ bài, xem điểm từng tiêu chí theo bảng đáp án và lưu điểm xác nhận. Mục xuất CSV mở bằng Excel, mục tải bài làm ZIP chứa mã nguồn, JSON do SV nộp và kết quả. Bài nộp được lưu vào data/exam.sqlite3 ngay trên máy chủ; sao lưu cả thư mục data khi tắt máy chủ. Dùng thư mục bản sao mới (không mang data cũ) cho ca thi tiếp theo. Không sửa hoặc xóa SQLite trong giờ thi.

## Chấm tự động
Bộ đề và 39 mục tiêu chí bám theo 4 đề/đáp án Word cung cấp, 4 điểm Câu 1 và 6 điểm Câu 2. Kiểm thử hành vi Python, cấu trúc lớp, JSON, dữ liệu lỗi và kịch bản menu. Các mục trình diễn/menu có thể cần giảng viên đối chiếu do cách viết, dấu câu và hướng tương tác khác nhau. Điểm tự động là đề xuất, không thay thế việc duyệt điểm chính thức. JSON do sinh viên dán được lưu phục vụ rà soát, không cấp điểm riêng.

## Bảo mật, giới hạn
Mã sinh viên chỉ chạy trong container Docker tách riêng, không chạy trực tiếp trên máy giảng viên, không gắn ổ đĩa, không có mạng, hạn chế bộ nhớ/CPU/quyền/thời gian. Docker và hệ điều hành phải cập nhật; chỉ dùng mạng phòng thi tin cậy, không mở port ra Internet (HTTP nội bộ không mã hóa). Đăng ký MSSV dựa vào danh sách giám thị, không có xác thực danh tính nâng cao, không chống gian lận tuyệt đối. Nếu Docker không hoạt động, phần mềm vẫn nhận và giữ bài nhưng điểm hiện lỗi; khởi động Docker rồi bấm chấm lại. Không tắt máy chủ lúc thi. Nếu mất mạng ngay trước hạn, máy chủ chỉ nhận bản đã lưu trước hạn. Kiểm thử trước với vài máy, kiểm tra địa chỉ LAN/firewall, kiểm tra điểm và cơ chế tự nộp.

Lưu ý kiểm thử bàn giao: logic máy chủ và bộ chấm đã được kiểm tra bằng bài mẫu đúng cho cả 4 mã (10/10), bài trắng (0 điểm), thao tác lưu, hết giờ, xuất CSV/ZIP. Môi trường tạo sản phẩm không có Docker và Chromium hoạt động nên cần chạy thử trên máy Windows thực tế trước kỳ thi.
