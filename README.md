# QNX kernel-call contention benchmark

For QNX 7.1 (Orin X 12-core) / 8.0. Measures per-API throughput scaling
and latency percentiles vs thread count, to detect kernel-lock contention.

## Build (SDP)
    source ~/qnx710/qnxsdp-env.sh   # or qnx800
    qcc -Vgcc_ntoaarch64le -O2 -o klock_bench klock_bench.c
    # x86_64: -Vgcc_ntox86_64

## Run on target
    ./run_sweep.sh ./klock_bench 20000 | tee sweep.csv
Modes: 0 ChannelCreate/Destroy, 1 mmap/munmap, 2 clock_gettime (control,
no kernel), 3 pthread_create/join, 4 MsgSendPulse, 5 MsgSend/Reply,
6 sem_post/wait, 7 mutex (control, user-space when uncontended).

## Interpretation
- Control modes 2/7 should scale ~linearly. Collapse in others =
  serialization (kernel lock on 7.1 single-lock; finer on 8.0).
- Compare total-throughput at 1/2/4/6/8/10/12 threads, and p99/max.
- Also compare 8 vs 12 cores enabled (7.1 good-scaling guide is 1-8).

## Trace capture (7.1, no direct lock-wait event)
    tracelogger -s 2 -k 256 -F5 -f /dev/shmem/orin-stall.kev
Run benchmark during capture, stop with SIGINT. Analyze SEND/REPLY/READY/
IRQ time decomposition; correlate stalls with independent kernel-call load.
Check hypervisor partition / physical core sharing first on DRIVE OS.

## Canary + health/headroom report
    qcc -Vgcc_ntoaarch64le -O2 -o canary canary.c
    ./canary 10 1000 > base.csv    # idle system
    ./canary 10 1000 > load.csv    # alongside real load
    python3 health_report.py base.csv load.csv sweep.csv
Outputs p99 inflation, rho (kernel occupancy) range + headroom %, signal
(blue/yellow/red), per-mode scaling efficiency, and a one-line explanation.
See HEALTH-ja.md / METRICS-ja.md. analyze_sweep.py reads sweep.csv
(run_sweep.sh stdout; env info goes to stderr).
