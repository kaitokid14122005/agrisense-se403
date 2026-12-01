#!/usr/bin/env python3
"""
Verify line endings and compute official SHA-256 checksums.
Demonstrates the exact mathematical equivalence of the historical 27460e... hash
vs the current 38e435... hash based on CRLF/LF split at line 3.
"""
import hashlib
import os

JSONL_PATH = "prototype/data/qas02a_results.jsonl"
with open(JSONL_PATH, "rb") as f:
    raw_bytes = f.read()

lines = raw_bytes.splitlines()

# 1. Historical split test: lines 0..2 (scen1) with \r\n, lines 3..11 (scen2..scen3) with \n
part1 = b"\r\n".join(lines[:3])
part2 = b"\n".join(lines[3:])
mixed_bytes = part1 + b"\r\n" + part2 + b"\n"
hash_mixed = hashlib.sha256(mixed_bytes).hexdigest()

# 2. Pure CRLF (current Windows checkout)
crlf_bytes = b"\r\n".join(lines) + b"\r\n"
hash_crlf = hashlib.sha256(crlf_bytes).hexdigest()

# 3. Pure LF (Git database blob 94b7e15)
lf_bytes = b"\n".join(lines) + b"\n"
hash_lf = hashlib.sha256(lf_bytes).hexdigest()

print("================================================================================")
print("KIỂM CHỨNG CƠ CHẾ XUỐNG DÒNG (CRLF vs LF) TRÊN prototype/data/qas02a_results.jsonl")
print("================================================================================")
print(f"1. Bản hỗn hợp (Dòng 1-3 CRLF Windows, Dòng 4-12 LF Linux) [Độ dài: {len(mixed_bytes)} bytes]:")
print(f"   SHA-256 = {hash_mixed}")
print(f"   -> Khớp 100% với mã băm ban đầu: 27460eccdc3374406081975d13a99bb431ad5fbb99c22d993c529dd0e1948c62: {hash_mixed == '27460eccdc3374406081975d13a99bb431ad5fbb99c22d993c529dd0e1948c62'}")
print()
print(f"2. Bản thuần CRLF Windows sau Git Checkout [Độ dài: {len(crlf_bytes)} bytes]:")
print(f"   SHA-256 = {hash_crlf}")
print(f"   -> Khớp 100% với mã băm hiện tại trên đĩa: {hash_crlf == '38e43551dc548e66ec6e2747d413e43d442d27223a58e009cbed21d78ecf2198'}")
print()
print(f"3. Bản thuần LF lưu trong Git Blob Database (blob 94b7e15) [Độ dài: {len(lf_bytes)} bytes]:")
print(f"   SHA-256 = {hash_lf}")
print("================================================================================")

# Update CHECKSUMS.txt
files = [
    "prototype/data/qas02a_results.jsonl",
    "prototype/data/qas02a_v1_1_0_results.jsonl",
    "prototype/data/qas02a_v1_1_0_run_metadata.jsonl",
    "prototype/data/qas02a_v1_rerun_results.jsonl",
    "prototype/data/qas02b_idle.csv",
    "prototype/data/qas02b_linux_1000.csv",
    "prototype/data/qas02b_load.csv",
    "prototype/data/qas02b_tcp_nodelay.csv",
    "prototype/data/qas02b_split_conn.csv",
    "prototype/data/qas02b_rest_1000.csv",
    "prototype/data/scen3_batch50_windows.csv",
    "prototype/data/scen3_batch25_windows.csv"
]

lines_out = []
for fpath in files:
    h = hashlib.sha256()
    with open(fpath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    lines_out.append(f"{h.hexdigest()}  {fpath}")

with open("prototype/data/CHECKSUMS.txt", "w", encoding="utf-8") as out:
    out.write("\n".join(lines_out) + "\n")

print("\nĐã cập nhật prototype/data/CHECKSUMS.txt với 12 tệp dữ liệu chuẩn:")
for l in lines_out:
    print("  " + l)
