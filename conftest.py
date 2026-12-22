"""Pytest configuration for ECHO.

The default suite is headless: no window, no GPU and no audio device are needed.
Tests that open the real Ursina window are marked ``gui`` and are skipped unless
you pass ``--gui`` on a machine with a display and an OpenGL driver.
"""
from __future__ import annotations

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--gui",
        action="store_true",
        default=False,
        help="Also run tests marked gui (they open the real Ursina window and need a display).",
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "gui: needs a real display, OpenGL driver and Ursina window (run with --gui).",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--gui"):
        return
    skip_gui = pytest.mark.skip(reason="GUI test needs a display: run `pytest --gui` on a desktop machine.")
    for item in items:
        if "gui" in item.keywords:
            item.add_marker(skip_gui)
