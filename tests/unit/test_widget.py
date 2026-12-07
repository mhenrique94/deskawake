from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from core import autostart, onboarding


@pytest.fixture(autouse=True)
def _isolate_ui_gtk():
    yield
    for name in [
        module
        for module in sys.modules
        if module == "ui_gtk" or module.startswith("ui_gtk.")
    ]:
        del sys.modules[name]


def _widget_module():
    import ui_gtk.widget as widget_module

    return widget_module


def _widget_class():
    from ui_gtk.widget import DeskAwakeWidget

    return DeskAwakeWidget


class FakeDialog:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.buttons = []
        self.secondary_text = ""
        self.default_response = None
        self.handlers = {}
        self.shown = False
        self.destroyed = False

    def format_secondary_text(self, text):
        self.secondary_text = text

    def add_button(self, label, response):
        self.buttons.append((label, response))

    def set_default_response(self, response):
        self.default_response = response

    def connect(self, signal, handler):
        self.handlers[signal] = handler

    def show_all(self):
        self.shown = True

    def destroy(self):
        self.destroyed = True


@pytest.fixture
def fake_gtk(monkeypatch):
    from gi.repository import Gtk

    module = _widget_module()
    namespace = SimpleNamespace(
        MessageDialog=FakeDialog,
        MessageType=Gtk.MessageType,
        ButtonsType=Gtk.ButtonsType,
        ResponseType=Gtk.ResponseType,
        main_quit=lambda: None,
    )
    monkeypatch.setattr(module, "Gtk", namespace)
    return namespace


@pytest.fixture
def widget_instance(monkeypatch, fake_gtk):
    widget = _widget_class().__new__(_widget_class())
    widget.window = None
    widget._autostart_dialog = None
    widget._autostart_prompt_shown_in_session = False
    widget._quitting = False
    widget.call_generation = 0
    widget.call_pending = False
    widget.spinner_source = 0
    widget.bus = None
    widget.state = "off"
    widget.last_error = ""
    monkeypatch.setattr(widget, "_apply_state", lambda state: None)
    monkeypatch.setattr(widget, "_request_last_error", lambda: None)
    return widget


def _track_onboarding(monkeypatch):
    calls = {"marked": [], "prompted": []}

    def mark_prompted(key, **kwargs):
        calls["marked"].append(key)
        return True

    def is_prompted(key, **kwargs):
        calls["prompted"].append(key)
        return False

    monkeypatch.setattr(onboarding, "mark_prompted", mark_prompted)
    monkeypatch.setattr(onboarding, "is_prompted", is_prompted)
    return calls


def test_sync_initial_state_queries_daemon(monkeypatch):
    widget = _widget_class().__new__(_widget_class())
    calls = []
    monkeypatch.setattr(widget, "_request_state", lambda: calls.append(True))

    widget._sync_initial_state()

    assert calls == [True]


