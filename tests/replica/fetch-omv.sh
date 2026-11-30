#!/bin/sh
# Copy what replica.py needs from an OpenMediaVault box, reading only: OMV's settings tools,
# its Python package, its web root's index.html and bundles, and its version.
# usage: fetch-omv.sh <ssh host> <destination folder>
set -e
host=$1 dest=$2
mkdir -p "$dest"
# sh -s: the box's login shell may be zsh, which aborts on a glob that matches nothing.
ssh -o BatchMode=yes "$host" sh -s <<'EOF' | tar --extract --directory "$dest" --no-same-owner
cd / && tar --create --file - --exclude=__pycache__ etc/default/openmediavault \
  usr/share/openmediavault/scripts/helper-functions usr/sbin/omv-confdbadm \
  usr/share/openmediavault/confdbadm usr/lib/python3/dist-packages/openmediavault \
  var/www/openmediavault/index.html var/www/openmediavault/styles.*.css var/www/openmediavault/*.js
EOF
ssh -o BatchMode=yes "$host" "dpkg-query --show --showformat='\${Version}' openmediavault" >"$dest/omv-version"
