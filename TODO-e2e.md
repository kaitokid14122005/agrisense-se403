# Quy trình Thực thi Kiểm chứng E2E Benchmark trên Môi trường Docker Thật (TODO-e2e.md)

> **LƯU Ý QUAN TRỌNG VỀ TÀI NGUYÊN & AN TOÀN HỆ THỐNG:**
> 1. **Điều kiện RAM:** Chỉ khởi động quy trình này khi RAM khả dụng của máy chủ $\ge 4.0\text{ GB}$ (tránh Out-Of-Memory / Thrashing).
> 2. **Tuyệt đối không can thiệp container ngoài dự án:** Các container của dự án khác đang chạy song song (`neo4j_db`, `qdrant_db`, `graphmind_postgres`, `aegis_file_watcher`) **KHÔNG ĐƯỢC PHÉP** dừng, xóa hoặc khởi động lại.
> 3. **Không dùng lệnh prune toàn cục:** Tuyệt đối không chạy `docker system prune`, `docker volume prune`, hoặc `docker container prune`.
> 4. **Mỗi bài đo phải lặp lại ít nhất 3 lần** để lấy phân bố thống kê (min, mean, median, p95, p99) và loại bỏ nhiễu.
> 5. **LƯU Ý ĐẶC BIỆT VỀ ĐÁNH GIÁ HIỆU NĂNG (ASR):**  
>    **Tuyệt đối không dùng số của lần đo in-process để kết luận hiệu năng kiến trúc.** Các bài đo in-process (chạy trong 1 tiến trình Python) bỏ qua hoàn toàn độ trễ serialize mạng, RTT socket TCP, và tranh chấp tài nguyên container phân tán. Mọi đánh giá đạt/không đạt về chỉ số chất lượng (ASR) bắt buộc phải căn cứ trên các bài đo Docker E2E đầu-cuối trong quy trình này.

---

## Bước 0: Kiểm tra điều kiện tiên quyết (Pre-flight Checks)

Mở PowerShell tại thư mục `C:\Users\phana\agrisense-se403` và chạy:

```powershell
# 1. Kiểm tra RAM khả dụng (phải >= 4.0 GB)
python -c "import psutil; mem = psutil.virtual_memory().available / (1024**3); print(f'RAM Kha Dung: {mem:.2f} GB'); assert mem >= 4.0, 'RAM duoi 4.0 GB, vui long tat bot ung dung truoc khi chay!'"

# 2. Kiểm tra danh sách container hiện hành
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```

---

## Giai đoạn A: Đo lường Cấu trúc Cũ (Baseline Before) từ Tag `pre-unify`

Quy trình sử dụng `git worktree` độc lập để bảo toàn mã nguồn nhánh hiện tại:

```powershell
# A.1. Tạo worktree độc lập từ tag pre-unify
git worktree add ../agrisense-e2e-before pre-unify
cd ../agrisense-e2e-before/prototype

# A.2. Ghi nhận thông số trước khi chạy
python -c "import psutil; print(f'RAM truoc khoi dong: {psutil.virtual_memory().available / (1024**3):.2f} GB')" > ../../agrisense-se403/baseline/e2e_before_env.txt
docker ps --format "table {{.Names}}\t{{.Status}}" >> ../../agrisense-se403/baseline/e2e_before_env.txt

# A.3. Khởi động cụm Docker nguyên mẫu cũ (prototype)
docker compose up --build -d

# Chờ 15s cho toàn bộ 6 service healthy
Start-Sleep -Seconds 15
docker compose ps

# A.4. Chạy bài đo qas02b_bench.py (Lặp 3 lần - Lưu ý: ở tag pre-unify, scripts nằm trong prototype/scripts/)
python scripts/qas02b_bench.py --samples 250 > ../../agrisense-se403/baseline/e2e_before_qas02b_run1.txt
python scripts/qas02b_bench.py --samples 250 > ../../agrisense-se403/baseline/e2e_before_qas02b_run2.txt
python scripts/qas02b_bench.py --samples 250 > ../../agrisense-se403/baseline/e2e_before_qas02b_run3.txt

# A.5. Chạy bài đo ngắt mạng WAN thật demo_docker_offline_live.py (nằm trong prototype/scripts/)
python scripts/demo_docker_offline_live.py > ../../agrisense-se403/baseline/e2e_before_demo_offline.txt

# A.6. Ghi nhận RAM kết thúc & Dọn dẹp stack cũ
python -c "import psutil; print(f'RAM sau khi do: {psutil.virtual_memory().available / (1024**3):.2f} GB')" >> ../../agrisense-se403/baseline/e2e_before_env.txt
docker compose down -v

# A.7. Trở về thư mục gốc và xóa worktree
cd ../../agrisense-se403
git worktree remove ../agrisense-e2e-before --force
```

