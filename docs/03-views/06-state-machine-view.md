# View 6: State Machine View (Biểu đồ Máy trạng thái: Device Shadow & Gateway Connection)

## 1. Mục đích & Phạm vi của View
- **Đối tượng Stakeholder phục vụ:** Kỹ sư Phần mềm Nhúng (Firmware / IoT Engineers), Kỹ sư Thiết kế Hệ thống Phân tán (Distributed Systems Architects), Đội ngũ Kiểm thử Tự động (QA Automation Engineers).
- **Thuộc tính Chất lượng (QAS) trả lời:**
  - **QAS-01 (Availability / Resilience):** Mô hình hóa chi tiết chu trình chuyển đổi trạng thái khi mạng chập chờn, rớt kết nối và tự động phục hồi của Edge Gateway.
  - **QAS-03 (Security & Safety):** Kiểm soát tính toàn vẹn trạng thái van tưới, ngăn ngừa lệnh tưới tồn đọng quá hạn (TTL Expiration) và đảm bảo nguyên tắc ưu tiên an toàn cục bộ (Safety Override).

---

## 2. Máy Trạng thái 1: Vòng đời Bản sao Số Thiết bị (Device Shadow State Machine)

Sơ đồ thể hiện chu trình đồng bộ giữa trạng thái mong muốn (`desired`) và trạng thái thực tế (`reported`) của một van tưới trên Cloud:

```mermaid
stateDiagram-v2
    [*] --> IN_SYNC: Khởi tạo Thiết bị / Cả 2 trạng thái = "CLOSED", version = 1

    %% IN_SYNC STATE
    IN_SYNC --> DELTA_PENDING: Người dùng hoặc AI phát lệnh mở/đóng van<br>[desired != reported]
    note right of IN_SYNC
        Trạng thái Bình thường / Nhất quán
        desired == reported
        delta == NULL
    end note

    %% DELTA_PENDING STATE
    DELTA_PENDING --> COMMAND_DISPATCHED: Ký số Ed25519, sinh Nonce, đính kèm TTL (15m)<br>& gửi qua MQTT Delta Topic
    note right of DELTA_PENDING
        Đang có sự chênh lệch trạng thái
        Hệ thống chuẩn bị đóng gói lệnh gửi xuống Edge
    end note

    %% COMMAND_DISPATCHED STATE
    COMMAND_DISPATCHED --> ACK_REPORTED: Gateway nhận lệnh, van mở thành công<br>& Gateway gửi Reported Update lên Cloud
    COMMAND_DISPATCHED --> EXPIRED_DROPPED: Gateway offline kéo dài vượt quá TTL (delta_t > 900s)<br>[Command Expired]
    COMMAND_DISPATCHED --> SAFETY_OVERRIDDEN: Local Rule Engine phát hiện Mưa to / Ngập úng<br>& cưỡng chế Đóng van cục bộ

    %% EXPIRED_DROPPED STATE
    EXPIRED_DROPPED --> IN_SYNC: Hủy bỏ lệnh tồn đọng, đồng bộ desired = reported cũ<br>& gửi thông báo giải thích cho người dùng
    note right of EXPIRED_DROPPED
        Tránh hiện tượng tưới nhầm giờ
        khi mạng phục hồi muộn
    end note

    %% ACK_REPORTED STATE
    ACK_REPORTED --> IN_SYNC: Cập nhật reported mới, tăng Monotonic Version Counter<br>[desired == reported, delta = NULL]

    %% SAFETY_OVERRIDDEN STATE
    SAFETY_OVERRIDDEN --> IN_SYNC: Cloud nhận cờ LOCAL_SAFETY_OVERRIDE<br>& tự động gán desired = "CLOSED" khớp với thực địa
    note left of SAFETY_OVERRIDDEN
        Nguyên tắc Ưu tiên An toàn Cây trồng
        Quyết định vật lý tại Biên phủ quyết lệnh Cloud
    end note
```

---

## 3. Máy Trạng thái 2: Vòng đời Kết nối & Đệm Dữ liệu Cổng biên (Gateway Connection & Store-and-Forward Lifecycle)

Sơ đồ thể hiện hành vi của Cổng biên (`edge-gateway`) từ trạng thái kết nối Internet ổn định, chuyển sang lưu trữ cục bộ khi mất mạng và xả đệm sau khi có mạng:

