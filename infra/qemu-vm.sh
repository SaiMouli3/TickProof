#!/bin/bash
# Build and boot a headless QNX 8.0 x86_64 VM with mkqnximage, then print its IP. Run on the host after
# `source ~/qnx800/qnxsdp-env.sh`. Root logs in with ~/.ssh/id_ed25519.
set -e
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -f ~/.ssh/id_ed25519
mkdir -p ~/qnxvm && cd ~/qnxvm   # must be empty or an existing mkqnximage directory
mkqnximage --type=qemu --arch=x86_64 --hostname=tickproof --ssh-ident=$HOME/.ssh/id_ed25519.pub --ram=2G --run=-h \
  > ~/qnxvm-build.log 2>&1
MAC=$(grep -o "mac=[0-9a-f:]*" ~/qnxvm-build.log | tail -1 | cut -d= -f2)
for i in $(seq 1 30); do
  IP=$(sudo virsh net-dhcp-leases default | awk -v m="$MAC" '$0 ~ m {print $5}' | cut -d/ -f1 | tail -1)
  [ -n "$IP" ] && ssh -o ConnectTimeout=3 -o StrictHostKeyChecking=accept-new root@$IP true 2>/dev/null && break; sleep 4
done
echo "QNX VM: root@$IP"; ssh root@$IP uname -a
