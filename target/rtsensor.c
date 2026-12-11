/* rtsensor: a QNX resource manager that serves a sensor at /dev/rtsensor.
 *
 * Each read() returns one struct rt_sample: the ClockCycles() timestamp it was taken at and a reading in
 * milli-degrees C. The reading is simulated so the project runs on QEMU and a bare Raspberry Pi 5; replace
 * sample_read() with an I2C/SPI read for a real part. Must run as root (it attaches to the path space).
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include "rt_sample.h"

static resmgr_connect_funcs_t connect_funcs;
static resmgr_io_funcs_t io_funcs;
static iofunc_attr_t attr;
static struct rt_sample sample; /* the reply is sent after io_read returns, so it can't live on the stack */

static void sample_read(struct rt_sample *s) {
    s->cycles = ClockCycles();
    s->milli_c = 21000 + (int32_t)(s->cycles % 500); /* simulated 21.0-21.5 C */
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb) {
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK) return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    sample_read(&sample);
    size_t n = msg->i.nbytes < sizeof sample ? msg->i.nbytes : sizeof sample;
    _IO_SET_READ_NBYTES(ctp, n);
    SETIOV(ctp->iov, &sample, n);
    return _RESMGR_NPARTS(1);
}

int main(void) {
    dispatch_t *dpp = dispatch_create();
    if (dpp == NULL) { perror("dispatch_create"); return 1; }

    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof rattr);
    rattr.nparts_max = 1;
    rattr.msg_max_size = 2048;

    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = io_read;
    iofunc_attr_init(&attr, S_IFCHR | 0444, NULL, NULL);

    if (resmgr_attach(dpp, &rattr, RT_SENSOR_PATH, _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attr) == -1) {
        perror("resmgr_attach " RT_SENSOR_PATH);
        return 1;
    }
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    for (;;) {
        if ((ctp = dispatch_block(ctp)) == NULL) { perror("dispatch_block"); return 1; }
        dispatch_handler(ctp);
    }
}
