# Đặc tả tạo workbook học viên

## Mục đích

Quy định cách `create_enrollment_excel.py` tạo workbook học viên có ngày chạy,
gồm bốn trang tính, từ workbook phản hồi khóa học và thư mục ảnh học viên được
đánh số.

## Đầu vào và đầu ra

- Chọn workbook định dạng mẫu bằng `--template`. Khi chạy tương tác mà không
  truyền `--template`, mở hộp thoại chọn file `.xlsx` của hệ điều hành thay vì
  tự tìm một tên template cố định. Nếu người dùng hủy, dừng mà không tạo đầu
  ra và thông báo chưa chọn template. Truyền `--template` sẽ bỏ qua hộp thoại.
- Mặc định, workbook phản hồi là file
  `LỚP TRUNG CẤP ... KHOÁ <mã-khóa> (Responses).xlsx` trong thư mục dự án. Đọc
  mã khóa từ tên file; mã của workbook mẫu đi kèm là `2.18`.
- Mặc định, đọc ảnh học viên trong thư mục `anh`. Tên ảnh bắt đầu bằng STT của
  học viên, sau đó là dấu phân cách và phần mở rộng được chương trình hỗ trợ.
- Mặc định, lưu đầu ra cạnh template. Tên file dựa trên tên template: thay
  placeholder khóa học dạng `N.xx` (trong đó `N` là cấp khóa dạng số, ví dụ
  `1.xx` hoặc `2.xx`) bằng mã khóa đọc từ tên workbook phản hồi; thay
  `ddmmyyy` bằng ngày chạy theo định dạng `ddmmyyyy`. Giữ nguyên phần tên còn
  lại và không ghi đè template.

## Hành vi với workbook

- Giữ nguyên bốn worksheet của template và thứ tự của chúng. Thay mã khóa
  trong tên worksheet cũng như nội dung ô/văn bản có sẵn từ template bằng mã
  đọc từ tên workbook phản hồi. Bao gồm mã khóa dạng số đã có trong template
  (ví dụ `2.18`), không chỉ placeholder `N.xx`. Mã trong workbook phản hồi là
  nguồn dữ liệu chuẩn: thay cả placeholder tổng quát `N.xx` và mã khóa số hiện
  có trong template; không thay số không liên quan hoặc giá trị được điền từ
  workbook phản hồi.
- Điền dữ liệu cho cả bốn worksheet từ các dòng phản hồi không rỗng, giữ bố
  cục cột và các trường riêng theo từng worksheet.
- Đánh STT tuần tự theo thứ tự dòng phản hồi, bỏ qua dòng phản hồi hoàn toàn
  trống. Dùng chính STT này để tìm ảnh; không ghép ảnh theo tên học viên.
- Ghép cột nguồn theo nhãn tiêu đề, bao gồm các tiêu đề dài về ngày sinh và
  ngày học sơ cấp. Nếu workbook phản hồi không có cột `GH`, để trống ô `GH`
  đích; thiếu bất kỳ trường nguồn bắt buộc nào khác thì báo lỗi. Giữ giá trị
  nguồn của `GH` và `ZALO` khi cả workbook nguồn lẫn worksheet đích đều có
  trường tương ứng.
- Để trống trường đích nếu workbook phản hồi không cung cấp giá trị. Cụ thể,
  để trống điểm danh vì nguồn không có dữ liệu điểm danh.
- Giữ công thức tên đăng nhập ở hai worksheet danh sách học viên và bảo đảm
  công thức tham chiếu đến bảng của đúng worksheet sau khi thay các dòng học
  viên.
- Chỉ đặt ảnh vào ô `Ảnh` của template dưới dạng ảnh Excel nguyên bản
  **Place in Cell** khi số đứng đầu tên ảnh khớp STT. Ảnh nổi neo phía trên ô
  không đáp ứng yêu cầu. Nếu thiếu ảnh, để ô ảnh tương ứng trống. Không thêm
  ảnh vào worksheet không có cột `Ảnh`.
- Giữ ảnh trong phạm vi ô ảnh tương ứng và giữ kích thước hàng/cột của
  template. Không âm thầm chuyển sang ảnh nổi nếu không thể đặt ảnh trong ô.
