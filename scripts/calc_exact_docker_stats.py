import sqlite3
import csv
import datetime

conn = sqlite3.connect('prototype/data/cloud_tsdb.db')
c = conn.cursor()

runs = [
    'scen1_rep1', 'scen1_rep2', 'scen1_rep3',
    'scen2_rep1', 'scen2_rep2', 'scen2_rep3',
    'ramp_120', 'ramp_140', 'ramp_160', 'ramp_180',
    'scen3_batch50', 'scen3_batch25'
]

run_windows = {}
for r in runs:
    c.execute('SELECT min(timestamp), max(timestamp), min(ingested_at), max(ingested_at) FROM telemetry_tsdb WHERE message_id LIKE ?;', (f'msg_load_{r}_%',))
    row = c.fetchone()
    # window from generator start to TSDB ingest end
    t_start = datetime.datetime.fromtimestamp(row[0])
    t_end = datetime.datetime.fromtimestamp(row[3])
    run_windows[r] = (t_start, t_end)
conn.close()

# Now parse docker_stats_qas02a.csv
stats_by_container = {r: {"load_gen": {"cpu": [], "mem": []}, "ingestion": {"cpu": [], "mem": []}} for r in runs}

with open("prototype/data/docker_stats_qas02a.csv", "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        cname = row["name"]
        if cname not in ["agrisense-load-gen", "agrisense-cloud-ingestion"]:
            continue
        try:
            t_row = datetime.datetime.fromisoformat(row["timestamp"])
        except Exception:
            continue
        
        cpu_val = float(row["cpu_perc"].replace("%", ""))
        mem_str = row["mem_usage"].split("/")[0].strip()
        if "MiB" in mem_str:
            mem_val = float(mem_str.replace("MiB", ""))
        elif "GiB" in mem_str:
            mem_val = float(mem_str.replace("GiB", "")) * 1024.0
        elif "kB" in mem_str:
            mem_val = float(mem_str.replace("kB", "")) / 1024.0
        else:
            mem_val = 0.0

        for r, (t_start, t_end) in run_windows.items():
            if t_start <= t_row <= t_end:
                target = "load_gen" if cname == "agrisense-load-gen" else "ingestion"
                stats_by_container[r][target]["cpu"].append(cpu_val)
                stats_by_container[r][target]["mem"].append(mem_val)

print("=" * 125)
print(f"{'Run ID':<15} | {'Window Start':<8} -> {'Window End':<8} | {'Load-Gen CPU (%)':<18} | {'Load-Gen RAM (MiB)':<20} | {'Ingestion CPU (%)':<18} | {'Ingestion RAM (MiB)':<20}")
print("-" * 125)

for r in runs:
    t_s, t_e = run_windows[r]
    lg_cpu = stats_by_container[r]["load_gen"]["cpu"]
    lg_mem = stats_by_container[r]["load_gen"]["mem"]
    ing_cpu = stats_by_container[r]["ingestion"]["cpu"]
    ing_mem = stats_by_container[r]["ingestion"]["mem"]

    lg_cpu_str = f"{sum(lg_cpu)/len(lg_cpu):.2f}% (max {max(lg_cpu):.2f}%)" if lg_cpu else "N/A"
    lg_mem_str = f"{sum(lg_mem)/len(lg_mem):.1f} (max {max(lg_mem):.1f})" if lg_mem else "N/A"
    ing_cpu_str = f"{sum(ing_cpu)/len(ing_cpu):.2f}% (max {max(ing_cpu):.2f}%)" if ing_cpu else "N/A"
    ing_mem_str = f"{sum(ing_mem)/len(ing_mem):.1f} (max {max(ing_mem):.1f})" if ing_mem else "N/A"

    print(f"{r:<15} | {t_s.strftime('%H:%M:%S'):<8} -> {t_e.strftime('%H:%M:%S'):<8} | {lg_cpu_str:<18} | {lg_mem_str:<20} | {ing_cpu_str:<18} | {ing_mem_str:<20}")

print("=" * 125)
