"""v1.0.295: tests for the new models and versions of the update check
(E.25-E.28, rapid3_medium)."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest


def test_the_trials_are_there() -> None:
    from modules import experiments, gui, test_child

    codes = [action.code for action in experiments.actions()]
    for code in ("E.25", "E.26", "E.27", "E.28"):
        assert code in codes
        assert code in gui.ASIDE_HERE
        assert code in test_child.CODES


def test_the_rounds_have_handlers() -> None:
    from modules import dutch_listeners, queue_jobs, separation_new
    from modules import torch_new

    handlers = queue_jobs.handlers()
    for module in (dutch_listeners, separation_new, torch_new):
        assert handlers[module.JOB_KIND] is module.run_round


def test_side_install_reads_requirements(tmp_path) -> None:
    from modules import side_install

    meta = tmp_path / "onnx_asr-0.13.0.dist-info"
    meta.mkdir()
    (meta / "METADATA").write_text(
        "Name: onnx-asr\nRequires-Dist: numpy>=1.23\n"
        "Requires-Dist: onnxruntime>=1.18; extra == 'cpu'\n"
        "Requires-Dist: regex (>=2020)\n")
    assert side_install.requirements_of(tmp_path, "onnx-asr") == [
        "numpy>=1.23", "regex (>=2020)"]
    assert side_install.name_of("torch==2.13.*") == "torch"


def test_side_install_once(tmp_path, monkeypatch) -> None:
    from modules import proc, side_install

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        target = Path(command[command.index("--target") + 1])
        (target / "numpy").mkdir(exist_ok=True)       # came along
        return None

    monkeypatch.setattr(proc, "run", run)
    first = side_install.ensure("KT_x", ["pkg"], with_deps=["other"])
    assert not (Path(first["deps"]) / "numpy").exists()
    again = side_install.ensure("KT_x", ["pkg"], with_deps=["other"])
    assert again["deps"] == first["deps"] and len(calls) == 2


def test_runner_failure_is_said(tmp_path, monkeypatch) -> None:
    from modules import proc, side_install

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    class Done:
        returncode = 2
        stdout = ""
        stderr = "line\nOSError: no model"

    monkeypatch.setattr(proc, "run", lambda *a, **k: Done())
    found = side_install.run_runner("KT_y", "pass\n", "-", ["a"],
                                    tmp_path / "out.json", 10)
    assert found == {"failed": "OSError: no model"}
    assert "sys.path.insert" in (tmp_path / "KT_y" / "kt_runner.py") \
        .read_text(encoding="utf-8")


def test_runners_are_python() -> None:
    import ast

    from modules import dutch_listeners, separation_new, side_install
    from modules import torch_new

    for body in (dutch_listeners.HF_RUNNER, dutch_listeners.ONNX_RUNNER,
                 separation_new.ROFORMER_RUNNER, torch_new.RUNNER):
        ast.parse(side_install.PREAMBLE + body)


def _timing(root: Path, stem: str, lyrics: bool, share: float) -> None:
    folder = root / "nakijken" / "carnaval" / "timing"
    folder.mkdir(parents=True, exist_ok=True)
    right = int(share * 10)
    words = [["w", 0, True, True]] * right + [["w", 0, False, False]] * \
        (10 - right)
    (folder / f"{stem}.json").write_text(json.dumps(
        {"lyrics": lyrics, "words": words}), encoding="utf-8")


def test_carnival_songs(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import carnaval_mp3, dutch_listeners, lyrics_fetch

    media = tmp_path / "media"
    (media / carnaval_mp3.FOLDER).mkdir(parents=True)
    for stem in ("A - Een", "B - Twee", "C - Drie"):
        (media / carnaval_mp3.FOLDER / f"{stem}.mp3").write_bytes(b"x")
    _timing(tmp_path, "A - Een", True, 0.9)
    _timing(tmp_path, "B - Twee", True, 0.3)        # one site only
    _timing(tmp_path, "C - Drie", False, 0.9)       # no lyrics
    monkeypatch.setattr(carnaval_mp3, "media_root", lambda context: media)
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda artist, title:
                        lyrics_fetch.Reference(
                            artist, title, ["la la"],
                            ["x"] if artist == "B" else ["x", "y"], [], 100))
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    found = dutch_listeners.carnival_songs(context)
    assert [mp3.stem for mp3, _ in found] == ["A - Een"]
    assert found[0][1] == ["la", "la"]


def test_listeners_report() -> None:
    from modules import dutch_listeners

    rows = [("CV: a", "buzz", {"words": 10, "wer": 20.0, "matched": 80.0,
                               "seconds": 50}),
            ("CV: a", "whisper", {"words": 10, "wer": 30.0,
                                  "matched": 70.0, "seconds": 20}),
            ("NL: b", "canary", {"failed": "no model"})]
    entries = dutch_listeners.totals(rows)
    assert [e["system"] for e in entries[:2]] == ["buzz", "whisper"]
    text = dutch_listeners.report_text(rows)
    assert "| buzz |" in text and "no model" in text


def test_onnx_pieces_lie_back_together() -> None:
    np = pytest.importorskip("numpy")
    from modules import separation_new

    rng = np.random.default_rng(1)
    mix = rng.standard_normal((2, separation_new.SEGMENT * 2 + 1000)) \
        .astype(np.float32)

    def echo(piece):                     # every stem the piece itself
        return np.repeat(piece[:, None], 4, axis=1)

    vocals = separation_new.onnx_vocals(mix, echo)
    assert vocals.shape == mix.shape
    assert np.allclose(vocals, mix, atol=1e-4)


def test_separation_report() -> None:
    from modules import separation_new

    rows = [("s", "demucs", {"music_words": 4, "seconds": 60,
                             "voice_wer": 40.0, "voice_matched": 60.0}),
            ("s", "mini_roformer", {"failed": "trust"})]
    state = {"s.mp3": {"words": {"roformer": 2, "demucs": 5}}}
    assert separation_new.roformer_clean(state, "s") == 2
    text = separation_new.report_text(rows, state)
    assert "| demucs | 1 |" in text and "trust" in text


def test_torch_alike_and_report(tmp_path) -> None:
    np = pytest.importorskip("numpy")
    sf = pytest.importorskip("soundfile")
    from modules import torch_new

    wave = np.sin(np.arange(44100, dtype=np.float32) / 10)[:, None] * 0.5
    sf.write(str(tmp_path / "a.wav"), wave, 44100)
    sf.write(str(tmp_path / "b.wav"), wave * 1.001, 44100)
    assert torch_new.alike_db(tmp_path / "a.wav", tmp_path / "b.wav") > 40
    text = torch_new.report_text([("s", {
        "now": {"torch": "2.8.0", "seconds": 10},
        "new": {"torch": "2.13.0", "seconds": 8,
                "checks": {"resample": "ok", "mms_fa": "KeyError: x"}},
        "alike_db": 60.0})])
    assert "2.13.0" in text and "mms_fa: KeyError" in text


def test_qwen35_is_looked_up(monkeypatch) -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools import llm_host

    listing = {"siblings": [{"rfilename": "Qwen3.5-9B-Q8_0.gguf"},
                            {"rfilename": "mmproj-Q4_K_M.gguf"},
                            {"rfilename": "Qwen3.5-9B-Q4_K_M.gguf"}]}

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(llm_host.urllib.request, "urlopen",
                        lambda request, timeout=0: Answer(
                            json.dumps(listing).encode()))
    url = llm_host.resolve(llm_host.MODELS["q35-9b"][0])
    assert url.endswith("/Qwen3.5-9B-Q4_K_M.gguf")
    assert url.startswith("https://huggingface.co/unsloth/")
    assert llm_host.resolve("https://x/y.gguf") == "https://x/y.gguf"
    assert llm_host.choose_model("auto", 24.0) == "32b"


def test_qwen35_asked_without_thinking(monkeypatch) -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools import llm_host

    sent = []

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def urlopen(request, timeout=0):
        sent.append(json.loads(request.data.decode()))
        return Answer(json.dumps({"choices": [{"message": {
            "content": "<think>\n</think>\nJa"}}]}).encode())

    monkeypatch.setattr(llm_host.urllib.request, "urlopen", urlopen)
    monkeypatch.setitem(llm_host.NO_THINK, "on", True)
    reply, _ = llm_host.ask([{"role": "user", "content": "x"}])
    assert reply == "ja"
    assert sent[0]["chat_template_kwargs"] == {"enable_thinking": False}
    monkeypatch.setitem(llm_host.NO_THINK, "on", False)
    llm_host.ask([{"role": "user", "content": "x"}])
    assert "chat_template_kwargs" not in sent[1]


def test_e26_report(tmp_path) -> None:
    from modules import llm_new_models, llm_rules_trial

    per = {"neutral": {"agree": {"asked": 2, "right": 2},
                       "all": {"asked": 2, "right": 2}}}
    (tmp_path / llm_rules_trial.RESULT_FILE).write_text(json.dumps(
        {"model": "7b", "per": per, "s_neutral": 3.1}))
    text = llm_new_models.report_text(tmp_path)
    assert "7b" in text and "2/2" in text and "q35-35b" in text


def test_rapid3_medium_is_a_reader() -> None:
    from modules import video_lyrics

    assert "rapid3_medium" in video_lyrics.OCR_ENGINES


def test_wav_at_a_rate(monkeypatch, tmp_path) -> None:
    from modules import ffmpeg

    said = []
    monkeypatch.setattr(ffmpeg, "_tool", lambda name: name)
    monkeypatch.setattr(ffmpeg, "_run", lambda args: said.append(args))
    ffmpeg.convert_to_wav(tmp_path / "a.mp3", tmp_path / "a.wav", 16000, 1)
    assert said[0][-5:] == ["-ar", "16000", "-ac", "1", str(tmp_path /
                                                           "a.wav")]
    ffmpeg.convert_to_wav(tmp_path / "a.mp3", tmp_path / "b.wav")
    assert "-ar" not in said[1]
