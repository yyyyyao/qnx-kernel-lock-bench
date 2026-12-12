#!/usr/bin/env python3
"""sweep.csv -> saturation & latency inflation per mode.
Input rows: mode,threads,iters,total,sec,us_per_op,ops_per_sec,p50,p99,max"""
import csv,sys,collections
rows=list(csv.DictReader(open(sys.argv[1])))
by=collections.defaultdict(list)
for r in rows: by[int(r['mode'])].append(r)
for mode,rs in sorted(by.items()):
    rs.sort(key=lambda r:int(r['threads']))
    base=rs[0]; bops=float(base['ops_per_sec']); bp99=float(base['p99_ns'])
    print(f"mode {mode}: base {bops:.0f} ops/s p99 {bp99:.0f}ns")
    for r in rs:
        sat=float(r['ops_per_sec'])/bops
        infl=float(r['p99_ns'])/bp99 if bp99 else 0
        print(f"  th={r['threads']:>2} ops/s={float(r['ops_per_sec']):>10.0f} saturation={sat:.2f}x p99_inflation={infl:.2f}x")
