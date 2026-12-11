#!/bin/bash
# TickProof demo video: explanation cards, QNX's own shell, TickProof end to end. Every command really runs.
Q=root@192.168.122.162
cd ~/TickProof; source ~/qnx800/qnxsdp-env.sh >/dev/null
rm -rf .tickproof target/build; cp examples/motor-controller.md /tmp/reqs.md; [ -f /tmp/work.orig.c ] && cp /tmp/work.orig.c target/work.c
B=$'\033[1m'; C=$'\033[1;36m'; Y=$'\033[1;33m'; G=$'\033[1;32m'; R=$'\033[1;31m'; M=$'\033[1;35m'; D=$'\033[2m'; N=$'\033[0m'
big()   { printf '\033]50;xft:DejaVu Sans Mono:size=%s\007' "$1"; sleep 0.3; }
l()     { printf '%s\n' "$1"; sleep "${2:-0.45}"; }
card()  { clear; echo; }
say()   { printf '\n%s# %s%s\n' "$C" "$1" "$N"; sleep "${2:-1.6}"; }
type_() { for ((i=0;i<${#1};i++)); do printf '%s' "${1:i:1}"; sleep 0.012; done; echo; sleep 0.4; }
run()   { printf '%s$%s ' "$G" "$N"; type_ "$1"; eval "$1"; sleep "${2:-2}"; }
show()  { (setsid google-chrome --kiosk --no-first-run --noerrdialogs --disable-infobars --disable-gpu --password-store=basic \
            --user-data-dir=/tmp/chr-prof --window-position=0,0 --window-size=1920,1080 file://$HOME/TickProof/report.html >/dev/null 2>&1 &)
          sleep "$1"; pkill -x chrome; sleep 0.8; }
qnx()   { printf '%sroot@tickproof (QNX 8.0):/#%s ' "$M" "$N"; type_ "$1"; ssh $Q "$1"; sleep "${2:-2}"; }

big 22; card
l "  ${C}TickProof${N}" 0.6
l "" 0
l "  Timing requirements, proven on QNX 8.0" 0.6
l "" 0
l "  ${D}QNX Global Hackathon 2026  ·  Developer Tooling & Host Tools${N}" 2.5

card
l "  ${Y}THE PROBLEM${N}" 0.8
l ""
l "  In cars, robots and medical devices, the critical requirements are about TIME:"
l "     \"Read the sensor every 1 ms.\"      \"Stop the motor within 5 ms of a fault.\"" 1.2
l ""
l "  Today the proof is manual: write the code by hand, measure by hand,"
l "  paste \"PASSED\" into a spreadsheet." 1.2
l ""
l "  Then the limit changes (5 ms -> 2 ms) or the code changes..."
l "  ${R}...and the old \"PASSED\" keeps circulating. Nobody notices it is no longer true.${N}" 1.5
l ""
l "  Safety standards (ISO 26262 cars, IEC 62304 medical) demand proof for every requirement." 3

card
l "  ${G}OUR SOLUTION${N}" 0.8
l ""
l "  TickProof turns each timing requirement into measured evidence on QNX:"
l ""
l "     requirement  ->  build (qcc)  ->  run on QNX  ->  measure  ->  verdict" 1.2
l ""
l "     ${G}Passed${N} / ${R}Failed${N}   with the measured worst case behind it"
l "     ${Y}Awaiting verification${N}   needs real hardware or a person's sign-off"
l "     ${R}Stale${N}   the requirement or the code changed since it was measured" 1.2
l ""
l "  ${B}The proof can never silently go out of date${N}, and every run produces an audit-ready report." 1.2
l ""
l "  ${M}AI writes the code, QNX judges it:${N} measurements go back to the AI until the requirements pass."
l ""
l "  Why QNX: a measured worst case only means something on a real-time OS."
l "  We use QNX's resource manager, pulses (message passing) and SCHED_FIFO threads." 4

big 12; clear
say "1. The requirements, in plain English"
run "cat /tmp/reqs.md" 2.5
say "2. Build for QNX 8.0 with the QNX SDP compiler (qcc)"
run "python3 host/tickproof.py build --arch x86_64 | grep qcc" 1.5
scp -q target/build/x86_64/rtsensor target/build/x86_64/rtloop $Q:/tmp/ 2>/dev/null
say "3. On QNX's own shell: the target is QNX 8.0, and our programs run on it"
qnx "uname -a" 1.2
qnx "nohup /tmp/rtsensor >/dev/null 2>&1 & sleep 1; ls -l /dev/rtsensor; pidin -p rtsensor -f anh" 2
say "rtsensor is a QNX resource manager: it serves the sensor at /dev/rtsensor" 1.8
qnx "/tmp/rtloop -p 1000 -n 2000 | head -9" 3
say "The SCHED_FIFO loop, woken by timer pulses, measured itself on QNX: 2,000 cycles at 1 ms" 2
qnx "slay rtsensor" 1
say "4. TickProof does all of that in one command and judges every requirement"
run "python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu" 4.5
say "This QNX runs in QEMU, a simulator, so timing stays 'Awaiting verification' with QEMU's number beside it" 2
say "The same evidence as a report for engineers and safety auditors"
run "python3 host/tickproof.py report /tmp/reqs.md -o report.html" 0.5
show 7
say "5. AI writes the code, QNX judges it. Start from a work function that is correct but slow"
run "cp examples/slow-work.c target/work.c && python3 host/tickproof.py build --arch x86_64 >/dev/null" 0.3
run "python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu -n 2000 | grep -E 'every|complete|in a row'" 3
say "QNX caught it: cycles overrun the 500 us deadline. The measurements go to the AI (via OpenRouter)" 1
run "python3 host/tickproof.py gen /tmp/reqs.md" 3.5
say "Measure the AI's fix on QNX, now with 2 busy threads competing for the CPU" 0.8
run "python3 host/tickproof.py build --arch x86_64 >/dev/null && python3 host/tickproof.py run /tmp/reqs.md --target $Q --arch x86_64 --qemu -n 3000 -L 2 | grep -E 'Evidence|every|complete|in a row'" 3
say "The AI never grades its own work: only what ran on QNX decides" 1.5
say "6. Someone tightens a requirement: wake-up latency 100 us -> 20 us"
run "sed -i 's/under 100 us/under 20 us/' /tmp/reqs.md" 0.8
run "python3 host/tickproof.py check /tmp/reqs.md | grep -E 'Evidence|latency'" 4
say "The old evidence no longer covers the new limit, so the row is Stale until it is measured again" 1.5
run "python3 host/tickproof.py report /tmp/reqs.md -o report.html" 0.5
show 6

big 22; card
l "  ${C}WHAT YOU SAW${N}" 0.8
l ""
l "  1. Plain-English timing requirements"
l "  2. Built with qcc from QNX SDP 8.0"
l "  3. Running on QNX 8.0: a resource manager and a SCHED_FIFO loop driven by pulses"
l "  4. Every requirement judged with a measured number"
l "  5. AI fixed slow code from QNX's measurements; QNX confirmed the fix under load"
l "  6. A requirement changed -> its proof turned Stale, visible in the evidence report" 1
l ""
l "  Next: the same command on a Raspberry Pi 5 running QNX gives real Passed / Failed."
l ""
l "  ${G}Requirement in. Measured evidence out. On QNX.${N}" 3.5
