# Quy Tắc Cho Agent (Agent Instructions)

- Chỉ dùng `docker compose` với project AgriSense (`agrisense-se403`).
- Tuyệt đối không chạy `docker system prune`, `docker volume prune`, `docker container prune`, hoặc `docker stop/rm/kill` với container không thuộc AgriSense (đặc biệt các container: `neo4j_db`, `qdrant_db`, `graphmind_postgres`, `aegis_file_watcher` thuộc các dự án khác đang chạy song song trên cùng host).
- Cấm git add . và git commit -a. Trước mọi commit chạy git status và stage từng đường dẫn cụ thể. Working tree phải sạch trước khi bắt đầu task mới.
- Không tạo script trung gian để xử lý hay tóm tắt output test. Mọi file tạm phải báo cáo rồi commit hoặc xóa kèm giải thích. Khi báo kết quả, dán đường dẫn file thô, không viết lại số liệu từ trí nhớ.
