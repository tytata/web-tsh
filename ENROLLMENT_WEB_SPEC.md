# Đặc tả ứng dụng web tạo workbook học viên

## Mục đích

Cung cấp giao diện web có xác thực để tạo workbook học viên bốn trang tính từ
workbook phản hồi và thư mục ảnh học viên được đánh số. Phát triển và kiểm thử
ứng dụng trên Windows qua localhost trước, sau đó chạy cùng ứng dụng và lược
đồ SQLite trong Docker trên Linux. Giữ nguyên hành vi workbook đã được duyệt
trong [đặc tả tạo workbook](./ENROLLMENT_EXCEL_SPEC.md).

## Người dùng và quyền truy cập

- Người dùng phải đăng nhập bằng tên người dùng và mật khẩu trước khi tải
  tệp lên, tạo tác vụ hoặc lấy kết quả. Không có chức năng đăng ký công khai.
- Lưu tài khoản trong SQLite; chỉ lưu mã băm mật khẩu, tuyệt đối không lưu
  mật khẩu dạng rõ. Tên tài khoản khởi tạo là `admin`; chỉ tạo tài khoản này
  khi chưa có tài khoản admin, bằng mật khẩu khởi tạo được cấu hình riêng tư
  qua môi trường. Không đưa mật khẩu mặc định có thể sử dụng vào mã nguồn hoặc
  image ứng dụng và không tự đặt lại mật khẩu đã tồn tại khi khởi động.
- Cung cấp script quản lý mật khẩu riêng để cập nhật mã băm mật khẩu admin
  trong cơ sở dữ liệu SQLite đã cấu hình. Script phải yêu cầu nhập mật khẩu
  tương tác thay vì nhận mật khẩu qua tham số dòng lệnh và không ghi mật khẩu
  vào log.
- Khi phát triển trên Windows, web server chỉ bind vào `127.0.0.1` và chỉ cho
  phép HTTP để kiểm thử trên máy cục bộ. Không đưa chế độ này ra mạng.
- Khi triển khai Docker, lưu SQLite trong Docker volume riêng tư, giữ service
  ứng dụng ở phía sau Caddy và phục vụ lưu lượng bên ngoài qua HTTPS. Không
  dùng cấu hình HTTP phát triển cục bộ cho triển khai công khai.
- Giữ tệp của từng tác vụ ở chế độ riêng tư, không cho tác vụ hoặc người dùng
  khác truy cập.
- Thư viện template dùng lại chỉ dành cho admin đã xác thực.
- Không ghi dữ liệu học viên, nội dung ảnh hoặc tên file tải lên có dữ liệu
  cá nhân vào log ứng dụng.
- Xóa tệp đã tải lên, workbook tạo ra và trạng thái tác vụ không muộn hơn 24
  giờ sau khi tải lên. Người dùng có thể xóa tác vụ sớm hơn. Template dùng
  lại trong thư viện không thuộc thời hạn này và được giữ cho đến khi admin
  chủ động xóa.
- Bảo vệ phiên đăng nhập và xác thực mật khẩu khỏi CSRF, đánh cắp phiên và
  thử mật khẩu lặp lại. Dùng cấu hình cookie phiên an toàn khi triển khai
  HTTPS; chỉ cho phép cookie không có cờ `Secure` trong môi trường loopback
  phát triển.

## Luồng người dùng và giao diện

1. Người dùng mở ứng dụng và đăng nhập bằng tài khoản admin đã khởi tạo.
2. Admin có thể tải template `.xlsx` gồm bốn worksheet lên thư viện dùng lại.
   Ứng dụng xác thực template và hiển thị tên file, dung lượng, thời gian tải
   lên. Admin có thể chọn template cho tác vụ hoặc xóa template đã lưu.
3. Với mỗi tác vụ, người dùng chọn một template đã lưu, rồi tải lên một
   workbook phản hồi `.xlsx` bằng hộp chọn tệp. Không cần tải template lên lại.
