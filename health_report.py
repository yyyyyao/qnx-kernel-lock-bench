#!/usr/bin/env python3
"""Canary baseline vs loaded CSV -> kernel-lock health/headroom report.

Usage: python3 health_report.py base.csv load.csv [sweep.csv]

Estimates (indirect by necessity: QNX 7.1 exposes no lock-wait event):
- p50/p99 latency inflation of the canary kernel call vs idle baseline.
- Kernel occupancy rho via M/G/1 inversion on mean latency:
    W/S = 1 + rho/(1-rho) * (1+CV^2)/2
  CV (service-time variation) is unknown, so rho is reported as a range
  for CV=0..1. Headroom = 1-rho. Treat as an order-of-magnitude gauge,
  corroborate with .kev READY ratio and core-count scaling.
- Control (clock_gettime) inflation: if this also inflates, suspect CPU
  sharing/frequency/thermal before blaming the kernel lock.
Signal thresholds per HEALTH-ja.md: red rho>0.8 or p99 inflation >5x.
"""
import csv, statistics, sys

def load(path):
    pulse, clock = [], []
    for r in csv.DictReader(open(path)):
        try:
            pulse.append(float(r["pulse_ns"])); clock.append(float(r["clock_ns"]))
        except (KeyError, TypeError, ValueError):
            continue
    if not pulse:
        sys.exit(f"no samples in {path}")
    return pulse, clock

def pct(v, q):
    s = sorted(v); return s[min(len(s) - 1, int(len(s) * q))]

def rho_range(ratio):
    # ratio = W/S >= 1; solve rho for CV=1 (k=1) and CV=0 (k=0.5)
    if ratio <= 1:
        return 0.0, 0.0
    out = []
    for k in (1.0, 0.5):
        x = (ratio - 1) / k          # = rho/(1-rho)
        out.append(x / (1 + x))
    return out[0], out[1]            # low (CV=1), high (CV=0)

def main():
    base_p, base_c = load(sys.argv[1])
    load_p, load_c = load(sys.argv[2])
    bp50, bp99, bmean = pct(base_p, .5), pct(base_p, .99), statistics.mean(base_p)
    lp50, lp99, lmean = pct(load_p, .5), pct(load_p, .99), statistics.mean(load_p)
    infl99 = lp99 / bp99 if bp99 else float("inf")
    ctrl99 = pct(load_c, .99) / pct(base_c, .99) if pct(base_c, .99) else float("inf")
    rho_lo, rho_hi = rho_range(lmean / bmean if bmean else 1)
    print(f"canary pulse ns   baseline p50={bp50:.0f} p99={bp99:.0f} mean={bmean:.0f}")
    print(f"                  loaded   p50={lp50:.0f} p99={lp99:.0f} mean={lmean:.0f}")
    print(f"p99 inflation     {infl99:.2f}x   (control clock p99 inflation {ctrl99:.2f}x)")
    print(f"rho estimate      {rho_lo:.2f}-{rho_hi:.2f}  -> headroom {1-rho_hi:.0%}-{1-rho_lo:.0%}")
    if ctrl99 > 2:
        print("signal            ? control also inflated: check CPU sharing/freq/thermal first")
    elif rho_lo > 0.8 or infl99 > 5:
        print("signal            RED: saturated; adding cores likely counterproductive")
    elif rho_hi > 0.5 or infl99 > 2:
        print("signal            YELLOW: congestion visible, headroom shrinking")
    else:
        print("signal            BLUE: comfortable headroom")
    print(f"\n説明文: カーネル占有率rho≈{rho_lo:.2f}-{rho_hi:.2f}で余剰は約{1-rho_hi:.0%}-{1-rho_lo:.0%}、"
          f"カナリアp99は無負荷比{infl99:.1f}倍。性能上限はCPU量でなく単一ロックの直列処理で決まっている。")
    if len(sys.argv) > 3:  # optional sweep.csv: worst kernel-mode scaling efficiency
        rows = [l for l in open(sys.argv[3]) if l[:1].isdigit() or l.startswith("mode,")]
        if rows and not rows[0].startswith("mode,"):
            rows.insert(0, "mode,threads,iters,total,sec,us_per_op,ops_per_sec,p50_ns,p99_ns,max_ns\n")
        by = {}
        for r in csv.DictReader(rows):
            by.setdefault(int(r["mode"]), []).append(r)
        for mode, rs in sorted(by.items()):
            if mode in (2, 7):
                continue  # controls
            rs.sort(key=lambda r: int(r["threads"]))
            top = rs[-1]
            eff = float(top["ops_per_sec"]) / float(rs[0]["ops_per_sec"]) / int(top["threads"])
            print(f"mode {mode}: scaling efficiency at {top['threads']}th = {eff:.2f}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main()
