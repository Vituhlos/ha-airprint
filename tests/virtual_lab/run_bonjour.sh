#!/bin/sh
# Disposable container only, on a dedicated internal Docker network.
set -eu
[ "${PBAS_ISOLATED_LAB:-}" = 1 ]
[ -n "${PBAS_LAB_ADDRESS:-}" ]
mkdir -p /run/dbus
dbus-daemon --system --fork
cat > /tmp/pbas-avahi.conf <<'EOF'
[server]
host-name=pbas-virtual-scanner
use-ipv4=yes
use-ipv6=no

[wide-area]
enable-wide-area=no

[publish]
publish-addresses=yes
publish-hinfo=no
publish-workstation=no
publish-aaaa-on-ipv4=no
EOF
avahi-daemon --daemonize --no-chroot --no-drop-root --file=/tmp/pbas-avahi.conf
python3 -m tests.bonjour_smoke
