# Ứng dụng tạo workbook học viên

Ứng dụng Flask có đăng nhập, tạo workbook Excel bốn trang tính từ workbook
phản hồi và ảnh học viên. Ứng dụng giữ định dạng template và đặt ảnh theo kiểu
Excel **Place in Cell**. Bộ tạo workbook cũng có thể chạy độc lập bằng dòng
lệnh.

## Trạng thái tích hợp hệ thống

Đây là một phần của kế hoạch tích hợp cùng giao diện `meditation-spa` và CMS,
định danh `tsh-strapi`. Đặc tả kiến trúc được duyệt nằm tại
[SYSTEM_INTEGRATION_SPEC.md](./SYSTEM_INTEGRATION_SPEC.md).

Đã có trong mã nguồn: trang quản trị chuyển workbook ở giao diện React; xác
minh danh tính và vai trò admin qua Strapi; hỗ trợ metadata PostgreSQL cho
converter. Chưa có cấu hình Compose/Caddy hợp nhất, nhập ba kho thành
kho mã hợp nhất, quy trình di trú dữ liệu hoàn chỉnh hoặc triển khai thực tế tích
hợp. Không xem các phần này là đã sẵn sàng chỉ vì từng service build riêng
thành công.

Mục **Chạy bằng Docker** ở dưới là quy trình triển khai độc lập cũ. Không chạy
các launcher cũ trên máy chủ/tên miền vận hành thực tế của hệ thống tích hợp: launcher
Linux cũ có thể thay upstream site mặc định trong Caddy. Chưa triển khai,
chuyển DNS hoặc sửa Caddy đang phục vụ thực tế trong quá trình phát triển này.

### Cấu hình xác thực tích hợp

`.env.integration.example` chỉ là mẫu tham khảo cho môi trường có thể phân
giải được các hostname service `strapi` và `postgres`; chưa phải cấu hình
Compose hoàn chỉnh để khởi chạy toàn hệ thống. Chế độ tích hợp cần
`AUTH_MODE=strapi`, URL endpoint xác minh của Strapi,
`CONVERTER_SERVICE_TOKEN`, `DATABASE_URL` PostgreSQL và `STORAGE_ROOT` bền
vững. Converter không tạo tài khoản cục bộ trong chế độ này; kiểm tra admin
ở giao diện không thay thế cho kiểm tra quyền phía server.

Tệp workbook, ảnh và template phải nằm trong vùng lưu trữ riêng tư, tồn tại
qua lần thay container. Script di trú metadata chưa thay thế cho việc sao lưu,
di chuyển và xác minh dữ liệu thực tế.

## Cấu trúc dự án