- Giữ nguyên toàn bộ độ phân giải pixel của ảnh nguồn trong tài nguyên ảnh
  nhúng. Việc thu phóng ảnh để hiển thị vừa ô chỉ được thay đổi kích thước
  hiển thị, không được giảm độ phân giải của tài nguyên nhúng.
- Giữ kiểu dáng và bố cục của bốn worksheet trong template, gồm kích thước
  hàng/cột, cột ẩn, màu nền, phông chữ, đường viền, căn lề, ô gộp, vùng cố
  định, thiết lập in và bảng/bộ lọc tương ứng. Dòng học viên mới dùng định
  dạng của dòng mẫu tương ứng.
- Không giữ lại các dòng học viên cũ của template vượt quá số bản ghi phản
  hồi. Giữ tiêu đề và nội dung bố cục không thuộc dữ liệu học viên theo từng
  worksheet.

## Lỗi và thông báo

- Báo lỗi rõ ràng nếu thiếu workbook đầu vào hoặc thư mục `anh`, tên file
  nguồn không có mã khóa, không ghép được trường nguồn bắt buộc (ngoại trừ
  `GH`), hoặc số ảnh bị trùng gây mơ hồ.
- Nếu người dùng hủy chọn template, thông báo chưa chọn template và không tạo
  workbook đầu ra.
- Thông báo ảnh không ghép được với STT và học viên không có ảnh tương ứng.
  Thiếu ảnh không phải lỗi và không ngăn việc tạo workbook.
- Báo lỗi rõ ràng nếu không thể đặt hoặc xác minh ảnh nguyên bản trong ô.
  Không thông báo thành công nếu workbook chỉ có ảnh nổi thay thế.
- Lưu vào đường dẫn đầu ra có ngày chạy, khác đường dẫn template.

## Tiêu chí nghiệm thu

1. Workbook được tạo mở được và có đúng bốn worksheet, giữ tên (đã cập nhật
   mã khóa theo tên file nguồn) và thứ tự của template.
2. Mỗi worksheet có các bản ghi phản hồi không rỗng theo đúng thứ tự đầu vào,
   STT và giá trị được ghép đúng; trường đích không có dữ liệu nguồn và điểm
   danh phải để trống.
3. Mỗi ảnh khớp được là ảnh Excel **Place in Cell** nguyên bản trong ô `Ảnh`
   của đúng dòng STT, không phải ảnh nổi neo trên ô. Ảnh thừa và ảnh bị thiếu
   được thông báo mà không ghép nhầm; ô thiếu ảnh để trống.
4. Mỗi ảnh nhúng giữ nguyên chiều rộng và chiều cao pixel của ảnh nguồn; kích
   thước hiển thị trong ô không làm giảm độ phân giải dữ liệu ảnh.
5. Định dạng template và thiết lập ẩn cột được giữ; không còn dòng học viên
   mẫu thừa ngoài số bản ghi đầu vào.
6. Tên đầu ra mặc định thay placeholder `N.xx` (ví dụ `1.xx`, `2.xx`) bằng mã
   khóa trong tên file phản hồi, có ngày chạy `ddmmyyyy` và không ghi đè
   template.
7. Sau khi lưu, chương trình mở lại và xác minh số worksheet, mã khóa, số
   dòng học viên, tham chiếu bảng/công thức, ảnh trong ô theo STT và độ phân
   giải pixel của từng ảnh nhúng. Việc xác minh phải từ chối ảnh nổi hoặc ảnh
   đã giảm độ phân giải.
8. Chạy CLI không có `--template` sẽ mở hộp thoại chọn template `.xlsx`; hủy
   hộp thoại không tạo đầu ra. Truyền `--template` tường minh không mở hộp
   thoại.
9. Với template chứa `1.xx` và tên file phản hồi có mã khóa `1.53`, thay
   placeholder bằng `1.53` trong tên file đầu ra, tên worksheet và nội dung
   văn bản có sẵn từ template. Nếu workbook phản hồi không có cột `GH`, các ô
   `GH` đích để trống và chương trình tiếp tục; thiếu cột bắt buộc khác phải
   báo lỗi rõ ràng.

## Ngoài phạm vi

- Không chỉnh sửa workbook phản hồi nguồn hoặc workbook định dạng mẫu.
- Không tính toán điểm danh hoặc tạo dữ liệu điểm danh.
- Không sửa thủ công giá trị phản hồi hoặc nội dung ảnh.
