#!/usr/bin/env bash
# Prepare a physical Linux machine (Debian/Ubuntu). Run from the repository root.
#   sudo bash deploy/bare-metal/setup.sh           install dependencies
#   bash deploy/bare-metal/setup.sh --check        only report what is missing
set -euo pipefail

check() {
    local missing=0
    for tool in ip tc ping unshare nsenter python3; do
        command -v "$tool" >/dev/null || { echo "missing: $tool"; missing=1; }
    done
    if [[ -d /sys/module/sch_netem ]] || modinfo sch_netem >/dev/null 2>&1; then
        echo "sch_netem: available"
    else
        echo "sch_netem: could not confirm (try: sudo modprobe sch_netem)"
    fi
    echo "virtualisation: $(command -v systemd-detect-virt >/dev/null && systemd-detect-virt || echo unknown)"
    echo "cpus: $(nproc)"
    return "$missing"
}

if [[ "${1:-}" == "--check" ]]; then
    check
    exit
fi
[[ $EUID -eq 0 ]] || { echo "run as root (or use --check)" >&2; exit 2; }
apt-get update
apt-get install -y iproute2 iputils-ping util-linux python3-venv
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1
.venv/bin/pip install matplotlib
check
