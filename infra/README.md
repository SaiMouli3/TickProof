# Infrastructure: how the QNX evidence and the demo video were produced

Everything here was used on 2026-12-11 to build TickProof with QNX SDP 8.0, run it on QNX 8.0 in QEMU, and record
the demo video. A Mac can't host QNX SDP 8.0, so the work ran on a temporary cloud machine that was deleted afterwards.

| File | What it does |
| --- | --- |
| `aws-up.sh` | Creates the host: EC2 **m8i.xlarge** with nested virtualization (8th-gen Intel, so QEMU gets real KVM), Ubuntu 22.04, 60 GB gp3, SSH from one IP only, everything tagged `Project=TickProof` |
| `cloud-init.sh` | First-boot setup: QEMU/KVM, libvirt (`virbr0` bridge), build tools, Java for the QNX Software Center |
| `qnx-signin.sh` | Run by **you**, interactively (`ssh -t host ./qnx-signin.sh`): signs in to myQNX with a hidden password prompt, activates the QNX Everywhere license, installs SDP 8.0 into `~/qnx800` |
| `qnx-get-rpi5.sh` | Same sign-in, downloads the Raspberry Pi 5 quick start image (`com.qnx.qnx800.quickstart.rpi5`) |
| `qemu-vm.sh` | Builds and boots a headless QNX 8.0 x86_64 VM with `mkqnximage` and prints its IP |
| `recording-setup.sh` | Xvfb, xterm, ffmpeg and Google Chrome for recording on a server with no screen |
| `aws-down.sh` | Deletes everything `aws-up.sh` created |
| `../demo/video.sh`, `../demo/record.sh` | The demo video: explanation cards, QNX shell, TickProof, the HTML report; recorded at 1920x1080 |

The session itself created the host through the AWS API with exactly these parameters; `aws-up.sh` is the same
thing as AWS CLI commands and hasn't been run as-is.

## Before you start (once)

| You need | Where |
| --- | --- |
| A myQNX account with a **QNX Everywhere** (free, non-commercial) license | qnx.com, then myQNX, then Licenses |
| The **QNX Software Center 2.0.4 Linux installer**, `qnx-setup-2.0.4-202501021438-linux.run` | qnx.com Download Center, "QNX Software Center 2.0.4 - Linux Hosts" (signed in). QNX's terms don't allow redistributing it, so it isn't in this repo |
| AWS CLI v2 signed in to an account that can run EC2 in `ap-south-1` (or set `REGION`) | `aws configure` |
| `~/.ssh/tickproof_ed25519` | `aws-up.sh` creates it if missing |
| `OPENROUTER_API_KEY` (only for `tickproof.py gen`, the AI step) | openrouter.ai, Keys |

Cost: m8i.xlarge is roughly $0.22/hour while running; the disk is charged until the instance is terminated,
even while it's stopped. The whole run below takes about 45 minutes.

## End to end

