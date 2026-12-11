#ifndef RT_SAMPLE_H
#define RT_SAMPLE_H
#include <stdint.h>

#define RT_SENSOR_PATH "/dev/rtsensor"

struct rt_sample {
    uint64_t cycles;  /* ClockCycles() when the sample was taken */
    int32_t milli_c;  /* reading, milli-degrees C */
};

/* The per-tick work, in work.c. `tickproof gen` lets a model rewrite it; the loop measures whatever it does.
 * Returns nonzero when it detects a fault (the loop records the fault-to-response time). */
int rt_work(const struct rt_sample *s);

#endif
