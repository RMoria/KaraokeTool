"""KaraokeTool modules.

Building karaoke videos for carnival parodies. A song is split into an
instrumental and a vocal track, the vocal is transcribed with Whisper,
the official lyrics are timed against that transcription word by word,
and a second text can be laid over exactly the same timing. Words left
behind in a bought karaoke track can be damped instead of removed.
"""

__version__ = "1.0.267"
#: v1.0.155 (the owner: fewer updates; when the helper does update, its
#: version is set level with the program's): the version of the helper,
#: raised only when the helper itself changes (tests/test_helper_files.py).
HELPER_VERSION = "1.0.267"
