# _NTO_TRACE_SYS_PROFILE_64 取得実験 (QNX 8.0 QEMU, 2026-12-19)

結論: **取れる**。ただし有効化の指定方法に癖がある。

## 仕様確認 (SDP 8.0 ヘッダ/公式ドキュメント)

- `sys/trace.h`: `_NTO_TRACE_SYSTEM` クラス = 13、`_NTO_TRACE_SYS_PROFILE` = 0x14、
  `_NTO_TRACE_SYS_PROFILE_64` = 0x14 | `_NTO_TRACE_KERCALL64`(1<<9) = 0x214。
- SAT イベント表: PROFILE_64 Fast = `ip(64), tid(32), pid(32)`、Wide も同じ。
  発生条件は「every clock tick, if statistical profiling is enabled」。
  https://www.qnx.com/developers/docs/8.0/com.qnx.doc.sat/topic/events_System_class.html

## 有効化の可否 (実測)

| 方法 | 結果 |
|---|---|
| tracelogger 通常モード (`-s 6 -F1 -F2 -F3 -F4 -F6`, Fast) | SYSTEM イベントは出るが PROFILE は 0 件 |
| `TraceEvent(_NTO_TRACE_ADDCLASS, _NTO_TRACE_SYSTEM)` (daemon モード) | PROFILE 0 件 |
| `TraceEvent(_NTO_TRACE_ADDEVENT, _NTO_TRACE_SYSTEM, _NTO_TRACE_SYS_PROFILE_64)` | **rc=-1, errno=48 (Not supported)**。SETEVENTFAST も同様 |
| `TraceEvent(_NTO_TRACE_ADDEVENT, _NTO_TRACE_SYSTEM, _NTO_TRACE_SYS_PROFILE)` | **rc=0。有効化され、発行されるイベントは PROFILE_64 形式** |

つまり「有効化マスクには 0x14 を指定し、出てくるのは 64bit 版」という形。
`_NTO_TRACE_SYS_PCTRACE` (0x1f) も ADDEVENT 可能で、コンテキストスイッチ毎に
ADDRESS イベント (addr のみ、pid/tid なし) が出ることも確認した (4秒で4106件)。

## 手順 (再現)

```sh
# ゲスト内。prof_hot = 既知ホットループ (70ms hot_a / 30ms hot_b を交互に回す)
# prof_ctl = TraceEvent でイベント有効化 → START → sleep → STOP
tracelogger -d1 -f /dev/shmem/p.kev &
sleep 1
/opt/dotbin/prof_hot 6 &
/opt/dotbin/prof_ctl 4 profile    # ADDEVENT SYSTEM/SYS_PROFILE + SETEVENTFAST + START/STOP
sleep 2; kill %1
```

prof_ctl の中身: `DELALLCLASSES` → `CLRCLASSPID/TID(SYSTEM)` →
`ADDEVENT(SYSTEM, _NTO_TRACE_SYS_PROFILE)` → `SETEVENTFAST` → `START` → sleep → `STOP`。
全呼び出し rc=0。

解析はホスト側 `traceprinter -f p.kev` (SDP 環境 `qnxsdp-env.sh` が必要)。
kev はシリアル経由 base64 で取り出した (216,890 bytes)。

## 実測値 (2 vCPU, TCG, 4.0秒)

- PROFILE_64 総数 **6,664件** (CPU0: 3,331 / CPU1: 3,333)。形式は
  `ip = 0x..., tid = 0x..., pid = 0x...` で PC/PID/TID すべて入る。
- 頻度はクロックティック毎 = **1kHz/コア** (間隔中央値 1.001ms)。
  期待 8,000件に対し 6,664件 (83%)。序盤2.7秒に両コア同時の 25〜32ms ギャップが
  約100ms間隔で入った (TCG/ホスト側の停止と推測、原因未確定)。DROPPED イベントはなし。
  ip=0 のサンプルが10件 (pid=1 等)。
