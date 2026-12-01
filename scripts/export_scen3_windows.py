import sqlite3
import csv
import os

DB_PATH = os.path.abspath("prototype/data/cloud_tsdb.db")
OUTPUT_DIR = os.path.abspath("prototype/data")

def export_windows(run_id, out_csv_name):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(f"SELECT ingested_at FROM telemetry_tsdb WHERE message_id LIKE 'msg_load_{run_id}_%' ORDER BY ingested_at ASC")
    rows = [r[0] for r in c.fetchall()]
    conn.close()

    if not rows:
        print(f"No rows for {run_id}")
        return

    t0 = rows[0]
    t_end = rows[-1]
    
    out_path = os.path.join(OUTPUT_DIR, out_csv_name)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["window_num", "start_offset_s", "end_offset_s", "msg_count", "rate_msg_s"])
        
        cur_w = t0
        w_idx = 1
        while cur_w < t_end:
            w_next = cur_w + 10.0
            cnt = sum(1 for t in rows if cur_w <= t < w_next)
            rate = cnt / 10.0
            writer.writerow([w_idx, f"{cur_w - t0:.1f}", f"{w_next - t0:.1f}", cnt, f"{rate:.2f}"])
            cur_w = w_next
            w_idx += 1
            
    print(f"Exported {run_id} windows to {out_path} (Total msgs: {len(rows)}, span: {t_end - t0:.2f}s)")

if __name__ == "__main__":
    export_windows("scen3_batch50", "scen3_batch50_windows.csv")
    export_windows("scen3_batch25", "scen3_batch25_windows.csv")