---

## Giai đoạn B: Đo lường Cấu trúc Mới Thống Nhất (Results After) trên `feature/unify-src`

Thực hiện trực tiếp trên cấu trúc thống nhất tại thư mục gốc `C:\Users\phana\agrisense-se403`:

```powershell
cd C:\Users\phana\agrisense-se403

# B.1. Ghi nhận thông số trước khi chạy
python -c "import psutil; print(f'RAM truoc khoi dong: {psutil.virtual_memory().available / (1024**3):.2f} GB')" > results/e2e_after_env.txt
docker ps --format "table {{.Names}}\t{{.Status}}" >> results/e2e_after_env.txt

# B.2. Khởi động cụm Docker thống nhất (1 lệnh duy nhất)
docker compose up --build -d

# Chờ 15s cho toàn bộ 6 service healthy
Start-Sleep -Seconds 15
docker compose ps

# B.3. Chạy bài đo qas02b_bench.py (Lặp 3 lần)
python scripts/qas02b_bench.py --samples 250 > results/e2e_after_qas02b_run1.txt
python scripts/qas02b_bench.py --samples 250 > results/e2e_after_qas02b_run2.txt
python scripts/qas02b_bench.py --samples 250 > results/e2e_after_qas02b_run3.txt

# B.4. Chạy bài đo ngắt mạng WAN thật demo_docker_offline_live.py
python scripts/demo_docker_offline_live.py > results/e2e_after_demo_offline.txt

# B.5. Ghi nhận RAM kết thúc & Dọn dẹp stack mới
python -c "import psutil; print(f'RAM sau khi do: {psutil.virtual_memory().available / (1024**3):.2f} GB')" >> results/e2e_after_env.txt
docker compose down -v
```

---

## Giai đoạn C: Đối soát & Lập Bảng So sánh (Before vs After)

Chạy script phân tích đối soát kết quả:

```powershell
python -c "
import glob, re, statistics

def parse_runs(prefix):
    files = sorted(glob.glob(f'{prefix}_qas02b_run*.txt'))
    p50s, p95s, p99s = [], [], []
    for f in files:
        txt = open(f, encoding='utf-8', errors='ignore').read()
        p50 = re.findall(r'p50.*?([0-9]+\.[0-9]+)\s*ms', txt)
        p95 = re.findall(r'p95.*?([0-9]+\.[0-9]+)\s*ms', txt)
        p99 = re.findall(r'p99.*?([0-9]+\.[0-9]+)\s*ms', txt)
        if p50: p50s.append(float(p50[-1]))
        if p95: p95s.append(float(p95[-1]))
        if p99: p99s.append(float(p99[-1]))
    return p50s, p95s, p99s

print('=== DOI SOAT QAS-02B DOCKER E2E LATENCY (BEFORE vs AFTER) ===')
b_p50, b_p95, b_p99 = parse_runs('baseline/e2e_before')
a_p50, a_p95, a_p99 = parse_runs('results/e2e_after')
print(f'Before (pre-unify)  - p50: {b_p50}, p95: {b_p95}, p99: {b_p99}')
print(f'After (unified src) - p50: {a_p50}, p95: {a_p95}, p99: {a_p99}')
"
```
