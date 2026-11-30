"""v1.0.186: the public copy names the owner's laptop MainPC; the
export stopped on 15 files with its own name."""


def test_the_version_is_186() -> None:
    from modules import __version__, HELPER_VERSION

    assert __version__ == "1.0.186"
    assert HELPER_VERSION in ("1.0.183", "1.0.185", "1.0.186")


def test_the_laptop_gets_another_name_in_every_spelling() -> None:
    import tools.github_export as g

    text = ("MainPC-program on mainpc, MAINPC.local and "
            r"\\MainPC\Tools")
    clean = g._scrub(text, g._rules())
    assert clean == ("MainPC-program on mainpc, MAINPC.local and "
                     r"\\MainPC\Tools")
    hunted = [name for name, _strict in g._hunted()]
    assert "mainpc" in hunted
    assert "mainpc" not in clean.lower()