```bash
# 1. Host: creates the instance, waits for it, writes ~/.ssh/config.tickproof so "ssh tickproof" works (~3 min)
MY_IP=$(curl -s https://checkip.amazonaws.com) infra/aws-up.sh
ssh tickproof 'ls /var/tmp/tickproof-ready'           # first-boot setup (cloud-init.sh) is done when this exists

# 2. QNX Software Center (accepts the QSC license on your behalf: read it first)
scp ~/Downloads/qnx-setup-2.0.4-202501021438-linux.run infra/qnx-signin.sh infra/qnx-get-rpi5.sh tickproof:
ssh tickproof 'chmod +x qnx-setup-*.run && ./qnx-setup-*.run --nox11 --quiet -- force-override disable-auto-start agree-to-license-terms ~/qnx-qsc'

# 3. License and SDP 8.0: YOU type the myQNX password at the hidden prompt (-t is required for the prompt)
ssh -t tickproof ./qnx-signin.sh
ssh tickproof 'tail -f ~/qnx-install.log'             # ~15-25 min; finished when it prints "EXIT 0"

# 4. TickProof source onto the host
git archive HEAD | ssh tickproof 'mkdir -p TickProof && tar -x -C TickProof'

# 5. A QNX 8.0 VM (x86_64, KVM). Prints "QNX VM: root@<ip>"; the run below used 192.168.122.162
scp infra/qemu-vm.sh tickproof: && ssh tickproof 'source ~/qnx800/qnxsdp-env.sh && ./qemu-vm.sh'
#    Optional ARM64 VM (slower, no KVM): mkdir ~/qnxvm-arm && cd ~/qnxvm-arm &&
#    mkqnximage --type=qemu --arch=aarch64le --hostname=tickproof-arm --ssh-ident=$HOME/.ssh/id_ed25519.pub --run=-h

# 6. Build, run, judge, report (replace <ip>)
ssh tickproof 'cd TickProof && source ~/qnx800/qnxsdp-env.sh && python3 host/tickproof.py build --arch x86_64 &&
  python3 host/tickproof.py run examples/motor-controller.md --target root@<ip> --arch x86_64 --qemu &&
  python3 host/tickproof.py run examples/motor-controller.md --target root@<ip> --arch x86_64 --qemu -L 2 &&
  python3 host/tickproof.py report examples/motor-controller.md -o report.html'

# 7. The AI loop: slow code fails on QNX, the model fixes it from QNX's numbers, QNX measures the fix.
#    The key goes over stdin, so it isn't stored on the host or shown in its process list.
printf '%s\n' "$OPENROUTER_API_KEY" | ssh tickproof 'read -r OPENROUTER_API_KEY; export OPENROUTER_API_KEY
  cd TickProof && source ~/qnx800/qnxsdp-env.sh && cp target/work.c /tmp/work.orig.c && cp examples/slow-work.c target/work.c
  T="--target root@<ip> --arch x86_64 --qemu -n 3000"
  python3 host/tickproof.py build --arch x86_64 && python3 host/tickproof.py run examples/motor-controller.md $T
  python3 host/tickproof.py gen examples/motor-controller.md
  python3 host/tickproof.py build --arch x86_64 && python3 host/tickproof.py run examples/motor-controller.md $T -L 2
  cp /tmp/work.orig.c target/work.c'

# 8. Demo video (2:39 at 1920x1080, raw). video.sh expects the VM at root@192.168.122.162: edit Q= at its top if yours differs
scp infra/recording-setup.sh demo/video.sh demo/record.sh tickproof: && ssh tickproof ./recording-setup.sh
printf '%s\n' "$OPENROUTER_API_KEY" | ssh tickproof 'read -r OPENROUTER_API_KEY; export OPENROUTER_API_KEY; ./record.sh ~/demo.mp4; cp /tmp/work.orig.c ~/TickProof/target/work.c'
scp tickproof:demo.mp4 ~/Desktop/

# 9. Raspberry Pi 5 image (optional): downloads into ~/qnx800; the 2026-09-02 image is kept in the private
#    repo SaiMouli3/qnx-rpi5-image (release v20260902), so this is only needed for a newer one
ssh -t tickproof ./qnx-get-rpi5.sh

# 10. Delete everything (terminate + disk, security group, key pair). Stopping alone still bills the disk
infra/aws-down.sh
```

Adding a voiceover needs only the Mac: record `voiceover.m4a` while watching the video, then
`ffmpeg -i demo.mp4 -i voiceover.m4a -map 0:v -map 1:a -c:v copy -c:a aac -b:a 160k -shortest demo-vo.mp4`.

## What was on the host

| Path | What |
| --- | --- |
| `~/qnx-qsc` | QNX Software Center (`qnxsoftwarecenter/qnxsoftwarecenter_clt`) |
| `~/qnx800` | QNX SDP 8.0 (`source ~/qnx800/qnxsdp-env.sh` puts `qcc` and `mkqnximage` on PATH) |
| `~/qnxvm` | the mkqnximage x86_64 VM (`mkqnximage --run=-h` boots it again, `--stop` stops it) |
| `~/TickProof` | this repo |
| `~/video.sh`, `~/record.sh` | copies of `demo/` |
| `/usr/bin/google-chrome` | for showing the HTML report in the recording |

## Lessons from the run

- **Nested virtualization needs 8th-gen Intel instances** (c8i, m8i, r8i) with `NestedVirtualization=enabled` at
  launch. `/dev/kvm` then exists and `mkqnximage` VMs boot in seconds.
- **The QNX Everywhere graphical QEMU image doesn't run on a GPU-less server.** It asks for `virtio-vga-gl`; QEMU 6.2
  under Xvfb can't show it, plain `virtio-vga` makes QNX Screen fail (`/dev/screen check failed`), and
  `egl-headless` needs a DRM render node. It also unpacks to 48 GB. Use a Raspberry Pi 5 (or a desktop with a GPU
  and QEMU 10) for the graphical desktop.
- **Recording disturbs timing in QEMU.** Pin the encoder away from QEMU's CPUs (`record.sh` uses `taskset`), and
  don't upload large files while measuring.
- **QNX images may lack sftp-server**, so `tickproof.py run` copies binaries over plain `ssh` and renames them
  into place (a binary still exiting from the last run can't be overwritten: "Resource busy").
