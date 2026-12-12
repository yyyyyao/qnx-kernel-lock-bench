#!/usr/bin/env python3
"""sweep.csv -> saturation, p99 inflation, scaling efficiency per mode.
Tolerates env-info lines before the header (older run_sweep.sh output)."""
import csv,sys,collections
lines=[l for l in open(sys.argv[1]) if l[:1].isdigit() or l.startswith("mode,")]
if not lines or not lines[0].startswith("mode,"):
    lines.insert(0,"mode,threads,iters,total,sec,us_per_op,ops_per_sec,p50_ns,p99_ns,max_ns\n")
rows=list(csv.DictReader(lines))
by=collections.defaultdict(list)
for r in rows: by[int(r["mode"])].append(r)
for mode,rs in sorted(by.items()):
    rs.sort(key=lambda r:int(r["threads"]))
    base=rs[0]; bops=float(base["ops_per_sec"]); bp99=float(base["p99_ns"])
    print(f"mode {mode}: base(1th) {bops:.0f} ops/s p99 {bp99:.0f}ns")
    for r in rs:
        th=int(r["threads"]); sat=float(r["ops_per_sec"])/bops
        infl=float(r["p99_ns"])/bp99 if bp99 else 0
        print(f"  th={th:>2} ops/s={float(r['ops_per_sec']):>10.0f} saturation={sat:.2f}x "
              f"scaling_eff={sat/th:.2f} p99_inflation={infl:.2f}x")
