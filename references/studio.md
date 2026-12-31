# Đăng video và tiếp tục công việc trong YouTube Studio

## Xác định đúng tệp và kênh

1. Đọc trạng thái trước khi ghi. Đối chiếu profile, mã liên kết, ID YouTube, tên, @handle, thư mục và tập. Với GPM, lấy ID từ danh sách mới nhất. Với Chrome, dùng đúng profile đã liên kết. Không suy từ thứ tự cửa sổ.
2. Quét đệ quy thư mục được giao. Kiểm tra tệp trùng bằng SHA-256 và đối chiếu lịch sử, bản nháp, video đang xử lý, lịch hẹn, thư mục da_dang cùng các mục cần xem xét. Xem báo cáo thư mục bổ sung riêng. Chỉ chọn READY cho lần tải mới. Quét lại sau khi thay đổi tệp nội dung. Khi chuyển tiếp nháp, đối chiếu đúng ID đã lưu.
3. Xem trước đúng lô, chế độ, ngày, giờ địa phương, khoảng cách và thứ tự. Chỉ gửi nếu đã có chỉ định. Bảng lịch từ đợt trước không tạo quyền đăng cho đợt tiếp theo.
4. Dùng một kết nối và con trỏ cho mỗi profile trong lô. Chỉ mở trang chủ Studio nếu cần để bắt đầu. Đóng hộp thoại của tác vụ hoàn tất rồi chuyển kênh bằng ảnh đại diện → Chuyển đổi tài khoản. Cuộn trong đúng danh sách, chọn đúng tên và @handle. Đợi tab hiện tại cập nhật rồi kiểm tra cả ID, tên và @handle. Tránh mở trang tài khoản để chuyển kênh.
5. Khi cửa sổ khác lên trước, ngừng gửi phím và chuột. Lấy lại đúng cửa sổ, kiểm tra profile, tab, hộp thoại, ID video và tiêu đề trước khi tiếp tục. Con trỏ bám theo cửa sổ cả lúc chờ và chọn tệp. Cuộn tại chỗ nếu đang trong đúng vùng. Kết thúc lô thì giải phóng con trỏ và kết nối điều khiển, giữ nguyên tab người dùng.

## Nội dung và khai báo

- Tệp JSON cùng tên video được ưu tiên. Nếu dùng DANG_YOUTUBE.txt, đặt một video trong thư mục. Viết tên mục riêng một dòng. HASHTAG nối vào mô tả. THẺ, TAGS, TỪ KHÓA và TỪ KHOÁ là các tên thay thế cho cùng một mục, dùng một tên và phân tách các thẻ bằng dấu phẩy. JSON dùng danh sách tags. Kiểm tra tổng độ dài, giới hạn 500 ký tự trong công cụ.
- Nếu không có thẻ riêng, giữ nguyên thẻ mặc định kể cả khi kênh chưa đặt thẻ. Nếu có từ khóa mới theo yêu cầu, chuẩn bị danh sách cuối gồm các thẻ cần giữ, tránh thẻ trùng hoặc không liên quan. Đọc lại từng thẻ sau khi nhập. Nếu trong ô vẫn còn chữ chưa tạo thành thẻ, dừng để kiểm tra. Phân biệt rõ thẻ mới, thẻ có sẵn và mục còn trống trong báo cáo.
- Kiểm tra đối tượng trẻ em theo liên kết đã xác minh cho video. Trong Chi tiết → Hiện thêm, đối chiếu quảng cáo trả phí, nội dung đã chỉnh sửa hoặc tổng hợp, ngôn ngữ và vị trí. Chọn đúng gợi ý vị trí trong danh sách, đợi danh sách đóng rồi đọc lại giá trị. Khi quay lại từ Kiểm tra, Studio có thể thu gọn phần này. Chỉ bấm Hiện thêm khi nó đang đóng.
- Với chỉ định đã xác nhận, có thể đặt trường studio_details trong JSON riêng của video. Mỗi khóa là tùy chọn. Hiện hỗ trợ paid_promotion bằng false, altered_content bằng false, language bằng "Tiếng Việt" và location bằng "Việt Nam". Giá trị false phải là boolean JSON. Chỉ dùng khi đúng với video. Bỏ khóa chưa được chỉ định để giữ thiết lập hiện có. Các giá trị khác cần xử lý trong Studio. Không lấy khai báo cũ để suy đoán cho video mới. Nếu chỉ có tệp văn bản, giữ nguyên nguồn và kiểm tra trực tiếp các trường cần thiết. Đừng tạo JSON chỉ chứa cài đặt làm mất tiêu đề và mô tả.
- Tiêu đề, mô tả, thẻ, ID và khai báo phải khớp trước khi xác nhận. Kiểm tra lại trạng thái lưu sau thay đổi. Khi Studio báo xử lý lâu hơn dự kiến, mở Kiểm tra trên chính video đó, xem riêng phần Bản quyền và tình trạng xử lý. Nếu có lỗi, cảnh báo, còn chờ hoặc chưa đủ bằng chứng thì giữ nháp, đối chiếu trước khi tiếp tục. Không bỏ qua điều kiện xác minh bằng cách sửa trạng thái trong bộ nhớ hoặc cơ sở dữ liệu.

