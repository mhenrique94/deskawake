# DeskAwake

DeskAwake keeps the screen unlocked and the system awake while it is active.
Use the switch in the applet, in the desktop widget or in the command line to
turn it on and off.

The applet is the interface only: it controls the DeskAwake daemon over D-Bus.
Install the DeskAwake 0.2.0+ package first (`.deb` from the release page or the
Flatpak) so the daemon and the `deskawake` command are available. Without the
daemon the applet shows an installation hint and does not toggle anything.

- Idle inhibition only: closing the lid or suspending manually still works.
- English and Brazilian Portuguese.
- MIT license.
- Source and issues: https://github.com/mhenrique94/deskawake
