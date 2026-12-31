# Cập nhật skill đăng video qua GitHub

## Cập nhật trên máy đã cài

Trong thư mục skill đã có trình cập nhật và `config.local.json`, chạy `python -I -B -X utf8 scripts/updater.py update --dry-run` để xem nội dung thay đổi. Khi đã kiểm tra đúng nguồn và phiên bản, chạy `python -I -B -X utf8 scripts/updater.py update`. Trong chat, dùng `$skill-dang-video update --dry-run` hoặc `$skill-dang-video update`. Trình cập nhật chỉ chạy khi được gọi.

## Hướng dẫn cho Chủ

Giữ một kho GitHub dành riêng cho Core. Đặt `SKILL.md`, `update-manifest.json`, `scripts/` ngay ở gốc kho. Chọn kho Private cho nội bộ, giới hạn người được ghi và bảo vệ nhánh nhân viên sử dụng. Người được phép đẩy mã lên nhánh phát hành có thể thay đổi chương trình chạy trên máy nhân viên. SHA-256 phát hiện tải sai tệp, quyền kiểm soát kho quyết định độ tin cậy của bản phát hành.

### Xuất bản lần đầu và các lần sửa

1. Sửa mã trong bản làm việc của chủ. Trong PowerShell ở thư mục chứa `SKILL.md`, dùng Python 3.11 trở lên. Đặt giá trị thật cho kho, nhánh và chọn một đường dẫn trống mới ở ngoài thư mục skill. Lệnh `export` tự tính SHA-256 theo byte rồi xuất đúng Core với manifest vào thư mục mới. Nếu có cảnh báo dữ liệu riêng, tách dữ liệu đó trước. Không dùng thư mục vận hành làm thư mục Git.

~~~powershell
$kho = 'https://github.com/phamngocthu661-lang/skill-dang-video.git'
$nhanh = 'main'
$ban = Join-Path $env:TEMP ("skill-core-" + [guid]::NewGuid())
$repo = Join-Path $env:TEMP ("skill-repo-" + [guid]::NewGuid())
python -I -B -X utf8 scripts/updater.py export "$ban"
if ($LASTEXITCODE -ne 0) { throw "Không xuất được Core" }
python -B -X utf8 -m unittest discover -s "$ban/tests" -p test_updater.py -v
if ($LASTEXITCODE -ne 0) { throw "Kiểm thử thất bại" }
~~~

2. Nếu kho GitHub mới tạo hoàn toàn trống, khởi tạo Git trong thư mục vừa xuất.

~~~powershell
$repo = $ban
git -C "$repo" init -b "$nhanh"
git -C "$repo" remote add origin "$kho"
~~~

Nếu đã có nhánh trên GitHub, dùng hai lệnh dưới đây thay cho thao tác khởi tạo. Xác nhận bản làm việc có đủ các thay đổi mới nhất trên nhánh trước khi xuất bản.

~~~powershell
git clone --single-branch --branch "$nhanh" "$kho" "$repo"
if ($LASTEXITCODE -ne 0) { throw "Không tải được nhánh" }
Get-ChildItem -LiteralPath "$ban" -Force | Copy-Item -Destination "$repo" -Recurse -Force
~~~

3. Kiểm tra danh sách tệp và nội dung thay đổi. Giữ `.gitattributes` để Git bảo toàn dấu xuống dòng. Đối chiếu mã băm của bản đưa lên Git với bản xuất. Nếu có tệp ngoài danh sách hoặc dữ liệu riêng thì dừng. Không đưa cấu hình, khóa, hồ sơ, video, log, ZIP sao lưu hay thư mục data lên GitHub.

