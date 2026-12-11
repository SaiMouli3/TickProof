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

## End to end

```bash
# 1. Host (about $0.22/hour in ap-south-1)
MY_IP=$(curl -s https://checkip.amazonaws.com) infra/aws-up.sh
# add the instance's public IP to ~/.ssh/config as host "tickproof" (user ubuntu, key ~/.ssh/tickproof_ed25519)

# 2. QNX Software Center: download the Linux installer (qnx.com, Download Center, "QNX Software Center 2.0.4 -
#    Linux Hosts") and install it; agree-to-license-terms accepts the QSC license
scp qnx-setup-2.0.4-202501021438-linux.run infra/qnx-signin.sh tickproof:
ssh tickproof './qnx-setup-2.0.4-202501021438-linux.run --nox11 --quiet -- force-override disable-auto-start agree-to-license-terms ~/qnx-qsc'

# 3. License and SDP 8.0 (you type the password; about 5 minutes)
ssh -t tickproof ./qnx-signin.sh

# 4. Build, boot QNX, run, report
git archive HEAD | ssh tickproof 'mkdir -p TickProof && tar -x -C TickProof'
scp infra/qemu-vm.sh tickproof: && ssh tickproof 'source ~/qnx800/qnxsdp-env.sh && ./qemu-vm.sh'
ssh tickproof 'cd TickProof && source ~/qnx800/qnxsdp-env.sh && python3 host/tickproof.py build --arch x86_64 &&
  python3 host/tickproof.py run examples/motor-controller.md --target root@<vm-ip> --arch x86_64 --qemu -L 2 &&
  python3 host/tickproof.py report examples/motor-controller.md -o report.html'

# 5. Demo video (optional)
scp infra/recording-setup.sh demo/video.sh demo/record.sh tickproof: && ssh tickproof './recording-setup.sh && ./record.sh ~/demo.mp4'

# 6. Delete everything
infra/aws-down.sh
```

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
