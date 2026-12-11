/* Per-tick work. Runs at real-time priority inside rtloop: no blocking calls, no allocation, no printing.
 * `tickproof gen` can replace this file with model-written code; the measurements decide whether it holds. */
#include "rt_sample.h"

#define FAULT_MILLI_C 21450

static int32_t filtered;

int rt_work(const struct rt_sample *s) {
    filtered = filtered ? filtered + (s->milli_c - filtered) / 8 : s->milli_c; /* 1/8 IIR low-pass */
    return s->milli_c >= FAULT_MILLI_C; /* over-temperature: the loop must react within the deadline */
}
