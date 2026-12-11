# TickProof

**Timing requirements, proven on QNX 8.0.**

QNX Global Hackathon 2026 · Category: **Developer Tooling & Host Tools**

> The model writes the code. QNX decides whether it passes.

Timing requirements such as *"read the sensor every 1 ms"* or *"stop the motor within 5 ms of a fault"* live in a
document, and the proof lives in a test log or an oscilloscope screenshot. When a limit tightens from 5 ms to 2 ms, the
old "passed" keeps circulating. TickProof closes that loop. It reads plain-language timing requirements, builds a
real-time loop with `qcc`, runs it on QNX 8.0, measures it there, and marks each requirement **Passed**, **Failed**,
**Awaiting verification** or **Stale**, with the measured number behind every verdict.

A real run on QNX 8.0.0 in QEMU (x86_64, KVM), from [`docs/evidence/qemu-run.txt`](docs/evidence/qemu-run.txt):

```
$ python3 host/tickproof.py run examples/motor-controller.md --target root@192.168.122.162 --arch x86_64 --qemu -L 2
Evidence: QNX 8.0.0 x86pc (QEMU), 10000 samples, 2 load threads, measured 2026-12-11 08:29:45

Read the temperature sensor every 1 ms.                   Awaiting verification  QEMU says Passed: ran every 1 ms, 0 missed; timing needs real hardware
Wake-up latency must stay under 100 us.                   Awaiting verification  QEMU says Failed: worst-case wake-up latency 205.4 µs > 100 µs; timing needs real hardware
Stop the motor within 5 ms of an over-temperature fault.  Awaiting verification  QEMU says Passed: worst-case fault response 22.3 µs ≤ 5 ms; timing needs real hardware
Must be reviewed by the safety engineer.                  Awaiting verification  a person signs this off

$ # requirement edited: latency limit 100 us -> 20 us
Wake-up latency must stay under 20 us.                    Stale                  requirement changed (was 100 µs); against the old run: Failed: worst-case wake-up latency 205.4 µs > 20 µs
```

A simulator's timing proves nothing either way, so every QEMU timing row stays *Awaiting verification* with what QEMU
measured beside it. On real hardware the same rows become **Passed** or **Failed**.

## Verified so far

| Claim | Status | Evidence |
| --- | --- | --- |
| Builds with `qcc` for QNX 8.0 (x86_64 and aarch64le), no warnings | ✅ | `docs/evidence/qemu-run.txt` |
| Runs on QNX 8.0.0 in QEMU: resource manager, pulse-driven SCHED_FIFO loop, 10,000 samples, 0 missed | ✅ | `docs/evidence/qemu-noload.json`, `qemu-load2.json` |
| Staleness when a requirement changes | ✅ | `docs/evidence/qemu-run.txt` |
| Real timing numbers on a Raspberry Pi | ⏳ not yet measured | |

## How it works

| Step | What happens | Where |
| --- | --- | --- |
| Read | Parses period, latency, jitter, deadline, fault-response and missed-sample requirements from Markdown. Any other *must/shall* line becomes a manual sign-off | `host/tickproof.py` `parse()` |
| Generate | Optional: a model rewrites the per-tick work function for the requirements, under real-time rules (no blocking, no allocation) | `tickproof.py gen`, `target/work.c` |
| Build | `qcc` from QNX SDP 8.0 cross-compiles for the Raspberry Pi (aarch64le) or QEMU (x86_64) | `target/Makefile` |
| Run | Deploys over SSH, starts the sensor resource manager, runs the loop at SCHED_FIFO priority, optionally under CPU load | `tickproof.py run` |
| Judge | Compares the worst case measured on the target with each limit. Runs on QEMU only count as build-and-run evidence | `judge()`, `check()` |
| Track | A requirement's fingerprint is its kind and limit, so rewording keeps the evidence but changing 5 ms to 2 ms makes it **Stale**, showing the old run against the new limit. Changing the target code makes every measured row Stale | `fingerprint()`, `code_hash()` |

## Where QNX is used

- **`target/rtsensor.c`** is a QNX resource manager (`resmgr_attach`, `iofunc_*`, `dispatch_*`) that serves the
  sensor at `/dev/rtsensor`. Samples carry a `ClockCycles()` timestamp. The reading is simulated so the project runs
  on any target; swap `sample_read()` for an I2C or SPI read on real hardware.
- **`target/rtloop.c`** is the real-time loop. A `timer_create` timer releases it at absolute `CLOCK_MONOTONIC` times
  by delivering a **pulse** to a private channel (`ChannelCreate`, `ConnectAttach`, `SIGEV_PULSE_INIT`,
  `MsgReceivePulse`). The thread runs at `SCHED_FIFO`, reads the sensor through the resource manager, runs
  `rt_work()`, and records release-to-wake latency, release-to-completion time, jitter, fault-to-reaction time
  (`ClockCycles()` and the syspage `cycles_per_sec`) and missed releases. It prints the evidence as JSON, including
  `uname` and the clock resolution, and the host refuses any result whose OS is not QNX.
