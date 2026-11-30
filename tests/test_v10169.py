"""v1.0.169: the owner's CD collection on the storage (C.11) - doubles by
size and content to _dubbel, a portion read, languages other than English
and Dutch from ten songs in a folder of their own; nothing removed."""
from pathlib import Path

from modules import cd_collection as cc


def _disc(folder: Path, name: str, data: bytes, sound: bytes = b"mp3"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.cdg").write_bytes(data)
    (folder / f"{name}.mp3").write_bytes(sound)
    return folder / f"{name}.cdg"


def test_a_double_is_the_same_bytes_whatever_its_name(tmp_path) -> None:
    mine = [_disc(tmp_path / "karaokecd", "Artist - Song", b"A" * 100),
            _disc(tmp_path / "karaokecd", "Other - Tune", b"B" * 100)]
    collection = tmp_path / "cd_collectie"
    _disc(collection, "Artist - Song [SC Karaoke]", b"A" * 100)   # double
    _disc(collection, "Artist - Song [SF Karaoke]", b"C" * 100)   # version
    _disc(collection, "Other - Tune [XY]", b"B" * 100, b"other")  # sound
    _disc(collection, "New - One", b"D" * 50)
    found = cc.doubles(collection, mine)
    assert [row["file"] for row in found] == [
        "Artist - Song [SC Karaoke].cdg"]
    moved = sorted(p.name for p in (collection / cc.DOUBLES).iterdir())
    assert moved == ["Artist - Song [SC Karaoke].cdg",
                     "Artist - Song [SC Karaoke].mp3"]
    assert len(cc.discs_in(collection)) == 3
    assert (collection / cc.DOUBLES_LIST).exists()


def test_a_portion_is_read_and_a_name_we_have_waits(tmp_path) -> None:
    mine = [_disc(tmp_path / "karaokecd", "Same - Name", b"x")]
    collection = tmp_path / "cd_collectie"
    for k in range(5):
        _disc(collection, f"New - Song {k}", bytes([k]) * 10)
    _disc(collection, "Same - Name", b"other version")
    chosen, waiting = cc.to_read(collection, tmp_path / "karaokecd", mine, 3)
    assert [d.name for d in chosen] == [f"New - Song {k}.cdg"
                                        for k in range(3)]
    assert waiting == 1


def test_a_language_gets_its_folder_from_ten_songs(tmp_path) -> None:
    collection = tmp_path / "cd_collectie"
    spoken = {}
    for k in range(10):
        spoken[_disc(collection, f"Es - {k}", bytes([k])).name] = "es"
    for k in range(9):
        spoken[_disc(collection, f"Fr - {k}", bytes([k])).name] = "fr"
    for k in range(12):
        spoken[_disc(collection, f"En - {k}", bytes([k])).name] = "en"
    moved = cc.sort_languages(collection, spoken)
    assert moved == {"es": 10}
    assert len(list((collection / "es").glob("*.mp3"))) == 10
    assert not (collection / "fr").exists() and not (collection / "en"
                                                    ).exists()
    # one more French one later: the folder comes, all ten go
    spoken[_disc(collection, "Fr - 9", b"z").name] = "fr"
    assert cc.sort_languages(collection, spoken) == {"fr": 10}


def test_a_file_on_the_storage_is_read_there() -> None:
    from modules.media_mirror import Mirror

    mirror = Mirror("\\\\10.0.0.242\\g\\kt_media", {})
    path = "\\\\10.0.0.242\\g\\kt_media\\cd_collectie\\A - B.cdg"
    assert mirror.path_of(Path(path)) == path


def test_c11_is_a_test_in_its_own_process() -> None:
    from modules import experiments, test_child

    assert "C.11" in [action.code for action in experiments.actions()]
    assert "C.11" in test_child.CODES
