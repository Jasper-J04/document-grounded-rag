"""Sample peak memory, CPU consumption and checkpoint progress during the study."""

import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
from time import sleep

from scripts._experiment_paths import DATA


def memory(pid):
    fields = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(("VmRSS:", "VmHWM:")):
            label, kib, _ = line.split()
            fields[label] = int(kib)
    return fields.get("VmRSS:", 0), fields.get("VmHWM:", 0)


def main(generator, embedding, web):
    cgroup = Path("/sys/fs/cgroup")
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    with (DATA / "logs" / "resources.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow([
            "utc", "cgroup_cpu_us", "cgroup_cpu_throttled_us", "cgroup_bytes", "cgroup_peak_bytes",
            "generator_rss_kib", "generator_peak_kib", "embedding_rss_kib", "embedding_peak_kib",
            "web_rss_kib", "web_peak_kib", "formal_completed", "pilot_completed", "supplement_completed",
        ])
        while True:
            cpu = dict(line.split() for line in (cgroup / "cpu.stat").read_text().splitlines())
            try:
                processes = [memory(pid) for pid in (generator, embedding, web)]
            except FileNotFoundError:
                return
            writer.writerow([
                datetime.now(timezone.utc).isoformat(timespec="seconds"), cpu["usage_usec"], cpu["throttled_usec"],
                (cgroup / "memory.current").read_text().strip(), (cgroup / "memory.peak").read_text().strip(),
                *(value for process in processes for value in process),
                *(len(list((DATA / "runs" / group / ".cases").glob("*.json")))
                  for group in ("formal", "pilot", "supplement")),
            ])
            file.flush()
            sleep(30)


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
