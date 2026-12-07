"""Smoke tests de ``install.sh``, ``uninstall.sh`` e ``verify.sh``.

Nenhum daemon, GUI ou sessão D-Bus real é usado: ``HOME``, ``XDG_DATA_HOME`` e
``PATH`` apontam para ``tmp_path`` e ``kpackagetool6``/``gdbus`` são scripts
falsos que registram as chamadas. ``verify.sh`` é executado apenas com
``deskawake``, ``gdbus``, ``systemd-inhibit`` e ``mate-screensaver-command``
falsos, para cobrir o caminho de falha de consulta no OFF; a validação real
continua manual.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import textwrap
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

FAKE_PYTHON = """
#!/bin/sh
if [ "$1" = "-c" ]; then
    exit 0
fi
exec "{real_python}" "$@"
"""

FAKE_SYSTEMD_INHIBIT = """
#!/bin/sh
exit 0
"""

FAKE_MSGFMT = """
#!/usr/bin/env python3
import struct
import sys
from pathlib import Path

args = sys.argv[1:]
if "-o" in args:
    target = Path(args[args.index("-o") + 1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(struct.pack("<7I", 0x950412DE, 0, 0, 28, 28, 0, 0))
sys.exit(0)
"""

FAKE_KPKG = """
#!/usr/bin/env python3
import json
import os
import shutil
import sys
from pathlib import Path

log = Path(os.environ["KPKG_LOG"])
with log.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")

if os.environ.get("KPKG_FAIL") == "1":
    sys.exit(1)

args = sys.argv[1:]
plasmoids = Path(os.environ["XDG_DATA_HOME"]) / "plasma" / "plasmoids"
if "-r" in args:
    plugin_id = args[args.index("-r") + 1]
    shutil.rmtree(plasmoids / plugin_id, ignore_errors=True)
elif "-i" in args or "-u" in args:
    source = Path(args[-1])
    metadata = json.loads(
        (source / "metadata.json").read_text(encoding="utf-8")
    )
    target = plasmoids / metadata["KPlugin"]["Id"]
    target.mkdir(parents=True, exist_ok=True)
    for source_path in source.rglob("*"):
        if source_path.is_file():
            relative = source_path.relative_to(source)
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source_path.read_bytes())
    (target / "metadata.json").write_text("{}\\n", encoding="utf-8")
sys.exit(0)
"""

FAKE_GDBUS = """
#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = Path(os.environ["GDBUS_LOG"])
with log.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(args) + "\\n")

state_path = Path(os.environ["GDBUS_STATE"])
try:
    state = json.loads(state_path.read_text(encoding="utf-8"))
except (OSError, ValueError):
    state = {}


def save():
    state_path.write_text(json.dumps(state), encoding="utf-8")


method = ""
for index, arg in enumerate(args):
    if arg == "--method":
        method = args[index + 1]

if method.endswith("NameHasOwner"):
    name = args[-1]
    owner = state.get(name)
    print("(true,)" if owner not in (None, 0) else "(false,)")
elif method.endswith(".Quit"):
    dest = ""
    for index, arg in enumerate(args):
        if arg == "--dest":
            dest = args[index + 1]
    if os.environ.get("GDBUS_QUIT_NOOP") != "1" and dest:
        state[dest] = None
        save()
    print("()")
elif method.endswith("GetConnectionUnixProcessID"):
    pid = state.get(args[-1])
    if pid in (None, 0):
        print("(uint32 0,)", file=sys.stderr)
        sys.exit(1)
    print(f"(uint32 {pid},)")
else:
    print("()")
