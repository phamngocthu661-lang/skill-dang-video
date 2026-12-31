# Hướng dẫn dùng Skill đăng video

Điều khiển bằng chat tiếng Việt trên máy Windows chạy Codex. Trang local chỉ hiện thông tin. Không cần nhập lệnh Python trong chat.

## Bước 1 — Khởi động, kiểm tra kết nối

Mở GPM Login và đăng nhập trên máy. Bật Local API. Dùng Python 3.11 trở lên và trình duyệt Chromium của GPM. Đăng nhập YouTube bằng đúng profile và mở YouTube Studio. Nên chọn giao diện tiếng Việt, múi giờ Việt Nam.

Dán câu sau vào một cuộc trò chuyện Codex có quyền truy cập thư mục Skill.

> Dùng $skill-dang-video. Kiểm tra môi trường, kết nối GPM, liệt kê profile đang chạy và gửi tôi link local.

Nếu cuộc trò chuyện chưa nhận ra tên Skill, dùng câu sau.

> Hãy đọc %USERPROFILE%\.agents\skills\skill-dang-video\SKILL.md và làm theo. Kiểm tra thư viện, liệt kê profile GPM và mở trang theo dõi.

Để cài trên máy mới, dùng gói ZIP sạch và xem CAI_DAT_MAY_MOI.md. Nhờ AI tạo môi trường Python riêng và cài requirements.txt rồi kiểm tra lại. Video vẫn ở thư mục tài nguyên bên ngoài. Cần gắn lại khi đổi đường dẫn. Chrome thường chỉ dùng được nếu phiên làm việc đã có cổng DevTools trên máy và xác minh được đúng cửa sổ. Không tự động chuyển từ Chrome sang GPM.

## Bước 2 — Chọn profile, kênh và thư mục

Thay tên và đường dẫn trong các ví dụ bằng dữ liệu thật. Mỗi kênh có một mã riêng. Một profile có thể quản lý nhiều kênh. Mỗi lần chỉ xử lý một video.

> Mở profile số 2 trong danh sách vừa quét. Đọc ID kênh từ tab Studio mà tôi đang mở. Cho tôi xem các kênh đã gắn.

> Gắn kênh đang mở với mã VUON, tên “Vườn nhà tôi”, handle @ten_kenh_mau, thư mục D:\Video\Vuon. Chọn loại Shorts. Video không dành riêng cho trẻ em. Chỉ kiểm tra, chưa đăng.

> Gắn kênh thứ hai với mã CHIM, profile “Kênh chim”, tên “Chuyện về chim”, handle @kenh_mau_b, ID kênh lấy từ Studio của profile đó, thư mục D:\Video\Chim. Video dài, dành cho trẻ em.

> Quét VUON và CHIM. Liệt kê từng tập mới, tiêu đề, file trùng và folder bị lỗi. Chưa gửi video.

Nếu tên hiển thị, ID kênh hoặc @handle không khớp thì dừng và đối chiếu lại. Các liên kết GPM cũ chưa xác minh sẽ hiện “Chưa chọn”. Yêu cầu AI gắn lại đúng mã với ID mới. Không chọn profile chỉ vì tên gần giống. Xác nhận đối tượng trẻ em cho từng kênh trước lần gửi đầu tiên.

### Cập nhật thẻ kênh qua chat

> Liệt kê các kênh của profile “Kênh chim”, kèm mã kênh, ghi chú và thư mục đang gắn.

> Trên profile “Kênh chim”, cập nhật kênh CHIM với tên hiển thị “Chuyện về chim”, chủ đề “Đời sống các loài chim”, ghi chú “Ưu tiên tập mới mỗi sáng” và link https://www.youtube.com/@kenh_mau_b.

> Trên profile “Kênh chim”, chỉ thay ghi chú của CHIM thành “Đã chuẩn bị tập tuần tới”. Giữ nguyên các trường khác.

Tên mới dùng trên trang local. Định danh GPM, tên đối chiếu Studio, kênh thật trên YouTube và thư mục gắn sẽ được giữ nguyên. Nếu một profile có nhiều kênh, hãy nêu thêm mã kênh. Khi chưa gắn link, trang dùng đường dẫn theo ID YouTube.

### Kiểm tra nhanh các kênh sắp hết video

> Quét lại và liệt kê các kênh sắp hết video, còn từ 3 video trở xuống. Gửi tôi tên, mã, số còn lại, thư mục lỗi và link xem cảnh báo. Chưa đăng video.

> Kênh CHIM còn bao nhiêu video mới? Tách riêng bản nháp, video hẹn giờ và những tệp cần kiểm tra.

