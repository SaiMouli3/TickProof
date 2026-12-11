#!/bin/bash
# EC2 user data: Ubuntu 22.04 host for QNX SDP 8.0 and QEMU (KVM). Runs once at first boot.
set -x
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y qemu qemu-system-x86 qemu-kvm qemu-utils libvirt-daemon-system libvirt-clients bridge-utils \
  build-essential python3 unzip openjdk-17-jre-headless git
usermod -aG kvm,libvirt ubuntu
# mkqnximage's QEMU targets attach to libvirt's virbr0 bridge
mkdir -p /etc/qemu && grep -q virbr0 /etc/qemu/bridge.conf 2>/dev/null || echo "allow virbr0" >> /etc/qemu/bridge.conf
chmod u+s /usr/lib/qemu/qemu-bridge-helper || true
virsh net-autostart default; virsh net-start default
touch /var/tmp/tickproof-ready
