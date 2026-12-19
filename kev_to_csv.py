#!/usr/bin/env python3
"""traceprinter 出力 -> pc_sample_agg.py 入力CSV (t_ns,core,pid,module,pc_offset)

使い方:
  traceprinter -f trace.kev > trace.txt     # SDP環境 (qnxsdp-env.sh) が必要
  ./kev_to_csv.py trace.txt > samples.csv   # 統計は stderr
  ./pc_sample_agg.py samples.csv

前提 (QNX 8.0 QEMU 実測 2026-12-19, PROFILE64-QEMU-ja.md):
- PROFILE_64 は ip/tid/pid を持つ。モジュール相対化は MAPNAME_64
  (pid/vaddr/len/name) の区間包含で引く。pc_offset = ip - モジュール基底
  (同一 pid+name の最小 vaddr) で、ELF の vaddr と一致する。
- ただし spawn 時に procnto が張る実行ファイル本体と ldqnx の MAPNAME_64 は
  実 pid ではなく別の過渡 pid で発行された (実測 +4 と +1 の両方。libc 等
  dlopen 分は実 pid)。そのため照合は優先順位付き: (1) 同一 pid
  (2) PROCCREATE_NAME の名前と basename 一致 (3) 全 pid 中で包含区間が一意、
  の順に採用し、どの段で何件当たったかを stderr に出す。(3) は、区間を
  持たない別プロセスのサンプルが偶然同じ VA に当たると誤帰属し得るので、
  件数が多い場合は procname 有効化で (2) に寄せること。
- トレース開始前から動いているプロセスの MAPNAME は発行されない
  (START 時の状態注入は PROCCREATE_NAME のみ)。そのサンプルは未照合になる。
- MUNMAP による区間失効・同一 VA 再利用は扱わない (短時間取得前提)。
"""
import argparse, csv, os, re, sys
from collections import Counter

EV_RE = re.compile(r'^t:0x([0-9a-f]+) CPU:(\d+) (\w+)\s+:(\w+)')
PROF_RE = re.compile(r'ip = (?:0x)?([0-9a-f]+), tid = 0x([0-9a-f]+), pid = 0x([0-9a-f]+)')
CPS_RE = re.compile(r'TRACE_CYCLES_PER_SEC::\s*(\d+)')

def parse(lines):
    cps = None; maps = []; profs = []; procname = {}
    cur = None
    for line in lines:
        if cps is None:
            m = CPS_RE.search(line)
            if m: cps = int(m.group(1)); continue
        m = EV_RE.match(line)
        if m:
            cur = {'t': int(m.group(1), 16), 'cpu': int(m.group(2)), 'ev': m.group(4)}
            if cur['ev'] == 'PROFILE_64':
                mm = PROF_RE.search(line)
                if mm:
                    cur.update(ip=int(mm.group(1), 16), tid=int(mm.group(2), 16),
                               pid=int(mm.group(3), 16))
                    profs.append(cur)
                cur = None
            elif cur['ev'] in ('MAPNAME_64', 'MAPNAME'):
                maps.append(cur)
            elif cur['ev'] != 'PROCCREATE_NAME':
                cur = None
            continue
        if cur is not None and ':' in line:
            k, v = line.strip().split(':', 1)
            cur[k.strip()] = v.strip()
            if cur['ev'] == 'PROCCREATE_NAME' and 'pid' in cur and 'name' in cur:
                procname[int(cur['pid'])] = cur['name']
    for mp in maps:
        mp['pid'] = int(mp['pid']); mp['vaddr'] = int(mp['vaddr'], 16)
        mp['len'] = int(mp['len'], 0)
    return cps, maps, profs, procname

def convert(cps, maps, profs, procname, pid_filter=None, full_name=False):
    # モジュール基底 = 同一 (pid, name) の最小 vaddr
    base = {}
    for mp in maps:
        k = (mp['pid'], mp['name'])
        base[k] = min(base.get(k, mp['vaddr']), mp['vaddr'])
    stats = Counter(); rows = []
    for p in profs:
        if pid_filter is not None and p['pid'] != pid_filter:
            continue
        stats['total'] += 1
        if p['ip'] == 0:
            stats['ip0'] += 1; continue
        if p['ip'] >= 0xffff800000000000:
            stats['kernel_ip'] += 1; continue
        cands = [mp for mp in maps if mp['vaddr'] <= p['ip'] < mp['vaddr'] + mp['len']]
        pick = tier = None
        for name, pred in [
            ('same_pid', lambda mp: mp['pid'] == p['pid']),
            ('name',     lambda mp: os.path.basename(mp['name']) ==
                                    os.path.basename(procname.get(p['pid'], ''))),
        ]:
            hit = [mp for mp in cands if pred(mp)]
            if hit:
                pick, tier = hit[0], name; break
        if pick is None and len(cands) == 1:
            pick, tier = cands[0], 'unique_any_pid'
        if pick is None:
            stats['unmatched' if not cands else 'ambiguous'] += 1
            continue
        stats[tier] += 1
        mod = pick['name'] if full_name else os.path.basename(pick['name'])
        t_ns = p['t'] * 10**9 // cps if cps else p['t']
        rows.append((t_ns, p['cpu'], p['pid'], mod,
                     p['ip'] - base[(pick['pid'], pick['name'])]))
    rows.sort()
    return rows, stats

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('trace_txt', help='traceprinter 出力ファイル (- で stdin)')
    ap.add_argument('--pid', type=lambda s: int(s, 0), default=None,
                    help='この pid の PROFILE のみ出力')
    ap.add_argument('--full-name', action='store_true', help='module をフルパスで出す')
    a = ap.parse_args()
    lines = sys.stdin if a.trace_txt == '-' else open(a.trace_txt, errors='ignore')
    cps, maps, profs, procname = parse(lines)
    rows, stats = convert(cps, maps, profs, procname, a.pid, a.full_name)
    w = csv.writer(sys.stdout)
    w.writerow(['t_ns', 'core', 'pid', 'module', 'pc_offset'])
    for t_ns, cpu, pid, mod, off in rows:
        w.writerow([t_ns, cpu, pid, mod, hex(off)])
    matched = sum(stats[k] for k in ('same_pid', 'name', 'unique_any_pid'))
    print(f"cycles_per_sec={cps} MAPNAME区間={len(maps)} "
          f"PROFILE対象={stats['total']} 相対化成功={matched} "
          f"({matched/stats['total']*100:.2f}%)" if stats['total'] else "PROFILE 0件",
          file=sys.stderr)
    print('内訳:', dict(stats), file=sys.stderr)

if __name__ == '__main__':
    main()
