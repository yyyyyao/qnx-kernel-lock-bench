/* Kernel congestion canary for QNX 7.1/8.0.
 * Periodically issues a light kernel call (MsgSendPulse to self channel)
 * and a control (clock_gettime). Latency inflation vs baseline = congestion.
 * Usage: canary [period_ms] [samples]   baseline: run on idle system first,
 * record p50, then compare under load. Output CSV per sample.
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/neutrino.h>
#include <unistd.h>
static long long ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (long long)t.tv_sec*1000000000LL+t.tv_nsec;}
int main(int argc,char**argv){
  int period_ms=argc>1?atoi(argv[1]):10;
  int samples=argc>2?atoi(argv[2]):1000;
  int chid=ChannelCreate(0);
  int coid=ConnectAttach(0,0,chid,_NTO_SIDE_CHANNEL,0);
  printf("t_ns,pulse_ns,clock_ns\n");
  for(int i=0;i<samples;i++){
    long long s=ns(); MsgSendPulse(coid,-1,1,0); long long p=ns()-s;
    s=ns(); struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); long long c=ns()-s;
    printf("%lld,%lld,%lld\n",ns(),p,c); fflush(stdout);
    struct timespec sl={period_ms/1000,(period_ms%1000)*1000000L};
    nanosleep(&sl,NULL);
  }
  return 0;
}
