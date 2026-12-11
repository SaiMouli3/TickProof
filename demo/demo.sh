#!/bin/bash
# TickProof raw demo: every command really runs; it is typed out so a viewer can follow.
Q=root@192.168.122.162
cd ~/TickProof
source ~/qnx800/qnxsdp-env.sh >/dev/null
rm -rf .tickproof target/build
cp examples/motor-controller.md /tmp/reqs.md
say() { printf '\n\033[1;36m# %s\033[0m\n' "$1"; sleep 2; }
run() { printf '\033[1;32m$\033[0m '; for ((i=0;i<${#1};i++)); do printf '%s' "${1:i:1}"; sleep 0.025; done; echo; sleep 0.6; eval "$1"; sleep "${2:-2.5}"; }
clear
say "TickProof: timing requirements, proven on QNX 8.0"
say "The target: QNX 8.0 running in QEMU (KVM) on this Ubuntu host"
run "ssh $Q uname -a"
say "1. Requirements, in plain English"
run "cat /tmp/reqs.md" 4
say "2. Build the resource manager and the real-time loop with qcc (QNX SDP 8.0)"
run "python3 host/tickproof.py build --arch x86_64"
say "3. Deploy to QNX, run 10,000 cycles at 1 ms, measure there, judge every requirement"
run "python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu" 5
say "QEMU timing is a simulator's, so timing rows stay 'Awaiting verification' with the measured value beside them"
say "4. The same run with 2 busy threads competing for the CPU (below the loop's SCHED_FIFO priority)"
run "python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu -L 2" 5
say "5. Someone tightens a requirement: latency 100 us -> 20 us"
run "sed -i 's/under 100 us/under 20 us/' /tmp/reqs.md && grep latency /tmp/reqs.md"
run "python3 host/tickproof.py check /tmp/reqs.md" 5
say "The old 'evidence' no longer covers the new limit: the row is Stale until it is measured again"
say "6. Measure again against the new limit"
run "python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu" 5
say "Requirement in, measured evidence out, on QNX 8.0. Next: the same run on a Raspberry Pi 5 for real timing."
sleep 3