```text
.
|-- create_enrollment_excel.py       # Bộ tạo workbook dùng chung cho web và CLI
|-- webapp/
|   |-- app.py                       # Flask, xác thực, API, SQLite và tác vụ
|   |-- run_local.py                 # Chạy web app trên localhost
|   |-- templates/index.html         # Giao diện
|   `-- static/
|       |-- app.js                   # Tải tệp, theo dõi tác vụ và lưu kết quả
|       `-- styles.css               # Kiểu giao diện
|-- scripts/set_admin_password.py    # Đổi mật khẩu admin
|-- tests/                           # Kiểm thử workbook, web và launcher Linux
|-- input/                           # Dữ liệu ảnh mẫu; không cần cho Docker image
|-- input-template/                  # Workbook mẫu; không cần cho Docker image
|-- deploy.bat                       # Điểm vào triển khai Windows
|-- deploy.ps1                       # Cài đặt và triển khai Windows
|-- deploy-linux.sh                  # Triển khai cạnh Caddy hiện có trên Linux
|-- docker-compose.yml               # App và Caddy trên cùng máy chủ
|-- docker-compose.linux.yml         # Chỉ service web, dùng network Caddy có sẵn
|-- Dockerfile
|-- Caddyfile
|-- requirements.txt
|-- ENROLLMENT_EXCEL_SPEC.md         # Đặc tả tạo workbook
`-- ENROLLMENT_WEB_SPEC.md           # Đặc tả ứng dụng web
```

Không xóa `local-data` nếu cần giữ cơ sở dữ liệu, template thư viện hoặc tác vụ
đã tải lên. Các file `.env*` chứa cấu hình riêng tư; không chia sẻ hoặc đưa lên
Git.

## Chạy ứng dụng độc lập trên Windows (localhost)

### 1. Chuẩn bị file cấu hình

Mở PowerShell tại thư mục gốc của dự án, sau đó sao chép file cấu hình mẫu:

```powershell
Copy-Item .\.env.local.example .\.env.local
```

Mở `.env.local`, thay `APP_SECRET_KEY` bằng một chuỗi ngẫu nhiên đủ mạnh và
thay `ADMIN_INITIAL_PASSWORD` bằng mật khẩu riêng có ít nhất 12 ký tự. Có thể
tạo khóa bí mật bằng lệnh:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Không chia sẻ hoặc đưa `.env.local` lên Git.

### 2. Tạo môi trường Python và cài thư viện

Nếu chưa có môi trường ảo `.venv`, tạo môi trường tại thư mục dự án:

```powershell
py -m venv .venv
```

Cài các thư viện của dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Khởi động web app

Chạy tại thư mục gốc dự án:

```powershell
.\.venv\Scripts\python.exe -m webapp.run_local
```

Khi server chạy, mở trình duyệt tại <http://127.0.0.1:5000> và đăng nhập bằng:

- Tên đăng nhập: `admin`
- Mật khẩu: giá trị `ADMIN_INITIAL_PASSWORD` trong `.env.local`

Sau khi đăng nhập, tải workbook mẫu Excel có đúng bốn trang tính lên thư viện
template. Mỗi template chỉ cần tải lên một lần; các template đã lưu sẽ hiện
trong danh sách để chọn khi tạo tác vụ, hoặc xóa khi không còn dùng. Thư viện
lưu tối đa 500 MB trong `local-data\templates` và giữ template cho đến khi admin
xóa. Khi tạo tác vụ, chọn template đã lưu, workbook phản hồi và thư mục ảnh
(hoặc tệp ZIP ảnh). Workbook phản hồi, ảnh và kết quả vẫn được lưu riêng theo tác vụ và
tự xóa trong vòng 24 giờ. Mã khóa được lấy từ tên workbook phản hồi: nếu tên
template có placeholder dạng `N.xx` (ví dụ `1.xx` hoặc `2.xx`), tên đầu ra sẽ
thay bằng mã khóa đó (ví dụ `1.xx` thành `1.53`). Nếu workbook phản hồi không có cột
`GH`, các ô `GH` trong kết quả sẽ để trống.

Server chỉ lắng nghe trên máy của bạn (`127.0.0.1`). Không mở cổng hoặc chia
sẻ chế độ HTTP này cho thiết bị khác hay Internet. Lần chạy đầu tiên sẽ tạo
cơ sở dữ liệu SQLite và thư mục lưu tác vụ trong `local-data`. Mật khẩu khởi
tạo chỉ được dùng khi cơ sở dữ liệu chưa có tài khoản admin; sau khi tạo
tài khoản, có thể xóa `ADMIN_INITIAL_PASSWORD` khỏi `.env.local` rồi khởi động
lại server.

Để dừng server, quay lại cửa sổ PowerShell đang chạy và nhấn `Ctrl+C`.

### 4. Đổi mật khẩu admin

Chạy script sau để nhập mật khẩu mới một cách tương tác:

```powershell
.\.venv\Scripts\python.exe .\scripts\set_admin_password.py
```

Mật khẩu không được truyền qua dòng lệnh. Mặc định, script cập nhật
`local-data\jobs.sqlite3`; các phiên đăng nhập admin hiện tại sẽ bị thu hồi.

## Chạy riêng công cụ tạo workbook

Lệnh sau chạy công cụ độc lập, không khởi động web app:

```powershell
.\.venv\Scripts\python.exe .\create_enrollment_excel.py
```

Nếu không truyền `--template`, chương trình mở hộp thoại để chọn file template
`.xlsx`. File phản hồi và thư mục ảnh `anh` mặc định được tìm trong thư mục gốc
dự án; nếu dữ liệu của bạn nằm ở vị trí khác, truyền thêm `--responses` và
`--images`. File kết quả có ngày chạy trong tên và được lưu cạnh template đã
chọn. Placeholder dạng `N.xx` như `1.xx` và `2.xx` được thay bằng mã khóa
lấy từ tên file phản hồi. Nếu workbook phản hồi không có cột `GH`, các ô `GH` trong kết
quả sẽ để trống. Khi chạy tự động, truyền `--template` để không mở hộp thoại.

## Chạy bằng Docker (quy trình độc lập cũ)

> **Lưu ý:** các hướng dẫn triển khai bên dưới thuộc ứng dụng độc lập đời
> trước, không đại diện cho kiến trúc xác thực Strapi/PostgreSQL đã duyệt.
> Không dùng chúng để triển khai hệ thống tích hợp hoặc thay đổi Caddy đang
> phục vụ website thực tế.

Chế độ này triển khai app và SQLite bằng Docker, dùng Caddy để phục vụ HTTPS
cho tên miền công khai. Máy phải có DNS trỏ tên miền về máy chủ và cho phép kết nối
đến các cổng TCP 80/443.

### Triển khai nhanh trên Windows

1. Nhấn đúp `deploy.bat` tại thư mục dự án. Nếu Docker Desktop chưa có, script
   hỏi xác nhận trước khi cài qua `winget`. Cài đặt có thể yêu cầu quyền
   quản trị, WSL 2 hoặc khởi động lại Windows; nếu vậy hãy hoàn tất bước đó rồi
   chạy lại `deploy.bat`.
2. Lần đầu, nhập tên miền công khai. Script tạo `.env` với khóa bí mật ngẫu nhiên.
   Không ghi đè `.env` đã tồn tại; nếu file đó còn giá trị mẫu, hãy sửa theo
   hướng dẫn bên dưới rồi chạy lại.
3. Có thể nhập mật khẩu admin khởi tạo bằng prompt ẩn. Mật khẩu chỉ được gửi
   cho lần khởi tạo SQLite, không ghi vào `.env` hoặc log và không thay đổi mật
   khẩu admin đã có. Để trống nếu database đã khởi tạo.
4. Script kiểm tra cấu hình, build và chạy app cùng Caddy, rồi chờ app khỏe.
   Khi HTTPS chưa hoạt động, xác nhận DNS và firewall/router cho phép inbound
   cổng 80/443; Caddy cũng cần thời gian để lấy chứng chỉ.
5. Khi được hỏi, nhập `Y` để cấu hình tự chạy sau khi bạn đăng nhập Windows.
   Script sẽ mở Docker Desktop nếu cần, chờ Docker sẵn sàng rồi chạy Compose.
   Điều này không chạy trước khi đăng nhập Windows. Log lỗi của bước tự khởi
   động nằm tại `%LOCALAPPDATA%\EnrollmentWorkbook\deploy-startup.log`.

Để tắt tự khởi động, mở `shell:startup` trong File Explorer và xóa shortcut
`Enrollment Workbook Docker`. Docker Desktop, Internet và máy chủ vẫn cần hoạt
động để website công khai truy cập được.

### Triển khai web trên Linux cạnh Caddy đang chạy

Chế độ này dùng Docker Engine và Caddy hiện có trên Linux; không chạy Caddy
thứ hai và không cài thêm package hệ thống. Caddy hiện có phải đang chạy bằng
Docker Compose, có service tên `caddy`, mount file `Caddyfile` cùng thư mục với
Compose file, và có thể truy cập network Docker của service mới.

Chạy tại thư mục dự án web:

```bash
chmod +x ./deploy-linux.sh
./deploy-linux.sh --caddy-compose "/đường/dẫn/arcgis-auth-core-service/docker-compose.yml"
```

Launcher lưu đường dẫn Compose Caddy vào `.env.linux`. Sau lần chạy đầu,
các lần triển khai lại sau khi cập nhật mã nguồn chỉ cần:

```bash
./deploy-linux.sh
```

Launcher kiểm tra Docker, Compose và Caddy, rồi tự tìm network đang dùng bởi
Caddy. Nếu Caddy tham gia nhiều network, chỉ định network dùng chung với web:

```bash
CADDY_NETWORK="tên-network-caddy" \
  ./deploy-linux.sh --caddy-compose "/đường/dẫn/arcgis-auth-core-service/docker-compose.yml"