~~~powershell
git -C "$repo" add --all
git -C "$repo" diff --cached --stat
git -C "$repo" diff --cached
$files = Get-ChildItem -LiteralPath "$ban" -File -Recurse -Force
$tracked = @(git -C "$repo" ls-files)
if ($tracked.Count -ne $files.Count) { throw "Danh sách Git khác bản xuất" }
foreach ($f in $files) {
    $name = $f.FullName.Substring($ban.Length + 1).Replace('\','/')
    $expected = git -C "$repo" hash-object --no-filters -- "$($f.FullName)"
    $staged = git -C "$repo" rev-parse ":$name"
    if ($LASTEXITCODE -ne 0 -or $staged -ne $expected) { throw "Sai nội dung Git ở $name" }
}
~~~

4. Khi đã kiểm tra, tạo commit và đẩy lên nhánh phát hành hoặc dùng pull request nếu kho yêu cầu xét duyệt.

~~~powershell
git -C "$repo" commit -m "Cập nhật Core skill đăng video"
if ($LASTEXITCODE -ne 0) { throw "Chưa tạo được commit" }
git -C "$repo" push -u origin "$nhanh"
git -C "$repo" rev-parse HEAD
~~~

Báo nhân viên tên kho, nhánh, chế độ riêng tư và commit sau khi GitHub nhận bản mới. Chạy `update --dry-run` trên một máy thử trước khi phổ biến. Nếu thư viện thay đổi, thông báo riêng cho nhân viên cách cài trong môi trường ảo. Trình cập nhật không chạy pip.

### Giới hạn và cách phục hồi

- Danh sách Core được cố định trong `scripts/updater.py`. Thay đổi nội dung tệp đã duyệt được phép. Nếu thêm, xóa hay đổi tên tệp Core, cần duyệt lại danh sách và phân phối bản cài tương thích. Tệp lạ trên máy nhân viên được giữ nguyên.
- Nếu bản mới yêu cầu trường cấu hình, khai báo đường dẫn khóa trong `required_config` của manifest trước khi xuất. Ví dụ `["studio.region"]`. Trường `required_local_files` chứa tên tệp bắt buộc ở gốc skill. Thiếu mục nào, chương trình thông báo và dừng trước khi ghi. Không tự điền dữ liệu riêng.
- Nếu một bản đã cập nhật thành công có lỗi nghiệp vụ, chủ dùng `git revert` cho commit phát hành trong kho, kiểm tra lại Core và manifest, rồi phát hành commit sửa. Máy nhân viên chạy lại `update`. Bản sao lưu ở `backups/` dành cho khôi phục Core, không chứa dữ liệu riêng đang vận hành. Hạn chế quyền truy cập vì các bản sao lưu từ trước lần tách dữ liệu có thể chứa mẫu cũ.

## Hướng dẫn cho Nhân viên

### Cài lần đầu

1. Nhận ZIP sạch có `scripts/updater.py` từ chủ. Xem `CAI_DAT_MAY_MOI.md`. Đặt thư mục `skill-dang-video` trong `%USERPROFILE%\.agents\skills\`. Nếu đã có bản cũ đang hoạt động, không giải nén đè lên dữ liệu. Nhờ chủ kiểm tra chuyển đổi một lần nếu máy chưa có trình cập nhật.
2. Trong PowerShell tại thư mục chứa `SKILL.md`, tạo hai tệp Local còn thiếu. Lệnh giữ nguyên tệp đã có.

~~~powershell
if (!(Test-Path -LiteralPath config.local.json)) { Copy-Item config.example.json config.local.json }
if (!(Test-Path -LiteralPath update_preserve.json)) { Copy-Item update_preserve.example.json update_preserve.json }
~~~

3. Điền `config.local.json` theo thông tin do chủ cung cấp. Ví dụ kho nội bộ dưới đây dùng nhánh main. Chỉ đặt `private` thành `false` nếu kho công khai.

~~~json
{
  "repository": "phamngocthu661-lang/skill-dang-video",
  "branch": "main",
  "private": true,
  "auth": "gh"
}
~~~

Với cấu hình trên, chạy `gh auth status --hostname github.com` để kiểm tra tài khoản của máy có quyền đọc kho. Nếu cần, dùng `gh auth login --hostname github.com`. Trình cập nhật dùng GitHub CLI để đọc dữ liệu, không lưu mã đăng nhập trong cấu hình. Mỗi máy dùng tài khoản riêng được cấp quyền đọc.

Nếu muốn dùng token thay cho GitHub CLI, đổi giá trị `auth` thành `token` cho kho riêng. Tạo token GitHub fine-grained chỉ cho kho này, cấp Contents ở mức Read-only. Đặt token trong biến môi trường `SKILL_GITHUB_TOKEN` hoặc tệp `.env` ở gốc skill với một dòng `SKILL_GITHUB_TOKEN=GIÁ_TRỊ_THẬT`. Không dán token vào chat, không gửi cho người khác. Biến môi trường có ưu tiên cao hơn tệp. Chế độ anonymous dành cho kho công khai không gửi token.

4. Trong `update_preserve.json`, có thể thêm tên tệp, mẫu như `examples/*.jsonl` hay thư mục kết thúc bằng `/` vào mảng `preserve`. Quy tắc mặc định vẫn có hiệu lực. Nếu bản phát hành muốn thay đổi tệp Core được bảo vệ hoặc đã sửa tại máy, toàn bộ cập nhật sẽ dừng để bạn xử lý. Cấu hình cá nhân, hồ sơ Agent và dữ liệu trong `data/` không thuộc Core.

### Khi chủ báo có bản mới

Kết thúc thao tác đăng video và chỉnh sửa trước khi cập nhật. Mở Codex tại máy đang dùng, gửi từng lệnh.

~~~text
$skill-dang-video update --dry-run
$skill-dang-video update
~~~

Có thể dùng PowerShell ngay tại thư mục skill.

~~~powershell
python -I -B -X utf8 scripts/updater.py update --dry-run
python -I -B -X utf8 scripts/updater.py update
~~~

Lệnh đầu chỉ xem trước. So sánh mã commit với chủ, xem các tệp Core dự kiến thay đổi và cảnh báo. Lệnh sau tra cứu lại nhánh, khóa tác vụ, kiểm tra SHA-256 và cú pháp, sao lưu bản hiện tại rồi thay từng tệp. Mỗi lần chạy cố định một commit. Nếu chủ vừa sửa nhánh, chạy xem trước lại. Tải theo đường dẫn Core đã duyệt qua GitHub API, không cần cài Git ở máy nhân viên.

Kết quả ghi nối tiếp vào `update_history.jsonl`, gồm thời gian, commit trước và sau, danh sách tệp của giao dịch, vị trí sao lưu và trạng thái. `version.local.json` quản lý mã phiên bản. Đây là các tệp vận hành do trình cập nhật quản lý. Sau khi cập nhật, mở phiên Codex mới và khởi động lại công cụ theo dõi nếu đang dùng để nạp mã mới.

Khi ghi lỗi, trình cập nhật tự khôi phục bản trước. Nếu mất điện hoặc đóng giữa chừng, giữ nguyên `.update-pending.json` và `backups/`. Gửi `$skill-dang-video update --recover` hoặc chạy `python -I -B -X utf8 scripts/updater.py update --recover`. Lệnh này chỉ xử lý giao dịch dang dở. Chạy xem trước lại sau khi khôi phục. Nếu báo có sửa đổi ngoài giao dịch, dừng và liên hệ chủ.

Khi nghiệm thu ngoại tuyến, chủ có thể dùng `python -I -B -X utf8 scripts/updater.py update --dry-run --source-dir "D:\ThuMucCoreDaKiemTra"` để đối chiếu một thư mục xuất tin cậy.