4. Người dùng chọn thư mục ảnh được đánh số nếu trình duyệt hỗ trợ. Cung cấp
   phương án tải ZIP ảnh cho trình duyệt không hỗ trợ chọn thư mục. Xác thực
   các mục trong archive trước khi xử lý; không giải nén tệp ra ngoài thư mục
   tạm riêng của tác vụ.
5. Ứng dụng xác thực template và đầu vào, rồi hiển thị tóm tắt bảo vệ riêng tư:
   tên workbook phản hồi, mã khóa đã đọc, số dòng phản hồi không rỗng, số ảnh
   dùng được và cảnh báo ảnh không khớp hoặc trùng số. Không hiển thị danh
   sách học viên hoặc giá trị trường dữ liệu học viên.
6. Người dùng bắt đầu tạo workbook. Giao diện hiển thị các trạng thái xác
   thực, xử lý và hoàn tất; ngăn gửi lặp khi tác vụ đang chạy. Khi lỗi, hiển
   thị thông báo có hướng xử lý, không để lộ đường dẫn máy chủ hay dữ liệu
   nhạy cảm.
7. Khi thành công, hiển thị tên file đầu ra và nút **Lưu vào thư mục**. Chỉ
   dùng tính năng ghi tệp vào thư mục cục bộ của trình duyệt sau khi người
   dùng chủ động thao tác và cấp quyền. Tính năng này cần ngữ cảnh trình duyệt
   an toàn và không được hỗ trợ đồng đều; luôn có phương án tải xuống thông
   thường.
8. Kết quả chỉ tồn tại đến khi hết hạn 24 giờ của tác vụ hoặc đến khi người
   dùng xóa tác vụ sớm hơn.

Giao diện phải dùng được trên máy tính và thiết bị di động. Màn hình chính
phải thể hiện trình tự rõ ràng giữa đầu vào, tóm tắt xác thực, thao tác tạo,
tiến độ và kết quả.

## Tệp và hành vi workbook

- Admin tải template `.xlsx` có bốn worksheet lên thư viện một lần. Xác thực
  workbook được hỗ trợ trước khi thêm vào thư viện. Ứng dụng không được yêu
  cầu template cấu hình sẵn hoặc có mặt trên máy chủ khi khởi động.
- Lưu workbook template dùng lại dưới dạng tệp trong thư mục con `templates`
  riêng tư của `STORAGE_ROOT`; lưu mã định danh, tên hiển thị an toàn, dung
  lượng và thời điểm tải lên trong SQLite. Không lưu nội dung workbook dưới
  dạng BLOB trong SQLite.
- Giữ template thư viện qua các lần khởi động lại ứng dụng cho đến khi admin
  chủ động xóa. Giới hạn tổng dung lượng thư viện là 500 MB. Nếu tệp mới làm
  vượt giới hạn, từ chối với lỗi rõ ràng và giữ nguyên các template hiện có.
- Chỉ yêu cầu admin đã xác thực mới được liệt kê, tải lên, chọn hoặc xóa
  template trong thư viện. Chỉ chấp nhận upload `.xlsx` có đúng bốn worksheet.
  Dùng mã định danh do máy chủ tạo và tên lưu an toàn; không dùng tên file từ
  client làm đường dẫn hệ thống tệp.
- Khi tạo tác vụ, xác minh mã template được chọn và sao chép workbook vào thư
  mục tạm riêng của tác vụ. Bản sao tuân theo thời hạn của tác vụ. Xóa template
  trong thư viện chỉ ảnh hưởng tác vụ mới; không làm hỏng tác vụ đã có bản sao.
- Chỉ xóa metadata của template sau khi tệp đã được xóa thành công. Nếu xóa
  tệp thất bại, trả lỗi rõ ràng và giữ template trong danh sách để admin thử
  lại.
- Lưu bản sao template của tác vụ, workbook phản hồi, ảnh và đầu ra trong khu
  vực riêng theo từng tác vụ; xóa cùng trạng thái tác vụ không muộn hơn 24 giờ
  sau khi tải lên hoặc sớm hơn khi người dùng yêu cầu. Template gốc trong thư
  viện không thuộc quy trình dọn dẹp theo tác vụ. Không lưu workbook phản hồi
  hoặc ảnh trong thư viện template.
