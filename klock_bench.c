/* QNX kernel-call contention benchmark (7.1 / 8.0, aarch64 / x86_64)
 * Modes: 0 ChannelCreate/Destroy, 1 mmap/munmap 64KiB, 2 clock_gettime,
 *        3 pthread_create/join, 4 MsgSendPulse, 5 MsgSend/Reply pingpong,
 *        6 sem_post/wait pair, 7 mutex lock/unlock (uncontended per-thread)
 * Usage: klock_bench <mode> <threads> <iters> [csv]
 * Per-thread latency samples (every op, ns) -> p50/p99/max in output.
 */
#include <pthread.h>
#include <semaphore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
#include <sys/neutrino.h>
#include <unistd.h>
static int mode; static long iters; static int chid;
static long long *samples; /* threads*iters, may be large; cap iters */
static double now_s(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;}
static long long now_ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (long long)t.tv_sec*1000000000LL+t.tv_nsec;}
static void *trivial(void *a){(void)a;return NULL;}
static void *receiver(void *a){(void)a;char buf[64];while(1){int rcvid=MsgReceive(chid,buf,sizeof buf,NULL);if(rcvid>0)MsgReply(rcvid,0,buf,1);}return NULL;}
static void *pulse_receiver(void *a){(void)a;struct _pulse p;while(1)MsgReceivePulse(chid,&p,sizeof p,NULL);return NULL;}
typedef struct{int idx;} arg_t;
static void *worker(void *a){
  int idx=((arg_t*)a)->idx;
  int coid=-1; sem_t sem; pthread_mutex_t mtx=PTHREAD_MUTEX_INITIALIZER;
  if(mode==4||mode==5)coid=ConnectAttach(0,0,chid,_NTO_SIDE_CHANNEL,0);
  if(mode==6)sem_init(&sem,0,0);
  for(long i=0;i<iters;i++){
    long long s=now_ns();
    switch(mode){
      case 0:{int c=ChannelCreate(0);if(c>=0)ChannelDestroy(c);break;}
      case 1:{void*p=mmap(NULL,65536,PROT_READ|PROT_WRITE,MAP_ANON|MAP_PRIVATE,-1,0);if(p!=MAP_FAILED){((char*)p)[0]=1;munmap(p,65536);}break;}
      case 2:{struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);break;}
      case 3:{pthread_t th;pthread_create(&th,NULL,trivial,NULL);pthread_join(th,NULL);break;}
      case 4:MsgSendPulse(coid,-1,1,0);break;
      case 5:{char b[8]={0},r[8];MsgSend(coid,b,1,r,1);break;}
      case 6:sem_post(&sem);sem_wait(&sem);break;
      case 7:pthread_mutex_lock(&mtx);pthread_mutex_unlock(&mtx);break;
    }
    samples[(long)idx*iters+i]=now_ns()-s;
  }
  return NULL;
}
static int cmp(const void *a,const void *b){long long x=*(long long*)a,y=*(long long*)b;return (x>y)-(x<y);}
int main(int argc,char **argv){
  if(argc<4){fprintf(stderr,"usage: %s mode threads iters\n",argv[0]);return 1;}
  mode=atoi(argv[1]);int nth=atoi(argv[2]);iters=atol(argv[3]);
  if(nth<1||nth>64||iters<1){fprintf(stderr,"bad args\n");return 1;}
  samples=malloc(sizeof(long long)*nth*iters);
  chid=ChannelCreate(0);
  pthread_t rec; int has_rec=(mode==4||mode==5);
  if(has_rec)pthread_create(&rec,NULL,mode==4?pulse_receiver:receiver,NULL);
  pthread_t th[64];arg_t args[64];
  double s=now_s();
  for(int i=0;i<nth;i++){args[i].idx=i;pthread_create(&th[i],NULL,worker,&args[i]);}
  for(int i=0;i<nth;i++)pthread_join(th[i],NULL);
  double e=now_s()-s; long total=(long)nth*iters;
  qsort(samples,total,sizeof(long long),cmp);
  printf("mode,threads,iters,total,sec,us_per_op,ops_per_sec,p50_ns,p99_ns,max_ns\n");
  printf("%d,%d,%ld,%ld,%.3f,%.2f,%.0f,%lld,%lld,%lld\n",mode,nth,iters,total,e,e/total*1e6,total/e,
    samples[total/2],samples[(long)(total*0.99)],samples[total-1]);
  return 0;
}
