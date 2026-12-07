from __future__ import annotations

import logging
from types import SimpleNamespace

import core.daemon
from core.inhibitors import NullInhibit


def test_systemd_health_check_ignores_flatpak_null_inhibitor(caplog):
    machine = SimpleNamespace(public_state="on")

    with caplog.at_level(logging.WARNING, logger="deskawake.daemon"):
        result = core.daemon._ensure_systemd_inhibit(NullInhibit(), machine)

    assert result == core.daemon.GLib.SOURCE_CONTINUE
    assert caplog.text == ""
