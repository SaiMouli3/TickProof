/* rtloop: a periodic real-time loop on QNX 8.0 that measures its own timing and prints the evidence as JSON.
 *
 * A timer delivers a pulse to a private channel every period (QNX message passing, absolute CLOCK_MONOTONIC
 * releases). A SCHED_FIFO thread wakes on each pulse, reads /dev/rtsensor (the rtsensor resource manager), runs
 * rt_work() and records, per tick:
 *   latency     release -> thread awake
 *   completion  release -> work done (the deadline metric)
 *   interval    wake -> previous wake, for jitter
 *   fault       sample taken -> reaction, on ticks where rt_work() reports a fault
 * A tick whose completion reaches the period is missed. Optional -L N starts N busy threads at normal priority
 * to show the real-time thread holds under load.
 *
 * usage: rtloop [-p period_us] [-n samples] [-P priority] [-L load_threads]
 */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/utsname.h>
#include "rt_sample.h"

#define PULSE_TICK _PULSE_CODE_MINAVAIL

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

/* sorts v; prints "name":{"max":..,"p99":..,"mean":..} in microseconds */
static void print_stat(const char *name, uint64_t *v, long n, int last) {
    if (n == 0) { printf("  \"%s\": null%s\n", name, last ? "" : ","); return; }
    double sum = 0;
    for (long i = 0; i < n; i++) sum += (double)v[i];
    qsort(v, (size_t)n, sizeof *v, cmp_u64);
    printf("  \"%s\": {\"max\": %.1f, \"p99\": %.1f, \"mean\": %.1f, \"count\": %ld}%s\n", name, v[n - 1] / 1e3,
           v[(n * 99) / 100 < n ? (n * 99) / 100 : n - 1] / 1e3, sum / n / 1e3, n, last ? "" : ",");
}

static void *burn(void *arg) {
    (void)arg;
    for (volatile unsigned long x = 0;; x++) {}
    return NULL;
}

int main(int argc, char **argv) {
    long period_us = 1000, n = 10000, load = 0;
    int prio = 50, opt;
    while ((opt = getopt(argc, argv, "p:n:P:L:")) != -1) {
        switch (opt) {
        case 'p': period_us = atol(optarg); break;
        case 'n': n = atol(optarg); break;
        case 'P': prio = atoi(optarg); break;
        case 'L': load = atol(optarg); break;
        default:
            fprintf(stderr, "usage: rtloop [-p period_us] [-n samples] [-P priority] [-L load_threads]\n");
            return 2;
        }
    }
    if (period_us <= 0 || n <= 0) { fprintf(stderr, "period and samples must be positive\n"); return 2; }

    for (long i = 0; i < load; i++) {
        pthread_t t;
        pthread_create(&t, NULL, burn, NULL); /* default SCHED_OTHER priority, below the loop */
    }

    struct sched_param sp = {.sched_priority = prio};
    int err = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    if (err) { fprintf(stderr, "SCHED_FIFO priority %d: %s\n", prio, strerror(err)); return 1; }

    int fd = open(RT_SENSOR_PATH, O_RDONLY);
    if (fd < 0) { perror("open " RT_SENSOR_PATH " (is rtsensor running?)"); return 1; }

    int chid = ChannelCreate(0);
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (chid == -1 || coid == -1) { perror("channel"); return 1; }
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, coid, prio, PULSE_TICK, 0);
    timer_t timer;
    if (timer_create(CLOCK_MONOTONIC, &ev, &timer) == -1) { perror("timer_create"); return 1; }

    uint64_t *lat = malloc(n * sizeof *lat), *done = malloc(n * sizeof *done), *jit = malloc(n * sizeof *jit),
             *fault = malloc(n * sizeof *fault);
    if (!lat || !done || !jit || !fault) { perror("malloc"); return 1; }
    uint64_t period_ns = (uint64_t)period_us * 1000u, cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    long nfault = 0, njit = 0, missed = 0, run = 0, max_run = 0;

    /* First release, absolute, on a clock tick: QNX timers expire on ticks, so an unaligned release would show
     * up as constant extra latency. ponytail: assumes ticks fall on multiples of the resolution; check clock_res_ns. */
    struct timespec res;
    clock_getres(CLOCK_MONOTONIC, &res);
    uint64_t res_ns = res.tv_nsec ? (uint64_t)res.tv_nsec : 1;
    uint64_t t0 = (now_ns() + 10 * period_ns + res_ns - 1) / res_ns * res_ns;
    struct itimerspec its = {
        .it_value = {(time_t)(t0 / 1000000000u), (long)(t0 % 1000000000u)},
        .it_interval = {(time_t)(period_ns / 1000000000u), (long)(period_ns % 1000000000u)},
    };
    if (timer_settime(timer, TIMER_ABSTIME, &its, NULL) == -1) { perror("timer_settime"); return 1; }

    uint64_t prev_wake = 0;
    for (long k = 0; k < n; k++) {
        struct _pulse pulse;
        if (MsgReceivePulse(chid, &pulse, sizeof pulse, NULL) == -1) { perror("MsgReceivePulse"); return 1; }
        uint64_t release = t0 + (uint64_t)k * period_ns, wake = now_ns();

        struct rt_sample s;
        if (read(fd, &s, sizeof s) != (ssize_t)sizeof s) { perror("read " RT_SENSOR_PATH); return 1; }
        if (rt_work(&s)) fault[nfault++] = (ClockCycles() - s.cycles) * 1000000000u / cps;
        uint64_t end = now_ns();

        lat[k] = wake > release ? wake - release : 0;
        done[k] = end > release ? end - release : 0;
        if (prev_wake) {
            uint64_t iv = wake - prev_wake;
            jit[njit++] = iv > period_ns ? iv - period_ns : period_ns - iv;
        }
        prev_wake = wake;
        if (done[k] >= period_ns) {
            missed++;
            if (++run > max_run) max_run = run;
        } else {
            run = 0;
        }
    }
    timer_delete(timer);

    struct utsname u;
    uname(&u);
    printf("{\n  \"os\": \"%s\", \"release\": \"%s\", \"machine\": \"%s\", \"cpus\": %d,\n", u.sysname, u.release,
           u.machine, _syspage_ptr->num_cpu);
    printf("  \"clock_res_ns\": %ld, \"period_us\": %ld, \"samples\": %ld, \"priority\": %d, \"load_threads\": %ld,\n",
           (long)res.tv_nsec, period_us, n, prio, load);
    printf("  \"missed\": %ld, \"max_consecutive_missed\": %ld,\n", missed, max_run);
    print_stat("latency_us", lat, n, 0);
    print_stat("completion_us", done, n, 0);
    print_stat("jitter_us", jit, njit, 0);
    print_stat("fault_response_us", fault, nfault, 1);
    printf("}\n");
    return 0;
}
