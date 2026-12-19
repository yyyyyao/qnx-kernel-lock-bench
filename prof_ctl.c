/* prof_ctl: enable specific SYSTEM trace events via TraceEvent, start,
 * sleep, stop. For use with: tracelogger -d1 -f file.kev &
 * Usage: prof_ctl <seconds> <event> [event...]
 *   event: profile64 | profile | pctrace | allsystem | address64
 *        | mapname | mapname64 | mmap | munmap   (SYSTEM, WIDE)
 *        | procname   (PROCESS class PROCCREATE_NAME, WIDE)
 * Prints rc/errno of each TraceEvent call. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/trace.h>

static void call(const char *name, int rc) {
    printf("%s rc=%d errno=%d %s\n", name, rc, rc == -1 ? errno : 0,
           rc == -1 ? strerror(errno) : "");
    fflush(stdout);
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: prof_ctl secs event...\n"); return 2; }
    double secs = atof(argv[1]);
    printf("SYSTEM class=%d PROFILE=0x%x PROFILE_64=0x%x PCTRACE=0x%x\n",
           _NTO_TRACE_SYSTEM, _NTO_TRACE_SYS_PROFILE,
           _NTO_TRACE_SYS_PROFILE_64, _NTO_TRACE_SYS_PCTRACE);
    call("DELALLCLASSES", TraceEvent(_NTO_TRACE_DELALLCLASSES));
    call("CLRCLASSPID", TraceEvent(_NTO_TRACE_CLRCLASSPID, _NTO_TRACE_SYSTEM));
    call("CLRCLASSTID", TraceEvent(_NTO_TRACE_CLRCLASSTID, _NTO_TRACE_SYSTEM));
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "allsystem")) {
            call("ADDCLASS SYSTEM", TraceEvent(_NTO_TRACE_ADDCLASS, _NTO_TRACE_SYSTEM));
            call("SETCLASSFAST", TraceEvent(_NTO_TRACE_SETCLASSFAST, _NTO_TRACE_SYSTEM));
            continue;
        }
        int cls = _NTO_TRACE_SYSTEM, wide = 0;
        int ev = !strcmp(argv[i], "profile64") ? (int)_NTO_TRACE_SYS_PROFILE_64
               : !strcmp(argv[i], "profile")   ? (int)_NTO_TRACE_SYS_PROFILE
               : !strcmp(argv[i], "pctrace")   ? (int)_NTO_TRACE_SYS_PCTRACE
               : !strcmp(argv[i], "address64") ? (int)_NTO_TRACE_SYS_ADDRESS_64
               : !strcmp(argv[i], "mapname")   ? (int)_NTO_TRACE_SYS_MAPNAME
               : !strcmp(argv[i], "mapname64") ? (int)_NTO_TRACE_SYS_MAPNAME_64
               : !strcmp(argv[i], "mmap")      ? (int)_NTO_TRACE_SYS_MMAP
               : !strcmp(argv[i], "munmap")    ? (int)_NTO_TRACE_SYS_MUNMAP
               : -1;
        if (!strcmp(argv[i], "procname")) {
            cls = _NTO_TRACE_PROCESS; ev = (int)_NTO_TRACE_PROCCREATE_NAME;
        }
        if (!strcmp(argv[i], "mapname") || !strcmp(argv[i], "mapname64") ||
            !strcmp(argv[i], "mmap") || !strcmp(argv[i], "munmap") ||
            !strcmp(argv[i], "procname"))
            wide = 1;   /* name/address payloads need WIDE, not FAST */
        if (ev < 0) { fprintf(stderr, "unknown event %s\n", argv[i]); return 2; }
        char buf[64];
        snprintf(buf, sizeof buf, "ADDEVENT %s(cls=%d,0x%x)", argv[i], cls, ev);
        call(buf, TraceEvent(_NTO_TRACE_ADDEVENT, cls, ev));
        snprintf(buf, sizeof buf, "SETEVENT%s %s", wide ? "WIDE" : "FAST", argv[i]);
        call(buf, TraceEvent(wide ? _NTO_TRACE_SETEVENTWIDE
                                  : _NTO_TRACE_SETEVENTFAST, cls, ev));
    }
    call("START", TraceEvent(_NTO_TRACE_START));
    usleep((useconds_t)(secs * 1e6));
    call("STOP", TraceEvent(_NTO_TRACE_STOP));
    return 0;
}
