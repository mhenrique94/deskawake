# DeskAwake

DeskAwake keeps the screen unlocked and the system awake while it is active.
Use the switch in the applet, in the desktop widget or in the command line to
turn it on and off.

The applet is the interface only: it controls the DeskAwake daemon over D-Bus.
Install the daemon via the `.deb` package or `install.sh` (Flatpak support
will be available once published) so the daemon and the `deskawake` command
are available. The `.deb` and `install.sh` already ship the Plasmoid, so do not
add another copy from the store; use this listing only to update the applet on
its own or alongside a future Flatpak install. Without the daemon the applet
shows an installation hint and does not toggle anything.

- Idle inhibition only: closing the lid or suspending manually still works.
- English and Brazilian Portuguese.
- MIT license.
- Source and issues: https://github.com/mhenrique94/deskawake
