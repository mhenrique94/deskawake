from __future__ import annotations

import sys

import pytest


@pytest.fixture(autouse=True)
def _isolate_ui_gtk():
    yield
    for name in [
        module
        for module in sys.modules
        if module == "ui_gtk" or module.startswith("ui_gtk.")
    ]:
        del sys.modules[name]


def _widget_class():
    from ui_gtk.widget import DeskAwakeWidget

    return DeskAwakeWidget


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