- Đọc mã khóa từ tên file workbook phản hồi.
- Ghép ảnh với STT tuần tự của dòng phản hồi bằng số đứng đầu tên ảnh, không
  ghép theo tên học viên.
- Giữ nguyên hành vi đầu ra, định dạng, bốn worksheet, mã khóa, cách ghép ảnh,
  ảnh Excel **Place in Cell** nguyên bản và độ phân giải pixel ảnh nguồn theo
  [đặc tả tạo workbook](./ENROLLMENT_EXCEL_SPEC.md).
- Dùng mã khóa trong tên file phản hồi làm nguồn chuẩn cho tên file đầu ra và
  nội dung workbook. Thay placeholder khóa dạng `N.xx` (trong đó `N` là cấp
  khóa dạng số, ví dụ `1.xx` hoặc `2.xx`) trong tên file template đã chọn; thay
  mã khóa hiện có trong tên worksheet và nội dung văn bản/ô được tạo từ
  template (ví dụ `2.18`) bằng mã khóa nguồn. Giữ nguyên giá trị lấy từ
  workbook phản hồi và các số không liên quan. Thay `ddmmyyy` bằng ngày chạy
  theo định dạng `ddmmyyyy`. Không ghi đè template đã tải lên hoặc âm thầm ghi
  đè tệp của tác vụ khác.
- Nếu workbook phản hồi không có cột `GH`, để trống các ô `GH` đích và tiếp
  tục xử lý. Thiếu trường nguồn bắt buộc khác vẫn là lỗi.
- Thiếu ảnh thì để trống ô ảnh tương ứng. Thông báo số ảnh không dùng được
  hoặc bị thiếu mà không ngăn tạo workbook. Từ chối ảnh có số thứ tự trùng và
  workbook không hợp lệ/không ghép được, kèm lỗi rõ ràng.
- Mở lại và xác thực workbook được tạo trước khi cung cấp cho người dùng.
- Tiếp tục hỗ trợ script dòng lệnh hiện có. Khi truyền tường minh `--template`,
  dùng trực tiếp template đó, không mở hộp thoại; hành vi tạo workbook theo
  [đặc tả tạo workbook](./ENROLLMENT_EXCEL_SPEC.md).

## Phát triển cục bộ, Docker và yêu cầu xử lý ảnh

- Tài liệu hóa cách chạy Windows localhost bằng một tệp SQLite ổn định, không
  cần nhà cung cấp OIDC, tên miền công khai hoặc Caddy.
- Lược đồ SQLite phải dùng được trong phát triển Windows và Docker. Docker
  phải giữ cơ sở dữ liệu trong volume riêng để tài khoản còn tồn tại sau khi
  thay container.
- Tài liệu hóa cách khởi tạo mật khẩu admin qua cấu hình riêng tư và cách đổi
  bằng script quản lý mật khẩu.
- Triển khai Docker phải giữ cơ sở dữ liệu và tệp tải lên riêng tư, sử dụng
  Caddy để phục vụ tên miền công khai đã cấu hình qua HTTPS.
- Ứng dụng web và xử lý workbook phải chạy được trong Linux Docker container
  mà không cần Microsoft Excel, Windows COM hoặc `pywin32`.
- Thay bước đặt ảnh trong ô hiện phụ thuộc Excel COM bằng phương pháp xử lý
  workbook chạy đa nền tảng. Phương pháp phải tạo ảnh **Place in Cell** nguyên
  bản và giữ nguyên kích thước pixel đầy đủ của từng ảnh nhúng. Không chấp
  nhận ảnh nổi, ảnh đã giảm độ phân giải hoặc phương án dự phòng tạo cảm giác
  thành công nhưng không đạt yêu cầu.
- Trước khi coi việc triển khai hoàn tất, xác minh workbook tạo ra bằng Excel
  và chạy các kiểm thử hồi quy workbook hiện có trong Linux container. Nếu
  không thể đạt hành vi ảnh trong ô một cách đa nền tảng, dừng và xin duyệt
  thiết kế thay thế; không âm thầm hạ thấp yêu cầu workbook.
