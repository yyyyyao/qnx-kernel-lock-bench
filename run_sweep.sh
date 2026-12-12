#!/bin/sh
# Sweep thread counts on target. Usage: ./run_sweep.sh [binary] [iters] > sweep.csv
# Environment info goes to stderr so stdout stays parseable CSV.
BIN=${1:-./klock_bench}; ITERS=${2:-20000}
echo "== $(uname -a) ==" >&2; pidin info 2>/dev/null | head -5 >&2
echo "mode,threads,iters,total,sec,us_per_op,ops_per_sec,p50_ns,p99_ns,max_ns"
for mode in 2 7 6 4 5 0 1 3; do
  for th in 1 2 4 6 8 10 12; do
    $BIN $mode $th $ITERS | tail -1
  done
done
