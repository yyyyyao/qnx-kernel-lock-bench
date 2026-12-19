/* prof_hot: known hot loops for _NTO_TRACE_SYS_PROFILE_64 check.
 * Usage: prof_hot [seconds]
 * Prints pid and function addresses, then spins: ~70% hot_a, ~30% hot_b
 * (time-sliced in 100ms periods: 70ms in hot_a, 30ms in hot_b). */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

static volatile uint64_t sink;

__attribute__((noinline)) static void hot_a(uint64_t n) {
    uint64_t x = sink;
    for (uint64_t i = 0; i < n; i++) x += i * 2654435761u;
    sink = x;
}
__attribute__((noinline)) static void hot_b(uint64_t n) {
    uint64_t x = sink;
    for (uint64_t i = 0; i < n; i++) x ^= i * 40503u + (x >> 3);
    sink = x;
}

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

int main(int argc, char **argv) {
    double secs = argc > 1 ? atof(argv[1]) : 8.0;
    printf("pid=%d hot_a=%p hot_b=%p main=%p\n",
           (int)getpid(), (void *)hot_a, (void *)hot_b, (void *)main);
    fflush(stdout);
    double end = now_s() + secs;
    while (now_s() < end) {
        double t0 = now_s();
        while (now_s() - t0 < 0.070) hot_a(200000);
        t0 = now_s();
        while (now_s() - t0 < 0.030) hot_b(200000);
    }
    printf("done sink=%llu\n", (unsigned long long)sink);
    return 0;
}