- Cung cấp cấu hình Docker Compose với reverse proxy Caddy để phục vụ ứng dụng
  qua HTTPS cho tên miền công khai đã cấu hình. Tên miền phải được cấu hình từ
  bên ngoài và Caddy phải có khả năng xin/gia hạn chứng chỉ HTTPS.
- Hỗ trợ triển khai web app cạnh một hệ thống Docker Linux hiện có mà Caddy
  đã chiếm các cổng HTTP/HTTPS công khai. Ở chế độ này, chỉ chạy service web,
  nối vào network Caddy hiện có và dùng Caddy đó làm reverse proxy công khai.
  Không chạy Caddy thứ hai và không publish cổng web ra máy host.
- Bản thân ứng dụng không được tuyên bố tự cấp tên miền công khai hoặc máy
  chủ đám mây.

## Yêu cầu bảo mật và độ tin cậy

- Bắt buộc xác thực và phân quyền trên mọi yêu cầu xem trạng thái, xóa hoặc
  tải kết quả của tác vụ.
- Dùng hàm băm mật khẩu cho thông tin xác thực SQLite; không lưu hoặc ghi log
  mật khẩu dạng rõ. Không cho phép đăng ký tài khoản công khai.
- Giới hạn tần suất đăng nhập sai và dùng bảo vệ CSRF cho yêu cầu làm thay đổi
  trạng thái.
- Dùng vùng lưu trữ tạm riêng cho từng tác vụ, mã tác vụ khó đoán và quy trình
  dọn dẹp vẫn chạy sau lỗi hoặc khởi động lại.
- Giữ tệp template thư viện trong vùng lưu trữ máy chủ riêng tư và metadata
  trong SQLite. Áp dụng giới hạn tổng 500 MB; không xóa template thư viện
  trong lúc dọn dữ liệu tác vụ sau 24 giờ.
- Áp dụng các giới hạn sau trước khi xử lý workbook:
  - Mỗi template dùng lại phải là workbook `.xlsx` có đúng bốn worksheet.
  - Workbook phản hồi tối đa 25 MB.
  - Mỗi ảnh tối đa 20 MB.
  - Tối đa 200 ảnh.
  - Tổng dữ liệu mỗi yêu cầu tải lên và tổng dữ liệu ZIP sau giải nén tối đa
    500 MB. Giới hạn tổng riêng cho thư viện template lâu dài cũng là 500 MB.
- Từ chối loại tệp không hỗ trợ và archive hỏng trước khi xử lý workbook.
- Không tin cậy tên tệp từ client hoặc đường dẫn trong archive khi tạo đường
  dẫn hệ thống tệp. Ngăn path traversal và lạm dụng giải nén archive.
- Trả lỗi xác thực/xử lý rõ ràng; không tiết lộ stack trace, đường dẫn cục bộ,
  thông tin xác thực hoặc dữ liệu của tác vụ khác.
- Tác vụ thất bại không được hiển thị như thành công hoặc làm lộ đầu ra chưa
  hoàn chỉnh.

## Tiêu chí nghiệm thu

1. Người chưa đăng nhập không thể tải đầu vào, xem tác vụ hoặc lấy đầu ra.
   Admin đã khởi tạo đăng nhập được bằng mật khẩu cấu hình.
2. SQLite chỉ lưu mã băm mật khẩu. Script đổi mật khẩu bên ngoài cập nhật được
   mật khẩu admin mà không đưa mật khẩu mới vào lịch sử shell hoặc log ứng
   dụng.
3. Ứng dụng khởi động được khi chưa cấu hình template trên máy chủ. Admin có
   thể tải một template bốn worksheet hợp lệ lên một lần, xem trong thư viện,
   chọn cho nhiều tác vụ và xóa khỏi thư viện.
4. Bản xem trước báo mã khóa, số lượng đầu vào và chỉ rõ số ảnh thiếu, không
   dùng được hoặc trùng mà không làm lộ dữ liệu từng học viên.
