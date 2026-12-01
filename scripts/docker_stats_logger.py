"""
Bộ thu thập docker stats liên tục mỗi 2s, lưu vào file CSV thô với timestamp ISO.
"""
import time
import subprocess
import os
import sys

OUTPUT_FILE = os.getenv("STATS_OUTPUT", "prototype/data/docker_stats_qas02a.csv")

def main():
    os.makedirs(os.path.dirname(os.path.abspath(OUTPUT_FILE)), exist_ok=True)
    write_header = not os.path.exists(OUTPUT_FILE) or os.path.getsize(OUTPUT_FILE) == 0

    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
        if write_header:
            f.write("timestamp,name,cpu_perc,mem_usage,mem_perc,net_io,block_io\n")
            f.flush()

        print(f"[*] Docker Stats Logger started. Logging to {OUTPUT_FILE} every 2.0s...")
        try:
            while True:
                ts = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()) + f".{int(time.time()*1000)%1000:03d}"
                try:
                    res = subprocess.run(
                        ["docker", "stats", "--no-stream", "--format", "{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}},{{.NetIO}},{{.BlockIO}}"],
                        capture_output=True,
                        text=True,
                        timeout=5.0
                    )
                    if res.returncode == 0:
                        lines = res.stdout.strip().split("\n")
                        for line in lines:
                            if line.strip():
                                f.write(f"{ts},{line.strip()}\n")
                        f.flush()
                except Exception as e:
                    pass
                time.sleep(2.0)
        except KeyboardInterrupt:
            print("\n[*] Docker Stats Logger stopped.")

if __name__ == "__main__":
    main()