```

Lần đầu, launcher tạo `.env.linux` với quyền riêng tư và sinh
`APP_SECRET_KEY`; mật khẩu admin khởi tạo được nhập qua prompt ẩn, không ghi vào
file hoặc log. Để trống mật khẩu nếu SQLite đã có tài khoản admin. Sau khi
khởi tạo, launcher tạo lại container để xóa mật khẩu bootstrap khỏi môi trường
đang chạy.

Web chạy nội bộ trên `web:8000` trong Docker network; cổng này không được mở ra
mạng ngoài. Launcher chờ web khỏe rồi sao lưu Caddyfile, đổi upstream của trang chính
từ `web:3000` sang `web:8000`, kiểm tra cấu hình và reload Caddy. Nếu kiểm tra
hoặc reload thất bại, launcher phục hồi cấu hình cũ. Bản sao lưu được giữ lại
và đường dẫn được in ra sau khi triển khai.

Sau khi triển khai, truy cập web mới tại `https://hoctruongsinhhoc.ddns.net/`
không cần ghi port. URL service cũ
`https://hoctruongsinhhoc.ddns.net:8000/` và các tuyến API hiện có được giữ
nguyên. Launcher không thay đổi cấu hình chuyển tiếp cổng của máy chủ/bộ định tuyến.