5. Tác vụ hợp lệ tạo workbook đạt toàn bộ tiêu chí áp dụng trong
   [đặc tả workbook](./ENROLLMENT_EXCEL_SPEC.md), gồm ảnh **Place in Cell**
   nguyên bản và giữ đủ độ phân giải pixel nguồn.
6. Phát triển Windows chạy trên loopback với SQLite, không cần OIDC, DNS công
   khai hoặc Docker.
7. Tạo workbook được trong Linux Docker container mà không cần cài Excel.
8. Người dùng lưu được kết quả vào thư mục đã chọn ở trình duyệt hỗ trợ và
   tải xuống được ở mọi trình duyệt được hỗ trợ.
9. Bản sao template của tác vụ và các tệp khác được cách ly giữa các tác vụ,
   không bị ghi log dưới dạng dữ liệu cá nhân và bị xóa trong vòng 24 giờ
   hoặc sớm hơn theo yêu cầu. Template gốc trong thư viện chỉ bị xóa khi
   admin chủ động yêu cầu.
10. Giới hạn dung lượng tệp và giải nén archive được thực thi; đầu vào không
    hợp lệ báo lỗi có hướng xử lý và không để lại kết quả có vẻ thành công.
11. Có thể build và khởi động ứng dụng cùng Caddy bằng Docker Compose theo
    hướng dẫn cho tên miền đã cấu hình.
12. Khi tên workbook phản hồi có mã khóa `2.18`, placeholder `2.xx` trong tên
    file đầu ra và mã khóa hiện có trong tên worksheet/văn bản template được
    thay bằng `2.18`; số không liên quan và dữ liệu phản hồi được giữ nguyên.
13. Khi tên workbook phản hồi có mã khóa `1.53` và template có `1.xx`, tên
    đầu ra, tên worksheet và văn bản template dùng `1.53`. Nếu phản hồi không
    có cột `GH`, ô `GH` đích để trống và tác vụ hoàn tất; thiếu trường nguồn
    bắt buộc khác phải báo lỗi rõ ràng.
14. Template hợp lệ được lưu thành tệp riêng tư kèm metadata SQLite, tồn tại
    qua lần khởi động lại và được chọn dùng lại cho nhiều tác vụ mà không phải
    tải lên lần nữa. Dung lượng tính vào giới hạn tổng 500 MB; upload vượt
    giới hạn bị từ chối mà không làm thay đổi thư viện hiện có.
15. Chọn template thư viện sẽ sao chép nó vào thư mục riêng của tác vụ mới.
    Xóa mục thư viện xóa tệp gốc nhưng không ảnh hưởng tác vụ đã có bản sao
    hoặc thời hạn 24 giờ của tác vụ đó.
16. Template không hợp lệ không bao giờ được thêm vào thư viện. Chỉ admin đã
    xác thực được liệt kê, tải lên, chọn hoặc xóa template. Nếu xóa tệp thất
    bại, mục thư viện vẫn hiển thị để thử lại.
17. Workbook phản hồi và ảnh thuộc phạm vi từng tác vụ, được xóa theo thời
    hạn hiện có 24 giờ hoặc khi người dùng xóa sớm hơn; không lưu chúng trong
    thư viện template.
18. Trên Windows, launcher có thể cài Docker Desktop bằng `winget` chỉ sau
    khi người dùng xác nhận, hoặc tiếp tục nếu Docker Desktop đã có. Launcher
    thông báo nếu cần quyền quản trị, cài WSL 2 hoặc khởi động lại Windows,
    không tuyên bố triển khai sẵn sàng khi các bước đó chưa hoàn tất.
19. Launcher Windows chỉ tạo `.env` khi file chưa tồn tại. Launcher hỏi tên
    miền công khai và mật khẩu admin khởi tạo, tạo secret ứng dụng mạnh,
    không hiển thị/ghi log mật khẩu và không ghi đè cấu hình triển khai đang
    có.
20. Launcher kiểm tra cấu hình Compose, build và khởi động app cùng Caddy,
    chờ kiểm tra tình trạng app và báo URL HTTPS cùng các điều kiện DNS,
    firewall hoặc chứng chỉ còn phụ thuộc môi trường bên ngoài.
