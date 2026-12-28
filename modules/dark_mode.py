"""v1.0.269: a dark mode for the program and the helpers, on by default.

The owner, 10 December: "Maak ook een 'dark mode' en zet die standaard aan
voor hoofdprogramma en helpers. Aan/uit bij helpers onderaan bij de rest
van de instellingen, in het hoofdprogramma bovenaan in instellingen."

The choice is a file in the settings folder (``light_mode.flag``: off;
none: on), so a helper and the program keep it without a setting more.
Qt's own "Fusion" style with a dark palette; the coloured blocks keep
their light colours and get dark text (:data:`INK`), the editors keep
their light drawing area.
"""
from __future__ import annotations

from pathlib import Path

LIGHT_FLAG = "light_mode.flag"
#: The text on a light block, in both modes.
INK = "#111111"


def is_on(folder) -> bool:
    return folder is None or not (Path(folder) / LIGHT_FLAG).exists()


def remember(folder, on: bool) -> None:
    if folder is None:
        return
    path = Path(folder) / LIGHT_FLAG
    try:
        if on:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("1", encoding="utf-8")
    except OSError:
        pass


def palette(on: bool):
    from PySide6.QtGui import QColor, QPalette

    if not on:
        return None
    colours = {
        QPalette.Window: "#2b2b2b", QPalette.WindowText: "#e8e8e8",
        QPalette.Base: "#1f1f1f", QPalette.AlternateBase: "#2a2a2a",
        QPalette.ToolTipBase: "#3a3a3a", QPalette.ToolTipText: "#f0f0f0",
        QPalette.Text: "#e8e8e8", QPalette.Button: "#3a3a3a",
        QPalette.ButtonText: "#e8e8e8", QPalette.BrightText: "#ff6b6b",
        QPalette.Link: "#7ab7ff", QPalette.Highlight: "#3d6fb4",
        QPalette.HighlightedText: "#ffffff",
        QPalette.PlaceholderText: "#9a9a9a"}
    found = QPalette()
    for role, colour in colours.items():
        found.setColor(role, QColor(colour))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        found.setColor(QPalette.Disabled, role, QColor("#7a7a7a"))
    return found


def apply(app, on: bool) -> None:
    """The mode on ``app`` (a QApplication)."""
    if app is None:
        return
    app.setStyle("Fusion")
    found = palette(on)
    app.setPalette(found if found is not None else
                   app.style().standardPalette())
