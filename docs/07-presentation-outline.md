# Dàn Ý Thuyết Trình Báo Cáo Kiến Trúc Hệ Thống (Presentation Outline - 15 Phút)

> **Đề tài:** Hệ thống IoT Nông Nghiệp Thông Minh AgriSense (SE-403)  
> **Thời lượng chuẩn:** 15 phút trình bày + 10 phút hỏi đáp (Q&A)  
> **Đối tượng lắng nghe:** Hội đồng Giảng viên chấm Đồ án Kiến trúc Phần mềm  
> **Mục tiêu:** Thuyết phục hội đồng rằng các quyết định kiến trúc được lựa chọn dựa trên phương pháp luận khoa học (QAS, ADR, ATAM), được chứng minh bằng Prototype thực thi và đo lường định lượng thực tế.

---

## 1. Phân Bổ Thời Gian & Phân Công Thuyết Trình (Roster & Timing)

| Phần | Nội dung | Thời lượng | Người trình bày (Gợi ý) | Trọng tâm kỹ thuật |
| :---: | :--- | :---: | :--- | :--- |
| **Phần 1** | Mở đầu, Bối cảnh & Động lực Kiến trúc (Slide 1–3) | **3.0 phút** | **Thành viên 1** (Trưởng nhóm / Requirements) | Business Goals, QAS Scenarios, Utility Tree |
| **Phần 2** | Thiết kế Kiến trúc, Views & Quyết định ADR (Slide 4–6) | **5.0 phút** | **Thành viên 2** (System / Cloud Architect) | C&C View, Edge Autonomy, Kappa, Ed25519 Security |
| **Phần 3** | Trình diễn Live Demo Prototype & Đo lường QA (Slide 7–8) | **4.0 phút** | **Thành viên 3** (Lead Dev / QA Engineer) | Demo ngắt mạng 5 phút, Số liệu p99, Throughput |
| **Phần 4** | Đánh giá ATAM, Lộ trình v2 & Kết luận (Slide 9–10) | **3.0 phút** | **Thành viên 4** (ATAM Evaluator / SRE) | Trade-offs THẬT, Benchmark v1 vs v2, Kết luận |

---

## 2. Kịch Bản Chi Tiết Từng Slide (Slide-by-Slide Walkthrough)

### Slide 1: Trang Tiêu Đề & Giới Thiệu Nhóm (1.0 phút — Thành viên 1)
- **Tiêu đề Slide:** *Hệ Thống IoT Nông Nghiệp Thông Minh AgriSense — Kiến Trúc Hệ Thống Phân Tán Đa Tầng Edge-Cloud*.
- **Nội dung hiển thị:**
  - Tên đề tài, Giảng viên hướng dẫn, Mã môn học SE-403.
  - Danh sách thành viên nhóm và vai trò kiến trúc tương ứng.
- **Kịch bản nói (Script):**  
  *"Kính thưa quý Thầy/Cô trong Hội đồng, hôm nay nhóm chúng em xin được báo cáo đề tài Đồ án Kiến trúc Phần mềm: Hệ thống IoT Nông nghiệp Thông minh AgriSense. Khác với các ứng dụng Web/Enterprise thông thường, AgriSense là một hệ thống phân tán biên - đám mây vận hành trong điều kiện môi trường nông nghiệp khắc nghiệt, nơi mạng 4G chập chờn và nguy cơ mất nguồn thường trực. Mục tiêu của bài báo cáo hôm nay là chứng minh nhóm đã thiết kế và kiểm chứng một kiến trúc có khả năng tự trị cao tại biên, an toàn tuyệt đối và có thể mở rộng lên hàng chục ngàn thiết bị."*

---

