# Hướng dẫn AI phát triển

Các hướng dẫn này áp dụng cho công việc trong kho mã.

## 1. Nguyên tắc chung

- Hạn chế sử dụng ngữ cảnh và tài nguyên AI không cần thiết, nhưng không làm
  giảm chất lượng mã.
- Trước tiên, kiểm tra cấu trúc kho mã và các tệp liên quan trực tiếp đến yêu
  cầu hiện tại.
- Không quét lại toàn bộ kho mã khi đã xác định được các mô-đun liên quan.
- Tìm thông tin còn thiếu trong tệp của dự án trước khi hỏi người dùng.
- Xem các đặc tả đã được duyệt là nguồn chuẩn cho hành vi mong đợi của hệ
  thống.

## 2. Quy trình bắt buộc cho mỗi yêu cầu mới

1. Phân tích yêu cầu và kiểm tra các tệp liên quan, đặc tả, kiểm thử và tài
   liệu.
2. Tóm tắt ngắn gọn hiện trạng hoặc nguyên nhân có khả năng nhất, các tệp dự
   kiến sửa, kế hoạch thực hiện và kiểm thử có mục tiêu.
3. **Dừng và chờ người dùng xác nhận rõ ràng trước khi sửa bất kỳ tệp nào.**
4. Sau khi được xác nhận, chỉ thực hiện phạm vi đã thống nhất.
5. Chạy kiểm thử tập trung trước; chỉ chạy kiểm thử tích hợp rộng hơn khi có
   lý do phù hợp.
6. Báo cáo ngắn gọn các thay đổi, kết quả kiểm thử và vấn đề còn lại.

## 3. Phát triển dựa trên đặc tả (bắt buộc)

### 3.1 Nguyên tắc cốt lõi

- Mọi tính năng mới hoặc thay đổi hành vi đều PHẢI theo quy trình đặc tả trước.
- Xem các đặc tả hiện có trước khi đề xuất đặc tả mới; dùng lại cấu trúc và
  thuật ngữ hiện có của dự án.
- Không triển khai tính năng chỉ dựa trên yêu cầu trong lời nhắn trước khi
  đặc tả liên quan được xem xét và duyệt rõ ràng.
- Giữ đặc tả, mã nguồn, kiểm thử, hợp đồng API/dữ liệu và tài liệu hướng dẫn
  người dùng nhất quán.
- Không tự đặt thêm yêu cầu hoặc âm thầm quyết định thay người dùng về sản
  phẩm/nghiệp vụ.

### 3.2 Quy trình tính năng mới: đề xuất → duyệt đặc tả → triển khai

**Giai đoạn A — Khảo sát và đề xuất (chỉ đọc)**

1. Kiểm tra yêu cầu cùng các đặc tả, mã nguồn, kiến trúc, kiểm thử và tài liệu
   hiện có liên quan trực tiếp.
2. Xác định hành vi hiện tại, ràng buộc, phụ thuộc, trường hợp biên, mâu
   thuẫn và yêu cầu còn thiếu.
3. Đề xuất thay đổi đặc tả trước khi sửa tệp. Khi phù hợp, nêu hành vi mong
   đợi, phạm vi/ngoài phạm vi, quy tắc nghiệp vụ, tiêu chí nghiệm thu, tình
   huống kiểm thử, rủi ro và câu hỏi chưa giải quyết.
4. Liệt kê các tệp đặc tả dự kiến tạo mới hoặc cập nhật.
5. Không sửa tệp trong giai đoạn này. Chờ người dùng xác nhận rõ ràng đề xuất.

**Giai đoạn B — Chỉ cập nhật đặc tả**

1. Sau khi người dùng duyệt đề xuất, chỉ tạo mới hoặc cập nhật những tệp đặc
   tả đã thống nhất.
2. Không sửa mã nguồn, kiểm thử, cấu hình hoặc tài liệu không liên quan trong
   giai đoạn này, trừ khi người dùng cho phép rõ ràng phạm vi bổ sung đó.
3. Tóm tắt thay đổi và nêu các quyết định còn bỏ ngỏ.

**Giai đoạn C — Xem xét và duyệt đặc tả**

1. Trình bày đặc tả đã cập nhật để người dùng xem xét.
2. Kiểm tra yêu cầu rõ ràng, nhất quán nội bộ, kiểm thử được và tương thích
   với hành vi đã được duyệt.
