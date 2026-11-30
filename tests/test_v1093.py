"""v1.0.93: the intro and outro without a logo, and the owner's songs
against their counterparts (1.5.27), whose discs go first."""
from __future__ import annotations

import inspect
import json

import numpy as np

from modules import counterparts


def test_a_counterpart_is_found_by_its_names() -> None:
    m = counterparts.matches
    assert m("Elvis Presley", "Jailhouse Rock",
             "Elvis Presley - Jailhouse Rock.cdg")
    assert m("Elvis Presley", "Jailhouse Rock",
             "Jailhouse Rock - Presley, Elvis.cdg")         # turned round
    assert m("The Police", "Dont stand so close to me",
             "Police - Don't Stand so Close to Me.cdg")
    assert m("Ruperts Holmes", "Escape (Pina Colada)",
             "Rupert Holmes - Escape (The Pina Colada Song).cdg")
    assert not m("Imca Marina", "Viva Espanja", "Kendrick Lamar - I.cdg")
    assert not m("Sieneke", "Ik ben verliefd",
                 "Ben E King - I (Who Have Nothing).cdg")
    assert not m("The Proclaimers", "I'm Gonna Be", "Kendrick Lamar - I.cdg")


def test_links_by_hand(tmp_path) -> None:
    (tmp_path / counterparts.LINKS_FILE).write_text(json.dumps(
        {"Lied_L": ["X - Y.mp4"], "bad": "z"}))
    assert counterparts.links(tmp_path) == {"Lied_L": ["X - Y.mp4"]}


def test_line_starts_against_the_disc() -> None:
    ours = np.array([0.0, 10.0, 20.0])
    theirs = np.array([5.0, 15.0, 25.0])             # five seconds later
    errors = counterparts.line_errors([1.0, 12.0], [6.1, 17.4, 30.0],
                                      ours, theirs)
    assert [round(e, 1) for e in errors] == [0.1, 0.4]
    found = counterparts.summary(errors)
    assert found["within_03"] == 50.0 and found["within_05"] == 100.0
    text = counterparts.report_text([{"project": "Lied_Q",
                                      "disc": "A - B.cdg",
                                      "numbers": {"complete": "",
                                                  "done_share": 95.7,
                                                  "unknown_glyphs": 1},
                                      "hand": found}])
    assert "Lied_Q" in text and "A - B.cdg" in text


def test_the_counterparts_go_first_in_the_last_pass() -> None:
    from modules import cdg_survey, test_panel

    assert "1.5.27" in [a.code for a in test_panel.ACTIONS]
    assert "ready.sort(key=lambda disc: disc.name not in first)" in \
        inspect.getsource(cdg_survey.final_pass)
    assert "first=counterparts.first_discs(context)" in \
        inspect.getsource(cdg_survey.run)


def test_an_intro_without_a_logo() -> None:
    from PIL import Image, ImageFont

    from modules import video

    font = ImageFont.load_default()
    palette = dict(video._DEFAULT_COLORS)
    frame = video._title_frame(0.0, 100.0, 320, 180, "Title", font, None,
                               palette, "Artist - Song", font, None)
    assert isinstance(frame, Image.Image)
    assert frame.getbbox() is not None
    source = inspect.getsource(video.render_video)
    assert "if intro is None:" in source and "if not intro:" in source


def test_noisy_libraries_only_warn(tmp_path) -> None:
    """v1.0.94: numba wrote 35,000 DEBUG lines in a minute."""
    import logging

    from modules import logger as log_setup

    log_setup.setup_logging(tmp_path)
    assert logging.getLogger("numba").level == logging.WARNING
    assert logging.getLogger("numba.core.ssa").getEffectiveLevel() == \
        logging.WARNING
