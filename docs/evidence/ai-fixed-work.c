/* Changed: replaced the 600x full-window rescan with an O(1) running sum (same 4000-sample average and fault test), so each tick is far inside the 500 us budget. */
#include "rt_sample.h"

#define WINDOW 4000
#define FAULT_MILLI_C 21450

static int32_t history[WINDOW];
static int next;
static int64_t sum;   /* sum of all WINDOW slots; unfilled slots count as 0, as before */

int rt_work(const struct rt_sample *s) {
    sum += (int64_t)s->milli_c - (int64_t)history[next];
    history[next] = s->milli_c;
    if (++next >= WINDOW)
        next = 0;

    /* avg = sum / WINDOW >= FAULT  <=>  sum >= FAULT * WINDOW (FAULT > 0), no division needed */
    return (sum >= (int64_t)FAULT_MILLI_C * WINDOW) || (s->milli_c >= FAULT_MILLI_C);
}