- ホットループ (pid=430096) のサンプル 3,323件:
  - `hot_a+0x20` に 2,368件、`hot_b+0x18` に 951件 → 比率 **71.3% : 28.6%**
    (仕掛けは 70:30)。PC は既知ループに正しく集まる。
  - tid は全件 1。スレッドは両コアを移行していた (core0: 1,432 / core1: 1,890)。
- pid=1 (procnto) が 1,819件で、ip はカーネルアドレス (`0xffff8000...`)。
  アイドル/カーネル時間もそのまま数えられる。

## pc_sample_agg.py への接続

traceprinter 出力を CSV (`t_ns,core,pid,module,pc_offset`) に変換して投入可能。
モジュール相対化にはロードベースが必要で、今回は prof_hot の実行時アドレス
(`hot_a=0x4db4878b70`, ELF 上 `hot_a=0xb70`) からベースを逆算した。
一般のプロセスでは MAPNAME/MMAP イベントを併せて取るか、別途マップ情報が要る
(今回の取得は PROFILE のみ有効化したため未検証)。

集計結果 (prof_hot のみ 3,322件): 間隔中央値 1.00ms、秒別件数に欠測秒なし、
大きなギャップ (最大31.7ms) が検出された。100ms位相カバレッジは100%だったが、
これは TCG のティック位相がドリフトしたためとみられ、実機では固定位相になる
可能性がある (未確認)。1KiB/256B 区画では hot_a/hot_b が同一区画に入るため、
関数分離には区画より IP そのものか関数境界情報が要る。

## 限界・未確認

- QEMU TCG (2 vCPU) での確認。ティック頻度・ギャップ・位相は実機と異なる可能性がある。
- **QNX 7.1 / Safety 7.1 Orin で同じ有効化が通るかは未確認**。
  7.1 でもイベント定義自体は存在する (公式7.1イベント表) が、
  ADDEVENT 0x14 → PROFILE_64 発行の挙動は実機で要確認。
- 計測オーバーヘッド (100ms処理群への影響) は未測定。次は計測OFF→ON→OFF 比較。
- 全プロセス分のモジュール相対化 (MAPNAME 併用) は下記 2026-12-19 追記で検証済み。
  残るのは「トレース開始前から動いているプロセス」のマップ取得手段 (未解決)。

## 追記 2026-12-19: MAPNAME 併用によるモジュール相対化 (同日午後)

結論: **トレース開始後に起動したプロセスは逆算なしで相対化できる。
開始前から動いているプロセスはできない** (MAPNAME が発行されない)。

### 定数と有効化 (SDP 8.0 `sys/trace.h` + 実測)

SYSTEM クラス=13。`_NTO_TRACE_SYS_MMAP`=0x06、`MUNMAP`=0x07、
`MAPNAME`=0x08、`MAPNAME_64`=0x15、`PROFILE`=0x14。
公式イベント表: 「カーネルは MAPNAME_64 のみ発行する」。

| 有効化マスク (全て ADDEVENT rc=0, SETEVENTWIDE) | 結果 |
|---|---|
| `mapname` (0x08) 単独 + profile | MAPNAME 系 **0件** |
| `mapname64` (0x15) 単独 + profile | MAPNAME_64 **8件** (prof_hot 起動分) |
| 両方 + mmap/munmap/procname | MAPNAME_64 8件、MMAP 31件、MUNMAP 16件 |

つまり PROFILE と逆で、MAPNAME は **0x15 を指定しないと何も出ない**。
MAPNAME_64 のペイロードは `pid / vaddr / len / name` (WIDE)。
MMAP は `pid/vaddr/len/flags/prot/fd` で名前なし。相対化には MAPNAME_64 で足りる。

### 実測 (2 vCPU, TCG, prof_hot 70:30)

A. トレース開始後に prof_hot 起動 (6秒取得、prof_hot 4秒):
- MAPNAME_64 8区間 = prof_hot×2 / ldqnx-64.so.2×2 / libc.so.6×2 / libgcc_s.so.1×2。
  区間 len は ELF LOAD と一致 (0xd38 / 0x260)、第2区間 vaddr−基底 0x1da8 = ELF vaddr。