### Slide 2: Bài Toán Thực Tiễn & Thách Thức Kỹ Thuật (1.0 phút — Thành viên 1)
- **Tiêu đề Slide:** *Bối Cảnh Nông Nghiệp Thực Tế & Thách Thức Kiến Trúc*.
- **Nội dung hiển thị:**
  - 3 Thách thức cốt lõi:
    1. *Đứt kết nối WAN thường xuyên:* Sóng di động 4G tại nông thôn/nhà màng không ổn định. Nếu lệ thuộc Cloud, cây trồng sẽ chết khô khi mất mạng.
    2. *Xung tải sau sự cố (Thundering Herd):* Khi mạng phục hồi, hàng triệu bản tin dồn về cùng lúc làm sập Broker.
    3. *Rủi ro an ninh mạng điều khiển:* Lệnh mở van tưới bị kẻ xấu can thiệp trái phép hoặc phát lại (Replay attack) gây ngập úng hoặc cạn kiệt nguồn nước.
- **Điểm nhấn kỹ thuật:** Không thiết kế theo thói quen (No ad-hoc design), mọi quyết định đều bắt nguồn từ bài toán thực địa.

---

### Slide 3: Cây Tiện Ích & 7 Kịch Bản Thuộc Tính Chất Lượng (1.0 phút — Thành viên 1)
- **Tiêu đề Slide:** *Architectural Drivers: Utility Tree & 7 Kịch Bản QAS (`QAS-01, 02A, 02B, 03, 04, 05, 06`)*.
- **Nội dung hiển thị:** Bảng tóm tắt Cây tiện ích (Utility Tree):
  - **Availability (High, High) — QAS-01:** Mất mạng **24h** không mất bản tin *(72h là mục tiêu mở rộng, chưa đo)*; Local Rule tự chạy khi offline.
  - **Scalability (High, High) — QAS-02A:** Xử lý ổn định 5.000 → 50.000 thiết bị (167 → 1.667 msg/s chuẩn, p95 < 500 ms, rớt gói 0%).
  - **Performance (High, Medium) — QAS-02B:** Lệnh mở/đóng van App → Thiết bị **p99 ≤ 3.0s** (N ≥ 1.000 lệnh end-to-end).
  - **Security (High, Medium) — QAS-03:** **0/500 tấn công lọt** (chữ ký Ed25519, chống Replay, TTL, OTA ký số).
  - **Modifiability / Interoperability (Medium, Medium) — QAS-04:** Hỗ trợ ≥ 2 vendor (MQTT + HTTP), **0 dòng sửa core** khi thêm vendor mới.
  - **Alert Timeliness (High, Medium) — QAS-05:** Cảnh báo vượt ngưỡng (pin < 15%, nhiệt > 40°C) & mất tín hiệu (45s) tới Zalo API ≤ 60s; phân biệt Gateway/Sensor offline.
  - **Traceability (Medium, Medium) — QAS-06:** Nhật ký canh tác Hash-chain bất biến *(kèm ghi chú rủi ro neo head hash ra ngoài)*.

---

### Slide 4: Kiến Trúc Tổng Thể & Sơ Đồ C&C (2.0 phút — Thành viên 2)
- **Tiêu đề Slide:** *Kiến Trúc Thành Phần & Kết Nối (Component & Connector View)*.
- **Nội dung hiển thị:** Sơ đồ C&C từ [`02-component-connector-view.md`](03-views/02-component-connector-view.md):
  - *Edge Layer:* Cảm biến → RS-485/Zigbee → Edge Gateway (Local Rule + SQLite WAL Outbox).
  - *Communication:* MQTT v5.0 qua TLS (Port 8883), QoS 1 có ACK.
  - *Cloud Layer:* Ingestion Adapter (ACL) → Stream Pipeline (Kappa) → TimescaleDB TSDB → Realtime Dashboard.
  - *Control Path:* Device Shadow Service → Chữ ký số Ed25519 → Direct MQTT → Gateway Actuator Validator.
- **Kịch bản nói (Script):**  
  *"Thưa Thầy/Cô, hệ thống được phân rã thành 3 phân vùng mạng tách biệt bằng Trust Boundaries: Vùng Biên (Edge), Vùng Vận chuyển (WAN) và Vùng Đám mây (Cloud). Điểm cốt lõi là đường truyền dữ liệu cảm biến (Data Path) và đường truyền lệnh điều khiển (Control Path) được tách rời hoàn toàn: Data Path đi qua Stream TSDB để lưu trữ, trong khi Control Path đi trực tiếp từ Device Shadow qua MQTT với chữ ký số để đạt độ trễ mili-giây."*