"""


def _write_executable(path: Path, content: str) -> None:
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
    path.chmod(0o755)


def _snapshot(*roots: Path) -> dict[str, tuple[int, bytes]]:
    snapshot: dict[str, tuple[int, bytes]] = {}
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            key = str(path)
            if path.is_file():
                snapshot[key] = (
                    stat.S_IMODE(path.stat().st_mode),
                    path.read_bytes(),
                )
            elif path.is_dir():
                snapshot[key] = (stat.S_IMODE(path.stat().st_mode), b"")
    return snapshot


class Sandbox:
    def __init__(self, root: Path, env: dict[str, str]) -> None:
        self.root = root
        self.home = root / "home"
        self.data = root / "data"
        self.bin = root / "bin"
        self.env = env
        self.kpkg_log = root / "kpackagetool6.log"
        self.gdbus_log = root / "gdbus.log"
        self.gdbus_state = root / "gdbus-state.json"

    @property
    def share(self) -> Path:
        return self.data / "deskawake"

    @property
    def launcher(self) -> Path:
        return self.home / ".local" / "bin" / "deskawake"

    @property
    def service(self) -> Path:
        return (
            self.data
            / "dbus-1"
            / "services"
            / "br.com.manivasoftware.DeskAwake.service"
        )

    @property
    def desktop(self) -> Path:
        return (
            self.data
            / "applications"
            / "br.com.manivasoftware.DeskAwake.desktop"
        )

    @property
    def metainfo(self) -> Path:
        return (
            self.data
            / "metainfo"
            / "br.com.manivasoftware.DeskAwake.metainfo.xml"
        )

    @property
    def icon(self) -> Path:
        return (
            self.data
            / "icons"
            / "hicolor"
            / "scalable"
            / "apps"
            / "br.com.manivasoftware.DeskAwake.svg"
        )

    @property
    def autostart(self) -> Path:
        return self.home / ".config" / "autostart"

    @property
    def launcher_launch(self) -> Path:
        return self.home / ".local" / "bin" / "deskawake-launch"

    @property
    def plasmoid(self) -> Path:
        return (
            self.data
            / "plasma"
            / "plasmoids"
            / "br.com.manivasoftware.deskawake"
        )

    def run(
        self,
        script: str,
        *args: str,
        env_extra: dict[str, str] | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [str(REPO_ROOT / script), *args],
            cwd=cwd or REPO_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
        )

    def _calls(self, path: Path) -> list[list[str]]:
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def kpkg_calls(self) -> list[list[str]]:
        return self._calls(self.kpkg_log)

    def gdbus_calls(self) -> list[list[str]]:
        return self._calls(self.gdbus_log)

    def read_owners(self) -> dict[str, int | None]:
        try:
            return json.loads(self.gdbus_state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def set_owner(self, name: str, pid: int) -> None:
        owners = self.read_owners()
        owners[name] = pid
        self.gdbus_state.write_text(json.dumps(owners), encoding="utf-8")

    def snapshot(self) -> dict[str, tuple[int, bytes]]:
        return _snapshot(self.home, self.data)


@pytest.fixture
def sandbox(tmp_path: Path) -> Sandbox:
    home = tmp_path / "home"
    data = tmp_path / "data"
    bin_dir = tmp_path / "bin"
    for directory in (home, data, bin_dir):
        directory.mkdir()

    env = dict(os.environ)
    for name in (
        "XDG_CURRENT_DESKTOP",
        "XDG_SESSION_TYPE",
        "WAYLAND_DISPLAY",
        "KPKG_TOOL",
        "KPKG_FAIL",
        "GDBUS_QUIT_NOOP",
        "KPKG_LOG",
        "GDBUS_LOG",
        "GDBUS_STATE",
        "XDG_CONFIG_HOME",
        "XDG_STATE_HOME",
    ):
        env.pop(name, None)

    env.update(
        HOME=str(home),
        XDG_DATA_HOME=str(data),
        PATH=f"{bin_dir}:{env.get('PATH', '')}",
        KPKG_LOG=str(tmp_path / "kpackagetool6.log"),
        GDBUS_LOG=str(tmp_path / "gdbus.log"),
        GDBUS_STATE=str(tmp_path / "gdbus-state.json"),
    )
    (tmp_path / "gdbus-state.json").write_text("{}", encoding="utf-8")
    real_python = shutil.which("python3")
    assert real_python is not None
    _write_executable(
        bin_dir / "python3", FAKE_PYTHON.format(real_python=real_python)
    )
    _write_executable(bin_dir / "systemd-inhibit", FAKE_SYSTEMD_INHIBIT)
    _write_executable(bin_dir / "kpackagetool6", FAKE_KPKG)
    _write_executable(bin_dir / "msgfmt", FAKE_MSGFMT)
    _write_executable(bin_dir / "gdbus", FAKE_GDBUS)

    return Sandbox(tmp_path, env)


def test_sandbox_is_isolated(sandbox: Sandbox):
    assert Path(sandbox.env["HOME"]) == sandbox.home
    assert Path(sandbox.env["XDG_DATA_HOME"]) == sandbox.data
    assert sandbox.env["PATH"].split(":")[0] == str(sandbox.bin)

    for name in ("python3", "systemd-inhibit", "kpackagetool6", "gdbus"):
        fake = sandbox.bin / name
        assert fake.is_file()
        assert os.access(fake, os.X_OK)


def _install_verify_fakes(sandbox: Sandbox) -> None:
    state = sandbox.root / "verify-state"
    deskawake = sandbox.share / "bin" / "deskawake"
    deskawake.parent.mkdir(parents=True, exist_ok=True)
    _write_executable(
        deskawake,
        f"""\
        #!/bin/sh
        state="{state}"
        case "$1" in
            on)
                printf on >"$state"
                printf 'on\\n'
                ;;
            off)
                printf off >"$state"
                printf 'off\\n'
                ;;
            status)
                if [ "$(cat "$state" 2>/dev/null)" = "on" ]; then
                    printf 'on\\n'
                    exit 0
                fi
                printf 'off\\n'
                exit 1
                ;;
        esac
        """,
    )

    service = sandbox.service
    service.parent.mkdir(parents=True, exist_ok=True)
    service.write_text(
        "[D-BUS Service]\nName=br.com.manivasoftware.DeskAwake\nExec=/bin/true\n",
        encoding="utf-8",
    )
    _write_executable(
        sandbox.share / "bin" / "deskawake-launch",
        "#!/bin/sh\nexit 0\n",
    )

    _write_executable(
        sandbox.bin / "gdbus",
        f"""\
        #!/bin/sh
        if [ "$(cat "{state}" 2>/dev/null)" = "on" ]; then
            printf '%s\\n' '(["Application=deskawake; Since=0; Reason=DeskAwake active;"],)'
            exit 0
        fi
        exit 1
        """,
    )
    _write_executable(
        sandbox.bin / "systemd-inhibit",
        f"""\
        #!/bin/sh
        if [ "$1" = "--list" ] && [ "$(cat "{state}" 2>/dev/null)" = "on" ]; then
            printf '%s\\n' 'DeskAwake ... DeskAwake active ... block'
        fi
        exit 0
        """,
    )
    _write_executable(
        sandbox.bin / "mate-screensaver-command",
        f"""\
        #!/bin/sh
        if [ "$(cat "{state}" 2>/dev/null)" = "on" ]; then
            printf '%s\\n' 'The screensaver is being inhibited by:' 'Application=deskawake; Reason=DeskAwake active;'
        else
            printf '%s\\n' 'The screensaver is not inhibited'
        fi
        """,
    )


def test_verify_reports_failure_when_off_query_fails(sandbox: Sandbox):
    _install_verify_fakes(sandbox)

    result = sandbox.run(
        "verify.sh",
        env_extra={"XDG_CURRENT_DESKTOP": "MATE"},
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "[ok] GetInhibitors contém deskawake" in result.stdout
    assert "[falha] GetInhibitors inacessível após o OFF" in result.stdout
    assert "[ok] GetInhibitors liberou deskawake" not in result.stdout


def test_verify_retries_systemd_inhibit_until_registered(sandbox: Sandbox):
    _install_verify_fakes(sandbox)
    state = sandbox.root / "verify-state"
    counter = sandbox.root / "systemd-inhibit-count"
    _write_executable(
        sandbox.bin / "systemd-inhibit",
        f"""\
        #!/bin/sh
        if [ "$1" = "--list" ]; then
            count=$(cat "{counter}" 2>/dev/null || printf 0)
            count=$((count + 1))
            printf '%s' "$count" >"{counter}"
            if [ "$count" -le 2 ]; then
                exit 0
            fi
            if [ "$(cat "{state}" 2>/dev/null)" = "on" ]; then
                printf '%s\\n' 'DeskAwake ... DeskAwake active ... block'
            fi
        fi
        exit 0
        """,
    )

    result = sandbox.run("verify.sh")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[ok] systemd-inhibit contém DeskAwake" in result.stdout


# --- install.sh ---------------------------------------------------------------


def test_install_only_mate_copies_code(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    assert (sandbox.share / "core").is_dir()
    assert (sandbox.share / "ui_gtk").is_dir()
    assert (sandbox.share / "assets").is_dir()
    assert not (sandbox.share / "data").exists()
    assert (
        sandbox.share / "locale" / "pt_BR" / "LC_MESSAGES" / "deskawake.mo"
    ).is_file()

    binary = sandbox.share / "bin" / "deskawake"
    launch = sandbox.share / "bin" / "deskawake-launch"
    assert binary.is_file()
    assert launch.is_file()
    assert stat.S_IMODE(binary.stat().st_mode) == 0o755
    assert stat.S_IMODE(launch.stat().st_mode) == 0o755
    assert sandbox.launcher_launch.is_file()
    assert sandbox.desktop.is_file()
    assert sandbox.metainfo.is_file()
    assert sandbox.icon.is_file()
    assert not sandbox.autostart.exists()


def test_install_only_mate_renders_files(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    exec_path = sandbox.share / "bin" / "deskawake"

    launcher = sandbox.launcher
    assert launcher.is_file()
    assert stat.S_IMODE(launcher.stat().st_mode) == 0o755
    launcher_text = launcher.read_text(encoding="utf-8")
    assert launcher_text.startswith("#!/bin/sh")
    assert str(exec_path) in launcher_text
    assert "@EXEC@" not in launcher_text

    service = sandbox.service
    assert service.is_file()
    assert stat.S_IMODE(service.stat().st_mode) == 0o644
    service_text = service.read_text(encoding="utf-8")
    assert f"Exec={exec_path} daemon" in service_text
    assert "@EXEC@" not in service_text

    assert not sandbox.autostart.exists()

    desktop_text = sandbox.desktop.read_text(encoding="utf-8")
    launch_path = sandbox.share / "bin" / "deskawake-launch"
    assert f"Exec={launch_path}" in desktop_text
    assert "@EXEC@" not in desktop_text


def test_install_only_mate_does_not_call_kpackagetool6(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    assert sandbox.kpkg_calls() == []


def test_install_only_mate_is_idempotent(sandbox: Sandbox):
    first = sandbox.run("install.sh", "--only-mate")
    assert first.returncode == 0, first.stderr
    before = sandbox.snapshot()

    second = sandbox.run("install.sh", "--only-mate")
    assert second.returncode == 0, second.stderr
    assert sandbox.snapshot() == before

    leftovers = [
        path
        for path in sandbox.root.rglob("*")
        if path.is_file()
        and (".new." in path.name or path.name.endswith(".tmp"))
    ]
    assert leftovers == []


def test_install_removes_legacy_autostart_and_keeps_new(sandbox: Sandbox):
    autostart = sandbox.autostart
    autostart.mkdir(parents=True)
    legacy_daemon = autostart / "deskawake-daemon.desktop"
    legacy_widget = autostart / "deskawake-widget.desktop"
    legacy_daemon.write_text(
        f"[Desktop Entry]\nExec={sandbox.share}/bin/deskawake daemon\n",
        encoding="utf-8",
    )
    legacy_widget.write_text(
        f"[Desktop Entry]\nExec={sandbox.share}/bin/deskawake ui\n",
        encoding="utf-8",
    )

    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    assert not legacy_daemon.exists()
    assert not legacy_widget.exists()

    new_daemon = autostart / "deskawake-daemon.desktop"
    new_widget = autostart / "deskawake-widget.desktop"
    new_daemon.write_text(
        f"[Desktop Entry]\nExec={sandbox.share}/bin/deskawake-launch "
        "--daemon-only\n",
        encoding="utf-8",
    )
    new_widget.write_text(
        f"[Desktop Entry]\nExec={sandbox.share}/bin/deskawake-launch\n",
        encoding="utf-8",
    )

    second = sandbox.run("install.sh", "--only-mate")

    assert second.returncode == 0, second.stderr
    assert new_daemon.exists()
    assert new_widget.exists()


def test_install_does_not_stop_daemon(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    assert all("Quit" not in call for call in sandbox.gdbus_calls())


def test_install_only_kde_with_tool_installs_daemon_and_plasmoid(
    sandbox: Sandbox,
):
    result = sandbox.run("install.sh", "--only-kde")

    assert result.returncode == 0, result.stderr
    assert (sandbox.share / "core").is_dir()
    assert (sandbox.share / "bin" / "deskawake").is_file()
    assert (sandbox.share / "bin" / "deskawake-launch").is_file()
    assert not (sandbox.share / "ui_gtk").exists()
    assert (sandbox.share / "assets").is_dir()
    assert sandbox.service.is_file()
    assert not sandbox.autostart.exists()
    assert sandbox.desktop.is_file()
    assert (sandbox.plasmoid / "metadata.json").is_file()
    assert (
        sandbox.plasmoid
        / "contents"
        / "locale"
        / "pt_BR"
        / "LC_MESSAGES"
        / "plasma_applet_br.com.manivasoftware.deskawake.mo"
    ).is_file()

    calls = sandbox.kpkg_calls()
    assert any(call[:3] == ["-t", "Plasma/Applet", "-i"] for call in calls)


def test_install_explicit_flag_wins_over_desktop(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--only-mate",
        env_extra={"XDG_CURRENT_DESKTOP": "KDE"},
    )

    assert result.returncode == 0, result.stderr
    assert (sandbox.share / "ui_gtk").is_dir()
    assert not sandbox.plasmoid.exists()


def test_install_all_with_tool_installs_and_upgrades_plasmoid(
    sandbox: Sandbox,
):
    first = sandbox.run("install.sh", "--all")
    assert first.returncode == 0, first.stderr
    first_calls = sandbox.kpkg_calls()
    assert any(
        call[:3] == ["-t", "Plasma/Applet", "-i"] for call in first_calls
    )
    assert (sandbox.plasmoid / "metadata.json").is_file()

    second = sandbox.run("install.sh", "--all")
    assert second.returncode == 0, second.stderr
    second_calls = sandbox.kpkg_calls()[len(first_calls) :]
    assert any(
        call[:3] == ["-t", "Plasma/Applet", "-u"] for call in second_calls
    )


def test_install_all_without_tool_degrades_with_warning(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--all",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 0
    assert "KDE indisponível: kpackagetool6 ausente" in result.stdout
    assert (sandbox.share / "core").is_dir()
    assert (sandbox.share / "ui_gtk").is_dir()
    assert not sandbox.plasmoid.exists()


def test_install_only_kde_without_tool_fails_without_copying(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--only-kde",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 1
    assert (
        "alvo KDE indisponível: kpackagetool6 ausente"
        in result.stdout + result.stderr
    )
    assert not sandbox.share.exists()


def test_install_auto_detects_mate(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        env_extra={"XDG_CURRENT_DESKTOP": "MATE"},
    )

    assert result.returncode == 0, result.stderr
    assert (sandbox.share / "ui_gtk").is_dir()
    assert not sandbox.plasmoid.exists()


def test_install_auto_detects_kde(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        env_extra={"XDG_CURRENT_DESKTOP": "KDE"},
    )

    assert result.returncode == 0, result.stderr
    assert not (sandbox.share / "ui_gtk").exists()
    assert (sandbox.plasmoid / "metadata.json").is_file()


def test_install_unknown_desktop_exits_2(sandbox: Sandbox):
    result = sandbox.run("install.sh")

    assert result.returncode == 2
    assert not sandbox.share.exists()


def test_install_all_unknown_desktop_installs_all(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--all")

    assert result.returncode == 0, result.stderr
    assert (sandbox.share / "ui_gtk").is_dir()
    assert (sandbox.plasmoid / "metadata.json").is_file()


def test_install_rejects_conflicting_flags(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--all", "--only-kde")

    assert result.returncode == 2
    assert not sandbox.share.exists()


def test_install_rejects_unknown_flag(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--wat")

    assert result.returncode == 2
    assert not sandbox.share.exists()


def test_uninstall_rejects_relative_xdg_state_home(sandbox: Sandbox):
    workdir = sandbox.root / "cwd"
    workdir.mkdir()

    result = sandbox.run(
        "uninstall.sh",
        env_extra={"XDG_STATE_HOME": "relative"},
        cwd=workdir,
    )

    assert result.returncode == 2
    assert "XDG_STATE_HOME" in result.stderr
    assert "caminho absoluto obrigatório" in result.stderr
    assert list(workdir.iterdir()) == []


def test_scripts_reject_relative_xdg_data_home(sandbox: Sandbox):
    workdir = sandbox.root / "cwd"
    workdir.mkdir()

    for script in ("install.sh", "uninstall.sh", "verify.sh"):
        result = sandbox.run(
            script,
            env_extra={"XDG_DATA_HOME": "relative"},
            cwd=workdir,
        )

        assert result.returncode == 2, script
        assert "XDG_DATA_HOME" in result.stderr
        assert "caminho absoluto obrigatório" in result.stderr
        assert list(workdir.iterdir()) == [], script


def test_scripts_reject_invalid_home(sandbox: Sandbox):
    workdir = sandbox.root / "cwd"
    workdir.mkdir()

    for script in ("install.sh", "uninstall.sh", "verify.sh"):
        for home in ("", "relative"):
            result = sandbox.run(
                script,
                env_extra={"HOME": home},
                cwd=workdir,
            )

            assert result.returncode == 2, (script, home)
            assert "HOME" in result.stderr
            assert "caminho absoluto obrigatório" in result.stderr
            assert list(workdir.iterdir()) == [], (script, home)

            help_result = sandbox.run(
                script,
                "--help",
                env_extra={"HOME": home},
                cwd=workdir,
            )
            assert help_result.returncode == 0, (script, home)


def test_installer_launcher_quotes_shell_specials(sandbox: Sandbox):
    data = sandbox.root / "data$HOME`id`"
    data.mkdir()

    result = sandbox.run(
        "install.sh",
        "--only-kde",
        env_extra={"XDG_DATA_HOME": str(data)},
    )

    assert result.returncode == 0, result.stderr
    launcher = sandbox.launcher
    text = launcher.read_text(encoding="utf-8")
    assert "$HOME" in text
    assert "`id`" in text

    run = subprocess.run(
        [str(launcher), "--help"],
        cwd=sandbox.root,
        env=dict(sandbox.env, XDG_DATA_HOME=str(data)),
        text=True,
        capture_output=True,
        timeout=60,
    )

    assert run.returncode == 0, run.stderr
    assert "usage: deskawake" in run.stdout


def test_install_renders_paths_with_sed_specials(sandbox: Sandbox):
    data = sandbox.root / "data&pipe|back\\slash"
    data.mkdir()

    result = sandbox.run(
        "install.sh",
        "--only-mate",
        env_extra={"XDG_DATA_HOME": str(data)},
    )

    assert result.returncode == 0, result.stderr
    exec_path = data / "deskawake" / "bin" / "deskawake"
    service = (
        data
        / "dbus-1"
        / "services"
        / "br.com.manivasoftware.DeskAwake.service"
    ).read_text(encoding="utf-8")
    assert f"Exec={exec_path} daemon" in service
    assert "@EXEC@" not in service


def test_uninstall_does_not_follow_final_symlinks(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--only-mate").returncode == 0

    canary = sandbox.root / "canary"
    for name in ("share", "state", "config"):
        (canary / name).mkdir(parents=True)
        (canary / name / "keep.txt").write_text(name, encoding="utf-8")

    shutil.rmtree(sandbox.share)
    sandbox.share.symlink_to(canary / "share")

    state_dir = sandbox.home / ".local" / "state" / "deskawake"
    state_dir.mkdir(parents=True)
    shutil.rmtree(state_dir)
    state_dir.symlink_to(canary / "state")

    config_dir = sandbox.home / ".config" / "deskawake"
    config_dir.mkdir(parents=True)
    shutil.rmtree(config_dir)
    config_dir.symlink_to(canary / "config")

    result = sandbox.run("uninstall.sh", "--purge")

    assert result.returncode == 0, result.stderr
    assert not sandbox.share.exists()
    assert not state_dir.exists()
    assert not config_dir.exists()
    for name in ("share", "state", "config"):
        assert (canary / name / "keep.txt").read_text(encoding="utf-8") == name


def test_install_deps_output_has_no_sudo(sandbox: Sandbox):
    result = sandbox.run("install.sh", "--install-deps")

    assert result.returncode == 0, result.stderr
    for block in (
        "Dependências obrigatórias (runtime):",
        "KDE (necessário apenas para o Plasmoid):",
        "Opcional (fonte Inter):",
        "Verificação:",
    ):
        assert block in result.stdout
    assert "sudo" not in result.stdout.lower()


def test_install_deps_only_kde_without_tool_exits_1(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--install-deps",
        "--only-kde",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 1


def test_install_deps_all_exits_0(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--install-deps",
        "--all",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 0


def test_install_deps_all_with_system_package_only_diagnoses(sandbox: Sandbox):
    _write_executable(
        sandbox.bin / "dpkg-query",
        """\
        #!/bin/sh
        printf 'install ok installed\\n'
        """,
    )

    result = sandbox.run(
        "install.sh",
        "--install-deps",
        "--all",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 0, result.stderr
    assert "Dependências obrigatórias (runtime):" in result.stdout
    assert not sandbox.share.exists()
    assert not sandbox.launcher.exists()


def test_install_handles_home_with_spaces(sandbox: Sandbox):
    home = sandbox.root / "home with space"
    data = sandbox.root / "data with space"
    home.mkdir()
    data.mkdir()

    result = sandbox.run(
        "install.sh",
        "--only-mate",
        env_extra={"HOME": str(home), "XDG_DATA_HOME": str(data)},
    )

    assert result.returncode == 0, result.stderr
    share = data / "deskawake"
    binary = share / "bin" / "deskawake"
    exec_path = f'"{binary}"'
    service = (
        data
        / "dbus-1"
        / "services"
        / "br.com.manivasoftware.DeskAwake.service"
    ).read_text(encoding="utf-8")
    assert f"Exec={exec_path} daemon" in service

    launch_binary = share / "bin" / "deskawake-launch"
    desktop = (
        data
        / "applications"
        / "br.com.manivasoftware.DeskAwake.desktop"
    ).read_text(encoding="utf-8")
    assert f'Exec="{launch_binary}"' in desktop
    assert not (home / ".config" / "autostart").exists()

    launcher = (home / ".local" / "bin" / "deskawake").read_text(
        encoding="utf-8"
    )
    assert f"exec '{binary}' \"$@\"" in launcher


def test_install_all_plasmoid_failure_exits_1(sandbox: Sandbox):
    result = sandbox.run(
        "install.sh",
        "--all",
        env_extra={"KPKG_FAIL": "1"},
    )

    assert result.returncode == 1


# --- uninstall.sh -------------------------------------------------------------


def test_uninstall_removes_everything_and_preserves_config(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--only-mate").returncode == 0

    config = sandbox.home / ".config" / "deskawake" / "config.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text("{}", encoding="utf-8")
    state = sandbox.home / ".local" / "state" / "deskawake" / "daemon.log"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("log\n", encoding="utf-8")

    result = sandbox.run("uninstall.sh")

    assert result.returncode == 0, result.stderr
    assert not sandbox.share.exists()
    assert not sandbox.launcher.exists()
    assert not sandbox.launcher_launch.exists()
    assert not sandbox.service.exists()
    assert not sandbox.desktop.exists()
    assert not sandbox.metainfo.exists()
    assert not sandbox.icon.exists()
    assert not (sandbox.autostart / "deskawake-daemon.desktop").exists()
    assert not (sandbox.autostart / "deskawake-widget.desktop").exists()
    assert state.is_file()
    assert config.is_file()


def test_uninstall_is_idempotent(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--only-mate").returncode == 0

    first = sandbox.run("uninstall.sh")
    assert first.returncode == 0, first.stderr
    after_first = sandbox.snapshot()

    second = sandbox.run("uninstall.sh")
    assert second.returncode == 0, second.stderr
    assert sandbox.snapshot() == after_first


def test_uninstall_purge_removes_config_and_state(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--only-mate").returncode == 0
    config_dir = sandbox.home / ".config" / "deskawake"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "config.json").write_text("{}", encoding="utf-8")
    state_dir = sandbox.home / ".local" / "state" / "deskawake"
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "daemon.log").write_text("log\n", encoding="utf-8")

    result = sandbox.run("uninstall.sh", "--purge")

    assert result.returncode == 0, result.stderr
    assert not config_dir.exists()
    assert not state_dir.exists()


def test_uninstall_removes_legacy_service(sandbox: Sandbox):
    legacy = (
        sandbox.data
        / "dbus-1"
        / "services"
        / "org.local.DeskAwake.service"
    )
    legacy.parent.mkdir(parents=True)
    legacy.write_text("[D-BUS Service]\n", encoding="utf-8")

    result = sandbox.run("uninstall.sh")

    assert result.returncode == 0, result.stderr
    assert not legacy.exists()


def test_uninstall_stops_daemon_by_quit(sandbox: Sandbox):
    sandbox.set_owner("br.com.manivasoftware.DeskAwake", 12345)

    result = sandbox.run("uninstall.sh")

    assert result.returncode == 0, result.stderr
    assert any(
        any("Quit" in argument for argument in call)
        for call in sandbox.gdbus_calls()
    )
    assert sandbox.read_owners().get("br.com.manivasoftware.DeskAwake") is None


def test_uninstall_falls_back_to_pid(sandbox: Sandbox):
    process = subprocess.Popen(["sleep", "60"])
    try:
        sandbox.set_owner("br.com.manivasoftware.DeskAwake", process.pid)

        result = sandbox.run(
            "uninstall.sh",
            env_extra={"GDBUS_QUIT_NOOP": "1"},
        )

        assert result.returncode == 0, result.stderr
        deadline = time.monotonic() + 3
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert process.poll() is not None
        assert any(
            any("GetConnectionUnixProcessID" in argument for argument in call)
            for call in sandbox.gdbus_calls()
        )
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_uninstall_stops_ui_widget(sandbox: Sandbox):
    process = subprocess.Popen(["sleep", "60"])
    try:
        sandbox.set_owner("br.com.manivasoftware.DeskAwake.Ui", process.pid)

        result = sandbox.run("uninstall.sh")

        assert result.returncode == 0, result.stderr
        deadline = time.monotonic() + 3
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_uninstall_removes_plasmoid_with_tool(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--all").returncode == 0
    assert (sandbox.plasmoid / "metadata.json").is_file()

    result = sandbox.run("uninstall.sh")

    assert result.returncode == 0, result.stderr
    assert not sandbox.plasmoid.exists()
    calls = sandbox.kpkg_calls()
    assert any(
        call[:3] == ["-t", "Plasma/Applet", "-r"] for call in calls
    )


def test_uninstall_removes_plasmoid_without_tool(sandbox: Sandbox):
    sandbox.plasmoid.mkdir(parents=True)
    (sandbox.plasmoid / "metadata.json").write_text("{}", encoding="utf-8")

    result = sandbox.run(
        "uninstall.sh",
        env_extra={"KPKG_TOOL": "__missing__"},
    )

    assert result.returncode == 0, result.stderr
    assert not sandbox.plasmoid.exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignora permissões de diretório")
def test_uninstall_continues_after_plasmoid_failure(sandbox: Sandbox):
    assert sandbox.run("install.sh", "--only-mate").returncode == 0
    sandbox.plasmoid.mkdir(parents=True)
    (sandbox.plasmoid / "metadata.json").write_text("{}", encoding="utf-8")

    parent = sandbox.plasmoid.parent
    parent.chmod(0o555)
    try:
        result = sandbox.run(
            "uninstall.sh",
            env_extra={"KPKG_TOOL": "__missing__"},
        )
    finally:
        parent.chmod(0o755)
        shutil.rmtree(sandbox.plasmoid, ignore_errors=True)

    assert result.returncode == 1
    assert "não foi possível remover o Plasmoid" in result.stdout
    assert "remoção do Plasmoid falhou" in result.stdout
    assert not sandbox.share.exists()
    assert not sandbox.launcher.exists()
    assert not sandbox.service.exists()
    assert not (sandbox.autostart / "deskawake-daemon.desktop").exists()


def test_uninstall_rejects_unknown_flag(sandbox: Sandbox):
    result = sandbox.run("uninstall.sh", "--wat")

    assert result.returncode == 2


def test_upgrade_from_010_removes_legacy_paths_and_preserves_state(
    sandbox: Sandbox,
):
    legacy_service = (
        sandbox.data
        / "dbus-1"
        / "services"
        / "org.local.DeskAwake.service"
    )
    legacy_service.parent.mkdir(parents=True, exist_ok=True)
    legacy_service.write_text(
        "[D-BUS Service]\nName=org.local.DeskAwake\n",
        encoding="utf-8",
    )
    legacy_plasmoid = (
        sandbox.data / "plasma" / "plasmoids" / "org.local.deskawake"
    )
    legacy_plasmoid.mkdir(parents=True)
    (legacy_plasmoid / "metadata.json").write_text("{}", encoding="utf-8")

    config = sandbox.home / ".config" / "deskawake" / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text('{"version": 1, "theme": "dark"}', encoding="utf-8")
    state = sandbox.home / ".local" / "state" / "deskawake" / "daemon.log"
    state.parent.mkdir(parents=True)
    state.write_text("log\n", encoding="utf-8")

    result = sandbox.run("install.sh", "--only-mate")

    assert result.returncode == 0, result.stderr
    assert not legacy_service.exists()
    assert not legacy_plasmoid.exists()
    assert config.read_text(encoding="utf-8") == '{"version": 1, "theme": "dark"}'
    assert state.read_text(encoding="utf-8") == "log\n"