def test_request_state_queries_even_without_owner(monkeypatch):
    widget = _widget_class().__new__(_widget_class())
    widget.call_generation = 0
    calls = []

    class Method:
        def __call__(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(widget, "_has_owner", lambda: False)
    monkeypatch.setattr(widget, "_proxy_method", lambda name: Method())

    widget._request_state()

    assert len(calls) == 1
    assert calls[0]["timeout"] == 2


def test_state_reply_triggers_autostart_prompt(monkeypatch, widget_instance):
    applied = []
    prompted = []
    monkeypatch.setattr(widget_instance, "_apply_state", applied.append)
    monkeypatch.setattr(
        widget_instance, "_maybe_prompt_autostart", lambda: prompted.append(True)
    )

    widget_instance._on_state_reply(0, "off")

    assert applied == ["off"]
    assert prompted == [True]


def test_state_reply_ignores_invalid_state(monkeypatch, widget_instance):
    prompted = []
    monkeypatch.setattr(
        widget_instance, "_maybe_prompt_autostart", lambda: prompted.append(True)
    )

    widget_instance._on_state_reply(0, "unknown")

    assert prompted == []


def test_maybe_prompt_autostart_shows_dialog_on_mate(
    monkeypatch, widget_instance
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "MATE")
    calls = _track_onboarding(monkeypatch)
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._maybe_prompt_autostart()

    dialog = widget_instance._autostart_dialog
    assert isinstance(dialog, FakeDialog)
    assert dialog.shown is True
    assert widget_instance._autostart_prompt_shown_in_session is True
    assert calls["prompted"] == [onboarding.PROMPT_KEY_WIDGET_AUTOSTART]
    assert calls["marked"] == []


def test_maybe_prompt_autostart_skips_outside_mate(
    monkeypatch, widget_instance
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    _track_onboarding(monkeypatch)
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._maybe_prompt_autostart()

    assert widget_instance._autostart_dialog is None
    assert widget_instance._autostart_prompt_shown_in_session is False


def test_maybe_prompt_autostart_skips_when_already_prompted(
    monkeypatch, widget_instance
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "MATE")
    monkeypatch.setattr(onboarding, "is_prompted", lambda key, **kwargs: True)
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._maybe_prompt_autostart()

    assert widget_instance._autostart_dialog is None


def test_maybe_prompt_autostart_marks_flag_when_already_enabled(
    monkeypatch, widget_instance
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "MATE")
    calls = _track_onboarding(monkeypatch)
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: True)

    widget_instance._maybe_prompt_autostart()
    widget_instance._maybe_prompt_autostart()

    assert widget_instance._autostart_dialog is None
    assert calls["marked"] == [onboarding.PROMPT_KEY_WIDGET_AUTOSTART]


def test_maybe_prompt_autostart_skips_when_dialog_is_open(
    monkeypatch, widget_instance
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "MATE")
    _track_onboarding(monkeypatch)
    widget_instance._autostart_dialog = FakeDialog()
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._maybe_prompt_autostart()

    assert widget_instance._autostart_prompt_shown_in_session is False


@pytest.mark.parametrize(
    "attribute", ["_autostart_prompt_shown_in_session", "_quitting"]
)
def test_maybe_prompt_autostart_skips_after_first_prompt(
    monkeypatch, widget_instance, attribute
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "MATE")
    _track_onboarding(monkeypatch)
    setattr(widget_instance, attribute, True)
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._maybe_prompt_autostart()

    assert widget_instance._autostart_dialog is None


def test_show_autostart_dialog_is_non_blocking(monkeypatch, widget_instance):
    monkeypatch.setattr(widget_instance, "_autostart_enabled", lambda: False)

    widget_instance._show_autostart_dialog()

    dialog = widget_instance._autostart_dialog
    assert dialog.shown is True
    assert dialog.kwargs["modal"] is False
    assert dialog.kwargs["message_type"] is not None
    assert dialog.default_response is None
    assert "response" in dialog.handlers
    labels = [label for label, _response in dialog.buttons]
    assert labels == ["Not now", "Yes, start"]


def test_autostart_dialog_ok_enables_and_marks(
    monkeypatch, widget_instance
):
    calls = _track_onboarding(monkeypatch)
    enabled = []
    monkeypatch.setattr(
        widget_instance, "_set_autostart", lambda value: enabled.append(value)
    )
    widget_instance._show_autostart_dialog()
    dialog = widget_instance._autostart_dialog

    widget_instance._on_autostart_dialog_response(dialog, _response_type().OK)

    assert enabled == [True]
    assert calls["marked"] == [onboarding.PROMPT_KEY_WIDGET_AUTOSTART]
    assert dialog.destroyed is True
    assert widget_instance._autostart_dialog is None


def _response_type():
    from gi.repository import Gtk

    return Gtk.ResponseType


@pytest.mark.parametrize("error", [autostart.AutostartError("x"), OSError("x")])
def test_autostart_dialog_ok_failure_keeps_prompt_unanswered(
    monkeypatch, widget_instance, error
):
    calls = _track_onboarding(monkeypatch)
    errors = []

    def fail(_enabled):
        raise error

    monkeypatch.setattr(widget_instance, "_set_autostart", fail)
    monkeypatch.setattr(widget_instance, "_show_autostart_error", errors.append)
    widget_instance._show_autostart_dialog()
    dialog = widget_instance._autostart_dialog

    widget_instance._on_autostart_dialog_response(dialog, _response_type().OK)

    assert calls["marked"] == []
    assert errors == [str(error)]
    assert dialog.destroyed is True
    assert widget_instance._autostart_dialog is None
    assert widget_instance._autostart_prompt_shown_in_session is False


@pytest.mark.parametrize("response", ["CANCEL", "DELETE_EVENT"])
def test_autostart_dialog_dismiss_marks_without_enabling(
    monkeypatch, widget_instance, response
):
    calls = _track_onboarding(monkeypatch)
    enabled = []
    monkeypatch.setattr(
        widget_instance, "_set_autostart", lambda value: enabled.append(value)
    )
    widget_instance._show_autostart_dialog()
    dialog = widget_instance._autostart_dialog

    widget_instance._on_autostart_dialog_response(
        dialog, getattr(_response_type(), response)
    )

    assert enabled == []
    assert calls["marked"] == [onboarding.PROMPT_KEY_WIDGET_AUTOSTART]
    assert dialog.destroyed is True


def test_menu_autostart_toggle_marks_flag(monkeypatch, widget_instance):
    calls = _track_onboarding(monkeypatch)
    enabled = []
    monkeypatch.setattr(
        widget_instance, "_set_autostart", lambda value: enabled.append(value)
    )
    widget_instance._updating_menu = False

    item = SimpleNamespace(get_active=lambda: True)
    widget_instance._on_autostart_toggled(item)

    assert enabled == [True]
    assert calls["marked"] == [onboarding.PROMPT_KEY_WIDGET_AUTOSTART]


def test_daemon_loss_closes_autostart_dialog(
    monkeypatch, widget_instance
):
    dialog = FakeDialog()
    widget_instance._autostart_dialog = dialog
    monkeypatch.setattr(widget_instance, "_stop_spinner", lambda: None)

    widget_instance._on_name_owner_changed("br.com.manivasoftware.DeskAwake", "x", "")

    assert dialog.destroyed is True
    assert widget_instance._autostart_dialog is None


def test_close_closes_autostart_dialog(monkeypatch, widget_instance):
    dialog = FakeDialog()
    widget_instance._autostart_dialog = dialog
    monkeypatch.setattr(widget_instance, "_stop_spinner", lambda: None)

    widget_instance._close()

    assert dialog.destroyed is True


def test_destroy_closes_autostart_dialog(monkeypatch, widget_instance):
    dialog = FakeDialog()
    widget_instance._autostart_dialog = dialog
    widget_instance._subscribe_source = 0
    widget_instance.drag_timeout = 0
    widget_instance.spinner_source = 0

    widget_instance._on_destroy()

    assert dialog.destroyed is True