---

### Slide 5: Ba Quyết Định Kiến Trúc Trọng Tâm (ADR-001, ADR-002, ADR-005) (1.5 phút — Thành viên 2)
- **Tiêu đề Slide:** *Các Quyết Định Kiến Trúc Cốt Lõi (Architectural Decision Records)*.
- **Nội dung hiển thị:**
  - **ADR-002: Edge Rule Engine + SQLite WAL Outbox:** Tự trị hoàn toàn tại biên; Store-and-Forward đảm bảo không mất mát dữ liệu; SQLite WAL cho phép vừa đọc xả đệm vừa ghi tin mới mà không khóa file.
  - **ADR-003: Kiến trúc Luồng Kappa thay vì Lambda:** Một pipeline duy nhất xử lý cả luồng thời gian thực và luồng dữ liệu lịch sử xả đệm, giảm 50% chi phí bảo trì code so với kiến trúc Lambda.
  - **ADR-005: Device Shadow Pattern:** Phân tách trạng thái mong muốn (`desired`) của người dùng trên App và trạng thái thực tế (`reported`) tại vườn, xử lý xung đột bằng Version Counter và TTL lệnh.

---

### Slide 6: Kiến Trúc An Ninh Bảo Mật Đa Tầng (1.5 phút — Thành viên 2)
- **Tiêu đề Slide:** *Bảo Mật Lệnh Điều Khiển & Firmware (Security by Design)*.
- **Nội dung hiển thị:**
  - Xác thực 3 lớp cho mỗi lệnh mở van:
    1. **Ed25519 Digital Signature:** Ký bằng Private Key của Cloud, chữ ký 64-byte nhỏ gọn.
    2. **Sliding Nonce Cache (15 phút):** Mỗi lệnh mang 1 UUID Nonce duy nhất; Gateway lưu cache; chặn đứng 100% cuộc tấn công phát lại (Replay Attack).
    3. **Timestamp Window (± 300s) & Command TTL (900s):** Tự động hủy lệnh nếu mạng bị trễ quá hạn, ngăn ngừa việc mở van nhầm thời điểm.
  - **Secure OTA (ADR-007):** Bản cập nhật firmware được băm SHA-256 và ký số Ed25519 trước khi nạp vào phân vùng kép Dual A/B.

---

### Slide 7: Live Prototype Demo (2.5 phút — Thành viên 3)
- **Tiêu đề Slide:** *Minh Chứng Thực Thi: Live Demo Offline Resilience & Zero-Loss*.
- **Hành động Demo:**
  - Chạy lệnh `make demo-offline` (hoặc mở Dashboard UI tại `localhost:3000`).
  - **Bước 1:** Cảm biến gửi dữ liệu bình thường, Dashboard nhảy số thời gian thực.
  - **Bước 2 (Mất mạng):** Ngắt kết nối mạng WAN Gateway ↔ Cloud.
  - **Bước 3 (Biên tự trị):** Bơm sự kiện độ ẩm đất giảm xuống 33.5% < 40% → Log màn hình chứng minh: **Rule Engine tại Gateway lập tức bật van tưới 10 phút ngay trong lúc offline**.
  - **Bước 4 (Phục hồi & Đối soát):** Khôi phục kết nối mạng → Luồng Store-and-Forward tự động xả đệm lên Cloud → Bảng đối soát hiển thị: **Tổng tin sinh ra: 56 | Tổng tin lưu tại Cloud: 56 | Tỷ lệ mất gói: 0.00%**.
- **Kịch bản nói (Script):**  
  *"Hội đồng có thể thấy trên màn hình: Khi kết nối mạng bị cắt hoàn toàn, van tưới vẫn tự động mở trong vòng 0.1 giây nhờ Rule Engine tại chỗ. Khi mạng có lại, toàn bộ các bản tin cảm biến trong thời gian mất mạng được đẩy nguyên vẹn lên Cloud mà không mất bất kỳ một gói tin nào."*

