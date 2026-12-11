#!/bin/bash
# Download the QNX 8.0 Raspberry Pi 5 quick start image into ~/qnx800 (password typed here, never stored).
CLT=~/qnx-qsc/qnxsoftwarecenter/qnxsoftwarecenter_clt
read -r -p "myQNX email: " U
read -r -s -p "myQNX password (hidden): " P; echo
echo "== Downloading the Raspberry Pi 5 image (a few minutes)..."
"$CLT" -installPackage com.qnx.qnx800.quickstart.rpi5 -destination ~/qnx800 -myqnx.user="$U" -myqnx.password="$P" 2>&1 | tail -3
unset P
find ~/qnx800/images -iname "*rpi*" -maxdepth 2 | head
echo "== Done."
