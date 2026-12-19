#!/usr/bin/env python3
"""PCサンプリング集計 (Dot提案 2026-12-18 のオフライン側プロトタイプ)

入力CSV: t_ns,core,pid,module,pc_offset  (pc_offsetはモジュール相対, 16進可)
- モジュール相対PCを bin_size (既定1KiB) 区画でコア別に集計
- 1秒ごとの取得総数を出し、サンプルが途切れた秒は 0% でなく「観測できず」
- 100ms周期に対する位相カバレッジ (1ms刻み100バケット) で固定刻みの穴を検出
注意: 数えるのは「その場所でCPUを使っていた割合」。待ちで寝ている時間は出ない。
"""
import argparse, csv, sys
from collections import Counter, defaultdict

def parse_int(s):
    return int(s, 0)

def load(path):
    rows=[]
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            rows.append((parse_int(r['t_ns']), int(r['core']), int(r['pid']),
                         r['module'], parse_int(r['pc_offset'])))
    rows.sort()
    return rows

def analyze(rows, bin_size=1024, period_ms=100.0, gap_factor=5.0):
    if not rows: return {'error':'no samples'}
    bins=Counter(); core_tot=Counter(); mod_tot=Counter()
    for t,core,pid,mod,off in rows:
        bins[(mod, off//bin_size, core)]+=1
        core_tot[core]+=1; mod_tot[mod]+=1
    # 1秒ごとの総数と欠測秒
    t0=rows[0][0]//10**9; t1=rows[-1][0]//10**9
    per_sec=Counter(t//10**9 for t,*_ in rows)
    missing=[s-t0 for s in range(t0,t1+1) if per_sec.get(s,0)==0]
    # サンプル間隔の中央値から期待間隔を推定し、大きなギャップを列挙
    gaps=sorted(b[0]-a[0] for a,b in zip(rows,rows[1:]))
    med=gaps[len(gaps)//2] if gaps else 0
    big_gaps=[(a[0],(b[0]-a[0])/1e6) for a,b in zip(rows,rows[1:])
              if med and b[0]-a[0] > gap_factor*med]
    # 位相カバレッジ: period_ms 周期を1msバケットに
    nb=int(period_ms)
    phase=Counter(int((t/1e6)%period_ms) for t,*_ in rows)
    holes=[i for i in range(nb) if phase.get(i,0)==0]
    total=len(rows)
    top=sorted(((mod,b*bin_size,core,c,c/total*100) for (mod,b,core),c in bins.items()),
               key=lambda x:-x[3])[:20]
    return dict(total=total, span_s=(rows[-1][0]-rows[0][0])/1e9,
                core_tot=dict(sorted(core_tot.items())),
                mod_tot=dict(mod_tot.most_common()),
                per_sec={s-t0:per_sec.get(s,0) for s in range(t0,t1+1)},
                missing_sec=missing, median_interval_ms=med/1e6,
                big_gaps_ms=[round(g,2) for _,g in big_gaps],
                phase_holes_ms=holes, phase_coverage_pct=(nb-len(holes))/nb*100,
                top_bins=top)

def report(r):
    if 'error' in r: return r['error']
    L=[f"総サンプル {r['total']} / 区間 {r['span_s']:.1f}s / 間隔中央値 {r['median_interval_ms']:.2f}ms",
       f"コア別 {r['core_tot']}  モジュール別 {r['mod_tot']}",
       f"秒別件数 {r['per_sec']}"]
    if r['missing_sec']: L.append(f"観測できず(欠測秒, 0%ではない): {r['missing_sec']}")
    if r['big_gaps_ms']: L.append(f"大きなギャップ ms: {r['big_gaps_ms'][:10]}")
    L.append(f"100ms位相カバレッジ {r['phase_coverage_pct']:.0f}%  穴(ms): {r['phase_holes_ms'][:30]}"
             + (" ←固定刻みで同じ位相しか見ていない疑い" if r['phase_coverage_pct']<50 else ""))
    L.append("上位区画 (module, offset, core, 件数, %):")
    L += [f"  {m} +0x{o:x} core{c} {n} ({p:.1f}%)" for m,o,c,n,p in r['top_bins']]
    return "\n".join(L)

def selftest():
    import random
    random.seed(1)
    # 固定10ms刻み: 100ms周期の同じ10位相しか見えないはず
    fixed=[(i*10_000_000,0,100,'app',0x1200) for i in range(600)]
    r=analyze(fixed); assert r['phase_coverage_pct']==10.0, r
    # 5-10msジッタ: 位相がほぼ埋まるはず
    t=0; jit=[]
    for i in range(8000):
        t+=int(random.uniform(5,10)*1e6); jit.append((t,1,100,'app',0x3400))
    r2=analyze(jit); assert r2['phase_coverage_pct']>90, r2['phase_coverage_pct']
    # 欠測秒: 2秒目を丸ごと抜く
    rows=[(i*10_000_000,0,1,'m',0) for i in range(100)]+[(3_000_000_000+i*10_000_000,0,1,'m',0) for i in range(100)]
    r3=analyze(rows); assert 1 in r3['missing_sec'] and 2 in r3['missing_sec'], r3['missing_sec']
    print("selftest OK: fixed10ms coverage=10%%, jittered=%.0f%%, missing-sec flagged" % r2['phase_coverage_pct'])

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('csv',nargs='?')
    ap.add_argument('--bin-size',type=int,default=1024)
    ap.add_argument('--period-ms',type=float,default=100.0)
    ap.add_argument('--selftest',action='store_true')
    a=ap.parse_args()
    if a.selftest: selftest(); sys.exit(0)
    if not a.csv: ap.error('csv or --selftest required')
    print(report(analyze(load(a.csv),a.bin_size,a.period_ms)))
