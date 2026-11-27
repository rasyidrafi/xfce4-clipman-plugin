#!/bin/sh
# Stage only the plugin in private bind mounts; never write to system paths.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d /tmp/clipman-panel-test.XXXXXX)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
mkdir -p "$stage/plugins" "$stage/modules" "$stage/home/config" "$stage/home/cache" "$stage/home/data"
cp -a /usr/share/xfce4/panel/plugins/. "$stage/plugins/"
module_dir=/usr/lib/$(gcc -dumpmachine)/xfce4/panel/plugins
cp -a "$module_dir/." "$stage/modules/"
cp "$root/panel-plugin/.libs/libclipman.so" "$stage/modules/"
cc "$root/tests/delayed_owner.c" -o "$stage/delayed_owner" -lX11
sed -e 's/^_Name=/Name=/' -e 's/^_Comment=/Comment=/' "$root/panel-plugin/xfce4-clipman-plugin.desktop.in" > "$stage/plugins/clipman.desktop"
cd "$root"
xvfb-run -a dbus-run-session -- env CLIPMAN_DELAYED_OWNER="$stage/delayed_owner" GSETTINGS_BACKEND=memory HOME="$stage/home" XDG_CONFIG_HOME="$stage/home/config" XDG_CACHE_HOME="$stage/home/cache" XDG_DATA_HOME="$stage/home/data" \
  bwrap --ro-bind / / --dev /dev --bind "$stage" "$stage" \
  --bind "$stage/plugins" /usr/share/xfce4/panel/plugins \
  --bind "$stage/modules" "$module_dir" -- /usr/bin/python3 tests/panel_smoke.py