- **`target/Makefile`** builds both with `qcc -Vgcc_ntoaarch64le` or `-Vgcc_ntox86_64`.

**Why a real-time OS:** on a general-purpose OS a timing measurement is one sample of an unpredictable system. QNX's
priority-preemptive scheduling and deterministic timers are what make a measured worst case mean something.
`-L N` starts N busy threads below the loop's priority to show that the worst case holds under load.

## Build and run

**QNX version:** QNX SDP 8.0 (QNX Everywhere, free non-commercial license).
**Targets:** Raspberry Pi (aarch64le) for timing evidence; QEMU x86_64 for build-and-run checks.
**Toolchain:** `qcc` (GCC for QNX) from SDP 8.0. The host tool needs Python 3.9+ and the standard library only.

```bash
# 1. Toolchain
source ~/qnx800/qnxsdp-env.sh

# 2. Build
python3 host/tickproof.py build                 # aarch64le, for the Raspberry Pi
python3 host/tickproof.py build --arch x86_64   # for QEMU

# 3. Measure on the target (SSH as root: rtsensor attaches to the path space)
python3 host/tickproof.py run examples/motor-controller.md --target root@<pi-address> -L 4
python3 host/tickproof.py run examples/motor-controller.md --target root@localhost --port 2222 --arch x86_64 --qemu

# AI writes the code, QNX judges it: gen sends QNX's measurements of the current work.c to a model
# (OpenRouter), which rewrites target/work.c; build and run again to measure the fix
OPENROUTER_API_KEY=... python3 host/tickproof.py gen examples/motor-controller.md

# 4. An HTML evidence report: verdict badges, measured value against each limit, the QNX run's details
python3 host/tickproof.py report examples/motor-controller.md -o report.html

# 5. Judge again later. Exits 1 on Failed, Stale or Not measured, so it can gate CI.
python3 host/tickproof.py check examples/motor-controller.md

# Optional: let a model rewrite the work function, then build and run again to measure it
OPENROUTER_API_KEY=... python3 host/tickproof.py gen examples/motor-controller.md
```

**QEMU target (as used for the evidence above):** on an Ubuntu 22.04 x86_64 host with KVM and libvirt's `virbr0`
bridge, in an empty directory:

```bash
mkqnximage --type=qemu --arch=x86_64 --ssh-ident=$HOME/.ssh/id_ed25519.pub --ram=2G --run=-h   # headless
sudo virsh net-dhcp-leases default                                                            # the VM's IP
```

**Raspberry Pi target:** install `com.qnx.qnx800.quickstart.rpi5` (or `.rpi4`) from the QNX Software Center and write
its `.img` to a micro SD card. The image's Developer Desktop should also be able to build TickProof on the Pi itself (not yet tried)
(`make -C target QCC=qcc`).

Tests (no QNX needed): `cd host && python3 test_tickproof.py`

## Reproduce everything

[`infra/README.md`](infra/README.md) is the full runbook used to produce the evidence and the demo video:
creating the cloud host (EC2 with nested virtualization), installing QNX SDP 8.0, booting QNX 8.0 in QEMU,
running TickProof and the AI loop, recording the video, and deleting the host. The demo videos are in the
[v0.1-demo release](https://github.com/SaiMouli3/TickProof/releases/tag/v0.1-demo).

## Writing requirements

| Written as | Measured as |
| --- | --- |
| `every 1 ms`, `period: 500 us` | The loop's period; passes when it ran at that period with no missed release |
| `latency ... under 100 us` | Worst-case release-to-wake latency |
| `jitter ... no more than 50 us` | Worst-case deviation of the wake interval from the period |
| `complete within 500 us`, `deadline 2 ms` | Worst-case release-to-completion time |
| `within 5 ms of a ... fault` | Worst-case time from the faulting sample to the reaction |
| `never miss more than one sample in a row`, `never miss a sample` | Longest run of missed releases, total missed |
| any other *must*, *shall* or *should* line | Awaiting verification until a person signs it off |

## Built during the hackathon

All code in this repository was written during the submission period (November 2 to December 15, 2026). It is a new
project. The requirement-to-evidence and staleness idea comes from the author's earlier hardware-design tool,
WireEmbedd, but no code is shared with it.

## Limits

- Requirements are parsed with patterns, not a model. Supported phrasings are listed above.
- The sensor is simulated. The timing measured is the loop's and the resource manager's, which is what the
  requirements constrain.
- Timer granularity depends on the target's clock period; `clock_res_ns` is recorded with every result.

## License

MIT
