from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from core.onboarding import (
    ACTION_NONE,
    ACTION_NOTIFY_GALLERY,
    ACTION_NOTIFY_INSTALL_APPLET,
    BUTTON_DISMISS,
    BUTTON_OPEN_GALLERY,
    NOTIFY_KEY_APPLET,
    NOTIFY_KEY_GALLERY,
    PROMPT_KEY_WIDGET_AUTOSTART,
    NotificationSpec,
    OnboardingPlan,
    is_kde_desktop,
    is_mate_desktop,
    is_notification_seen,
    is_prompted,
    load_seen_notifications,
    mark_prompted,
    notification_flag_path,
    plan_launch_onboarding,
    prompt_flag_path,
    should_prompt_autostart,
)


@pytest.fixture(autouse=True)
def _force_english(monkeypatch):
    # Os textos-fonte são ingleses; o catálogo pt-BR é validado à parte.
    monkeypatch.setenv("LANGUAGE", "C")


@pytest.mark.parametrize(
    "desktop", ["KDE", "kde", "plasma", "Plasma", "ubuntu:KDE", "KDE:Plasma"]
)
def test_is_kde_desktop(desktop):
    assert is_kde_desktop(desktop) is True


@pytest.mark.parametrize("desktop", ["MATE", "GNOME", "X-Cinnamon", "XFCE", ""])
def test_is_kde_desktop_rejects_others(desktop):
    assert is_kde_desktop(desktop) is False


@pytest.mark.parametrize("desktop", ["MATE", "mate", "ubuntu:MATE", "MATE:X11"])
def test_is_mate_desktop(desktop):
    assert is_mate_desktop(desktop) is True


@pytest.mark.parametrize("desktop", ["KDE", "plasma", "GNOME", "X-Cinnamon", ""])
def test_is_mate_desktop_rejects_others(desktop):
    assert is_mate_desktop(desktop) is False


GALLERY_SPEC = NotificationSpec(
    key=NOTIFY_KEY_GALLERY,
    title="Add DeskAwake to your panel",
    body=(
        "The daemon and the applet are already installed. Open the widget "
        "gallery and add DeskAwake to control the screen awake state."
    ),
    primary_label="Open gallery",
    primary_action=BUTTON_OPEN_GALLERY,
    dismiss_label="Not now",
    dismiss_action=BUTTON_DISMISS,
)


@pytest.mark.parametrize(
    ("desktop", "applet_present", "seen"),
    [
        ("KDE", False, ()),
        ("KDE", None, ()),
        ("kde", False, ()),
        ("plasma", None, ()),
        ("KDE", False, (NOTIFY_KEY_APPLET,)),
    ],
)
def test_plan_launch_onboarding_notifies_gallery(desktop, applet_present, seen):
    result = plan_launch_onboarding(
        desktop=desktop,
        flatpak=False,
        daemon_only=False,
        daemon_present=False,
        applet_present=applet_present,
        seen_notifications=seen,
    )

    assert result.action == ACTION_NOTIFY_GALLERY


@pytest.mark.parametrize(
    ("applet_present", "seen"),
    [(None, ()), (True, ()), (False, ()), (None, (NOTIFY_KEY_GALLERY,))],
)
def test_plan_launch_onboarding_notifies_install_applet(applet_present, seen):
    result = plan_launch_onboarding(
        desktop="KDE",
        flatpak=True,
        daemon_only=False,
        daemon_present=False,
        applet_present=applet_present,
        seen_notifications=seen,
    )

    assert result.action == ACTION_NOTIFY_INSTALL_APPLET


@pytest.mark.parametrize("desktop", ["KDE", "kde", "plasma"])
def test_plan_applet_present_suppresses_gallery_notification(desktop):
    result = plan_launch_onboarding(
        desktop=desktop,
        flatpak=False,
        daemon_only=False,
        daemon_present=False,
        applet_present=True,
    )

    assert result == OnboardingPlan(action=ACTION_NONE)


@pytest.mark.parametrize(
    ("desktop", "flatpak", "daemon_only", "daemon_present", "applet_present", "seen"),
    [
        ("KDE", False, True, False, False, ()),
        ("MATE", True, True, False, False, ()),
        ("KDE", False, False, True, False, ()),
        ("KDE", True, False, True, None, ()),
        ("MATE", False, False, False, None, ()),
        ("MATE", True, False, False, False, ()),
        ("GNOME", True, False, False, None, ()),
        ("KDE", True, False, False, None, (NOTIFY_KEY_APPLET,)),
        ("KDE", False, False, False, True, ()),
        ("KDE", False, False, False, False, (NOTIFY_KEY_GALLERY,)),
    ],
)
def test_plan_launch_onboarding_none(
    desktop, flatpak, daemon_only, daemon_present, applet_present, seen
):
    result = plan_launch_onboarding(
        desktop=desktop,
        flatpak=flatpak,
        daemon_only=daemon_only,
        daemon_present=daemon_present,
        applet_present=applet_present,
        seen_notifications=seen,
    )

    assert result == OnboardingPlan(action=ACTION_NONE)
    assert result.notification is None


def test_gallery_notification_spec_texts():
    result = plan_launch_onboarding(
        desktop="KDE",
        flatpak=False,
        daemon_only=False,
        daemon_present=False,
        applet_present=False,
    )

    spec = result.notification
    assert spec is not None
    assert spec.key == "plasmoid-gallery"
    assert spec.title == "Add DeskAwake to your panel"
    assert spec.body == (
        "The daemon and the applet are already installed. Open the widget "
        "gallery and add DeskAwake to control the screen awake state."
    )
    assert spec.primary_label == "Open gallery"
    assert spec.primary_action == "open-gallery"
    assert spec.dismiss_label == "Not now"
    assert spec.dismiss_action == "not-now"


