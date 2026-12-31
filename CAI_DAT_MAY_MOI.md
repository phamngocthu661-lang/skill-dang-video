# Cài skill đăng video trên máy Windows mới

Gói này dùng cho một máy độc lập. Các thiết lập và lịch sử trên máy cũ được giữ ở máy cũ. Chỉ chuyển tệp ZIP này. Sau khi cài đặt và sử dụng, hãy giữ tệp ZIP gốc để làm bản cài sạch cho những máy khác.

## 1. Đặt thư mục skill đúng chỗ

1. Cài Codex và Python 3.11 trở lên trên Windows.
2. Trong File Explorer, mở %USERPROFILE%\.agents\skills và tạo các thư mục còn thiếu. Giải nén vào đây sao cho SKILL.md nằm ngay trong thư mục skill-dang-video. Nếu đã có bản cùng tên, dừng và kiểm tra trước để tránh trộn dữ liệu hoặc ghi đè.
3. Kiểm tra đường dẫn %USERPROFILE%\.agents\skills\skill-dang-video\SKILL.md. Đảm bảo chỉ có một cấp thư mục skill-dang-video.
4. Mở lại Codex, tạo cuộc trò chuyện mới và gửi yêu cầu bên dưới.

> Dùng $skill-dang-video. Hãy cài môi trường Python riêng từ requirements.txt trong thư mục skill, kiểm tra kết nối và hướng dẫn tôi gắn đúng profile, kênh và thư mục video trên máy này. Chưa tải hoặc đăng video.

## 2. Cài thư viện thủ công nếu cần

Mở PowerShell trong thư mục chứa SKILL.md rồi chạy lần lượt.

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B scripts\check_env.py
~~~

Nếu máy có lệnh python thay cho py, thay py -3 bằng python. Kiểm tra Python từ 3.11 trở lên. Sử dụng .venv\Scripts\python.exe cho các tác vụ tiếp theo. Kiểm tra modules_failed rỗng. Lệnh kiểm tra môi trường có thể tạo dữ liệu mới và dò các profile có trên máy đích.

## 3. Cấu hình trên máy đích

- Nếu dùng GPM Login, cài và đăng nhập, bật Local API. Nếu dùng Chrome, chuẩn bị profile và quyền kết nối Chrome trên máy mới. Đăng nhập YouTube bằng đúng profile.
- Chọn tên, ID kênh và @handle thực tế trong Studio. Gắn thư mục video trên máy mới, xác minh từng kênh và xem trước trước khi gửi. Các mã kênh trong tài liệu chỉ là ví dụ.
- Gói cài không có lịch sử chống trùng của máy cũ. Nếu dùng cùng kênh, đối chiếu cả video đã đăng, bản nháp và lịch hẹn trên Studio trước khi gửi. Các lịch đã lưu trên YouTube vẫn có hiệu lực. Đừng để hai máy cùng xử lý một video.
- Tham khảo HUONG_DAN_SU_DUNG.md và references\studio.md để dùng từng tính năng.

## 4. Cập nhật qua GitHub

Xem [hướng dẫn cho nhân viên](README.md) để thiết lập nguồn do chủ cấp. Kiểm tra bằng lệnh $skill-dang-video update --dry-run trước khi dùng $skill-dang-video update.
