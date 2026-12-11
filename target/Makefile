# Build with the QNX SDP 8.0 toolchain: `source ~/qnx800/qnxsdp-env.sh` first so qcc is on PATH.
#   make                      # Raspberry Pi 5 (aarch64le)
#   make ARCH=x86_64          # QEMU x86_64 target
ARCH ?= aarch64le
QCC = qcc -Vgcc_nto$(ARCH)
CFLAGS = -O2 -Wall -Wextra -std=gnu11
OUT = build/$(ARCH)

all: $(OUT)/rtsensor $(OUT)/rtloop

$(OUT)/rtsensor: rtsensor.c rt_sample.h | $(OUT)
	$(QCC) $(CFLAGS) -o $@ rtsensor.c

$(OUT)/rtloop: rtloop.c work.c rt_sample.h | $(OUT)
	$(QCC) $(CFLAGS) -o $@ rtloop.c work.c

$(OUT):
	mkdir -p $@

clean:
	rm -rf build

.PHONY: all clean
