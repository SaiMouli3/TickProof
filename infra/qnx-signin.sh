#!/bin/bash
# Sign in to myQNX, activate the license and install QNX SDP 8.0 into ~/qnx800.
# You type the password here; it is never written to disk or shown.
# QSTI=1 ./qnx-signin.sh also installs the graphical QEMU quick start image (48 GB unpacked, needs a GPU host;
# not needed for TickProof, whose QNX VM comes from mkqnximage in the SDP).
CLT=~/qnx-qsc/qnxsoftwarecenter/qnxsoftwarecenter_clt
read -r -p "myQNX email: " U
read -r -s -p "myQNX password (hidden): " P; echo
echo "== Activating your license..."
if ! "$CLT" -syncLicenseKeys -activateAll -listLicenseKeys -myqnx.user="$U" -myqnx.password="$P"; then
  echo "License step failed: check the email/password and run ./qnx-signin.sh again."; exit 1
fi
echo "== Installing QNX SDP 8.0 in the background (15-25 min). You can close this window."
export U P CLT QSTI
nohup bash -c '"$CLT" -mirror -installBaseline com.qnx.qnx800 -destination ~/qnx800 -myqnx.user="$U" -myqnx.password="$P" \
  && { [ -z "$QSTI" ] || "$CLT" -installPackage com.qnx.qnx800.quickstart.qemu -destination ~/qnx800 -myqnx.user="$U" -myqnx.password="$P"; }; \
  echo "EXIT $?" ; touch ~/qnx-install.done' > ~/qnx-install.log 2>&1 &
unset P
sleep 3; tail -3 ~/qnx-install.log
echo "== Started. Progress: tail -f ~/qnx-install.log"
