# Hướng dẫn GitHub Copilot trong kho mã

Tuân theo quy trình áp dụng cho toàn bộ kho mã trong [`AGENTS.md`](../AGENTS.md).

Các yêu cầu chính:
- Trước tiên, chỉ kiểm tra những tệp đặc tả, mã nguồn, kiểm thử và tài liệu liên
  quan trực tiếp.
- Với tính năng mới hoặc thay đổi hành vi, áp dụng quy trình đặc tả trước:
  khảo sát và đề xuất sửa đặc tả; chờ duyệt; chỉ cập nhật đặc tả đã được thống
  nhất; trình bày để người dùng xem xét; chờ duyệt đặc tả rõ ràng; sau đó mới
  lập kế hoạch và triển khai phạm vi đã duyệt.
- Không xem việc duyệt đề xuất là đồng ý sửa mã nguồn.
- Với lỗi, xác định mã nguồn có vi phạm đặc tả hiện hành hay cần sửa chính đặc
  tả.
- Giữ đặc tả, mã nguồn, kiểm thử và tài liệu liên quan đồng bộ.
- Trước mỗi giai đoạn chỉnh sửa đã được cho phép, nêu rõ phạm vi và các tệp sẽ
  sửa. Không sửa ngoài phạm vi đó.
- Chạy kiểm thử tập trung trước và báo cáo trung thực kết quả thực tế.
- Hạn chế sử dụng ngữ cảnh/tài nguyên không cần thiết nhưng không được bỏ qua
  bước xác minh cần thiết.
- Không ghi đè hoặc loại bỏ thay đổi của người dùng khi chưa được cho phép.