- **癖**: 実行ファイル本体と ldqnx の MAPNAME_64 は実 pid でなく別の過渡 pid で
  発行される (A: 実 667664 に対し 667668、D: 実 725011 に対し 725012。
  libc/libgcc は実 pid)。同一 pid 照合だけでは prof_hot の PROFILE 4,044件中
  14件しか当たらない。
- 照合を「同一 pid → PROCCREATE_NAME と basename 一致 → 全 pid 中で包含区間が一意」
  の順にすると **4,042/4,044件 (99.95%)** 相対化成功 (内訳: 同一pid 14 /
  名前一致 4,015 / 一意包含 13、未照合1、カーネル ip 1)。
  prof_hot モジュール内訳: `+0xb90` (hot_a+0x20) 2,804件、`+0xbc8` (hot_b+0x18)
  1,208件 = 69.9% : 30.1%。MAPNAME 基底 0x3787526000 + ELF hot_a 0xb70 =
  実行時 hot_a 0x3787526b70 と完全一致 (逆算なしで検証できた)。
- mapname64 単独 (D) でも 3,024/3,027件 (99.90%)、+0xb90:+0xbc8 = 2,088:902。

B. prof_hot 実行中にトレース開始 (4秒取得):
- MAPNAME_64 **0件**。START 時の状態注入は PROCCREATE_NAME のみ (19件、
  prof_hot 含む) で、既存マッピングは注入されない。
- prof_hot の PROFILE 3,995件中、相対化できたのは **0件**。
  既存プロセスを測る場合はマップ情報を別途取る手段が要る (未解決。
  /proc 配下や pidin 系で取れるかは未確認)。

全プロセス分 (A): PROFILE 11,990件中相対化 4,042件 (33.7%)。残りは
pid=1 カーネル ip 7,817件 + ip=0 10件 + 既存プロセス分 121件で、
既存プロセス分が上記 B の問題そのもの。

### 変換スクリプト

`kev_to_csv.py` を追加。traceprinter 出力 → `t_ns,core,pid,module,pc_offset`
CSV (pc_offset はモジュール基底相対 = ELF vaddr)。上記3段照合の内訳を
stderr に出す。A の実データで `pc_sample_agg.py --bin-size 64` まで通し確認:
総サンプル 4,042、間隔中央値 1.00ms、prof_hot +0xb80 区画 69.4% /
+0xbc0 区画 29.9%。制限: MUNMAP による区間失効・同一 VA 再利用は未処理
(短時間取得前提)、「一意包含」段は別プロセスの同 VA サンプルを誤帰属し得る。

prof_ctl.c に `mapname` / `mapname64` / `mmap` / `munmap` (SYSTEM, WIDE) と
`procname` (PROCESS クラス PROCCREATE_NAME, WIDE) を追加した。
推奨取得形: `prof_ctl <秒> profile mapname64 procname` を先に開始し、
対象プロセスをその後に起動する。

### 未確認 (更新)

- **QNX 7.1 / Safety 7.1 Orin で 0x15 有効化・過渡 pid 発行が同じかは未確認**。
- 既存プロセスのマップ取得手段 (B の解決策) は未検討・未確認。
- TCG 由来の限界は前節の通り (ティック位相・ギャップは実機と異なる可能性)。
  相対化の可否自体はアドレス対応の問題で TCG 影響を受けないとみるが、実機未確認。

## 追加ファイル

- `prof_hot.c` — 既知ホットループ (70:30)
- `prof_ctl.c` — TraceEvent 有効化制御 (`profile` / `profile64` / `pctrace` / `allsystem`
  / `mapname` / `mapname64` / `mmap` / `munmap` / `procname`)
- `kev_to_csv.py` — traceprinter 出力 → pc_sample_agg.py 入力 CSV 変換
