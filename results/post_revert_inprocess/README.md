# CẢNH BÁO: THƯ MỤC NÀY KHÔNG DÙNG LÀM BẰNG CHỨNG

Thư mục `results/post_revert_inprocess/` được đánh dấu là **KHÔNG DÙNG LÀM BẰNG CHỨNG** cho kiểm thử kiến trúc (ASR verification) vì các lý do sau:

1. **Phương pháp thực thi gián tiếp:** Kết quả trong thư mục này được tạo ra thông qua script bọc trung gian `run_post_revert_tests.py` sử dụng `subprocess.run()`, làm mất môi trường shell gốc và thiếu ghi nhận metadata hệ thống (lệnh thực thi, timestamp ISO, RAM khả dụng tại thời điểm đo).
2. **Sai lệch trong báo cáo tổng hợp:** Phiên làm việc trước đó đã tóm tắt sai các chỉ số kỹ thuật cốt lõi trong báo cáo chat (nhầm chữ ký Ed25519 thành HMAC-SHA256, nhầm 500 bản tin thành 5 bản tin, nhầm đo độ trễ van/CEP thành throughput, v.v.).
3. **Đã được thay thế:** Toàn bộ kết quả kiểm thử chuẩn xác đã được thực thi trực tiếp từng script gốc và lưu trữ nguyên văn tại thư mục `results/post_revert_inprocess_v2/`.
