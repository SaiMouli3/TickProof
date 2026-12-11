#!/bin/bash
# Tools for recording the demo headlessly on the host: a virtual display, a terminal, ffmpeg and Chrome
# (Google's .deb: the Chromium snap needs a newer glibc than Ubuntu 22.04 has).
set -e
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y xvfb xterm ffmpeg fonts-dejavu-core
cd /tmp && curl -sSLO https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y ./google-chrome-stable_current_amd64.deb
