[![License](https://img.shields.io/badge/License-GPL%20v2-blue.svg)](https://gitlab.xfce.org/panel-plugins/xfce4-clipman-plugin/-/blob/master/COPYING)

# xfce4-clipman-plugin

Xfce4-clipman-plugin is a plugin for the Xfce Panel and as a standalone application (it is a
bundle). It keeps the clipboard contents around (even after an application
quits). It is able to handle text and images, and has a feature to execute
actions on specific text selection by matching them against regexes.

### Searchable popup in this fork

Left-click the panel icon or bind `xfce4-popup-clipman` to an Xfce keyboard
shortcut. Both open the same history picker at the pointer. Type to search full
text (or `image` to find images), use Up/Down and Enter to select, and Escape or
focus another window to dismiss. `xfce4-clipman-history` opens this same live
picker. Configure the number of retained images from 0 to 5 in Clipman settings;
the default remains one. Images remain subject to the existing history saving
and privacy settings.

The picker replaces the old menu and full-history dialog. It shows all retained
items in a scrollable list, so the former menu-item limit and position options
do not apply. The old QR-code menu action and primary-selection-only menu row
are not available. Clear history is available in the picker; settings remain
available through the panel context menu or `xfce4-clipman-settings`.

To run the isolated X11 picker smoke test after building, from the repository
root (requires Xvfb, xfwm4, xfconf-query, D-Bus, PyGObject and XTest):

```sh
test_home=$(mktemp -d /tmp/clipman-picker-test.XXXXXX)
xvfb-run -a dbus-run-session -- env HOME="$test_home" \
  XDG_CONFIG_HOME="$test_home/config" XDG_CACHE_HOME="$test_home/cache" \
  /usr/bin/python3 tests/picker_smoke.py
rm -rf "$test_home"
```

That smoke test runs the standalone Clipman executable. On Linux systems with
Bubblewrap, AT-SPI, a C compiler and X11 development headers, run
`sh tests/panel_smoke.sh` to test the built panel plugin as well. It uses
private bind mounts and a temporary home, without installing the plugin, and
exercises delayed PRIMARY replies during history clear and plugin removal.

----

### Homepage

[Xfce4-clipman-plugin documentation](https://docs.xfce.org/panel-plugins/xfce4-clipman-plugin)

### Changelog

See [NEWS](https://gitlab.xfce.org/panel-plugins/xfce4-clipman-plugin/-/blob/master/NEWS) for details on changes and fixes made in the current release.

### Required Packages

  * [GTK](https://www.gtk.org)
  * [libxfce4ui](https://gitlab.xfce.org/xfce/libxfce4ui)
  * [libxfce4util](https://gitlab.xfce.org/xfce/libxfce4util)
  * [xfconf](https://gitlab.xfce.org/xfce/xfconf)
  * [xfce4-panel](https://gitlab.xfce.org/xfce/xfce4-panel)

For concrete information on the minimum required versions, check [configure.ac.in](https://gitlab.xfce.org/panel-plugins/xfce4-clipman-plugin/-/blob/master/configure.ac.in).

### Source Code Repository

[Xfce4-clipman-plugin source code](https://gitlab.xfce.org/panel-plugins/xfce4-clipman-plugin)

### Download a Release Tarball

[Xfce4-clipman-plugin archive](https://archive.xfce.org/src/panel-plugins/xfce4-clipman-plugin)
    or
[Xfce4-clipman-plugin tags](https://gitlab.xfce.org/panel-plugins/xfce4-clipman-plugin/-/tags)

### Installation

From source code repository: 

    % cd xfce4-clipman-plugin
    % ./autogen.sh
    % make
    % make install

From release tarball:

    % tar xf xfce4-clipman-plugin-<version>.tar.bz2
    % cd xfce4-clipman-plugin-<version>
    % ./configure
    % make
    % make install

### Reporting Bugs

Visit the [reporting bugs](https://docs.xfce.org/panel-plugins/xfce4-clipman-plugin/bugs) page to view currently open bug reports and instructions on reporting new bugs or submitting bugfixes.