```mermaid
stateDiagram-v2
    [*] --> ONLINE_HEALTHY: Gateway khởi động, nạp chứng chỉ mTLS X.509 thành công

    %% ONLINE_HEALTHY
    ONLINE_HEALTHY --> WAN_DEGRADED: Ping Keepalive mất gói > 3 lần liên tiếp<br>[Đường truyền 4G chập chờn]
    note right of ONLINE_HEALTHY
        Mạng WAN thông suốt
        - Gửi Telemetry trực tiếp qua MQTT (QoS 1)
        - Nhận lệnh điều khiển thời gian thực
        - Bộ đệm SQLite trống (0 records)
    end note

    %% WAN_DEGRADED
    WAN_DEGRADED --> ONLINE_HEALTHY: Mạng ổn định trở lại, Ping latency < 200ms
    WAN_DEGRADED --> OFFLINE_AUTONOMOUS: Mất hoàn toàn tín hiệu kết nối trong 30s<br>[TCP Socket Reset / Carrier Lost]

    %% OFFLINE_AUTONOMOUS
    OFFLINE_AUTONOMOUS --> OFFLINE_AUTONOMOUS: Tiếp tục thu thập telemetry<br>-> INSERT outbox_telemetry (status='PENDING')<br>-> Local Rule Engine kiểm tra đóng/mở van cục bộ
    OFFLINE_AUTONOMOUS --> RECONNECTING_JITTER: Phát hiện sóng di động / Khôi phục tầng vật lý<br>[Socket Available]
    note left of OFFLINE_AUTONOMOUS
        Tự trị Hoàn toàn tại Hiện trường
        - Toàn bộ dữ liệu ghi đệm vào SQLite WAL
        - Local Rule Engine tự quyết định tưới tiêu
        - Cam kết 24h (~24.1 MB/hộ; ~1.42 GB worst-case 1K sensor)
        - Mục tiêu mở rộng 72h (~4.25 GB worst-case, chưa kiểm chứng)
    end note

    %% RECONNECTING_JITTER
    RECONNECTING_JITTER --> OFFLINE_AUTONOMOUS: mTLS Handshake thất bại / Mạng lại rớt
    RECONNECTING_JITTER --> FLUSHING_BUFFER: Bắt tay mTLS X.509 thành công với EMQX<br>& kết thúc thời gian chờ Jitter ngẫu nhiên
    note right of RECONNECTING_JITTER
        Chống Thundering Herd
        Ngủ ngẫu nhiên: sleep(random(0, min(60, 2^attempt)))
    end note

    %% FLUSHING_BUFFER
    FLUSHING_BUFFER --> FLUSHING_BUFFER: Đọc 100 bản ghi PENDING -> Gửi Lô (Rate-limit 100 msg/s)<br>-> Nhận PUBACK -> Đánh dấu 'SENT'
    FLUSHING_BUFFER --> OFFLINE_AUTONOMOUS: Đang xả đệm thì mạng lại đứt gãy giữa chừng
    FLUSHING_BUFFER --> ONLINE_HEALTHY: Đã xả hết 100% bản ghi tồn đọng (PENDING = 0)<br>& đồng bộ reported trạng thái van mới nhất
    note right of FLUSHING_BUFFER
        Xả Đệm Tuần tự & Dedup
        Bảo toàn thứ tự bằng seq_num
        Cloud lọc trùng lặp tự động
    end note
```

---

## 4. Chú giải Sơ đồ & Bảng Đặc tả Biến Chuyển Trạng thái (Transition Matrix)

### Bảng Đặc tả Chuyển trạng thái Device Shadow:
| Trạng thái Hiện tại | Sự kiện Kích hoạt (Trigger) | Điều kiện Kiểm tra (Guard) | Trạng thái Đích | Hành động Kèm theo (Action) |
| :--- | :--- | :--- | :--- | :--- |
| `IN_SYNC` | Lệnh điều khiển mới từ App | desired \neq reported | `DELTA_PENDING` | Ký số Ed25519, tính TTL, sinh Nonce. |
| `COMMAND_DISPATCHED`| Hết hạn TTL tại Gateway | \Delta t > 900 giây | `EXPIRED_DROPPED` | Bỏ lệnh, giữ nguyên trạng thái cũ, báo về App. |
| `COMMAND_DISPATCHED`| Sự cố thời tiết tại Edge | Cảm biến mưa phát hiện ngập | `SAFETY_OVERRIDDEN` | Cưỡng chế đóng van, ghi đè cờ an toàn lên Cloud. |
| `COMMAND_DISPATCHED`| Van mở vật lý thành công | Gateway gửi Reported ACK | `IN_SYNC` | Triệt tiêu Delta, tăng số phiên bản `version++`. |

### Bảng Đặc tả Chuyển trạng thái Gateway Connection:
| Trạng thái Hiện tại | Sự kiện Kích hoạt (Trigger) | Điều kiện Kiểm tra (Guard) | Trạng thái Đích | Hành động Kèm theo (Action) |
| :--- | :--- | :--- | :--- | :--- |
| `ONLINE_HEALTHY` | Mất kết nối socket | 3 lần mất ping keepalive | `OFFLINE_AUTONOMOUS` | Kích hoạt Local Rule Engine, chuyển hướng ghi SQLite WAL. |
| `OFFLINE_AUTONOMOUS`| Có lại tín hiệu mạng | Mở được TCP socket | `RECONNECTING_JITTER` | Tính toán thời gian ngủ ngẫu nhiên T_sleep \in [0, 2^att]. |
| `RECONNECTING_JITTER`| Hết thời gian chờ Jitter | Bắt tay mTLS X.509 hợp lệ | `FLUSHING_BUFFER` | Bắt đầu đọc batch 100 bản tin `PENDING` để xả đệm. |
| `FLUSHING_BUFFER` | Xả sạch toàn bộ bản ghi | Số dòng `PENDING == 0` | `ONLINE_HEALTHY` | Khôi phục chế độ truyền telemetry trực tiếp thời gian thực. |

---

## 5. Tóm tắt Biện luận Kiến trúc cho View này
1. **Kiểm soát tính đúng đắn của Trạng thái Số (State Consistency - QAS-01):** Mô hình hóa trạng thái tường minh giúp lập trình viên không bao giờ bỏ sót các trường hợp biên (Edge Cases) như: mạng phục hồi muộn khi lệnh tưới đã hết hạn, hoặc xung đột giữa lệnh nông dân và cảm biến báo mưa tại thực địa.
2. **Loại trừ bão kết nối (Thundering Herd Prevention - QAS-02A):** Trạng thái `RECONNECTING_JITTER` buộc mọi gateway phải giải phóng tải một cách so le ngẫu nhiên, bảo vệ hạ tầng máy chủ Cloud luôn ổn định ngay cả khi toàn bộ khu vực vừa có điện/mạng trở lại cùng lúc.