## Khi Studio chưa bật nút Lên lịch

1. Kiểm tra ID, tiêu đề, trạng thái lưu và kết quả Kiểm tra. Dùng ngày cụ thể, định dạng 24 giờ và UTC+7. Nếu đã qua nửa đêm, đối chiếu lại ngày. Không tự cộng ngày hay đổi giờ để bỏ cảnh báo.
2. Nhập giờ và nhấn Enter. So sánh sau khi bỏ khoảng trắng đầu cuối. Nếu danh sách giờ vẫn mở che nút, chỉ đóng danh sách vừa nhận diện rồi đọc lại. Không nhấn Esc khi chưa chắc đang ở danh sách.
3. Phân biệt nút bị che với nút đang bị vô hiệu hóa. Dấu hiệu đã gặp là giờ trong tương lai nhưng ô vẫn nhận phím và Studio báo “Hãy chọn thời điểm trong tương lai”. Khi đúng ngày, giờ, múi giờ và còn ở chính ô này, bấm Tab một lần rồi đọc lại. Không gõ lại giờ liên tục.
4. Chỉ tiếp tục khi nút Lên lịch đúng nhãn, bấm được, hết cảnh báo và thời điểm còn cách hiện tại hơn một phút. Bước chờ nút tối đa 24 giây, thoát ngay khi đủ điều kiện. Nếu lỗi kéo dài, giữ nguyên ID, báo trạng thái và giờ quan sát được. Không dùng ngưỡng này làm giới hạn cho thời gian tải và kiểm tra video.
5. Bấm một lần. Xác nhận thông báo hoặc hàng tương ứng trong Studio bằng ID và lịch. Nếu chưa rõ kết quả, đối chiếu trước mọi lần gửi tiếp. SCHEDULED ghi nhận lịch hẹn. Sau giờ hẹn cần xác minh riêng trạng thái công khai.

## Phục hồi và bàn giao

| Dấu hiệu | Thao tác tiếp theo |
| --- | --- |
| PROFILE_NOT_FOREGROUND hoặc mất tiêu điểm | Dừng nhập, xác minh cửa sổ và kênh trước khi thao tác tiếp. |
| SCHEDULE_BUTTON_COVERED hoặc DATE_TIME_OR_ZONE | Kiểm tra cả danh sách giờ, trạng thái khóa, cảnh báo, tiêu điểm và múi giờ theo các bước trên. |
| CHECKS_OR_SAVE_PENDING | Xem tiến độ tải, trạng thái lưu, Kiểm tra và Bản quyền của đúng video. |
| REVIEW, SAVING hoặc SUBMITTING bị gián đoạn | Đọc trạng thái và lịch sử. Đã có ID thì đối chiếu ID. Chưa có ID thì tìm trên đúng kênh trước khi quyết định. Không tự xếp hàng lại. |
| Đã cập nhật mã khi lô đang chạy | Để tác vụ hiện tại kết thúc hoặc dừng an toàn. Xác minh không còn tiến trình ghi và kiểm tra công việc đang dở. Dùng tiến trình mới cho lần sau để tránh chạy mã cũ. |

Đối chiếu số lịch đã xác nhận, ID, giờ và số READY từng kênh. Báo khi còn 0–3 video theo kết quả mới nhất. Không tự khởi động lại hàng chờ đã tạm dừng. Khi sửa lỗi, chọn ít kiểm thử cục bộ liên quan. Với lỗi ô giờ, dùng ca test_padded_clock_and_delayed_button trong tests/test_account_session.py. Dữ liệu thực và lịch sử chống trùng nằm trong data/state.db. Không thay thế bằng tài liệu hay tệp tạm của một phiên.
