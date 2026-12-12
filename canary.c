/* Kernel congestion canary for QNX 7.1/8.0.
 * Periodically issues a light kernel call (MsgSendPulse to own channel,
 * drained by a receiver thread so the pulse queue never fills) and a
 * control (clock_gettime, no kernel entry). Latency inflation vs an
 * idle baseline = kernel-lock congestion proxy.
 * Usage: canary [period_ms] [samples]
 *   baseline: run on idle system first  -> canary 10 1000 > base.csv
 *   loaded:   run alongside real load   -> canary 10 1000 > load.csv
 *   report:   python3 health_report.py base.csv load.csv
 * CSV (t_ns,pulse_ns,clock_ns) to stdout; p50/p99/max summary to stderr.
 * Build: qcc -Vgcc_ntoaarch64le -O2 -o canary canary.c
 */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/neutrino.h>
#include <unistd.h>
static int chid;
static long long ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
  return (long long)t.tv_sec*1000000000LL+t.tv_nsec;}
static void *drain(void *a){(void)a;struct _pulse p;
  for(;;)MsgReceivePulse(chid,&p,sizeof p,NULL);
  return NULL;}
static int cmp(const void *a,const void *b){
  long long x=*(const long long*)a,y=*(const long long*)b;return (x>y)-(x<y);}
static void summary(const char *name,long long *v,int n){
  qsort(v,n,sizeof(long long),cmp);
  fprintf(stderr,"%s ns: p50=%lld p99=%lld max=%lld\n",name,
          v[n/2],v[(int)(n*0.99)<n?(int)(n*0.99):n-1],v[n-1]);}
int main(int argc,char**argv){
  int period_ms=argc>1?atoi(argv[1]):10;
  int samples=argc>2?atoi(argv[2]):1000;
  if(period_ms<0||samples<1){fprintf(stderr,"bad args\n");return 1;}
  chid=ChannelCreate(0);
  if(chid<0){perror("ChannelCreate");return 1;}
  pthread_t th; pthread_create(&th,NULL,drain,NULL);
  int coid=ConnectAttach(0,0,chid,_NTO_SIDE_CHANNEL,0);
  if(coid<0){perror("ConnectAttach");return 1;}
  long long *pulse=malloc(sizeof(long long)*samples);
  long long *clockv=malloc(sizeof(long long)*samples);
  if(!pulse||!clockv){fprintf(stderr,"oom\n");return 1;}
  int errors=0;
  printf("t_ns,pulse_ns,clock_ns\n");
  for(int i=0;i<samples;i++){
    long long s=ns();
    if(MsgSendPulse(coid,-1,1,0)<0)errors++;
    pulse[i]=ns()-s;
    s=ns(); struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    clockv[i]=ns()-s;
    printf("%lld,%lld,%lld\n",ns(),pulse[i],clockv[i]); fflush(stdout);
    struct timespec sl={period_ms/1000,(period_ms%1000)*1000000L};
    nanosleep(&sl,NULL);
  }
  summary("pulse",pulse,samples);
  summary("clock(control)",clockv,samples);
  if(errors)fprintf(stderr,"MsgSendPulse errors: %d/%d\n",errors,samples);
  return errors?2:0;
}
