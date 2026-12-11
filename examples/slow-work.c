/* Demo: a work function that is correct but too slow. It recomputes a 4,000-sample average from scratch 600 times on every
 * tick, so each 1 ms cycle overruns its deadline. `tickproof gen` gets QNX's measurements and has to fix it. */
#include "rt_sample.h"

#define WINDOW 4000
#define FAULT_MILLI_C 21450

static int32_t history[WINDOW];
static int next;

int rt_work(const struct rt_sample *s) {
    history[next] = s->milli_c;
    next = (next + 1) % WINDOW;
    volatile int64_t sum = 0;           /* volatile: the compiler may not skip the work */
    for (int k = 0; k < 600; k++)         /* pointless repetition: the bug */
        for (int i = 0; i < WINDOW; i++)
            sum += history[i];
    int32_t avg = (int32_t)(sum / (600 * WINDOW));
    return avg >= FAULT_MILLI_C || s->milli_c >= FAULT_MILLI_C;
}
