# TickProof

**Timing requirements, proven on QNX 8.0.**

QNX Global Hackathon 2026 · Category: **Developer Tooling & Host Tools**

> The model writes the code. QNX decides whether it passes.

Timing requirements such as *"read the sensor every 1 ms"* or *"stop the motor within 5 ms of a fault"* live in a
document, and the proof lives in a test log or an oscilloscope screenshot. When a limit tightens from 5 ms to 2 ms, the
old "passed" keeps circulating. TickProof closes that loop. It reads plain-language timing requirements, builds a
real-time loop with `qcc`, runs it on QNX 8.0, measures it there, and marks each requirement **Passed**, **Failed**,
**Awaiting verification** or **Stale**, with the measured number behind every verdict.

```
Evidence: QNX 8.0.0 aarch64le (hardware), 10000 samples, 4 load threads, measured 2026-12-14 10:02:11

Read the temperature sensor every 1 ms.                   Passed                 ran every 1 ms, 0 missed
Wake-up latency must stay under 100 us.                   Passed                 worst-case wake-up latency 42 µs ≤ 100 µs
Stop the motor within 5 ms of an over-temperature fault.  Passed                 worst-case fault response 9 µs ≤ 5 ms
Must be reviewed by the safety engineer.                  Awaiting verification  a person signs this off
```
*(Illustrative output: these are the test fixture's numbers from `examples/result-pi5.json`, not a measurement.)*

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

# 4. Judge again later. Exits 1 on Failed, Stale or Not measured, so it can gate CI.
python3 host/tickproof.py check examples/motor-controller.md

# Optional: let a model rewrite the work function, then build and run again to measure it
OPENROUTER_API_KEY=... python3 host/tickproof.py gen examples/motor-controller.md
```

For QEMU, SDP 8.0's `mkqnximage` tool can build and boot an x86_64 image with SSH. For the Raspberry Pi, use the QNX
Everywhere image from the QNX Everywhere documentation.

Tests (no QNX needed): `cd host && python3 test_tickproof.py`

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