---

### Slide 8: Kết Quả Kiểm Chứng Định Lượng QA (1.5 phút — Thành viên 3)
- **Tiêu đề Slide:** *Kết Quả Đo Lường QA Định Lượng (Empirical Results)*.
- **Nội dung hiển thị:** Trích xuất từ [`05-qa-results.md`](05-qa-results.md):
  - **Availability:** Đứt mạng 5 phút → Mất gói: **0.0% (Kỳ vọng: 0%)**; Replay speed: 120.1 msg/s.
  - **Performance:** N = 250 lệnh van → **p50 = 2.71 ms, p95 = 3.06 ms, p99 = 3.24 ms** (Vượt xa mục tiêu ≤ 3.000 ms).
  - **Cảnh báo khẩn cấp:** CEP Detector phát hiện trong **0.006 ms** (Mục tiêu ≤ 60s).
  - **Security Rejection Rate:** 500/500 cuộc tấn công giả lập (Không chữ ký, Tampering, Replay, Expired TTL, Firmware giả mạo) bị chặn **100.0%**.
  - **Scalability (Trung thực):** Single-node SQLite đạt trần tại ~ 120 msg/s do I/O đĩa đơn luồng → Dẫn nhập sang phần Đánh giá ATAM và Kiến trúc v2.

---

### Slide 9: Đánh Giá ATAM, Điểm Đánh Đổi THẬT & Đột Phá v2 (2.0 phút — Thành viên 4)
- **Tiêu đề Slide:** *Đánh Giá ATAM: Sensitivity Points, Trade-offs & Bước Nhảy v2*.
- **Nội dung hiển thị:**
  - **Trade-off THẬT:**
    - *Availability vs Consistency:* Chấp nhận Eventual Consistency trên Dashboard để vườn cây luôn được tưới đúng hạn.
    - *Durability vs Flash Memory Lifespan:* Ghi đĩa liên tục bảo đảm an toàn dữ liệu nhưng làm mòn thẻ nhớ Flash ngoài thực địa.
  - **Đột phá Kiến trúc v2 (ADR-011, ADR-012, ADR-013):**
    - Thay thế Single Commit bằng **Group Commit Batch Ingestion (executemany)**.
    - **Kết quả đo thực nghiệm Trước/Sau:**
      - v1: 123.0 msg/s → **v2: 28.872,6 msg/s (Tăng tốc gấp 234.7 lần!)**.
      - Đủ sức gánh tải đỉnh Thundering Herd của 50.000 cảm biến (8.333 msg/s) với mức dư thừa năng lực > 3.4× lần.

---

### Slide 10: Tổng Kết & Mở Đầu Phiên Hỏi Đáp (0.5 phút — Thành viên 4)
- **Tiêu đề Slide:** *Tổng Kết Đồ Án & Sẵn Sàng Vấn Đáp (Q&A Ready)*.
- **Nội dung hiển thị:**
  - AgriSense hoàn thành đầy đủ 6 giai đoạn: Requirements → Design Rationale → Views/ADR → Prototype → QA Benchmark → ATAM Evaluation.
  - Hệ thống sở hữu bộ **14 ADR** chuẩn MADR (bao gồm vòng đời `Superseded` từ v1 sang v2), **7 Architecture Views** và bộ mã nguồn kiểm chứng tự động.
  - Lời cảm ơn Hội đồng Giảng viên.
- **Kịch bản nói (Script):**  
  *"Kính thưa Thầy/Cô, nhóm đã hoàn thành toàn diện chu trình kỹ thuật kiến trúc phần mềm, chứng minh mọi khẳng định bằng số liệu thực nghiệm đo đạc và mã nguồn kiểm chứng. Nhóm chúng em xin trân trọng cảm ơn quý Thầy/Cô đã lắng nghe và rất mong nhận được những câu hỏi góp ý từ Hội đồng!"*