def test_applet_notification_spec_texts():
    result = plan_launch_onboarding(
        desktop="KDE",
        flatpak=True,
        daemon_only=False,
        daemon_present=False,
        applet_present=None,
    )

    spec = result.notification
    assert spec is not None
    assert spec.key == "plasmoid-hint"
    assert spec.title == "DeskAwake is running"
    assert spec.body == (
        "The daemon is already active. To control it from Plasma, install "
        "the DeskAwake applet from the KDE Store and add it to your panel. "
        "The applet also lets you enable start at login."
    )
    assert spec.primary_label == "How to install the applet"
    assert spec.primary_action == "open-instructions"
    assert spec.dismiss_label == "Not now"
    assert spec.dismiss_action == "not-now"


def test_notification_spec_is_frozen():
    with pytest.raises(FrozenInstanceError):
        GALLERY_SPEC.title = "outro"


@pytest.mark.parametrize(
    ("desktop", "daemon_present", "autostart_enabled", "already_prompted", "expected"),
    [
        ("MATE", True, False, False, True),
        ("mate", True, False, False, True),
        ("ubuntu:MATE", True, False, False, True),
        ("MATE", True, True, False, False),
        ("MATE", True, False, True, False),
        ("MATE", True, True, True, False),
        ("MATE", False, False, False, False),
        ("MATE", False, True, False, False),
        ("KDE", True, False, False, False),
        ("GNOME", True, False, False, False),
        ("", True, False, False, False),
    ],
)
def test_should_prompt_autostart(
    desktop, daemon_present, autostart_enabled, already_prompted, expected
):
    assert (
        should_prompt_autostart(
            desktop=desktop,
            daemon_present=daemon_present,
            autostart_enabled=autostart_enabled,
            already_prompted=already_prompted,
        )
        is expected
    )


def test_notification_flag_path_uses_state_dir(tmp_path):
    assert (
        notification_flag_path(NOTIFY_KEY_GALLERY, state_dir=tmp_path)
        == tmp_path / "plasmoid-gallery.notified"
    )


def test_prompt_flag_path_uses_state_dir(tmp_path):
    assert (
        prompt_flag_path(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=tmp_path)
        == tmp_path / "widget-autostart.prompted"
    )


def test_notification_flag_path_defaults_to_app_state_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))

    assert (
        notification_flag_path(NOTIFY_KEY_APPLET)
        == tmp_path / "deskawake" / "plasmoid-hint.notified"
    )


def test_prompt_flag_path_defaults_to_app_state_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))

    assert (
        prompt_flag_path(PROMPT_KEY_WIDGET_AUTOSTART)
        == tmp_path / "deskawake" / "widget-autostart.prompted"
    )


def test_is_notification_seen_false_when_flag_missing(tmp_path):
    assert is_notification_seen(NOTIFY_KEY_GALLERY, state_dir=tmp_path) is False


def test_is_notification_seen_true_when_flag_exists(tmp_path):
    (tmp_path / "plasmoid-gallery.notified").write_text("", encoding="utf-8")

    assert is_notification_seen(NOTIFY_KEY_GALLERY, state_dir=tmp_path) is True


def test_is_notification_seen_ignores_missing_directory(tmp_path):
    missing = tmp_path / "nao-existe"

    assert is_notification_seen(NOTIFY_KEY_GALLERY, state_dir=missing) is False


def test_load_seen_notifications_returns_keys(tmp_path):
    (tmp_path / "plasmoid-gallery.notified").write_text("", encoding="utf-8")
    (tmp_path / "plasmoid-hint.notified").write_text("", encoding="utf-8")
    (tmp_path / "widget-autostart.prompted").write_text("", encoding="utf-8")
    (tmp_path / "outro.txt").write_text("", encoding="utf-8")

    result = load_seen_notifications(state_dir=tmp_path)

    assert result == frozenset({"plasmoid-gallery", "plasmoid-hint"})


def test_load_seen_notifications_without_directory(tmp_path):
    assert load_seen_notifications(state_dir=tmp_path / "nao-existe") == frozenset()


def test_is_prompted_false_when_flag_missing(tmp_path):
    assert is_prompted(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=tmp_path) is False


def test_is_prompted_true_when_flag_exists(tmp_path):
    (tmp_path / "widget-autostart.prompted").write_text("", encoding="utf-8")

    assert is_prompted(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=tmp_path) is True


def test_mark_prompted_creates_directory_and_empty_flag(tmp_path):
    state_dir = tmp_path / "estado"

    result = mark_prompted(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=state_dir)

    flag = state_dir / "widget-autostart.prompted"
    assert result is True
    assert flag.is_file()
    assert flag.read_text(encoding="utf-8") == ""


def test_mark_prompted_is_idempotent(tmp_path):
    assert mark_prompted(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=tmp_path) is True
    assert mark_prompted(PROMPT_KEY_WIDGET_AUTOSTART, state_dir=tmp_path) is True
    assert (tmp_path / "widget-autostart.prompted").is_file()


def test_mark_prompted_oserror_returns_false_and_logs(
    tmp_path, caplog, monkeypatch
):
    # Um arquivo no lugar do diretório força OSError em mkdir().
    blocking_file = tmp_path / "estado"
    blocking_file.write_text("", encoding="utf-8")
    caplog.set_level("WARNING")
    logs = []
    monkeypatch.setattr(
        "core.onboarding.logger.warning",
        lambda message, *args: logs.append(message % args if args else message),
    )

    result = mark_prompted(
        PROMPT_KEY_WIDGET_AUTOSTART, state_dir=blocking_file / "sub"
    )

    assert result is False
    assert len(logs) == 1
    assert "flag" in logs[0].lower()
    assert "failed" in logs[0].lower()