Mở **Sắp hết ≤ 3** trên bảng tổng quan hoặc nhấn tên kênh để xem chi tiết. Có thể tìm tên không dấu. Màu vàng báo còn 1–3 video, màu đỏ báo hết. Kênh chưa kích hoạt, chưa quét hay lỗi thư mục có trạng thái riêng. Trang tải trạng thái sau mỗi 2 giây. Khi mở máy chủ theo dõi, Skill kiểm tra thư mục lúc khởi động và sau mỗi vòng khoảng 30 giây. Lệnh quét và xác nhận video cũng cập nhật số còn lại. Chat báo **Sắp hết video – cần tạo thêm** khi trả kết quả quét hoặc theo dõi tác vụ trong cuộc trò chuyện đang chạy.

Số còn lại đếm video mới đủ điều kiện trong thư mục kể cả thư mục con, mỗi nội dung tính một lần trên một kênh. Không tính nháp, lịch hẹn, việc đã xếp hàng, tệp đã gửi, tệp không hợp lệ, trùng, bị bỏ qua hoặc đang cần đối chiếu. Khi vừa thêm tệp, yêu cầu quét video để tạo ID công việc trước khi đăng. Đừng đặt tệp mới vào thư mục con da_dang vì các tệp đó chỉ dùng để đối chiếu và không được xếp hàng.

### Xem tệp có thật trong thư mục

Trên trang tổng quan, chọn **Tất cả tệp** để tìm theo tên kênh, tên tệp, thư mục ngày hoặc ID. Chọn **YouTube công khai** để xem danh sách video theo ID, kể cả khi tệp đã đổi hoặc chuyển đi. Dấu — chỉ thông tin chưa có. Với nguồn Nexlev, lượt xem có thể được làm tròn. Mốc cập nhật là giờ đối chiếu. Nhãn trong lịch sử công việc phản ánh thao tác lúc đó.

**Khớp bản đăng** đếm tệp trùng nội dung theo SHA-256 và có xác nhận Studio hoặc ID trên đúng kênh công khai. Tệp đã thay đổi nằm trong **Cần kiểm tra**. Mục **Bổ sung** chỉ thống kê các tệp trong các đợt cùng tên kênh đã chọn thêm. Mỗi phiên bản tính một tệp. Các tệp bổ sung không làm tăng số sẵn sàng và không tạo công việc. Thiết lập report_days trong dữ liệu cục bộ lưu thư mục gốc và danh sách các đợt VIDEO_DD_MM_YYYY theo ID kênh. Đổi thư mục đăng sẽ ngừng quét các đợt bổ sung cũ.

> Quét thư mục tất cả kênh, liệt kê tệp đã đăng và chưa đăng.

> Quét thư mục KENH_05, chỉ cho tôi video còn sẵn sàng và tệp cần kiểm tra.

Mở **Tổng quan → Thư mục** rồi chọn tên kênh. Dùng ô tìm kiếm hoặc bộ lọc **Đã đăng**, **Chưa đăng**, **Sẵn sàng**, **Cần kiểm tra** và **Trong da_dang**. Xem tên tệp, thư mục con, trạng thái và thời gian. Bảng **Công việc** phía dưới giữ lịch sử kể cả khi tệp đã chuyển đi.

Báo cáo quét từ thư mục gốc xuống mọi thư mục con, kể cả da_dang. Skill nhận MP4, MOV, WEBM, MKV, M4V và AVI, bỏ qua liên kết tệp và thư mục chuyển hướng. Lệnh chat đọc lại nội dung để so SHA-256 theo từng kênh. Vòng kiểm tra nền đọc lại danh sách đường dẫn và dùng lại mã của tệp có thông tin hệ thống không đổi. Thư mục không truy cập được sẽ báo lỗi và hiện dấu —.

- **Đã đăng** gồm tệp khớp bản xác nhận Studio hoặc có ID đối chiếu được với lần lấy số liệu công khai đã lưu. Trang phân biệt giờ YouTube công khai và giờ Studio xác nhận. Cả hai đều hiển thị theo giờ Việt Nam.
- **Chưa đăng** gồm tệp mới cùng các bản nháp, lịch hẹn chưa đến giờ và công việc chưa hoàn thành. Khi đã qua giờ hẹn mà chưa có xác nhận công khai, tệp chuyển sang **Cần kiểm tra** trên báo cáo. Trạng thái công việc gốc vẫn được giữ nguyên. **Sẵn sàng** là phần có thể dùng ngay theo báo cáo. Chỉ số này kích hoạt cảnh báo khi còn 0–3 video. Cần quét công việc trước khi đăng.
- **Cần kiểm tra** gồm bản sao mới bị trùng, tệp lỗi, mục bị bỏ qua, tên trùng nhưng nội dung khác, kết quả chưa rõ và tệp trong da_dang thiếu xác nhận. Thời gian sửa tệp không cho biết giờ đăng. Báo cáo không di chuyển, xóa tệp hay đổi trạng thái công việc.

