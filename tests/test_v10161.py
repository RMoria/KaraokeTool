"""v1.0.161: K.1 finishes every video again with the rules of v1.0.160
(see tests/test_v10160.py)."""
from modules import karafun_check


def test_every_video_is_finished_again() -> None:
    assert karafun_check.FINISH_VERSION >= "6"
    assert karafun_check.FINISH_SINCE >= "1.0.161"
    one = karafun_check.fingerprint({"lines": []}, "a", "b")
    assert len(one) == 40