Kiểm tra service và log:

```bash
docker compose --project-name enrollment-web-linux \
  --env-file ./.env.linux -f ./docker-compose.linux.yml ps
docker compose --project-name enrollment-web-linux \
  --env-file ./.env.linux -f ./docker-compose.linux.yml logs -f web
```

### Cấu hình hoặc triển khai thủ công

Nếu không dùng launcher, cần có Docker Engine với Compose v2. Tạo `.env` từ
file mẫu, chỉnh `DOMAIN`, `APP_SECRET_KEY` và mật khẩu admin khởi tạo:

1. Sao chép cấu hình mẫu:

   ```powershell
   Copy-Item .\.env.example .\.env
   ```

2. Sửa `.env`, đặt `DOMAIN`, `APP_SECRET_KEY` mạnh và
   `ADMIN_INITIAL_PASSWORD` riêng có ít nhất 12 ký tự. Chỉ giữ mật khẩu khởi
   tạo trong cấu hình đến khi tài khoản admin được tạo. Không chia sẻ hoặc
   đưa `.env` lên Git.

3. Kiểm tra cấu hình và khởi động các dịch vụ:

   ```powershell
   docker compose config --quiet
   docker compose up --build -d
   docker compose ps
   docker compose logs -f caddy app
   ```

4. Mở `https://TEN_MIEN_CUA_BAN` và đăng nhập với tên `admin`, cùng mật khẩu
   `ADMIN_INITIAL_PASSWORD` đã cấu hình. Khi DNS và kết nối mạng phù hợp, Caddy
   sẽ tự xin và gia hạn chứng chỉ HTTPS.

Trong giao diện web, tải template Excel có đúng bốn trang tính lên thư viện một
lần, rồi chọn lại khi tạo các tác vụ sau. Template được lưu trong volume dữ liệu
riêng của ứng dụng, không được chép vào Docker image; thư viện có giới hạn tổng
500 MB và template được giữ đến khi admin xóa. Response, ảnh và kết quả của từng
tác vụ vẫn được tự xóa trong vòng 24 giờ.

Sau khi tài khoản admin được tạo, xóa `ADMIN_INITIAL_PASSWORD` khỏi `.env` và
tạo lại container ứng dụng để mật khẩu không còn trong môi trường của
container khi deploy thủ công. Launcher tự tạo cấu hình tạm chỉ chứa biến
bootstrap rỗng khi khởi động lại app; nếu `.env` đã có mật khẩu từ cấu hình thủ
công, launcher giữ nguyên file đó nên hãy xóa giá trị này sau khi khởi tạo để
tránh lộ mật khẩu trong các lần chạy Compose thủ công:

```powershell
docker compose up -d --force-recreate app
```

Dữ liệu SQLite và trạng thái chứng chỉ Caddy được lưu trong Docker volume.
Service `app` không được mở trực tiếp ra host; không công khai cổng 8000 hoặc
volume dữ liệu.

Đổi mật khẩu bên trong container đang chạy:

```powershell
docker compose exec app python scripts/set_admin_password.py --database /var/lib/enrollment-web/jobs.sqlite3
```

Dừng các dịch vụ nhưng vẫn giữ dữ liệu:

```powershell
docker compose down
```

## Chạy kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check .\webapp\static\app.js
```

Kiểm thử launcher triển khai Linux:

```bash
bash -n ./deploy-linux.sh
bash ./tests/test_deploy_linux.sh
```

Kiểm thử tích hợp với Excel trên Windows chỉ chạy khi máy đã cài Microsoft
Excel. Trước khi đưa vào sử dụng thực tế, hãy build và chạy image Linux, sau
đó mở workbook kết quả bằng Excel để xác minh.
