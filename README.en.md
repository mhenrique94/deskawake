# DeskAwake

[![CI](https://github.com/mhenrique94/deskawake/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mhenrique94/deskawake/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

[Português](README.md) · **English**

Keeps your screen on and your system awake while you need it — no conventional window, no taskbar entry, no `Alt+Tab`.

Runs on **Linux Mint 22.3 MATE (X11)** and **Kubuntu 26.04 / KDE Plasma 6.6 (Wayland)**: a GTK3 widget on MATE and a native Plasmoid on Plasma.

> Version `0.3.0`, MIT license.

## What it does

- Prevents screen blanking/locking and **idle** suspension while it is on.
- Lives on the desktop, behind normal windows and draggable; on Plasma, size and position are remembered by Plasma itself.
- Always starts off; `Quit` releases the locks immediately.
- Provides the `deskawake` CLI for terminals, shortcuts and diagnostics.

## What it does not do

- **Does not** block closing the laptop lid or manual suspend (`systemctl suspend` or the system menu).
- **Does not** replace the system screen lock; it only prevents idle blanking/locking.
- **Does not** add the Plasmoid automatically: use “Add Widgets”.

## Distribution channels

| Channel | For | UI |
|---|---|---|
| `.deb` | MATE/X11 and KDE Plasma | GTK widget on MATE; Plasmoid on KDE |
| `install.sh` | per-user, no `sudo` | same as above |
| KDE Store | Flatpak daemon users | Plasmoid (requires the 0.3.0+ daemon) |
| Flatpak | MATE/X11 and KDE Plasma | GTK on MATE; daemon only on KDE |

The Plasmoid is only the interface: it controls the `br.com.manivasoftware.DeskAwake` daemon over D-Bus. The `.deb` and `install.sh --only-kde/--all` **already install the Plasmoid**; do not install another copy from the KDE Store. The KDE Store listing is for users running the daemon through Flatpak (or updating the Plasmoid on its own) and requires the 0.3.0+ daemon.

## Installation

### Via `.deb` (recommended)

Download the package from [Releases](https://github.com/mhenrique94/deskawake/releases/latest) and install it:

```bash
sudo apt install ./deskawake_0.3.0_all.deb
```

`sudo dpkg -i ./deskawake_0.3.0_all.deb` works as a fallback, but it does not resolve dependencies; run `sudo apt install -f` afterwards.

The package installs for all users under `/usr/lib/deskawake` and `/usr/bin/deskawake` (plus `deskawake-launch`). Configuration (`~/.config/deskawake`) and state (`~/.local/state/deskawake`) remain per-user and are preserved on removal.

### Flatpak

The Flatpak ships the daemon, the GTK widget and the CLI. On MATE/X11 the default command opens the widget; on KDE Plasma it starts only the daemon and the host Plasmoid controls the app.

```bash
flatpak run br.com.manivasoftware.DeskAwake
```

- Config: `~/.var/app/br.com.manivasoftware.DeskAwake/config/deskawake/`
- State/log: `~/.var/app/br.com.manivasoftware.DeskAwake/.local/state/deskawake/`
- Autostart: `~/.config/autostart/deskawake-*.desktop` (on the host, through a narrow permission)
- No GTK on non-KDE Wayland: the launcher explains that the UI requires X11.

The Flathub submission status, when available, will be published in the release notes; for now, use the `.deb` or `install.sh`.

### Per-user (no `sudo`)

```bash
./install.sh
./install.sh --only-mate
./install.sh --only-kde
./install.sh --all
```

- Without a flag, the desktop is detected automatically. `--only-mate` installs daemon + GTK widget; `--only-kde`, daemon + Plasmoid; `--all` installs whatever is available.
- To see the dependencies and install commands: `./install.sh --install-deps`.
- If `~/.local/bin` is not in `PATH`, add it for Bash:

  ```bash
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
  source ~/.bashrc
  ```

- On Kubuntu, after installing, add DeskAwake through “Add Widgets”.
- Autostart is no longer system-wide: enable “Start with the system” in the widget or Plasmoid menu.
- `kpackagetool6` does not exist on Linux Mint 22.3; on that system the KDE target is unavailable.

### Coexistence

The native installations (`.deb` and `install.sh`) should not coexist. Always run `./uninstall.sh` before installing the `.deb`. The Flatpak is independent and can coexist with the `.deb`; it uses its own config/state inside the sandbox.

- With the system-wide package present, `./install.sh` refuses and asks you to run `apt remove deskawake`.
- `./uninstall.sh` only warns that the package is not removed by it.
- `./verify.sh` accepts both installations and warns if both exist.

### Integrity

Each release publishes the `.deb`, the source code in `deskawake-0.3.0.tar.gz`, the KDE Store package `br.com.manivasoftware.deskawake-0.3.0.tar.gz` and `SHA256SUMS`. Download the files and verify them in the downloads directory:

```bash
sha256sum -c SHA256SUMS
```

HTTPS and SHA-256 provide integrity; there is no GPG signature or APT repository.

## Usage

```bash
deskawake on       # turns on; prints "on"
deskawake off      # turns off; prints "off"
deskawake toggle   # toggles
deskawake status   # 0 = on, 1 = off/error, 3 = daemon unreachable
deskawake ui       # opens the GTK widget (refuses Wayland without --force)
```

On MATE, click the widget toggle. The menu offers `Turn on/off`, `Theme`, `Start with the system`, `About DeskAwake…` and `Quit` (translated to pt-BR when the locale is pt-BR).

On Plasma, use the Plasmoid toggle or the hamburger menu with `Turn on/off`, `Start with the system` and `Quit`.

## Updating

Updating is manual: download the `.deb` for the new version and install it over the old one with `sudo apt install ./deskawake_<new>_all.deb`. The 0.1.0 → 0.2.0 upgrade removes the old `org.local.*` files and replaces the D-Bus service. **Log out and back in** after the upgrade to stop the old daemon (`org.local.*`), which may keep running until logout. Config/state are preserved. The 0.2.0 → 0.3.0 update has no data migration; just install over the old version. There is no auto-update or APT repository in this version.

## Removal

System-wide:

```bash
sudo apt remove deskawake
```

Per-user:

```bash
./uninstall.sh
./uninstall.sh --purge
```

`--purge` also removes `~/.config/deskawake`. Without it, configuration and state are preserved. `uninstall.sh` removes the autostarts created by the toggles; to remove them manually, delete `~/.config/autostart/deskawake-daemon.desktop` and/or `deskawake-widget.desktop`.

## Diagnostics

```bash
deskawake status
./verify.sh
systemd-inhibit --list
```

- `./verify.sh` prints one `[ok]`/`[falha]` line per check and always ends with DeskAwake **OFF**.
- `systemd-inhibit --list` shows the `DeskAwake` inhibition while the state is `on`.
- The log is at `~/.local/state/deskawake/daemon.log`, rotated to `daemon.log.1` at 256 KB.

## Limitations

- **Lid and manual suspend:** both still work while DeskAwake is on. Closing the lid still suspends the laptop; `systemctl suspend` and the system menu do too.
- **Plasmoid:** adding it to the desktop is manual, through “Add Widgets”. After removing the package, it disappears on the next login.
- **`kpackagetool6`:** absent on Mint 22.3, so the KDE target is unavailable on that distribution.
- **GTK on Wayland:** the GTK widget is blocked on Wayland; `--force` is for debugging only.
- **Plasmoid `Configure`:** opens Plasma's native configuration, without custom categories.
- **Updating 0.1.0 → 0.2.0:** the old daemon (`org.local.*`) may keep running until logout; log out and back in.
- **Removal with a running daemon:** after `sudo apt remove deskawake`, an already running daemon continues until logout. Log out and back in to stop it.
- **Autostart is opt-in:** nothing starts at login until you enable “Start with the system”; disable it in the same menu or delete `~/.config/autostart/deskawake-*.desktop`.
- **MATE — “Show Desktop”:** Marco may hide the widget; it returns when the desktop is restored.

## Contributing

Contributions are welcome — issues and pull requests in English are explicitly welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) to set up the environment, run the tests and find your way around the code. The project follows the [Code of Conduct](CODE_OF_CONDUCT.md); questions go to [Discussions](https://github.com/mhenrique94/deskawake/discussions) and vulnerabilities must be reported privately as described in [SECURITY.md](SECURITY.md).

## Credits and license

Developed by **Marcelo Silva · Maniva Software** — [https://manivasoftware.com.br](https://manivasoftware.com.br).

Version `0.3.0`. MIT license.

Marcelo Silva, MANIVA SOFTWARE E TECNOLOGIA LTDA - CNPJ 66.739.634/0001-79