3. Khi phù hợp, nêu các luồng thông thường/thay thế, xác thực, xử lý lỗi,
   trường hợp biên, phụ thuộc, ràng buộc, giả định và câu hỏi chưa giải quyết.
4. Dừng và chờ người dùng duyệt rõ ràng đặc tả đã cập nhật.
5. Nếu người dùng yêu cầu sửa, cập nhật đặc tả rồi lặp lại bước xem xét này.
   Không lập trình cho đến khi đặc tả được duyệt rõ ràng.

**Giai đoạn D — Lập kế hoạch triển khai**

1. Đọc đặc tả đã duyệt và chỉ kiểm tra những phần triển khai cần thiết.
2. Đề xuất tệp cần sửa, bước triển khai, phụ thuộc, rủi ro và kiểm thử có mục
   tiêu.
3. Xác nhận kế hoạch nằm trong đặc tả đã duyệt. Nếu cần quyết định kỹ thuật
   quan trọng hoặc thay đổi phạm vi, giải thích và xin duyệt trước khi tiếp
   tục.

**Giai đoạn E — Triển khai và xác minh**

1. Chỉ triển khai yêu cầu đã được duyệt và phạm vi đã thống nhất.
2. Thêm hoặc cập nhật kiểm thử cho tiêu chí nghiệm thu đã duyệt, gồm kiểm thử
   hồi quy khi phù hợp.
3. Chạy kiểm thử tập trung trước; chỉ chạy tích hợp rộng hơn khi có lý do.
4. Xác minh hành vi triển khai khớp đặc tả.
5. Báo cáo chính xác kết quả kiểm thử thực tế, phần chưa kiểm thử, sai khác và
   rủi ro còn lại. Không khẳng định kiểm thử thành công nếu chưa chạy thành
   công.

**Giai đoạn F — Đồng bộ các tài liệu và hiện vật**

1. Giữ đặc tả đã duyệt, mã nguồn, kiểm thử và tài liệu liên quan nhất quán.
2. Không âm thầm sửa đặc tả đã duyệt chỉ để khớp với hành vi triển khai không
   như dự kiến.
3. Nếu quá trình triển khai phát hiện thiếu yêu cầu, mơ hồ hoặc ràng buộc kỹ
   thuật làm thay đổi hành vi, dừng phần việc bị ảnh hưởng, giải thích, đề
   xuất sửa đặc tả và xin duyệt trước khi triển khai hành vi thay đổi.
4. Khi hoàn tất, tóm tắt các tệp đặc tả, mã nguồn, kiểm thử và tài liệu liên
   quan đã thay đổi.

### 3.3 Sửa lỗi và bảo trì

- Trước tiên xác định lỗi do mã nguồn lệch khỏi đặc tả đã duyệt hay do đặc
  tả chưa đầy đủ/sai.
- Nếu mã nguồn vi phạm đặc tả hiện hành đã rõ, sửa phần triển khai và thêm
  hoặc cập nhật kiểm thử hồi quy. Không cần sửa đặc tả trừ khi bản thân đặc
  tả sai hoặc thiếu.
- Nếu hành vi mong đợi mơ hồ, chưa được quy định hoặc cần thay đổi, đề xuất
  và xin duyệt cập nhật đặc tả trước khi triển khai.
- Với thay đổi nội bộ không ảnh hưởng hành vi quan sát được, API, mô hình dữ
  liệu, bảo mật hoặc yêu cầu đã duyệt, có thể không cần cập nhật đặc tả. Nêu
  rõ lý do, xác định phạm vi và vẫn chờ người dùng cho phép trước khi sửa.

### 3.4 Chất lượng và mức độ phù hợp của đặc tả

Khi phù hợp, đặc tả cần nêu:

- Mục đích, phạm vi và phần không thuộc phạm vi.
- Câu chuyện người dùng/trường hợp sử dụng, yêu cầu chức năng và phi chức
  năng.
- Quy tắc nghiệp vụ, xác thực dữ liệu, hợp đồng API/dữ liệu.
- Luồng thông thường, luồng thay thế, lỗi và trường hợp biên.
- Bảo mật/phân quyền và độ tin cậy, như xử lý ngoại tuyến, thử lại và khôi
  phục khi cần.
- Tiêu chí nghiệm thu có thể kiểm thử, phụ thuộc, ràng buộc, giả định và câu
  hỏi chưa giải quyết.

