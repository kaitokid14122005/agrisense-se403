import csv
import datetime

STATS_CSV = "prototype/data/docker_stats_qas02a.csv"

# Let's find periods where agrisense-load-gen was logged
gen_samples = []
with open(STATS_CSV, "r", encoding="utf-8") as f:
    r = csv.DictReader(f)
    for row in r:
        if row["name"] == "agrisense-load-gen":
            gen_samples.append(row)

print(f"Total load-gen samples: {len(gen_samples)}")
if gen_samples:
    print(f"First load-gen sample: {gen_samples[0]['timestamp']}")
    print(f"Last load-gen sample:  {gen_samples[-1]['timestamp']}")

# Group into continuous running sessions (gap > 10 seconds indicates new run)
sessions = []
current_session = []

for s in gen_samples:
    # parse timestamp
    t = datetime.datetime.fromisoformat(s["timestamp"])
    if not current_session:
        current_session.append((t, s))
    else:
        prev_t = current_session[-1][0]
        if (t - prev_t).total_seconds() > 15.0:
            sessions.append(current_session)
            current_session = [(t, s)]
        else:
            current_session.append((t, s))
if current_session:
    sessions.append(current_session)

print(f"\nDetected {len(sessions)} distinct load-gen execution sessions:")
for i, sess in enumerate(sessions):
    t_start = sess[0][0]
    t_end = sess[-1][0]
    dur = (t_end - t_start).total_seconds()
    cpus = [float(x[1]["cpu_perc"].replace("%", "")) for x in sess]
    mems = []
    for x in sess:
        m_str = x[1]["mem_usage"].split("/")[0].strip()
        if "MiB" in m_str:
            mems.append(float(m_str.replace("MiB", "")))
        elif "GiB" in m_str:
            mems.append(float(m_str.replace("GiB", "")) * 1024.0)
    print(f"Session {i+1:02d}: {t_start.strftime('%H:%M:%S')} -> {t_end.strftime('%H:%M:%S')} ({dur:6.1f}s, {len(sess):3d} samples) | CPU mean={sum(cpus)/len(cpus):5.2f}%, max={max(cpus):5.2f}% | RAM mean={sum(mems)/len(mems):5.2f}MiB, max={max(mems):5.2f}MiB")