### Thông số công khai của YouTube

> Kiểm tra thông số tất cả kênh.

> Kiểm tra thông số KENH_05 và từng video.

> Xem số liệu đã lưu của KENH_05.

Chọn **YouTube công khai** trong bảng tổng quan hoặc trang chi tiết. Xem số đăng ký công khai do YouTube làm tròn, lượt xem và số video của từng kênh. Trong một kênh, xem tiêu đề, ID, trạng thái, thời lượng, giờ công khai, lượt xem, lượt thích và bình luận. Dấu — là dữ liệu thiếu hoặc bị ẩn. Không thể kết luận một video bị xóa hay chuyển riêng tư chỉ vì không thấy trong danh sách công khai. Báo cáo không truy cập doanh thu, CTR hay số liệu nội bộ Studio.

**Cài khóa một lần trên máy Windows**

1. Trong [Google Cloud Console](https://console.cloud.google.com/apis/library/youtube.googleapis.com), chọn dự án và bật **YouTube Data API v3**. Tạo API key tại **APIs & Services → Credentials** và giới hạn khóa cho YouTube Data API v3.
2. Mở **Edit environment variables for your account** từ Start. Trong **User variables**, tạo biến `YOUTUBE_API_KEY`, nhập khóa vào ô giá trị rồi lưu. Không ghi khóa vào thư mục Skill, ảnh chụp hoặc chat.
3. Gọi lệnh kiểm tra một kênh. Nếu vừa thay khóa cũ, khởi động lại ứng dụng chạy lệnh và chờ hết thời gian giãn cách.

Lệnh mặc định kiểm tra các kênh đang dùng. API chỉ được gọi khi kiểm tra thông số. Trang localhost và lệnh xem bản lưu chỉ đọc SQLite trên máy. Không đăng nhập tài khoản kênh hoặc mở profile. Script đọc danh sách tải lên công khai theo trang và lấy tối đa 50 ID mỗi yêu cầu chi tiết. Khoảng cách tối thiểu 1,1 giây giữa các yêu cầu, chờ thêm 5 giây khi đổi kênh và dùng lại kết quả trong 5 phút. Giới hạn 240 yêu cầu mỗi lượt. Khi gặp lỗi hạn mức, kết nối hoặc khóa, script dừng gửi thêm và giữ nguyên kết quả đầy đủ gần nhất. Báo cáo công khai dùng bản lưu tối đa 30 ngày. Skill dọn bản hết hạn khi theo dõi hoặc chạy báo cáo và chỉ lấy mới theo lệnh. Kiểm tra giờ cập nhật và thông báo lỗi trước khi sử dụng số liệu.

### Cách sắp xếp tài nguyên

Có thể đặt nhiều video trong thư mục hoặc chia theo tập. Skill đọc đệ quy MP4, MOV, WebM, MKV, M4V và AVI. YouTube quyết định video có thuộc Shorts dựa trên nội dung và định dạng thực tế. Chọn đúng loại để kiểm tra ở đúng tab.

```text
D:\Video\Vuon\
  01_ca_chua\
    01_ca_chua.mp4
    DANG_YOUTUBE.txt
  02_bac_ha.mp4
  02_bac_ha.json
```

JSON cùng tên được ưu tiên. Ví dụ cho `02_bac_ha.json`

```json
{
  "title": "Bạc hà lan trong vườn bằng cách nào?",
  "description": "Theo dõi một nhánh bạc hà trong vườn. #BacHa #Shorts",
  "tags": ["bạc hà", "vườn nhà"]
}
```

Nếu dùng DANG_YOUTUBE.txt, đặt một video trong thư mục đó. Viết từng tiêu đề mục trên một dòng, nội dung ở dòng tiếp theo. Các mục gồm TIÊU ĐỀ, MÔ TẢ, HASHTAG và THẺ. Có thể thay THẺ bằng TAGS, TỪ KHÓA hoặc TỪ KHOÁ. Chỉ dùng một tên mục cho thẻ và phân cách các thẻ bằng dấu phẩy. HASHTAG nằm trong mô tả. Khi danh sách thẻ riêng trống hoặc thiếu, công cụ giữ thẻ mặc định trong Studio. Với video có JSON riêng, xem [các lựa chọn studio_details](references/studio.md) để áp dụng từng cài đặt đã xác minh. Lưu tệp UTF-8. Nếu thiếu cả hai tệp, Skill dùng tên video làm tiêu đề và để trống mô tả, giữ thẻ có sẵn trong Studio. Kiểm tra trước khi đăng. Ảnh thu nhỏ theo thiết lập mặc định của Studio.

## Bước 3 — Đăng video và lấy link local

> Chọn tập 04 của VUON, cho tôi xem trước tiêu đề, mô tả, thẻ và kênh. Chưa tải lên.

> Tải tập 04 của VUON lên dạng bản nháp. Gửi link theo dõi ngay khi bắt đầu.

> Lên lịch công khai tập 05 của VUON và CHIM vào ngày mai theo giờ Việt Nam, bắt đầu 18 giờ, cách nhau ngẫu nhiên 10 đến 20 phút. Thực hiện và gửi link theo dõi.

> Đăng công khai ngay bản nháp số 47 do Skill này lưu cho VUON, sau khi kiểm tra đúng tiêu đề và kênh.

Các số trong ví dụ chỉ minh họa. Dùng ID trả về sau lần quét. Nếu yêu cầu xem trước thì không có tệp nào được tải. Khi hẹn ngẫu nhiên, giờ trong kế hoạch thực thi có thể khác bản xem trước. Không khóa màn hình hay dùng chuột, bàn phím lúc Skill đang nhập liệu. Để máy hoạt động tới khi Studio xác nhận đã lưu lịch. Hãy dành đủ thời gian tải lên trước giờ công khai.

Mở đúng URL trong trường `monitor` của lệnh `python -B scripts/status.py`. Cổng mặc định là 8765 và có thể thay đổi nếu đang bận. Trang chỉ hoạt động trên máy chạy Skill. Trang cập nhật mỗi 2 giây, danh sách GPM khoảng 8 giây một lần. Nhật ký hiển thị 80 sự kiện gần nhất. Người có quyền truy cập máy có thể xem tên kênh và đường dẫn. Giữ riêng thư mục data.

### Kiểm tra trực quan mà không tải video

1. Mở trang theo dõi và bấm **Xem phát lại thao tác trên Chromium**. Khi không chạy máy chủ, có thể mở trực tiếp `scripts/demo.html` trong trình duyệt.
2. Theo dõi chấm cam di chuyển, tiêu đề cũ bị xóa và chữ “Đắk Lắk mùa mưa” hiện dần. Sau khi khung cuộn xuống, mô tả được thay bằng hai dòng có dấu và nút **Kiểm tra xong** nhận cú bấm. Dùng **Phát lại** để xem lại.
3. Đây là bản phát lại sự kiện từ trang thử. Để chạy kiểm tra mới, dùng `python -B -m unittest discover -s tests -v` từ thư mục Skill. Các bài thử Chromium cần Playwright và Chromium như hướng dẫn trong SKILL.md. Bài thử không điều khiển kênh thật.

## Bước 4 — Theo dõi kết quả và xử lý lỗi

> Báo cáo từng video vừa đăng, kênh, ID YouTube, giờ đã xác nhận, lỗi và những video còn chờ.

> Tạm dừng sau video đang làm. Không hủy lịch trên YouTube.

> Kiểm tra các lỗi. Đối chiếu video số 1 với Studio trước khi cho chạy tiếp. Đừng tải lại nếu đã có ID.

> Tiếp tục hàng chờ đã tạm dừng. Chỉ thực hiện những mục còn chờ.

> Hủy những mục chưa bắt đầu, giữ nguyên video đã tải và lịch đã lưu.

| Trạng thái | Ý nghĩa |
|---|---|
| READY / QUEUED | Sẵn sàng / đã xếp hàng |
| STALE | Tệp cũ sau khi đổi thư mục, thay đổi tệp hoặc khi dữ liệu không còn hợp lệ. Quét lại trước khi dùng |
| Gián đoạn | Tiến trình ngừng khi còn việc chưa hoàn thành. Kiểm tra lịch sử và Studio |
| SKIPPED | Đã bỏ qua |
| CHECKING / SUBMITTING / UPLOADING / SAVING | Đang xác minh, gửi tệp, xử lý hoặc chờ Studio xác nhận |
| DRAFT / PRIVATE / UNLISTED / PUBLIC | Bản nháp / riêng tư / không công khai / công khai |
| SCHEDULED | Đã ghi nhận lịch. Sau giờ hẹn cần kiểm tra Studio để biết đã công khai chưa |
| ARCHIVE | Lịch sử nhập từ hệ thống cũ, có thể chỉ có tiêu đề và ID |
| ERROR / REVIEW | Lỗi trước khi gửi / kết quả chưa rõ. Không tự tải lại |

Khi quét nhiều thư mục, xem từng mục trong kết quả lệnh và nhật ký. SCAN_ERROR là lỗi thư mục, INVALID_FILE là lỗi tệp hoặc thông tin đi kèm, DUPLICATE_CONTENT là trùng nội dung. Đổi tên tệp không thay đổi nội dung. Trạng thái cổng CDP chỉ phản ánh việc lắng nghe tại thời điểm kiểm tra.

### Lịch sử chống trùng

> Cho tôi xem các video đã được Studio xác nhận của CHIM và thời gian xác nhận. Liệt kê riêng các mục cũ chưa kiểm chứng.

Skill giữ video gốc tại chỗ. Cùng nội dung dù đổi tên vẫn bị chặn trên cùng ID kênh bằng SHA-256. Mã này nhận diện tệp giống từng byte. Tệp đã dựng lại có thể khác mã nên Skill còn kiểm tra tên tệp và tiêu đề. Lịch sử nhập cũ chỉ có tiêu đề và ID có thể thiếu thông tin để nhận diện bản đổi tên. Hãy đối chiếu trước khi gửi.

Sau khi Studio xác nhận đúng video và chế độ công khai, riêng tư hoặc không công khai, Skill ghi một lần vào bảng publications trong `data/state.db`. Bản xem bằng Excel là `data/lich_su_dang.csv`, có ID kênh, mã kênh, profile, tên, tệp, tiêu đề, mã nội dung, ID video, chế độ và giờ xác nhận UTC+7. Khi đối chiếu muộn, giờ này có thể khác giờ YouTube phát hành. Đóng CSV nếu Excel khóa tệp, rồi yêu cầu xem trạng thái để xuất lại. Khi cài mới độc lập, giữ dữ liệu cũ trên máy gốc. CSV riêng lẻ không khôi phục được cơ chế chống trùng.

Nháp và lịch hẹn được giữ riêng. Sau giờ hẹn, yêu cầu “Đối chiếu video số 1 với Studio và xác nhận đã công khai chưa”. Lỗi trước khi gửi có thể thử lại. Lỗi sau khi gửi cần đối chiếu để tránh tải hai lần. Kết quả chưa xác minh sẽ không được ghi thành công.

### Câu lệnh chat xử lý nhanh

| Vấn đề | Câu gửi cho AI |
|---|---|
| GPM_OFFLINE, mất kết nối | “Kiểm tra GPM Login và cổng Local API, dò cổng lại rồi liệt kê profile. Không đổi profile.” |
| Trùng cổng hoặc trang mất kết nối | “Chạy lại kiểm tra môi trường, lấy URL localhost thực tế. Giữ nguyên ứng dụng đang dùng cổng cũ.” |
| Sai folder | “Kiểm tra folder VUON, gắn lại D:\Video\Vuon và quét thử, chưa đăng.” |
| Thiếu thư viện | “Tạo .venv trong Skill, cài requirements.txt và kiểm tra lại.” |
| Tên trùng, video thay đổi, lịch sử cũ | “So sánh mã kênh, SHA-256, tên file và ID YouTube. Đưa danh sách cần kiểm tra, đừng tải lại.” |
| Mất tiêu điểm, sai tài khoản, yêu cầu xác minh | “Tạm dừng. Tôi sẽ tự đăng nhập lại. Sau đó hãy kiểm tra đúng profile, kênh và @handle.” |
| LIST_INCOMPLETE | “Đối chiếu tab Shorts hoặc Video, xóa bộ lọc hiển thị và kiểm tra số hàng. Nếu danh sách còn nhiều trang, dừng để đối chiếu.” |
| Giờ hẹn không hợp lệ hoặc DATE_TIME_OR_ZONE | “Kiểm tra múi giờ Việt Nam và giờ còn đủ xa. Nếu video đã tải, đối chiếu bản nháp trước.” |
| ERROR hoặc REVIEW | “Cho tôi biết bước lỗi cuối. Nếu có ID hãy đối chiếu Studio. Chỉ trả về sẵn sàng khi chắc chắn chưa gửi.” |

Việc tạm dừng có hiệu lực giữa hai video. Khi đã gửi tệp, đừng xóa dữ liệu để thử lại. Nếu máy tắt giữa lúc gửi và chưa có ID, cần kiểm tra danh sách Studio trước. Gỡ liên kết hoặc hủy hàng chờ không xóa video trên YouTube.

## Cộng đồng

### Nói ngay trong khung chat

| Việc cần làm | Mẫu câu |
|---|---|
| Xem hồ sơ | “Liệt kê Agent và cho tôi xem ví dụ trả lời của KENH_01.” |
| Tạo Agent cho liên kết mới | “Tạo Agent Mít cho KENH_06, xưng Mít, gọi người xem là bạn. Nói dí dỏm và không dùng emoji.” |
| Cập nhật | “Sửa Agent KENH_02 thành giọng điềm tĩnh hơn, giữ tên An. Đổi câu cảm ơn thành ‘An cảm ơn bạn đã ghé vườn.’” |
| Nhập và xem trước | “Nhập lo01/queue.jsonl vào KENH_01, mã lô T01. Cho xem 20 bài và giờ hẹn, chưa chạy.” |
| Hẹn thật | “Chạy hẹn lịch thật lô T01 của KENH_01 theo danh sách vừa xem.” |
| Quét nháp | “Quét tối đa 15 bình luận mới trên KENH_02, chỉ lưu nháp. Cho tôi xem câu hỏi và lời kể liên quan.” |
| Duyệt | “Duyệt bản trả lời số 7 của KENH_02 và đề xuất thả tim số 9, chưa gửi.” |
| Chạy thật | “Gửi thật các mục đã duyệt số 7 và 9 của KENH_02.” |
| Tự gửi một đợt | “Cho phép tự gửi lời cảm ơn hoặc cảm xúc cho các nháp 11 và 12 của KENH_02 trong lần này.” |
| Tra nhanh | “Xem tiến độ lô T01, các bài lỗi và nhật ký bình luận mới nhất của KENH_01.” |
| Tạm dừng | “Tạm dừng tác vụ cộng đồng, giữ nguyên hàng đợi.” |

**Hồ sơ theo kênh** nằm ở `data/community/agents/<ID kênh>/persona.json`. Bản cài sạch không gắn sẵn hồ sơ. Khi tạo mới, tên mặc định lấy từ tên kênh vừa liên kết. Mỗi hồ sơ có chủ đề, tính cách, cách xưng hô, quy ước emoji, điều cần tránh, ghi nhớ, ví dụ bài và câu trả lời, phiên bản và lần cập nhật. Ví dụ Minh có thể hỏi “Cá vàng ngoi lên mặt nước có phải lúc nào cũng vì đói?”. Khung chat dùng hồ sơ khi soạn. Bộ xử lý tại máy dùng quy tắc, câu mẫu của Agent và trích đoạn kịch bản. Nếu đổi tên, nên đổi cả những ví dụ có nhắc tên cũ.

### Chuẩn bị 20 bài

Sao chép [mẫu 20 dòng](examples/posts_20.jsonl) vào `lo01/queue.jsonl`. Lưu UTF-8, mỗi dòng là một đối tượng JSON độc lập. Không bọc cả tệp trong dấu ngoặc vuông. Thay toàn bộ chữ giữ chỗ và ngày ví dụ bằng ngày tương lai theo UTC+7. Đặt ảnh trong thư mục của tệp hoặc thư mục con. Ví dụ dưới đây có một bài chữ và một bài kèm ảnh.

```jsonl
{"id":"T01-01","alias":"KENH_01","text":"Bạn từng thấy cá vàng ngoi lên mặt nước chưa?","image":"","at":"2099-02-01 12:00","status":"cho_dang"}
{"id":"T01-02","alias":"KENH_01","text":"Góc bể hôm nay có gì mới?","image":"anh/02.jpg","at":"2099-02-02 12:00","status":"cho_dang"}
```

| Trường | Cách điền |
|---|---|
| `id` | Mã duy nhất trên kênh, 1–80 ký tự chữ không dấu, chữ số, `-` hoặc `_`. Dùng tiền tố riêng cho từng lô. |
| `alias` | Mã kênh đang hoạt động. Mỗi tệp chỉ gồm 1 kênh và 1–20 bài. |
| `text` | Nội dung đã chốt, tối đa 1.500 ký tự. Ghi `\n` để xuống dòng trong nội dung, `\"` để viết dấu nháy kép. |
| `image` | Để trống cho bài chữ hoặc dùng đường dẫn tương đối tới một ảnh JPG, PNG hay WebP tối đa 16 MiB. |
| `at` | `YYYY-MM-DD HH:MM` theo giờ Việt Nam, mỗi bài một giờ riêng. Chừa đủ thời gian cho cả lô. |
| `status` | Dùng `cho_dang` khi nhập. Trạng thái chạy lưu trong `data/community/community.db`, tệp đầu vào được giữ nguyên. |

Mã lô truyền riêng khi nhập. Công cụ kiểm tra mã bài, nội dung chuẩn hoá kèm mã băm ảnh và giờ trùng trong lô và lịch sử đã nhập của kênh. Một dòng lỗi sẽ chặn nhập cả lô và ghi nhật ký từng dòng. Chỉnh tệp sau khi nhập không sửa dữ liệu đã xếp hàng. Cần xem lại bài cũ đã đăng thủ công vì lịch sử local có thể chưa có chúng.

### Lệnh trực tiếp khi cần

Mở PowerShell ở thư mục Skill và dùng Python của Skill. Các số và mã xác nhận bên dưới chỉ để minh hoạ.

```powershell
python -B scripts/community_cli.py agent-list
python -B scripts/community_cli.py agent-show --alias KENH_01
python -B scripts/community_cli.py agent-create --alias KENH_06 --name "Mít" --voice "Vui vẻ, nói ngắn"
python -B scripts/community_cli.py agent-update --alias KENH_02 --voice "Điềm tĩnh hơn" --reply-example "An cảm ơn bạn đã ghé vườn."
python -B scripts/community_cli.py posts-import --alias KENH_01 --batch T01 --file "lo01/queue.jsonl"
python -B scripts/community_cli.py posts-status --alias KENH_01
python -B scripts/community_cli.py posts-run --alias KENH_01 --batch T01
python -B scripts/community_cli.py comments-scan --alias KENH_02 --limit 15 --reaction heart
python -B scripts/community_cli.py comments-log --alias KENH_02
python -B scripts/community_cli.py comments-context --alias KENH_02 --video VIDEO_ID
python -B scripts/community_cli.py comments-review --alias KENH_02 --id 7 --action reply --reply "An cảm ơn bạn đã ghé vườn."
python -B scripts/community_cli.py comments-review --alias KENH_02 --id 9 --action heart
python -B scripts/community_cli.py comments-send --alias KENH_02 --ids 7 9
python -B scripts/community_cli.py comments-send --alias KENH_02 --ids 11 12 --auto
```

**Chỉ chạy các lệnh sau khi muốn hẹn hoặc tương tác thật.** Với mỗi lệnh, thay `MA` bằng giá trị `confirm` trong kế hoạch tương ứng vừa xem. Khi dữ liệu đổi, xem lại kế hoạch. Chế độ tự gửi theo lô chỉ áp dụng cho các ID nháp khen và cảm xúc đã chọn. Không bật vĩnh viễn.

```powershell
python -B scripts/community_cli.py posts-run --alias KENH_01 --batch T01 --execute --confirm MA
python -B scripts/community_cli.py comments-send --alias KENH_02 --ids 7 9 --execute --confirm MA
python -B scripts/community_cli.py comments-send --alias KENH_02 --ids 11 12 --auto --execute --confirm MA
```

**Ba nhóm xử lý bình luận**

1. Lời khen và chia sẻ có gợi ý cảm ơn, có thể đổi sang thích hoặc thả tim. Bình luận chỉ có emoji được đề xuất tương tác. Mỗi lần chọn một hành động. Tránh lặp nguyên câu tự động.
2. Câu hỏi cần đúng ID kênh và video. Công cụ kiểm tra MP4 với lịch sử, đối chiếu `LOI_KE.txt` của tập và bản ở `KICH_BAN`. Khi khớp, lưu bản đối chiếu trong `data/community/video_context`. Cần đọc lại trích đoạn trước khi duyệt. Thiếu dữ kiện thì để chờ. Không chọn kịch bản theo tên gần giống.
3. Spam được bỏ qua. Nội dung nhạy cảm hoặc không rõ cần người xem xét trực tiếp. Lệnh `comments-review` nhận `--action skip` để ghi nhận bỏ qua.

Quét mặc định chỉ lưu nháp. Chọn đúng kênh và bộ lọc **Chưa phản hồi** trong Studio. Công cụ chỉ đọc danh sách truy cập được, tối đa 30 mục mỗi đợt và chỉ xử lý mục xác minh được ID. Khi quét lại, mục đã xử lý được bỏ qua. Nếu đổi Agent hoặc người xem sửa chữ, quét lại để duyệt bản mới. Gửi tối đa 5 mục đã chọn mỗi lần. Đây là giới hạn cục bộ của công cụ. Khi giao diện khác, thiếu quyền, có thông báo giới hạn hoặc phải xác minh tài khoản, dừng để kiểm tra.

### Theo dõi và khôi phục

Chạy `python -B scripts/status.py` và mở địa chỉ localhost trả về. Chọn kênh rồi mở **Cộng đồng**. Bốn bảng gồm Agent, bài viết, bình luận và nhật ký. Bộ lọc theo kênh dùng chung với trang video. Trang chỉ dùng để xem. Giữ đúng cửa sổ trình duyệt phía trước trong lúc chạy. Tác vụ cộng đồng dùng chung khóa chuột và bàn phím với video, mỗi lần chỉ chạy một luồng. Công cụ hẹn trực tiếp trên giao diện YouTube, không có tiến trình tự gửi chạy ngầm sau khi nhập.

- `python -B scripts/community_cli.py pause` dừng trước thao tác tiếp theo. `python -B scripts/community_cli.py resume` gỡ cờ dừng. Xem lại kế hoạch rồi chạy tiếp phần còn chờ.
- `cho_dang` là chưa hẹn, `da_hen_lich` là có xác nhận lịch. Sau khi kiểm tra bài đã lên, ghi `python -B scripts/community_cli.py posts-reconcile --alias KENH_01 --batch T01 --id T01-01 --verified da_dang --post-id ID_BAI_THAT`. Nếu mới hẹn, dùng `da_hen_lich`.
- `loi` trước bước gửi sẽ dừng lô. Khi đã khắc phục và kiểm tra chưa gửi, dùng `python -B scripts/community_cli.py posts-reconcile --alias KENH_01 --batch T01 --id T01-01 --verified chua_gui`. Công cụ sẽ kiểm tra lại giờ và tệp ảnh.
- `dang_gui` sau khi mất kết nối hoặc `can_doi_chieu` cần kiểm tra trực tiếp trên YouTube. Không tự gửi lại. Với bình luận đã đối chiếu, dùng `python -B scripts/community_cli.py comments-reconcile --alias KENH_02 --id 7 --verified da_gui` hoặc `bo_qua`.
- Lưu riêng `data/community` nếu sao lưu. Thư mục này có bình luận, nháp, hồ sơ và lời kể. Không công khai thư mục hay chia sẻ trang quan sát với người không có quyền.

## Khi tải video bằng Chrome

Công cụ dùng chung một kết nối trong mỗi lô của cùng profile. Chrome có thể hỏi Allow khi bắt đầu kết nối mới. Chỉ cấp quyền khi chính bạn yêu cầu điều khiển. Kiểm tra môi trường thông thường không cần quyền điều khiển.

Công cụ ưu tiên tab Studio đang chọn khi không có hộp thoại. Nếu cần, công cụ mở trang chủ Studio một lần để bắt đầu. Khi đổi kênh, công cụ bấm ảnh đại diện → Chuyển đổi tài khoản → chọn đúng tên và @handle. Công cụ kiểm tra mã kênh, tên và @handle trong cùng tab trước khi chọn tệp. Nếu thông tin sai hoặc mất tiêu điểm, lô sẽ dừng để tránh gửi nhầm.

Khi nhập giờ hẹn, công cụ nhấn Enter, bỏ khoảng trắng thừa khi đối chiếu và kiểm tra ngày, giờ cùng múi giờ Việt Nam. Nếu danh sách giờ che nút, công cụ đóng riêng danh sách. Nếu ô giờ vẫn nhận phím và nút bị khóa hoặc có cảnh báo, công cụ nhấn Tab một lần để Studio ghi nhận giờ. Công cụ chờ tối đa 24 giây ở bước kiểm tra nút, bấm Lên lịch một lần khi đã sẵn sàng rồi đối chiếu kết quả đúng ID video.

Nếu đã tải lên mà gặp lỗi, giữ bản có ID và đối chiếu trong Studio. Xem [cách xử lý từng lỗi](references/studio.md) trước khi tiếp tục. Khi quay về Chi tiết, bấm Hiện thêm nếu mục cài đặt nâng cao đã bị thu gọn.

Con trỏ ảo cuộn tại chỗ khi nằm trong đúng vùng cuộn. Con trỏ gắn với cửa sổ Chrome trong suốt lô, kể cả lúc chờ và khi chọn tệp. Chuyển sang ứng dụng khác sẽ che con trỏ cùng cửa sổ Chrome. Khi dừng hoặc hoàn thành lô, công cụ giải phóng con trỏ và kết nối.