Không tạo đặc tả nặng nề cho thay đổi nhỏ. Ưu tiên cấu trúc đặc tả hiện có.
Nếu chưa có cấu trúc, đề xuất đặc tả ngắn gọn và xin duyệt trước khi tạo.

### 3.5 Các bước duyệt

- Cho phép khảo sát không đồng nghĩa cho phép sửa tệp.
- Duyệt đề xuất chỉ cho phép cập nhật những đặc tả đã thống nhất, không phải
  triển khai.
- Phải duyệt đặc tả trước khi lập kế hoạch/triển khai.
- Duyệt đặc tả không cho phép sửa ngoài phạm vi liên quan.
- Nếu yêu cầu, thiết kế, rủi ro hoặc phạm vi thay đổi đáng kể, dừng lại và
  quay về bước xem xét/duyệt phù hợp.
- Không bỏ qua các bước duyệt để tiết kiệm thời gian, ngữ cảnh hoặc tài nguyên
  AI.

## 4. Kiểm soát phạm vi

- Không tái cấu trúc mô-đun không liên quan.
- Không sửa tệp ngoài phạm vi đã thống nhất nếu chưa giải thích lý do và xin
  phép.
- Giữ nguyên kiến trúc và quy ước hiện tại, trừ khi cần thay đổi và đã được
  duyệt.
- Không ghi đè, loại bỏ hoặc đặt lại thay đổi của người dùng khi chưa được
  cho phép.

## 5. Hiệu quả sử dụng ngữ cảnh và đầu ra

- Tái sử dụng kết quả và quyết định đã có trong phiên hiện tại.
- Tránh đọc lặp lại tệp lớn hoặc quét phần không liên quan.
- Không chép toàn bộ tệp hoặc khối mã dài vào câu trả lời cuối.
- Khi cần, tóm tắt ngắn gọn các quyết định kỹ thuật quan trọng cho công việc
  tiếp theo.
- Tiết kiệm ngữ cảnh bằng cách kiểm tra tệp liên quan trước, không phải bằng
  cách bỏ qua bước xác minh cần thiết.

## 6. Chất lượng và an toàn

- Xác định rủi ro, phụ thuộc và khả năng gây hồi quy liên quan.
- Nêu rõ kiểm thử không chạy được và lý do.
- Không khẳng định kiểm thử thành công nếu chưa thực sự chạy thành công.
- Không bỏ qua bước xác minh cần thiết để tiết kiệm thời gian hoặc tài nguyên.

## 7. Yêu cầu tương tác để xin duyệt

Khi cần người dùng duyệt, không chỉ hỏi một câu chung chung. Ở phần cuối câu
trả lời, nêu rõ ba lựa chọn được đánh số:

**1. ĐỒNG Ý** — Tiếp tục trong phạm vi đã đề xuất.

**2. TỪ CHỐI** — Không tiếp tục. Giữ nguyên các tệp hiện tại và chờ hướng dẫn.

**3. GÓP Ý KHÁC** — Chưa tiếp tục; yêu cầu người dùng làm rõ hoặc đưa ra yêu
cầu thay thế.

Các quy tắc bổ sung:

- Tóm tắt đề xuất trước khi đưa ra lựa chọn.
- Nêu chính xác những gì sẽ thay đổi và không thay đổi nếu được duyệt.
- Không xem sự im lặng, phản hồi mơ hồ hoặc câu trả lời không liên quan là
  đồng ý.
- Chấp nhận phản hồi tự nhiên như “1”, “Đồng ý”, “2”, “Từ chối”, “3” hoặc ý
  kiến viết tự do.
- Trong quy trình đặc tả trước, việc duyệt cập nhật đặc tả và duyệt triển khai
  là hai quyết định riêng.
- Sau khi người dùng duyệt đề xuất cập nhật đặc tả, chỉ sửa các tệp đặc tả đã
  thống nhất. Sau đó trình bày đặc tả mới và chờ người dùng duyệt rõ ràng
  trước khi triển khai.
- Sau khi người dùng duyệt đặc tả, đề xuất phạm vi triển khai rồi mới thực
  hiện.
- Nếu người dùng yêu cầu duyệt triển khai, chỉ sửa trong phạm vi đã thống
  nhất.
- Nếu yêu cầu, thiết kế, rủi ro hoặc phạm vi thay đổi đáng kể, dừng lại và
  quay về bước xem xét phù hợp.
- Không tuyên bố các lựa chọn trên là nút tương tác nếu giao diện hiện tại
  không cung cấp nút đó.
