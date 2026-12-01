# AgriSense — SE403 Software Architecture Project

Hệ thống IoT Nông nghiệp thông minh (**Smart Agriculture IoT Architecture**) được thiết kế theo hướng tiếp cận **Attribute-Driven Design (ADD)** và mô hình **C4 Model**.

---

## 1. Cấu trúc Thư mục Nguồn (Single Source of Truth)

Mã nguồn thực thi được thống nhất trực tiếp tại thư mục `src/`, ánh xạ 1-1 với C4 Container View:

```text
agrisense-se403/
├── certs_and_keys/                 # Cặp khóa Ed25519 (Private/Public) & Device Credentials demo
│   ├── generate_keys.py
│   ├── cloud_ed25519_private.pem
│   └── cloud_ed25519_public.pem
├── src/                            # Mã nguồn thực thi chuẩn của hệ thống
│   ├── edge-gateway/               # Edge Gateway: Outbox SQLite WAL, Local Rule Engine, Ed25519 Validator
│   │   ├── storage/sqlite_outbox.py
│   │   ├── rule_engine/evaluator.py
│   │   ├── actuator/command_validator.py
│   │   ├── ota/ota_verifier.py
│   │   └── main.py
│   ├── cloud-ingestion/            # Ingestion: Mosquitto + ACL Normalizer + TSDB + CEP Engine
│   │   ├── adapters/acl_normalizer.py
│   │   ├── alert_engine/cep_detector.py
│   │   ├── tsdb/tsdb_storage.py
│   │   └── main.py
│   ├── device-shadow-svc/          # Device Shadow: Digital Twin state + Ed25519 Signer + OTA Signer
│   │   ├── security/signer.py
│   │   ├── ota_server/ota_signer.py
│   │   └── main.py
│   ├── sensor-simulator/           # Mô phỏng 1.000 cảm biến (950 MQTT + 50 HTTP Vendor B)
│   │   └── main.py
│   └── dashboard-ui/               # Web Dashboard giám sát thời gian thực
│       └── index.html
├── tests/                          # Bộ kiểm thử Unit Test & QA Benchmark
│   ├── smoke_test.py
│   ├── test_rule_engine.py
│   ├── test_dedup_and_ordering.py
│   ├── test_security_and_crypto.py
│   ├── test_vendor_c_pipeline.py
│   ├── test_cep_suppression.py
│   └── qa/                         # Bộ kịch bản đo lường tự động QA
│       ├── qa_availability.py      # QA-01: Đo tính sẵn sàng & mất tin khi offline
│       ├── qa_performance.py       # QA-02: Đo độ trễ van p50/p95/p99 & cảnh báo CEP
│       ├── qa_scalability.py       # QA-03: Đo thông lượng 1K -> 5K -> 10K & ngoại suy 50K
│       ├── qa_security.py          # QA-04: Đo tỷ lệ chặn 5 vector tấn công
│       ├── qa_v2_optimization_benchmark.py # Đo tăng tốc Group Commit (Batch Ingestion)
│       └── run_all_qa.py           # Bộ chạy tổng hợp tự động xuất JSON
├── scripts/                        # Kịch bản demo kiểm thử & đo đạc E2E
│   ├── demo_offline.py             # Demo ngắt mạng & phục hồi Store-and-Forward
│   ├── demo_docker_offline_live.py # Demo ngắt mạng trực tiếp trên cụm Docker
│   └── qas02b_bench.py             # Đo đạc độ trễ E2E trên container thật
├── docs/                           # Tài liệu kiến trúc ADD + C4 (M1 -> M5)
│   ├── M5-final-sad.md             # Software Architecture Document hoàn chỉnh
│   └── known-discrepancies.md      # Phân tích nguyên nhân lệch số liệu lý thuyết vs thực nghiệm
├── data/                           # Dữ liệu SQLite TSDB & Outbox (gitignored)
├── baseline/                       # Dữ liệu đo đạc baseline trước khi tái cấu trúc
├── docker-compose.yml              # Khởi chạy toàn bộ hệ thống bằng 1 lệnh duy nhất
├── Makefile                        # Phím tắt điều khiển các lệnh có sẵn
├── AGENTS.md                       # Quy tắc vận hành môi trường và Docker an toàn
└── ai-log.md                       # Nhật ký sử dụng trợ lý AI
```

---

## 2. Cách chạy (Quickstart)

> **Xác nhận Khởi động Một Lệnh từ Bản Clone Sạch:**  
> Toàn bộ khóa Ed25519 demo (`cloud_ed25519_private.pem`, `cloud_ed25519_public.pem`) và mã định danh (`device_credentials.json`) đã được commit và whitelist trong `.gitignore` tại thư mục `certs_and_keys/`.  
> Do đó, từ một bản `git clone` mới hoàn toàn, **không cần chạy bất kỳ lệnh chuẩn bị nào khác**, chỉ cần gõ đúng một lệnh duy nhất:

```bash
docker compose up --build -d
```

*(Hoặc sử dụng Makefile: `make up`)*

> *Ghi chú tái sinh khóa:* Nếu người dùng muốn tái tạo cặp khóa Ed25519 mới trước khi khởi động, chạy `python certs_and_keys/generate_keys.py`.

Sau khi khởi chạy thành công:
- **Realtime Web Dashboard:** [http://localhost:3000](http://localhost:3000)
- **Cloud Ingestion API Docs:** [http://localhost:8081/docs](http://localhost:8081/docs)
- **Device Shadow API Docs:** [http://localhost:8082/docs](http://localhost:8082/docs)
- **Edge Gateway Status:** [http://localhost:5001/status](http://localhost:5001/status)
- **MQTT Broker:** `localhost:1883` (Cloud) / `localhost:1884` (Edge)

Dừng hệ thống:
```bash
docker compose down -v
# Hoặc: make down
```

---

## 3. Chạy Kiểm thử (Testing)

### 3.1. Chạy toàn bộ Unit Tests (13 tests in-process)
```bash
python -m unittest discover -s tests -p "test_*.py"
# Hoặc: make test
```

### 3.2. Chạy bộ kiểm chứng QA Benchmark (In-process Suite)
```bash
python tests/qa/run_all_qa.py
# Hoặc: make qa-benchmark
```
Kết quả được xuất tại `tests/qa/qa_benchmark_results.json`.

### 3.3. Demo Ngắt kết nối & Phục hồi không mất tin (Offline Resilience Demo)
```bash
python scripts/demo_offline.py --duration 30 --sensors 50
# Hoặc: make demo-offline
```