21. Sau khi người dùng xác nhận rõ ràng, launcher cấu hình chạy sau khi người
    dùng Windows đăng nhập. Tại thời điểm đăng nhập, launcher khởi chạy
    Docker Desktop nếu cần, chờ Docker Engine sẵn sàng rồi chạy Compose.
    Không khởi chạy trước khi đăng nhập và không cài như Windows service.
    Container app và Caddy giữ chính sách tự khởi động lại.
22. Launcher không xóa hoặc tạo lại volume lâu dài trong quá trình deploy
    thông thường hay cập nhật. Dữ liệu SQLite, template tải lên và dữ liệu
    chứng chỉ/cấu hình Caddy còn nguyên sau khi build lại container.
23. Launcher Linux xác minh Docker Engine và plugin Compose đã có, không cài
    hoặc thay đổi gói hệ thống. Chỉ tạo cấu hình triển khai khi chưa có, tạo
    `APP_SECRET_KEY` mạnh, yêu cầu nhập mật khẩu admin khởi tạo không hiển
    thị/ghi log và không ghi đè cấu hình hiện có.
24. Triển khai Linux kết nối được với hệ thống Caddy Compose có sẵn qua đường
    dẫn cấu hình. Service web chạy trên network Docker bên ngoài hiện có của
    Caddy sau khi kiểm tra tình trạng web; không khởi chạy Caddy thứ hai và
    không mở cổng web ra host. Cổng nội bộ 8000 của web có thể trùng cổng nội
    bộ 8000 của API vì chúng thuộc container khác nhau; Caddy định tuyến theo
    tên service (`web:8000` và `api:8000`).
25. Với cấu hình Caddy hiện có, launcher Linux chỉ đổi upstream của site HTTPS
    mặc định từ `web:3000` thành `web:8000` trên Docker network riêng tư.
    Truy cập ứng dụng mới tại `https://hoctruongsinhhoc.ddns.net/` bằng cổng
    HTTPS mặc định, không có hậu tố cổng. URL service cũ
    `https://hoctruongsinhhoc.ddns.net:8000/` được giữ nguyên; launcher giữ
    site API đang chạy trên cổng Caddy 8443 và không thay đổi chuyển tiếp
    cổng ở host/router.
26. Trước khi thay đổi định tuyến Caddy, launcher lưu cấu hình gốc, xác thực
    Caddyfile đã cập nhật và chỉ reload Caddy sau khi kiểm tra tình trạng web
    thành công. Nếu xác thực hoặc reload thất bại, launcher phục hồi Caddyfile
    gốc và báo lỗi; không được báo triển khai thành công.
27. Cập nhật và khởi động lại trong môi trường Linux giữ nguyên volume dữ
    liệu web và Caddy hiện có. Quy trình triển khai thông thường không xóa
    volume lâu dài.

## Cấu hình triển khai

- Cấu hình mật khẩu admin khởi tạo và secret ứng dụng bên ngoài mã nguồn.
  Không phát hành mật khẩu mặc định dùng chung.
- Cấu hình tên miền công khai cho Caddy và trỏ DNS về host công khai. Host
  phải cho phép kết nối HTTPS đến và các kết nối xác thực chứng chỉ cần thiết
  theo cấu hình Caddy được chọn.
- Giữ secret, cấu hình riêng theo tên miền, cơ sở dữ liệu SQLite và dữ liệu
  chứng chỉ lâu dài của Caddy trong cấu hình triển khai hoặc volume được bảo
  vệ, không đưa vào image ứng dụng.
- Cung cấp điểm vào triển khai Windows `.bat` cho Docker Compose hiện có. Có
  thể dùng script PowerShell đi kèm để nhập thông tin bảo mật và cấu hình
  khởi động cùng Windows.
- Cung cấp điểm vào triển khai Linux Bash cho host Docker Engine hiện có.
  Script phải kiểm tra Docker Compose và không cài package hay chạy reverse
  proxy công khai thứ hai.
- Triển khai Linux nhận đường dẫn Compose của Caddy hiện có dưới dạng cấu
  hình thay vì mã hóa cứng đường dẫn riêng của máy. Service web tham gia
  Docker network mà service Caddy dùng và không publish cổng ra host. Cổng
  nội bộ 8000 có thể trùng với cổng nội bộ API; Caddy phân biệt bằng tên
  service (`web:8000` và `api:8000`).
- Khi tích hợp Caddyfile hiện có, chỉ đổi upstream `web:3000` của site HTTPS
  mặc định thành `web:8000` trên Docker network riêng tư. Giữ URL công khai
  cũ `https://hoctruongsinhhoc.ddns.net:8000/`, site API và định tuyến Caddy
  cổng 8443, cùng mọi chuyển tiếp cổng host/router hiện có cho service cũ.
  Web app mới phục vụ tại tên miền đã cấu hình trên cổng HTTPS mặc định 443,
  không thêm hậu tố cổng. Giữ nguyên tên miền Caddy hiện có, trạng thái TLS
  và volume chứng chỉ.
- Khởi động và kiểm tra tình trạng web trước khi đổi định tuyến Caddy. Giữ
  bản sao khôi phục của Caddyfile gốc; xác thực cấu hình mới trước khi reload
  và phục hồi file gốc nếu xác thực/reload thất bại.
- Không ghi mật khẩu admin khởi tạo vào `.env`, lịch sử shell hoặc log. Sau
  khi tài khoản admin được tạo, xóa mật khẩu bootstrap khỏi môi trường của
  container đang chạy mà không đổi mật khẩu hiện có.
- Nếu Docker Desktop chưa có, đề nghị cài qua `winget` và yêu cầu xác nhận
  trước khi cài phần mềm. Nếu không có `winget` hoặc cài đặt cần quyền quản
  trị, thiết lập WSL 2 hay khởi động lại, hãy dừng và chỉ rõ bước tiếp theo;
  không báo triển khai thành công.
- Khi cấu hình lần đầu, thu thập tên miền công khai và mật khẩu admin khởi
  tạo qua tương tác; ẩn ký tự mật khẩu; tạo `APP_SECRET_KEY` bằng nguồn ngẫu
  nhiên an toàn về mật mã; tạo `.env` nhưng không ghi đè file hiện có. Không
  bao giờ in hoặc ghi log mật khẩu admin hay secret đã tạo. Giữ `.env` ngoài
  Git và Docker build context.
- Xác thực cấu hình Compose trước khi build. Khởi động app và Caddy, chờ
  health check của app rồi báo URL HTTPS. DNS, firewall/router, khả năng truy
  cập công khai và cấp chứng chỉ Caddy phụ thuộc cấu hình mạng bên ngoài,
  không được trình bày như việc launcher đảm bảo.
- Chỉ khi người dùng xác nhận, cấu hình khởi động sau khi người dùng Windows
  hiện tại đăng nhập. Nếu cần, khởi chạy Docker Desktop, chờ Docker Engine rồi
  chạy Compose để service có thể phục hồi khi Engine chưa sẵn sàng ngay.
  Không cấu hình Windows service chạy trước đăng nhập.
- Giữ nguyên volume có tên dùng cho SQLite/template và trạng thái Caddy khi
  build, cập nhật hoặc khởi động lại service. Không dùng lệnh xóa volume trong
  quá trình deploy thông thường.

## Ngoài phạm vi

- Chỉnh sửa workbook phản hồi hoặc template.
- Cho phép xử lý công khai ẩn danh.
- Lưu trạng thái tác vụ, bản sao template, workbook phản hồi, ảnh hoặc đầu
  ra quá thời hạn 24 giờ. Template gốc trong thư viện được giữ cho đến khi
  admin chủ động xóa.
- Cấp tài khoản cloud, tên miền công khai hoặc hạ tầng lưu trữ.
- Thay đổi hành vi workbook được quy định trong
  [đặc tả tạo workbook](./ENROLLMENT_EXCEL_SPEC.md).
