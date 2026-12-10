# Further development – approach and current state

The log of this program: per version what changed, why, and what the measurement said about it.

## Approach

The working agreement between the owner and the assistant that builds
this program is not part of this public copy. What follows is the log
itself: per version what changed, why, and what the measurement said
about it.

## Data model

- `input/<song>/` – only the original files (original, karaoke,
  songtekst.txt, karaoketekst.txt, logo).
- `output/<song>/settings/` – all choices + `timing.json` (+ `timing_auto.json`,
  `project.json`); permanent.
- `output/<song>/` – end products (karaoke_edit, video); permanent.
- `cache/<song>/` – regenerable; wiped recursively every session.

## Pipeline (short)

1. Detect words (Whisper large-v3/distil/small) on the original and the
   karaoke; language from the lyrics (langdetect, threshold 0.70),
   otherwise auto or a manual choice.
2. Analysis + phonetic clustering (tracking down residual vocals in the
   karaoke).
3. Align original↔karaoke (offset regions; outliers are rejected, the
   projection is monotonic). Karaoke made from the original → offset 0.
4. Adjust the karaoke (damp clusters, −25 dB) + export.
5. Render the karaoke video (timing per syllable, crowd sections red).

## Large models (optional, install.bat)

- **Demucs** – separate the vocals (residual-vocal detection) and make
  "karaoke from the original".
- **WhisperX** – forced alignment (more precise word times per language).
- The rhythm anchor runs on **librosa** and is fixed in the core.

## Backlog

Handled through v0.53: B58–B101.

Included in v0.54: B103, B104, B106, B108, B110–B120, B129, B130, B131
(bugfixes, startup/cache/project management, language detection per track,
and the core of the timing overhaul). B105 is partly done (syllable model +
cleanup); the full word/syllable hierarchy follows.

Included in v0.54.1: B132, B133, B134, B135.
Included in v0.54.2: B137 (original track no longer squashed), B138 (original
1-to-1 above the karaoke line via the coupling), redistribution between anchors.
Included in v0.55: onset fix (percentile floor instead of median; first line
on the real entry, verified on the Oerend Hard audio -> ~3.7 s).
Included in v0.56: B141 (hallucination/"MUZIEK" segments filtered out of the
coupling -> no more false anchors, verified on the supplied transcription)
and B142 (original transcribed on the Demucs vocal track instead of the full
mix, for more reliable words/times).

Included in v0.57: B146 (button "Timing verfijnen"), B147 (pauses between
lines), B143 (diagnostics subfolder + version tracking + a Settings toggle),
B149 (the right language in the bookkeeping instead of the config default "auto").

Included in v0.58: B139/B148 (partly) - crammed repeat/crowd lines in the
fade-out get spread out (minimum duration wins, overlap pushes forward). The
deeper B148 (with many repetitions the coupling sometimes picks the wrong
source spot) stays open; that needs better source detection/coupling.

Included in v0.59: own app icon (window + Windows taskbar via AppUserModelID)
and deterministic language detection (fixed langdetect seed).

Included in v0.59: app icon (window + Windows taskbar via AppUserModelID),
deterministic language detection (fixed langdetect seed), and the manual
(B128, `docs/manual.md`).
Included in v0.60: B148 - a fade-out with many untranscribed repeat lines is
spread over the full remaining time up to the end of the song (verified on
the Oerend Hard data: Whisper stops after ~188 s, the fade-out runs to
~219 s).

Included in v0.61: B121 - word coupling editor between step 1 and 2. The
testable core (pins -> lyrics↔transcription coupling -> effect on
analysis/timing, including invalidation) is tested; the Qt UI
(`koppeleditor.py`) still needs a test on the machine with a screen. The
base is reusable for B151 (syllable/stress); full unification with the
waveform editors (B152) stays a separate refactor.

Included in v0.62: B121 (continued) - the word coupling editor can now couple
1-to-many (one lyrics word to several found words) and the click logic is
repaired: a click on a word box selects/(un)couples (box click takes
precedence over line click, so lines no longer disappear by accident), and
manual couplings stay blue instead of reverting to red. The model behind the
editor now uses list pins (`dict[int, list[int]]`) from lyrics index to
transcript index. Plus `download_fonts.bat`: a one-off script that reads the
google/fonts folder per typeface and fetches the right .ttf into
`assets/fonts/` (preparation for B102; the .ttf files are supplied and then
bundled with the render).

Included in v0.63:
- **B102** – 15 extra typefaces shipped in `assets/fonts`; a new
  `modules/fonts.py` reads the folder; Settings has a font-choice dropdown
  that refreshes when the tab is opened; `install.bat` checks the folder and
  fetches only the missing fonts. The separate `download_fonts.bat` is gone.
  (Preview/85% fit still to come.)
- **B107** – inline `[pause]`/`[pauze]`: the pause sign (…) as its own
  syllable inside the line; the render draws dots that light up on the
  average beat (`karaoketekst.apply_pause/is_pause`, `video._draw_pause`).
- **B127** – timing editor display choice blocks/lines/words
  (`timing.editor_view_cells/word_spans`, `TimedLine.blok`); dragging stays
  at line level, the other views are for orientation.
- **B153** – cut/merge found words in the coupling editor
  (`songtekst.cut_word/merge_words/remap_pins`), with a persistent
  transcript override (`pipeline.transcript_override`).

Included in v0.63.1: a fix for fetching variable fonts in `install.bat`. The
file names contain `[wght]`/`[wdth,wght]`; PowerShell's `-OutFile` read those
brackets as wildcards, so Oswald, Montserrat, Fredoka, Baloo 2 and Rubik were
never written out. The target name now has `[...]` stripped off (e.g.
`Oswald.ttf`). Rerun `install.bat` to fetch the five variable fonts after
all.

Included in v0.64:
- **B154/B155** – coupling editor selection UX: a second click on the same
  word clears the selection; after making a coupling the selection is
  released.
- **B156** – cutting/merging on the lyrics row as well (on top of the
  found-words row from B153), via a lyrics override
  (`pipeline.lyrics_override`, `songtekst.cut_lyric/merge_lyrics/
  remap_pin_keys`). Only for coupling/timing; the video text
  (karaoketekst.txt) stays unchanged.
- **B157/B158** – coupling lines made readable: only the lines of the
  selected/pinned word solid and thick, the rest very faint.
- **B159** – tail analysis (`songtekst.trim_tail_matches`): a run of weak
  matches at the end (fade-out, no reliable transcription) is uncoupled
  instead of dragging the last good word through.
- **B160-B163** – timing editor: dropdown order blocks/lines/words (lines by
  default); the view also applies to the original text track
  (`timing.original_view_cells`); blocks are now draggable and stretchable
  just like lines (cells carry their source lines; the whole block scales
  along); a block shows the full text instead of only the first line.
- **B150** – syllable model: `timing.split_syllables` uses pyphen (Dutch
  hyphenation) when available, falling back on the vowel-group heuristic.
  Added to requirements.txt.

Included in v0.65:
- **B164** – step buttons renumbered: 1 Detecteer · 2 Woorden koppelen ·
  3 Analyse · 4 Karaoke aanpassen.
- **B165** – the manual as a tab (to the right of Settings), renders
  `docs/manual.md` through a QTextBrowser (Markdown).
- **B167** – (regression in v0.64) the probability colours in the coupling
  editor are visible again: without a selection everything is coloured, only
  dimming when a word is selected.
- **B166** – fade-out/leftover lines get the duration of the earlier line
  with exactly the same text (median), placed sequentially
  (`timing._reference_durations`), instead of spread proportionally.
- **B139** – short crowd shouts ('Oeh!', 'Ah!') get a visible minimum
  duration (`_MIN_CROWD_S`) so they are not squashed into a dash.
- **B136** – temporary test button "Modellen vergelijken" (Settings):
  `pipeline.compare_models` transcribes the original both as a full mix and
  as the Demucs vocal track with large-v3/distil-large-v3/small and reports
  the word count + lyrics coverage per combination; writes
  `diagnostiek/model_vergelijking.txt`. Can go later.

Still open here (reviewed at B302, v0.95):
- **B139 (rest)** – the full crowd coupling/placement (inline vs block,
  order, manual overlap) stays a bigger overhaul. Partly built; whether the
  rest is still needed is a judgement call in use.
- **wav2vec2** – already used via WhisperX forced alignment on the original
  (more precise word times). Further gain could come from forced alignment
  on the karaoke residual vocals too, and from VAD-driven segmentation.
- *(B136 was listed here too as "can go later" – the button "Modellen
  vergelijken" and `pipeline.compare_models` have since been removed.)*

Included in v0.66:
- **B122** – video fields on the karaoke video tab: karaoke title, original
  artist, original title (in `config.VideoSettings`, stored). The karaoke
  title is leading for the title + file name.
- **B123/B124** – intro/outro show the title with a credit line underneath,
  "artist - title" of the original (`video.render_video(artist=...,
  orig_title=...)`).
- **B126** – configurable background image (center crop behind all the
  images, `video._load_background`).

Included in v0.67:
- **B168** – credit line (artist - original title) only in the intro.
- **B125** – karaoke video without karaoke text: fall back on `songtekst.txt`
  (`pipeline.karaoke_text_path`), used in generate_timing, build_coupling and
  the input status. That is how you make a karaoke video of the original.
- **B102 (preview)** – live typeface preview in Settings
  (`_update_font_preview` via QFontDatabase).

Included in v0.68:
- **B102 (completed)** – the body font is chosen as large as possible in the
  render, but shrunk until every line fits in at most two rows within 85% of
  the width (`video._fit_body_font`, `_TEXT_WIDTH_FRAC=0.85`). Drawing and
  overflow checks use the same 85% limit.

Included in v0.69:
- **B151** – stress (KO-men vs ko-MEN). `Syllable.nadruk` (stored in
  timing.json), an automatic default stress per word on the first
  syllable (`timing.apply_default_stress`), toggle logic
  (`timing.set_word_stress`), a stress editor
  (`modules/klemtooneditor.py`) with a button on the video tab, and a
  subtle render accent (fake bold) for the stressed syllable.

That completes the original backlog (B58–B168, B102/B105/B107/B121–B168 and
the stress items B150/B151). Further ideas (audio template finder, deeper
crowd coupling) stand on their own.

Included in v0.72: B171 (titles on tab 1, left of the input), B172 (background
on Settings under Background colour), B173 (message panel hidden on
Settings/Manual), B174 (Options block gone; enabled_tracks always
original+karaoke; dead toggle code gone), B178 ("Video-invoer controleren"
button gone, video buttons renumbered, _check_video_inputs removed), B180
(TimedLine.uitgeschakeld; lines/blocks/words off/on in the timing editor;
render skips disabled lines), B181/B183 (project/version/time header in
timing.json + timing_auto.json via save_timing; timing_project + mismatch
warning), B182 (install.bat no longer moves anything, only warns), B184
(clean_cache empties everything incl. read-only via onexc/onerror + chmod),
B175-B177 (unused imports/functions/locals cleaned up).

Standing rule: with every change, check for code that has become redundant and
clean it up (pyflakes + an unused-function scan).

Included in v0.73: B179 (crowd handling). Inline `[crowd]...[/crowd]` stays
inside the logical line (`karaoketekst._parse_inline` + `TextLine.crowd_words`)
and is marked as crowd at syllable level (`Syllable.crowd`,
`timing.apply_inline_crowd`); the render colours per syllable red
(`video._draw_line`), a `[pause]` before it stays normal. Separate crowd lines
(B179b) and crowd blocks (B179c) behave as before. Because inline crowd is no
longer split off, the separate crowd lines that had no coupling to the
original disappear as well.

That completes the whole collected backlog up to and including B184.

Included in v0.74: B185 (project name -> prefill Karaoketitel, one direction),
B186 (karaoke input message), B187 (window vertically scalable via lower
minimum heights + window size remembered with QSettings), B188 ("Titels en
artiest"), B190 (coupling top->bottom in the coupling editor), B199/B199b
(disabled lines out of the overlap; re-enabled lines fitted back in keeping
order, 2x min + neighbours 1x min), B200 (button order stress before timing),
B203 (intro with silence up to >=5 s via adelay + lines shifted), B204 (last
line keeps its vocal/crowd colour until the outro), B205 (audio files released
when the editor closes so the cache empties).

~~Still open (heavier/research items): B189, B191, B193, B194/B195, B196,
B198, B201/B202.~~ **Out of date** – reviewed at B302 (v0.95): all of these
items were built in later versions after all and have an implementation in
`modules/` (B189 `_merged_spans` in koppeleditor.py, B191 `extend_coupling`,
B193 `_ORIG_CROWD` in timingeditor.py, B194/B195/B196 in
ritme.py/timingeditor.py, B198/B201/B202 in timingeditor.py and
klemtooneditor.py). The list had simply been left standing without being
updated; anyone reading it got a wrong picture of what was still to be
done.

Included in v0.70:
- **B169** – stress counts in the auto timing
  (`timing.redistribute_by_stress`): best-effort lines divide their span in
  proportion to stress (the stressed syllable heavier), without changing the
  line span or reliable/manual times. Runs in `generate_timing` and on saving
  in the stress editor.
- **install.bat** warns when run from a Temp/Downloads folder; Windows
  security policy (AppLocker/Smart App Control/WDAC) often blocks DLLs there
  (e.g. PyAV with faster-whisper: "DLL load failed ... blocked by an
  application control policy"). Fix: install in e.g.
  %USERPROFILE%\KaraokeTool.

Included in v0.71:
- **install.bat move option** – if you run it from a Temp/Downloads folder,
  install.bat offers to copy the folder (excl. venv/cache) to
  %USERPROFILE%\KaraokeTool (robocopy) and continue the installation there.
  That leaves Windows security alone. Start the program from that new folder
  afterwards.
  (lyrics) words to the found Whisper words; downstream uses the real
  words; also runs when the editor is closed.
- **B139** – crowd timing: do not treat inline/block crowd too loosely, keep
  it in order, no automatic overlap (overlap only by hand). Needs the
  transcription JSON (B131) to reproduce the placement exactly.
- **B105 (rest)** – full hierarchical timing: word relative to the line,
  syllable relative to the word (now largely via forced-alignment word times;
  edge cases remain).
- **B127** – timing editor: switchable view blocks/lines/words.
- **B107** – inline `[pause]`: one logical line, two parts for
  placement/timing, dots on the average beat in the render.
- **B127** – timing editor: switchable view blocks/lines/words.
- **B121** – word match editor (couple original↔lyrics, colours by
  probability, 1-to-many).
- **B122** – input fields for original artist/title + karaoke title (leading
  for the render).
- **B123/B124** – video variants (music×text); logo/title/artist lines.
- **B125** – karaoke text optional (karaoke video of the original).
- **B126** – background image in Settings (center/crop).
- **B102** – bundle extra fonts (Bebas Neue and others) + preview + 85% fit;
  install.bat fetches the .ttf files on the machine itself.
- **B128** – manual/help for `[crowd]`, `[pause]`, the workflow, the choices.

Included in v0.75 (big combined round):
- **B207** – language detection first filters out filler lines ("na-na",
  "la-la", "oh-oh") with a structural heuristic (repetition of short
  syllables + crowd markers), not with a word list; falls back on the whole
  text if nothing sensible would be left otherwise.
  `pipeline._is_filler_line`/`_strip_filler_for_language`.
- **B208** – if the two best language candidates are within 5% of each other,
  the GUI asks for a choice after all and `_language_for` lets Whisper decide
  itself (`language_ambiguous`).
- **B191** – `songtekst.extend_coupling`: the automatic 1-to-1 coupling hooks
  in an adjacent, not yet claimed found word as long as that noticeably
  improves the phonetic similarity ("Tinus" → "Tien" + "Is").
- **B189** – the coupling editor shows a double coupling of consecutive found
  words as one merged box; undoing it splits them again
  (`KoppelCanvas._merged_spans`).
- **B193** – separate crowd lines (which exist only in the karaoke) are
  mirrored 1-to-1 into the original track of the timing editor.
- **B194/B195/B209** – vocal energy analysis on the Demucs vocal track of the
  original (`pipeline.ensure_original_vocals` secures the vocals). Held notes
  of reliable lines run on until the energy really drops
  (`ritme.held_note_end`), bounded by the next entry. Untranscribed runs of
  filler lines are placed on the energy pulses (`ritme.energy_onsets`), with
  a fallback on an even/beat distribution. On/off via Settings
  (`geavanceerd.zangstem_analyse`).
- **B196** – the timing editor also shows the vocal track under the karaoke
  waveform (projected onto the karaoke timeline), selectable as playback
  source in "Bron"; fixed, non-scrolling track labels at the top left.
- **B198** – lines can be switched off/on from the original track; the grey
  applies to both tracks (`original_view_cells` now carries `rows`).
- **B201/B202** – stress editable on both the karaoke and the original (two
  groups in the editor, original stress stored in step `klemtoon_origineel`).
  The stress difference aligns the karaoke timing at most one syllable slot
  onto the original (`timing.shift_stress_to` / `align_karaoke_stress`),
  without changing text or order.
- **B206** – input fields show the original file name (stored in
  project.json) and the file picker opens on the last used folder if it still
  exists (`pipeline.input_display_name`/`input_start_dir`).
- **B195** – `install.bat` now always installs the large models (a message +
  pause instead of a Y/N question; `:skip_smart` removed).

Included in v0.76:
- **B210** – Karaoke title/Original artist/Original title per project in
  `project.json` (`pipeline.set_project_title`/`apply_project_titles`), loaded
  into `config.video` on opening/switching projects so the render picks them
  up. One-off migration of existing global values; no global storage any
  more, no leaking between projects or loss on restart.
- **B211** – the sound cluster field shrinks first (at least ~2 clusters with
  their own scrollbar); only after that the window scrollbar. Window minimum
  lowered to 760×360.
- **B212** – a shared helper `pipeline.export_demucs_stems` writes
  `karaoke_demucs.mp3` (instrumental) and `vocal_demucs.mp3` (vocals) into the
  output folder on every Demucs split. Called from "Karaoke uit origineel",
  the original split in `detect_track`, `ensure_original_vocals` and the
  generation of the karaoke. (The karaoke residual-vocal split deliberately
  does not export, so as not to overwrite the meaningful original stems.)
- **B213** – `songtekst.is_filler_word` + `align_lyrics(..., skip_filler=True)`:
  na-na/la-la filler words take no part in the Needleman-Wunsch alignment, so
  the real words couple cleanly 1-to-1 and the coupling lines are not pulled
  askew by a big na-na chunk or a hallucination. Timing of those filler lines
  runs through the vocal energy (B209).

Included in v0.77:
- **B214** – configurable output folder (`GeavanceerdSettings.uitvoermap`,
  `ProjectPaths.output_base`). Settings has an "Output-map" block;
  `pipeline.output_writable` tests writability, `relocate_output_base` moves
  existing project folders and rewrites the path references in every
  `project.json` (via `ProjectStore.rewrite_prefix`). Input and cache stay at
  the app root. Back to `<root>/output` = default (no folder of your own).
  The choice is global in config.json.
- **B215** – `pipeline.remove_demucs_stems` wipes `karaoke_demucs.mp3` and
  `vocal_demucs.mp3` from the output folder when a new original is chosen
  (called from `_choose_file`).
- **B220** – the coupling editor gets a column layout (`_relayout`): coupled
  top/bottom words share a column, uncoupled ones get a column of their own.
  That keeps the coupling lines straight through the whole song, even with
  many uncoupled na-na words on one row. Hit testing and the merged boxes
  (B189) work on the columns.
- **B216** – revision of B211: the sound cluster field now has vertical size
  policy Ignored (small minimum height), so it shrinks/grows symmetrically
  with the window instead of only ratcheting upwards.
- Path scan: the code contains no hard absolute paths; everything is derived
  from the app root. (Read-only location -> data to %LOCALAPPDATA% follows as
  B221.)

Included in v0.78:
- **B136** – temporary button "Modellen vergelijken" + `compare_models`/
  `_transcription_agreement` and the accompanying language texts/test removed.
- **B223** – vocal track in the timing editor under the karaoke lines
  (constants shifted; label along with them).
- **B222** – the coupling editor now merges on the bottom row as well:
  several consecutive lyrics words at one found word as a single box, a
  single line, click = undo (`_merged_bottom_spans`), symmetric with B189.
- **B224/B225** – `ritme.active_windows`/`active_end` clamp lines to where the
  vocals really sound (no overrun of empty vocal patches); `count_repetitions`
  estimates chant repeats from the energy. Hooked into `_refine_with_vocals`.
- **B226** – `run_video(text_source, audio_source)` + `_render_audio`/
  `_render_timed_lines`; on "Video maken" the GUI shows a pop-up with one
  text kind (karaoke/original) and one music kind (karaoke/original/
  demucs/vocals). Default karaoke + karaoke text.
- **B227** – `video.GAP_MIN_S`: an instrumental gap ≥5s between two lines ->
  no (grey) text but a 3-2-1 countdown to the next line.
- **B221** – `filesystem.is_writable`/`resolve_data_root`: with a read-only
  app location the data (input/output/cache/logs/config) goes to
  `%LOCALAPPDATA%\KaraokeTool`. `install.bat` puts the venv there and the
  launcher passes the data folder on via `KARAOKETOOL_DATA`. The code knows
  no hard paths; assets/docs stay readable in the app folder.

Included in v0.79:
- **B230** – clicking the vocal waveform moves the playback line (the seek
  band extended with the vocal track at the bottom).
- **B232** – the cache-clearing setting is global (config.json) and
  persistent (round-trip confirmed); defaults to clearing=True.
- **B229** – all buttons turn 'yellow' (busy) as long as their action runs
  (`_install_busy_indicator`/`_mark_busy_click`); the colour is configurable
  via `thema.knop_actief` (colour picker at the GUI colours, default #f2c200).
- **B222** – the coupling editor now merges bottom-row groups on the basis of
  overlapping targets (`_merged_bottom_spans` groups transitively), which also
  covers "Oh bébé," ↔ "Eh l'bébé"; the merged line is blue as soon as one
  member has been coupled by hand.
- **B228** – `songtekst.creative_couplings`: 2-to-1 ("fort minable" →
  "formidable") and 1-to-1 gaps within the anchor window; distant duplicates
  stay out of range. Applied in `word_coupling_view`.
- **B234** – `timing.distribute_over_windows` +
  `pipeline._apply_energy_word_timing`: within each line the words are spread
  over the vocal-active sub-windows, so pauses between words end up in the
  timing. Vocals projected onto the karaoke timeline; clean fallback without
  vocals. (Syllable stretching on held vowels follows.)

Included in v0.80:
- **B216 (final)** – the whole-window `QScrollArea` (B187) has been removed:
  it used the preferred height of the content, which meant the flexible
  cluster field never shrank along. Now the plain `QMainWindow` layout drives
  the size (`setCentralWidget(central)`); the cluster field and the video
  "karaoke text with timing" group (both stretch) grow/shrink with the window.
  Settings got a `QScrollArea` of its own. Window minimum 760×520.
- **B236** – `CacheSettings.wissen` defaults to `False`; a button "Nu legen"
  (`_clear_cache_now`) next to the checkbox for a one-off clear.
- **B235** – `_do_generate_timing` warns when the timing fell back on an even
  spread (transcription/coupling missing, e.g. after clearing the cache).

Included in v0.81:
- **B241** – `modules/fonetiek.py`: a language-independent segment engine
  (`segment_word`, `segment_weight`, `distribute_word`, `SegmentConfig`) with
  a language register `LANGUAGES` (nl/en; a new language = one extra entry).
  Weights: consonant 1, sonorant 2, short vowel 6, long vowel group 8; the
  last vowel gets +30% reserve; min 15 ms. `timing.apply_phonetic_timing`
  rebuilds the syllable timing per word on segments (vowels longer, the final
  vowel stretched), called in `generate_timing` after B234, behind
  `geavanceerd.fonetische_timing` (on by default) with a fallback.
- **B242** – `video`: smooth line transitions; just after a new line the lines
  move up over `_LINE_TRANSITION_S` (0.35 s, quadratic damping), with the
  outgoing line drawn along. Non-uniform y positions are preserved.
- **B239** – `songtekst.is_symbol_token`/`_meaningful_words`: stray
  punctuation/symbol tokens from the transcription filtered out of
  `flat_transcript` and of the alignment, so they cannot be a coupling target.
- **B240** – timing list refreshed when the Karaoke video tab is opened.
- **B237** – empty title fields for an empty project (at startup).
- Typeface preview: a pangram per language instead of "Oerend hard".

Included in v0.82:
- **B248** – Demucs separates each source only once now, through a shared
  cache (instead of up to 4× the original).
- **B249** – Drift-aware alignment: robust median filter + enforced
  monotonicity, `project_time` interpolates linearly between regions; the
  timing no longer drifts cumulatively in later verses. Finer alignment
  defaults (max_offsets 4→12, window 20→10 s, step 10→5 s).
- **B250** – Weighted timing anchors: reliable anchors (vocal onset,
  syllable/high) win conflicts against repeated chorus lines.
- **B245** – Typeface stored portably (file name instead of an absolute path),
  so the choice does not reset after a folder move or on another computer.
- **B241 follow-up** – Languages on the go: French built in; missing languages
  are created and kept with a header/version in the project diagnostics plus a
  shared `talen/` collection folder for reuse
  (`fonetiek.ensure_language`/`save_language`/`load_language_dir`).
- **B247** – Render pop-up: "Karaoke uit origineel" removed; the music is
  always "Karaoke-muziek".
- Karaoke video tab: the redundant input hint removed (it is in the
  manual). The shipped `config.json`: cache clearing explicitly off.
  Manual: button order brought in line with the app, optional steps
  marked.
- **Review hotfix (this handover)** – `modules/fonetiek.py`: the missing
  `from pathlib import Path` added at module level (the forward-ref annotation
  `-> "Path | None"` on `save_language` failed under pyflakes and would have
  raised a `NameError` when writing out a language). Local duplicate imports
  cleaned up. pytest 321 green, pyflakes clean.

Included in v0.83:
- **B251** – ordered + weighted timing arbitration with block barriers. A new
  `modules/timing_rules.py` (`Candidate`, `best_per_ref`, `arbitrate_anchors`,
  `clamp_refinement`): anchors are picked on effective weight (base weight ×
  confidence). `timing.sanitize_timing` now uses that engine for the anchor
  sequence. **Core fix** (repeated choruses/Formidable): an anchor from an
  earlier block is no longer displaced by a later block, so the offset of a
  chorus does not leak into the next verse and every block anchors on its own
  onset. Toggle `geavanceerd.blok_anker_barriere` (on by default; off =
  everything in one virtual block = old behaviour). The anchor weights
  (`anker_gewicht_lettergreep/hoog/woord/onset`) are tunable via `config.json`
  (like `SegmentConfig`), passed down from `generate_timing`. For a single
  block the behaviour is identical to v0.82 (B250 preserved), verified by the
  suite.
  - **Eval harness** – `modules/timing_eval.py` (`vergelijk`/`vergelijk_paden`/
    `format_report`) + CLI `python -m tools.timing_eval <auto.json>
    <referentie.json>`: compares the auto timing with the manual one per block
    and in total (mean/median/max |onset error| and |duration error| in ms);
    only lines with exactly the same text count. This makes "closer to my own
    version" measurable.
  - **Open / next step**: acceptance on "Lied G" (blocks
    2–6 down) and on Formidable has to be measured on the user's PC (step 0 =
    regenerate `timing_auto.json` on v0.83 and set it against the manual
    `timing.json(.bak)` with `tools/timing_eval`, then adjust the weights).
    The audio/references are not in the zip. The engine is ready to accept
    **per-block vocal onset candidates** (spec priority 3); that source hooks
    the vocal energy analysis (`_refine_with_vocals`/`ritme`) in as extra
    anchors – a next step that needs the audio. `clamp_refinement` stands
    ready to clamp phonetic/energy windows as a refinement within the anchor
    span.
- **B252** – an underscore joins words into one syllable. `split_syllables`
  returns a word with `_` as a single syllable (the marker stays internally);
  `apply_phonetic_timing` does not split such a word phonetically; in the
  render (`video._disp`) the underscore becomes a space, also when measuring
  the text width. Example: `'k_heb` (one syllable, sung "kep") shows as
  "'k heb". Word boundary and comma detection stay on the raw text.
- **B253** – dead translation keys `video_prep_hint` (nl+en) removed (the
  visible input hint on the Karaoke video tab was already gone in v0.82; only
  the keys were left behind). The nl/en key sets stay equal.
- **Maintenance** – the stale Qt test `test_klemtoon_canvas_zet_klemtoon`
  brought in line with the grouped `KlemtoonCanvas` API (B201/B202); it only
  failed when PySide6 is present. A few unused test imports cleaned up
  (pyflakes clean over modules/tools/tests). pytest 349 green.

Included in v0.84 (findings from "Lied B"):
- **B256** – `ritme._rms_envelope` now caches the failure result as well (per
  file path+mtime+size). Root cause: a broken/incompatible numba
  installation on the user's PC (`AttributeError: module 'numba' has no
  attribute 'core'` during librosa's JIT compilation) made every line of a
  song retry the same expensive and broken `librosa.load` call, with a full
  stack trace every time (189× identical messages for one song in today's
  log). Now both the failure result is cached and the error message is
  logged only once per file. This does not solve the underlying numba
  problem itself (that sits in the user's Python environment, not in the
  code) but it does prevent the repetition.
- **B254** – the forced-alignment window came back: the same broken numba
  installation also made the `librosa.resample` step in
  `woorduitlijning._load_mono_16k` fail (needed because WhisperX works at
  16 kHz), with a silent fallback on the audio path - after which WhisperX
  loads the audio itself through an ffmpeg subprocess, which reintroduces
  the flashing window from before B97. A new
  `woorduitlijning._resample_to` tries librosa first and falls back on
  `scipy.signal.resample_poly` on an error (no numba needed, scipy is
  already a core dependency), so the in-process approach - and therefore
  no window - holds up even when librosa/numba is broken.
- **B260 (core fix)** – a mixed block (vocals + separate crowd lines) never
  counted the crowd lines in the line coupling with the lyrics
  (`timing.couple_timing`'s `kar_zang`), not even when the number of karaoke
  lines (crowd included) exactly matched the number of lyrics lines. In "Lied B
  " (5 karaoke lines: 2 crowd + 3 vocal, against 5 lyrics
  lines) the crowd lines ("De Rood Wit-te Zangers...") therefore stayed
  uncoupled and got a short "shout" slot instead of the time of their lyrics
  line ("Met bloed, zweet en tranen") - which also disturbed the original
  track in the waveform editor. `kar_zang` now simply counts crowd along as
  soon as the block sizes match (block crowd and separate-line crowd); if they
  do not match, the old shout behaviour still applies (e.g. an audience "Oeh!"
  with no lyrics equivalent). The final assignment now uses `line.index in
  assign` instead of a separate crowd check, so both places are guaranteed to
  stay in sync.
- **B257 (turned out to be a symptom of B260)** – the mirrored crowd line
  in the waveform editor looked like "a karaoke line in among the original
  lines" because (through B260) it never got coupled and therefore always
  appeared, via `gui.py`'s crowd mirror logic (B193), as an extra, loose
  cell on top of the lyrics line that was already there. With B260 fixed,
  the crowd line simply lands in its proper, coupled place and no separate
  cell appears any more. The `crowd` flag added earlier to the
  `originals` dicts (`gui.py`/`timing.original_view_cells`/
  `timingeditor.py`, red/dotted with a `[crowd]` label) stays useful for
  the remaining, genuinely uncoupled case (a shout with no lyrics
  equivalent).
- **B258** – the Whisper hallucination "ZANG EN MUZIEK" (the function word
  "en" glueing two words together) survived `pipeline._filter_hallucinations`
  because that only rejects a whole segment when *all* of its words are on the
  fixed `cluster.HALLUCINATIONS` list; "zang" was not on it. Function words
  ("en", "de", "het", "een") no longer count in that check. "zang" has been
  added as a signal word, but **only** at segment level in `pipeline.py` (not
  to `cluster.HALLUCINATIONS` itself, which would also affect the sound
  clustering/damping) and **only** when the word occurs nowhere (phonetically,
  via `cluster.similarity`) in the lyrics of this song - a song that really
  sings about "zang" therefore does not lose the word. Generic Whisper
  artefacts like `MUZIEK`/`ondertiteling` always stay hallucinations,
  regardless of the lyrics.
- **B255 (investigated, not a bug)** – "Woorden koppelen" deliberately
  shows transcribed words from the **original** coupled to the
  **lyrics** (both original-based); the karaoke only comes into view at
  "Timing verfijnen" and the waveform editor. The manual now spells this
  out explicitly, so it no longer looks like a bug where the original
  text appears twice.
- **B259 (investigated, not a bug)** – after an ffmpeg update, ffmpeg was
  only found again after a reboot (the Windows PATH is only refreshed in new
  processes/sessions, the same as install.bat already reports after a winget
  install). No code change needed.
- **ffmpeg 9.0 checked** – the parts removed/changed in 9.0 (CELT
  decoding, deprecated NVENC options) touch none of the ffmpeg/ffprobe
  calls in this project (`-acodec pcm_s16le`, `-codec:a libmp3lame`,
  `-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p`, ffprobe
  `-show_format -show_streams -print_format json`) - all of them broad,
  stable options. No code change needed. `install.bat` does not pin a
  version anyway (`winget install -e --id Gyan.FFmpeg` always fetches the
  newest stable), so new installations get 9.0 by themselves; existing
  installations are, as always, not upgraded automatically (deliberately,
  the same policy as for Python).
- pytest 365 green (349 + 16 new B254/B256/B257/B258/B260 tests in
  `tests/test_v084.py`), pyflakes clean over modules/tools/tests.

Included in v0.85 (finishing "Lied B", starting "Lied
P"/Sunday Bloody Sunday):
- **B261** – lines sometimes ran on well past the point where the voice-only
  track was already (almost) silent, right up to just before the next line
  started (easy to spot visually). Root cause: `ritme.active_end` (the B224
  clip-back that should shorten a line to where the vocals really stop)
  tested the silence threshold (`thr_ratio`) against `window.max()` - the
  peak **inside** the window `[start, end]` itself. If that window had
  already been stretched by B194 (following a held note) to just before the
  next line, and there happened to be some residual sound/noise (e.g. a crowd
  shout dying away) just before the end of the window, then that became the
  local "peak" and the threshold (peak × 8%) was met almost everywhere -
  `active_end` found no silence and nothing was clipped back. Verified on
  "Lied B": karaoke line 8 was given 8.43s in
  `timing_auto.json`, while the actual lyrics alignment (word level) covered
  only 5.2s - the remaining ~2s (the breath before the next line) was "eaten
  up". `active_end` now tests the threshold against the peak of the **whole**
  vocal envelope (a stable reference, no matter how far the window itself has
  already been stretched) instead of against its own, possibly dirty window.
- **B262** – every project switch (`gui.py`'s `_switch_instance`, used
  both by "Nieuw project" and by switching over to an existing project)
  now goes back to the first tab ("Audio"). Previously you stayed on
  whatever tab you happened to be on (for example Settings or the
  Manual), while a new or different project in fact starts at the input
  files on the Audio tab. The `QTabWidget` is now kept around as
  `self._tabs`.
- **B263** – Whisper held on to certain words consistently (the same mistake
  at every repeat of the same phrase). `whisper.transcribe()` now passes the
  (deduplicated, unique-words-first) lyrics to faster-whisper as
  `initial_prompt`, only for the original track
  (`songtekst.deduped_prompt_text`, trimmed on a word boundary to
  `INITIAL_PROMPT_MAX_CHARS`). Repetitions (choruses, "Sunday, Bloody Sunday"
  ×4, ...) are removed first so that the available room goes to the full
  unique vocabulary, not to the same words over and over. The prompt counts in
  the whisper cache key: edited lyrics without an audio change transcribe
  again.
- **B264** – new `[bg]...[/bg]` notation (analogous to `[crowd]`:
  block/line/inline) for simultaneous backing vocals - text that sounds *at
  the same time* as the previous line instead of after it, like a backing
  vocal "(Tonight, tonight)" next to the lead "Sunday, Bloody Sunday" in
  "Sunday Bloody Sunday" (project "Lied P"). Works independently in
  both `songtekst.txt` (`songtekst.LyricWord.bg`) and `karaoketekst.txt`
  (`karaoketekst.TextLine.bg`) - one file can use `[bg]` without the other. A
  `[bg]` line/word: does not count in the block/line tally of `couple_timing`
  (just like a non-matching crowd block, B260) and is skipped in the DP word
  alignment (`songtekst.align_lyrics`, just like filler words via
  `skip_filler`) so that it does not steal transcription words from the lead;
  gets the same time slot as its preceding (non-bg) line through the new
  `timing.attach_bg_lines` instead of a place of its own; and is by default
  not shown in "Timing verfijnen" and not rendered
  (`TimedLine.uitgeschakeld=True`, switchable back on per line in the
  editor). The text does count in B263's `initial_prompt` and in B258's
  lyrics-presence check.
- pytest 381 green (365 + 16 new B261/B262/B263/B264 tests in
  `tests/test_v085.py`; 1 of them skips without PySide6), pyflakes clean over
  modules/tools/tests.

Included in v0.86:
- **B265** – running "1 Detecteer woorden" again with a genuinely new
  transcription (other audio/model/language/`initial_prompt`, so no
  cache hit in `pipeline.detect_track`) left the old, manual word
  coupling (step "2 Woorden koppelen", `woordkoppeling.pins`) simply
  standing. Those pins point at transcript **indices** of the old
  transcription; after a real re-detection those positions no longer
  match the new text, but they were applied all the same
  (`songtekst.apply_pins`) - reported as "I coupled the words. There was
  still old data in there." A new
  `pipeline.invalidate_after_fresh_transcript()` now wipes, only on a
  genuinely new transcription (not on a cache hit), the steps
  `woordkoppeling`, `align`, `koppeling` and `timing` (plus the timing
  files) - the same steps as `invalidate_derived`, but without the
  input-file-specific cleanup (Demucs stems, transcript/lyrics override)
  that does not apply here. An unchanged re-detection (cache hit) rightly
  leaves the manual coupling alone; only a genuinely new transcription
  triggers the cleanup.
- pytest 383 green (381 + 2 new B265 tests in `tests/test_v086.py`),
  pyflakes clean over modules/tools/tests.

Included in v0.87 (findings while finishing "Lied P"):
- **B266** – the "Video klaar" prompt accidentally showed both the Dutch and
  the English text: `video_done_prompt` in the NL translation was literally
  `"{title}:\n{target}\n\nMeteen openen? / Open now?"` - the EN text was
  hardcoded into the NL string, not a language-selection bug. Now simply
  `"Meteen openen?"`.
- **B267** – next to "Video openen" there is now also a button **"Map
  openen"** in the video-done dialog. A new `pipeline.open_folder(path)`
  (analogous to the existing `open_file`, same cross-platform approach:
  `os.startfile` on Windows, `open` on macOS, `xdg-open` on Linux) opens the
  *containing* folder if `path` is a file. The dialog itself has been
  replaced: instead of `_ask_yes_no` (Yes/No) there is now `_ask_video_done`
  with three buttons ("Video openen" / "Map openen" / "Sluiten", new
  translation keys `open_video_button`/`open_folder_button`, `close` existed).
- **B268** – at an instrumental gap (≥5s between two lines, B227) both the
  line just sung and the text of the next line were removed entirely
  during the 3-2-1 countdown (`_compose_frame` did an early `return frame`
  after drawing the digit, before the normal line display). Reported
  behaviour: the text disappeared and only came back once the countdown
  was finished, instead of simply scrolling on. The `return` has been
  removed: the countdown is now drawn as an **overlay**, after which the
  normal three-line display (the line just sung grey, the waiting line
  white where there is one) carries on - `active_index` stayed on the last
  started line during the gap anyway, so no other change was needed. The
  digit disappears by itself as soon as `countdown_number` returns `None`
  again.
- pytest 387 green (383 + 4 new B266/B267/B268 tests in
  `tests/test_v087.py`; 1 of them was first added as a separate test in
  `test_video.py` and has been moved here for consistency with the earlier
  B26x versions - no net increase on that point), pyflakes clean over
  modules/tools/tests.

Included in v0.88:
- **B270** – after B268 (the 3-2-1 countdown as an overlay during an
  instrumental gap, instead of hiding the text) the countdown itself
  turned out to still sit at a fixed screen position (`height * 0.18`),
  independent of how much room the text line just above it takes up. A
  line long enough to be split over 2 rows by `_wrap_syllables` can then
  overlap the digit: that happens specifically with the line in **slot
  -1** (the line that stays on screen above the active line during the
  smooth B242 transition, or during a gap) - not with the line that was
  sung just before the gap, because that one sits in slot 0 itself and
  grows downward with its possible second row, away from the digit. A new
  helper `_line_text_height(line, font, width)` computes (with the same
  `_wrap_syllables` logic as `_draw_line`) how many px a line takes up; a
  new `countdown_y(above_slot)` closure in `_compose_frame` uses that to
  place the digit: the fixed base position, or - if the line in
  `above_slot` takes up more room - just below that line, with a hard
  margin (`_MIN_MARGIN_BOVEN_SLOT0 = 12px`) before slot 0's text so the
  digit never ends up inside the next line itself. The intro countdown
  (before the very first line) has no slot -1 and was therefore always
  safe; it uses the same helper with `above_slot=None` (no behaviour
  change, purely for consistency).
- pytest 390 green (387 + 3 new B270 tests in `tests/test_v088.py`),
  pyflakes clean across modules/tools/tests.

Included in v0.89:
- **B271** – a video render with a non-standard music/text combination
  (via the B226 render dialog, e.g. `audio_source="vocals"` +
  `text_source="origineel"` for voice-only music with the original lyrics)
  got the same filename (`<titel>.mp4`) as the default render (karaoke
  music + karaoke lyrics) and therefore silently overwrote it on every new
  variant. A new `pipeline.render_filename_suffix(audio_source,
  text_source)` now returns an empty suffix for the default combination
  (no change to existing behaviour or filenames), and otherwise
  ``_<music>_<text>`` with 3-letter codes
  (`_AUDIO_SUFFIX_CODES`/`_TEXT_SUFFIX_CODES`: kar/ori/voc/dem) - music
  first, text second, as requested. Example: `titel_voc_ori.mp4`. An
  unknown source (should not be reachable from the GUI) falls back to the
  first 3 letters of the source code itself instead of crashing.
- pytest 394 green (390 + 4 new B271 tests in `tests/test_v089.py`),
  pyflakes clean across modules/tools/tests.

Included in v0.90:
- **B272** – follow-up to B270: during a long instrumental gap the
  "frozen" layout simply left the line in slot -1 (the oldest visible
  one, already out of the "busy now" focus) standing next to the waiting
  line(s), with a large empty gap in between into which the 3-2-1
  countdown then had to fit (visible in "Lied P": "Zondag,
  Lied P." at the top, "Ja, kom op!" (sung) after it, then an
  empty gap, then the next lines far below). On explicit request the line
  in slot -1 now disappears entirely during the gap; the remaining 3
  lines (just sung in slot 0 - next up in slot 1 - after that in slot 2)
  and the countdown between them spread evenly over 4 positions within
  the same vertical band (previously the space between slot 0 and slot
  2). Result: "Ja, kom op!" (grey) - countdown - "Het decor..." - "Want
  de werkdruk...", without an empty gap. The B270 margin logic (the
  countdown shifts along if the line above it runs over 2 rows, with a
  hard margin before the next line) stays intact within this more compact
  scheme. The crowd line below slot 0 (normally a fixed `height*0.45`)
  has been made gap-aware as well, because slot 0's y now changes during
  a gap.
- **B273** – the version number of KaraokeTool is now in the metadata of
  every rendered video (ffmpeg `-metadata comment="KaraokeTool vX.Y.Z"`),
  so that during later testing you can work out exactly which version
  produced a given video file (`ffprobe -show_format` shows the tag).
- pytest 397 green (394 + 3 new B272/B273 tests in `tests/test_v090.py`;
  the 2 B270 tests in `tests/test_v088.py` that checked the old slot -1
  visibility have been rewritten for the new slot 0 margin situation),
  pyflakes clean across modules/tools/tests.

Included in v0.91:
- **B274** – in "Lied I" (a parody of "500 Miles") number words
  in the lyrics ("500", "1000") never linked to Whisper's transcription, not
  even when Whisper wrote the number out in full ("five hundred"). Root
  cause: `phonetic_key` keeps only letters, so a pure-digit word got an EMPTY
  key, and `similarity` always returns 0.0 for an empty key - however Whisper
  wrote the number. A new `cluster.number_word_forms(n)` turns a non-negative
  integer (0 through 999.999.999 - "10.000.000" does turn up in lyrics now
  and then, "miljard"/"billion" and up do not) into the Dutch AND the English
  written-out form, as two SEPARATE strings (deliberately not merged into one
  key - that turned out to pollute and lengthen the phonetic match and
  actually lowered the similarity). `cluster.number_key_best_match(text,
  other_key)` tries both language forms of a number word against the
  comparison key and picks the best; `songtekst._align_core` uses this
  through local `_lyric_key_for`/`_lyric_sim`/`_lyric_pair_sim` helpers
  instead of the fixed `lyric_keys[i]`, both when building the DP table and
  in the backtrack (m11/m21/m12). No regression for ordinary (non-number)
  lyric words.
- **B275** – a reported GUI problem: editing the karaoke title and immediately
  clicking "Detecteer woorden" sometimes did not apply the change (it did if you
  clicked another field first). Root cause: the title fields save via
  `editingFinished` (which fires on Enter or on focus loss), but a mouse click
  on a `QPushButton` does not always reliably take focus away from a `QLineEdit`
  before the click itself is handled (platform- and style-dependent, on Windows
  in particular) - so the step buttons sometimes still read the `self._context`
  from before the change. A new `_commit_pending_field()` explicitly forces
  `clearFocus()` on an active input field, called as the first line in all step
  handlers (Detecteren/Koppelen/Analyseren/Karaokevideo/Timing maken/Klemtoon
  bewerken/Timing bewerken/Video maken) - that way `editingFinished` is
  guaranteed to fire before the button starts its action, whatever the focus
  behaviour.
- **B276** – filler words ("oh", whole "da-da-da"/"la-la-la" blocks) were
  always kept out of the main alignment via `align_lyrics(...,
  skip_filler=True)`, even when Whisper had transcribed them perfectly well
  (measured concretely in "Lied A": "oh" sat with confidence 0.92
  exactly between "veranderd" and "het" in the transcription, but showed
  "(niet gekoppeld)"). After the DP alignment on the "real" words,
  `align_lyrics` now makes one match attempt per skipped filler word within
  the transcript window between the two nearest neighbours that did get linked
  (`similarity`/`phonetic_key`, threshold `_FILLER_MATCH_FLOOR = 0.6`); only
  without a good match does the word stay unlinked (the old energy-timing
  fallback). Every word of a filler block is matched separately (with a
  `claimed` set so that consecutive "da"s do not grab the same transcript
  word) - a block without a real match in the window (say Whisper heard
  nothing meaningful there) simply stays skipped, no regression. A new
  `pipeline._filler_priority_lines` compares songtekst.txt/karaoketekst.txt
  line by line (they share the same line structure); if the karaoke line does
  contain real (non-filler) content while the lyrics line has a filler word, a
  more lenient threshold applies (`_FILLER_MATCH_FLOOR_PRIORITY = 0.5`),
  because the timing there directly determines when the karaoke content
  appears on screen.
- **B277 (first version - see "Included in v0.92" for the revision)** – lines
  often stayed "on" too long: the user traced this (partly) to
  `held_note_end`/`active_end`, which tested the vocal energy at a SINGLE
  RMS sample point (`window >= threshold`). Measured concretely
  (`active_end` on a line in "Lied A": raising `thr_ratio` from
  0.08 to 0.20 moved the cut-off point by only 0.02s), a stubborn low
  noise floor/reverb tail on individual sample points keeps hanging just
  above even a raised threshold, while the AVERAGE there is already
  (nearly) zero - exactly as the user described it ("the average waveform
  over 0.1 seconds is nearly 0"). A new shared
  `ritme._last_active_time(rms, times, mask, drempel)` tested a ~0.1s
  (`_ACTIVE_WINDOW_S`) sliding average instead of a single sample point;
  `held_note_end` (stretching, with floor/ceil) and `active_end` (clipping
  back, song-wide peak - B261 stays intact) were thin wrappers around this
  helper. Investigated separately and NOT in scope: the backing-choir case
  (energy stays 16-80% of the peak, so a genuine second voice, not noise
  or residual signal) - that requires real source separation and stays a
  manual correction, as the user confirmed.
- **B278** – the Karaokevideo tab showed no progress at all during
  "Video maken" (first render) beyond the subtle B229 yellow-button
  styling; the actual ffmpeg encoding progress went only to the bar on
  the Audio tab (`self._progress`/`self._status`, built in
  `_build_progress_group`, which hangs off `audio_layout` only).
  `_build_video_tab` now has its own `self._video_progress`
  (`QProgressBar`) + `self._video_status` (`QLabel`) under the button
  row; `_on_progress`/`_on_message`/`_set_busy` and the "video done"
  handling in `_do_render_video` now write there as well, so both bars
  always stay in sync without touching the background-task wiring
  itself.
- **B279** – separately from B277 (line length): the syllable alignment
  within a line could go wrong too. Root cause in
  `timing._spans_over_words`: all karaoke syllables were resampled in one
  flat pass, purely on relative POSITION, over the total original-word
  timeline. Shown concretely with "Ik zeg miauw." (9 syllables) against
  the original "hoe is het nou?" (4 words, the last one stretched to 3.42s
  by B194/B277): the syllable "auw." (the end of "miauw", positionally by
  chance inside the 4th word's window) inherited 3.42s, while "Ik" (1st
  syllable, rhythmically belonging with the short "hoe") got only 0.28s -
  a completely wrong ratio. A new two-stage ``_spans_over_words``: first
  the KARAOKE words (``_karaoke_word_groups``, which groups ``pieces`` on
  the leading-space boundary of ``split_line``) are projected
  proportionally onto the original words (the same even distribution used
  elsewhere in the codebase for lines and blocks), and only then are the
  syllables spread evenly within each matched word pair. Result on the
  same example: "miauw" (the whole word, linked to the stretched "nou?")
  shares its 3.42s over its 2 syllables (1.77s each), and "Ik" gets 0.51s
  (in line with the shorter first 3 original words) instead of 0.28s.
- pytest 413 green (397 + 16 new B274-B279 tests in `tests/test_v091.py`),
  pyflakes clean across modules/tools/tests.

Included in v0.92:
- **B277 revision** – the user explicitly asked to test B277 against
  real project data: compare "Lied_A"'s `timing.json` (his
  manually corrected version) with `timing_auto.json` (the same auto
  run) to see whether v0.91's approach gets closer. On that particular
  project both files turned out to be identical (no separate manual
  correction available as a reference) - after reloading from the
  shared folder this proved to be right, and the user said the "2
  previous projects" could be used as well (`Lied_B` and
  `Lied_P`, with the warning that the latter has the known
  backing-choir problem in places and is therefore less
  representative). On `Lied_B` (a clean test case after
  all, 47 lines, 31 of them with a difference >0.3s between auto and
  manual) v0.91's sliding-average approach turned out to help hardly at
  all (it improved only 2 of the 31 cases) - the real root cause was
  that a line's analysis window often runs on until the start of the
  next line, and "the last sample point above threshold" then picks up
  the BUILD-UP of that next line, even with a long silent gap in
  between. `ritme._last_active_time` has been rebuilt around a
  gap-based approach: scan from right to left for the first contiguous
  silent gap (`_SUSTAINED_SILENCE_S = 0.3`) between two above-threshold
  moments and return the last genuinely active moment before it, on the
  RAW RMS sample points (no more smoothing) - a combination of
  smoothing + gap detection was tested too but performed worse (a short
  surge of ~0.07-0.08 fraction could end up just above the threshold
  after averaging, smearing a genuinely long silent gap shut; on one
  line that gave a 4.3s deviation instead of 0.2s). Result on
  `Lied_B`: mean deviation 1.63s -> 0.28s, median 1.47s
  -> 0.25s, max 3.22s -> 1.43s. `held_note_end`/`active_end` remain
  thin wrappers around the rebuilt helper; their public signature and
  B261 song-wide-peak behaviour are unchanged. `tests/test_v091.py`'s
  B277 tests have been updated to the new gap behaviour (from 16 to 17
  tests: an extra test covers the "no long gap found -> old behaviour"
  path).
- **B277 follow-up check** – after the gap approach was delivered the
  user explicitly asked about further improvements. Two variants were
  tested empirically on all three projects (Lied_A,
  Lied_B, Lied_P): (1) instead of taking the
  FIRST silent gap (≥0.3s) from the right, pick the LONGEST gap in the
  window; (2) raise the sustain threshold to 0.4/0.5/0.6s. Neither
  improved the results across the board - "longest gap" did clearly worse
  on Lied_P (lines 0 and 40 overshot into a far too early
  cut-off, 5.2s and 6.9s off instead of 0.6s/2.1s), and a higher sustain
  threshold improved Lied_P slightly but made Lied_A
  worse. The current setting (first gap, 0.3s) stands; no change in
  `ritme.py`.
- **Line timing of Lied_A updated** – at the user's request
  `output/Lied_A/settings/timing.json` has been regenerated
  with the v0.92 insights (the existing file first set aside as
  `timing.json.bak`). Because there was no `project.json`/`cache/`
  context available to run the full pipeline, this was done surgically:
  `held_note_end`/`active_end` applied per line to the existing
  start/end times (audio: `vocal_demucs.mp3`), and wherever the end
  changed the syllables were redistributed via
  `timing._spans_over_words` with the original Whisper words from
  `origineel/woorden.csv` (23 segments, each overlapping 1-2 of the 46
  karaoke lines on a time basis - established by time overlap, not by
  1:1 index matching). That brought an edge case to light: on line 17
  ("Word jij een luiaard in een boom,") `active_end` found an incidental
  short breath-pause gap (0.348s, just over the 0.3s threshold) in the
  middle of the line, while the singing simply ran on afterwards until
  the real silent gap 1.7s further along - without a correction that
  would have set the last syllables to zero duration. Solved with a
  targeted guard in the regeneration script (not in `ritme.py` itself,
  see above): an `active_end` shortening is ignored if the cut-off point
  found lies more than 0.5s before the end of the last overlapping
  original word. Result: 6 of the 46 lines stretched via `held_note_end`
  (held notes such as "miauw.", "pinguïn,"), line 17 rightly left
  unchanged; the new end times land remarkably close to the original
  `timing_auto.json` values.
- **Button label fix** – the render button on the Karaokevideo tab was
  called "4. Video maken (eerste render)", even though the same button and
  function (`_do_render_video` → `pipeline.run_video` → always
  `timing.json`, never `timing_auto.json`) serves just as well for a
  re-render after a manual timing correction. Renamed to "4. Video maken"
  (NL and EN in `modules/taal.py`) so that the label no longer suggests a
  separate first-time-only action.
- The B277 tests and the new button-label test have been moved into a
  `tests/test_v092.py` of their own (following the existing convention of
  one test file per version) instead of growing further in `test_v091.py`:
  the 3 B277 tests have been moved out of it (16 → 13 in `test_v091.py`) and
  placed together with 1 new button-label test in `test_v092.py` (4 tests).
- **B280** – in the "Lied J" project (a parody of Waylon Jennings -
  Good Ol' Boys) the user added a Dukes-of-Hazzard dixie horn to the
  original, merged in with Clipchamp; that program exports as `.m4a`.
  `filesystem.SUPPORTED_EXTENSIONS` only knew `.wav`/`.mp3`, while
  ffmpeg/ffprobe (which already do all the audio analysis and conversion)
  handle any container format just as generically - so this was purely a
  whitelist extension, no new processing logic. Looked at more broadly than
  m4a alone, on request: `.flac`/`.ogg`/`.aac` have been added as well (all
  four supported by ffmpeg; common with lossless rips, Audacity exports and
  bare AAC streams). Changed: `SUPPORTED_EXTENSIONS` (6 extensions now,
  `.wav` stays first - no conversion needed when several variants exist),
  the `find_audio_file` docstring, the error message in `prepare_track`
  (which now lists all supported extensions instead of a hardcoded ".wav or
  .mp3"), the file dialog filter in `gui._choose_file`, the cleanup loop in
  `_generate_karaoke_from_original` (which only walked `.mp3`/`.wav`, now
  `SUPPORTED_EXTENSIONS`), and `export.export_result`: a source in one of
  the four new formats exports (just like mp3) to `karaoke_edit.mp3` -
  there is no separate "m4a/flac/ogg/aac output format"; the OUTPUT stays
  deliberately limited to mp3/wav (an explicit user wish, not mirroring the
  input). The existing test `test_export_unknown_format` used `.flac` as
  its example of an unsupported format; that has been updated to `.xyz` now
  that `.flac` is a valid input format.
- pytest 418 green (414 + 1 export test + 3 new B280 tests in
  `test_v092.py`), pyflakes clean across modules/tools/tests.

Included in v0.93:
- **Interjection timing (Lied J "Whoo!") - investigated, eventually dropped**
  – the user asked why `ritme._last_active_time` (B277) looks for a
  silent gap at all in the case of an interjection or shout, when it
  was meant for getting line lengths right in general, not specifically
  for shouts. He then asked for an empirical search for whatever brings
  `timing_auto.json` closest to the manually corrected `timing.json`.
  In total 9 signals were tested over two sessions (a
  gap-scan-direction fix: longest instead of first gap from the right;
  a higher and a lower sustain threshold; a Whisper/lyrics-based check
  of whether the next transcribed word after a line is a real lyric
  word or a stray sound; and the earlier B277 follow-up variants) - not
  one of them improved the general picture without causing a regression
  elsewhere (a fix for "yeah," for instance broke the legitimate short
  last-syllable case "t'rug" in line 6, because the two are
  acoustically indistinguishable: short and isolated between two
  silences). The user then steered explicitly: "those are exceptions, I
  care more about the general case now". Conclusion: within acceptable
  regression risk there is no robust general solution for this
  particular acoustic edge case; this item has been dropped from the
  build scope with no change in `ritme.py`.
- **B281** – the actual cause of the "Whoo!" problem turned out not to
  sit in `ritme.py` but in `songtekst.py`'s coupling DP: a multiple link
  (m21/m12, two lyric words against one transcription word or the other
  way round) was allowed on the basis of the COMBINED similarity, which
  let "allow" (from "Than the law will allow") link to "land Whoo!" in
  the DP backtrack (combination score 0.333) - the audience noise
  "Whoo!" was thereby pulled into the duration of "allow". A first
  attempt with a fixed combination threshold (`_MIN_MULTI_MATCH_SIM`,
  tried from 0.5 down to 0.34) turned out to be unable to separate the
  bug from the module's own "Kedeng Kedeng" ↔ "de trein" flagship case:
  that scores exactly the same combination-wise (0.333), so every
  threshold ≥0.34 blocked the legitimate link too and shifted the DP
  backtrack (it broke `test_align_matches_gedengedeng_and_de_trein` and
  `test_extra_intervals_finds_new_and_estimates_gap`). Fix: instead of
  the combined score, test against the BEST of the two SEPARATE
  half-similarities (`_m21_best_half_sim`/`_m12_best_half_sim`,
  threshold `_MIN_MULTI_HALF_SIM = 0.3`). That does separate the cases:
  with Kedeng, "Kedeng"↔"de" AND "Kedeng"↔"trein" both score around
  0.333 (the BEST clears the threshold), with "allow", "allow"↔"land"
  scores 0.0 and "allow"↔"Whoo!" 0.25 (the BEST does not clear it). Also
  checked that this is not too strict: "is"↔"ik zo" has one half at 0.0
  but the OTHER at 0.5, and "best of the two" (not "both required")
  rightly lets that legitimate link through. All 5 existing tests in
  `test_lyrics.py` plus 3 new tests in `test_v092.py` (Whoo! case
  blocked, Kedeng case still works, `_MIN_MULTI_HALF_SIM` does not touch
  m11 links) are green.
- **B282: "Terug uit origineel"** – on request, a counterpart to damping:
  in the damping editor you can now place green blocks next to the red
  damping blocks, which lay the corresponding piece of the ORIGINAL over
  the karaoke (instead of attenuating it), for sound that Demucs (or a
  manual edit) removed but that does belong there (a shout, a sound effect)
  - "Karaoke aanpassen" (step 4) can only damp, never put back something
  that is no longer there. New: `karaoke.RestoreInterval` +
  `karaoke.apply_restore()` (which replaces, rather than mixes, the karaoke
  samples within the window with resampled original samples, with the same
  in/out crossfade ramps as damping, applied AFTER the damping so that
  restored sound is not damped itself); `align.project_time_reverse` (the
  reverse direction of `project_time`: karaoke time → original time, needed
  because the user marks the window on the KARAOKE waveform but the
  matching original fragment has to be fetched); `ffmpeg.resample_to_match`
  (explicit target sample rate/channels, instead of `convert_to_wav`'s
  "stays the same as the source" - needed because original and karaoke can
  each have their own sample rate when supplied separately). Persistence
  via a new, separate store step `restore_fragmenten` (alongside
  `fragment_uitsluitingen`/the cluster damping) so that a later step-4
  rerun (a new cluster selection) does not wipe out the manual restore
  choices - `run_karaoke` and `apply_manual_damping` both reapply them, and
  `reset_damping` clears them together with the cached resample. Damping
  editor UI: `DampingCanvas` blocks have been extended from `[start, end]`
  to `[start, end, kind, label]` (kind = "demping" or "herstel"); a new
  "Terug uit origineel" button adds a green block; `_save()` splits the
  blocks by kind and calls the save callback with both the damping and the
  restore spans. The button that opens the editor used to require step 4 to
  have run already (`context.store.get_step("karaoke")`) - that has been
  relaxed to step 1 only (`pipeline.stored_wav`), so the restore function
  is reachable without a prior cluster selection. Validated with a targeted
  test (`test_apply_manual_damping_terug_uit_origineel`): the restored
  audio demonstrably comes from the original (RMS > 0.3 inside the window
  vs. ~0 outside it), and the choice survives a subsequent damping-only
  call.
- **B283: sound-cluster group / damped-fragments group** – on request the
  "Klankclusters" group has to disappear completely (empty or not, not merely
  be emptied) as soon as "Gedempte fragmenten" is active: whatever was ticked
  there already shows up under "Gedempte fragmenten". `_build_cluster_group`
  now keeps the group as `self._cluster_group`; hidden in
  `_refresh_fragments` (as soon as fragments are shown) and on a full project
  reset, visible again after a new step-3 analysis (`_show_analyse_results`)
  and on `_reset_damping`. On top of that, "Gedempte fragmenten" now has the
  flexible grow/shrink role when the window is resized, which used to sit
  with "Klankclusters" (`stretch=1`/`stretch=0` swapped on the audio layout,
  `scroll.setFixedHeight(140)` → `setMinimumHeight`).
- pytest 422 green (418 + 1 new restore test in `test_pipeline.py` + 3 new
  B281 tests in `test_v092.py`), pyflakes clean across modules/tools/tests.
  The only remaining failure is `test_language_for_uses_songtekst`
  (language-detection library behaviour, independent of every change in
  this version - present before and after all the B281/B282/B283 work).
- **B284: B283 correction, two bugs** – after installing on the local
  machine, Klankclusters turned out to be hidden already on simply OPENING
  or starting a project instead of only after step 4:
  `_reset_project_view` (called on every project switch) hid the group
  explicitly, whereas before it was always visible until fragments became
  active - a wrong assumption while building B283 ("a consistently empty
  state" turned out not to be consistent with the existing behaviour). A
  first isolated fix (just reverting that one line to `setVisible(True)`)
  solved that, but the user rightly pointed at a deeper problem:
  Klankclusters and Gedempte fragmenten sat as two SEPARATE widgets
  stacked in the audio layout, each with its own minimum height (64 and
  140) and stretch - switching one on or off let the other take the freed
  space, giving a window that jumps on every switch. Alternatives
  suggested: either guarantee the same size for both, or (as before B283)
  not have two separate groups at all. Chosen: both groups stay
  functionally separate (their own buttons and logic per phase, no mixing
  of cluster selection and fragment ticking), but they now sit in the same
  place in a single `QStackedWidget` (`self._cluster_fragment_stack`,
  added where the two separate `addWidget` lines used to be) with a shared
  minimum-height constant `_CLUSTER_FRAGMENT_MIN_H = 140` (both
  `scroll.setMinimumHeight(...)` calls now refer to it). All the separate
  `self._fragment_group.setVisible(...)`/`self._cluster_group.setVisible(...)`
  calls (4 places: `_reset_project_view`, `_refresh_fragments`,
  `_reset_damping`, `_show_analyse_results`) have been replaced by two new
  helpers `_show_cluster_group()`/`_show_fragment_group()` that call
  `self._cluster_fragment_stack.setCurrentWidget(...)` - never two
  `setVisible` calls set independently again, so no more risk of them
  drifting out of sync. Validated (offscreen,
  `QT_QPA_PLATFORM=offscreen`): a real `MainWindow` built with a temporary
  project, stack index at startup is 0 (Klankclusters), and the
  `sizeHint()` height of both groups is identical (209px) after switching
  via `_show_fragment_group()`/`_show_cluster_group()`. pytest stays 422
  green.

Included in v0.94:
- **Background** – on a real alignment ("Lied_S") the user ran into a
  mess at the end of the song. Investigation pointed to a 27-second
  transcription gap (169.44s-196.62s: "Espagna por favor" plus the full
  4x repeated outro "Lalaala lalalalalaa e viva Espagna") after which
  Whisper hallucinated "SPANNENDE MUZIEK" (already filtered out,
  "muziek" is on the fixed list) followed by "Heerlijke Heer, Heerlijke
  Heer." - neither word was on any hallucination list, so that last
  segment stayed in place as an anchor and pulled the alignment around
  it out of true.
- **Dead ends, investigated and honestly reported back before anything was
  built** – (1) the suspicion that "la" is not always taken along as a
  filler word would be the core of this particular case turned out on
  measurement not to hold: Lied_S's exact spelling ("Lalaala",
  "lalalalalaa") has an odd character length and therefore already
  fails `is_filler_word`'s exact-multiple check - so these words were
  already going through the normal DP alignment, not through the filler
  mechanism. And "Heerlijke"/"Heer" score at most 0.33-0.40 phonetic
  similarity with the full lyrics, with or without those words in the
  comparison set - well below any reasonable threshold. (2) "Ole!"
  (lines 1, 3 and 60) turned out NOT to be explained by the filler
  mechanism (it is not even in `_VOCALISE`), but to have exactly the
  same cause as the outro gap: Whisper transcribes "Ole!" nowhere in
  the entire song (verified with a grep over transcript.txt/woorden.csv
  - zero hits). For this kind of "there simply is no Whisper
  transcription of this word" case there is no reliable
  automatic-detection solution without unacceptable regression risk -
  hence the editor-visible marking (B287) as a safety net instead of a
  fifth detection heuristic. (3) Also looked into on the side
  (unrelated to this bug, a pure knowledge question from the user): is
  there an acoustic signal or MIR technique (pitch stability, spectral
  flatness, chroma width, HNR, singer diarisation, multi-F0 estimation,
  MedleyVox, CREPE/RMVPE) for telling a backing choir or several
  simultaneous singers apart from the lead vocal, as an alternative to
  the manual `[bg]` marking? None of these techniques turned out to be
  robust or production-ready enough; the user agreed to let this rest
  ("what we have works well enough in that area for now") - no change
  as a result.
- **B285: song-wide hallucination check** – `pipeline._filter_hallucinations`
  so far had only a fixed-word-list check (B141/B258): a segment is a
  hallucination if all of its content words are on
  `cluster.HALLUCINATIONS`, or (for the standalone signal word "zang")
  appear nowhere in the lyrics. "Heerlijke"/"Heer" are on no list at all,
  so they slipped through. A new, broader check (only as a supplement
  AFTER the existing fixed-list check, and only if that found nothing): a
  segment with at least `_SEGMENT_HALLUCINATION_MIN_KERNWOORDEN` (2)
  content words is dropped as well if (a) NONE of the content words
  matches the lyrics of this song even reasonably
  (`_SEGMENT_HALLUCINATION_MATCH_FLOOR = 0.65`) in phonetic terms - per
  content word the BEST match over the whole lyrics counts, not the
  average, because one word that does match somewhere is enough to spare
  the whole segment (the same principle as the existing "zang" check) -
  AND (b) Whisper's own LOWEST word confidence in the segment stays below
  `_SEGMENT_HALLUCINATION_CONF_CEILING` (0.6). That has to be explicitly
  the LOWEST, not the average: the actual "Heerlijke Heer" segment
  averages 0.63 (just above an average threshold of 0.6) but its lowest
  individual word confidence is 0.34 - a hallucination in which Whisper's
  language model "fills in" part of the sentence with high certainty
  despite weak audio gives exactly that kind of uneven pattern, and an
  average would have masked it. Without lyrics (`lyrics` empty/`None`)
  this broader check is skipped entirely - there is then nothing to weigh
  "matches nothing anywhere" against. Testing against the phonetic-key
  comparison turned up a catch: "heer" loses both its 'h' and its 'r' in
  phonetisation (`cluster._DROPPED`) and then has only one character left
  ("e") - by chance identical to the key of the lyric word "E" (from "E
  viva Espagna"), which gave a false match of 1.0. Solved with
  `_MIN_BROAD_MATCH_KEY_LEN = 2`: a phonetic key shorter than 2 characters
  does not count in the broader check. Kept backwards compatible via a new
  optional `dropped_out` argument (instead of changing the return value) -
  all 6 existing direct calls in `test_pipeline.py`/`test_v084.py` keep
  working unchanged. Validated against the 10 real projects currently on
  the installation (Lied_S, Lied_N, Lied_P,
  Lied_B, Lied_T, Lied_J,
  Lied_O, Lied_I, Lied_G,
  Lied_A): besides the "Heerlijke Heer" hallucination (Lied_S)
  the broader check also caught three previously unnoticed hallucinations
  and artefacts in other projects - "TV Gelderland 2021" (Lied_N,
  right at the end, presumably a broadcast watermark on the source
  recording), "Alright, stop!" (Lied_P) and "Thank you."
  (Lied_T, one of the best-known Whisper hallucination
  phrases) - every one of them an English phrase without a lyrics match
  and with a low lowest-word confidence. None of the 10 projects lost a
  segment that was rightly kept before B285.
- **B286: repeated filler sounds as deliberate lyrics** – the user
  rightly noted that the reverse holds as well: if "la la la" is
  literally in the lyrics, it is not incidental filler to be skipped.
  New: `songtekst.is_repeated_filler_line` (true if every word on a line
  is a filler sound AND the line has at least 3 words) and
  `repeated_filler_lines` (the corresponding line numbers).
  `align_lyrics` now excludes such lines from the normal filler skipping
  (`skip_filler`) - a word only counts as a "filler word to skip" if it
  is both a filler sound AND not on a deliberately repeated line. This is
  (as shown above) not the cause of the Lied_S bug itself, but it is a
  correct, standalone improvement for songs where this pattern does
  occur.
- **B287: three status markers in the coupling editor** – as a safety net
  for all the "word cannot be found" cases (including "Ole!", B285's
  filtered hallucinations, and ordinary filler words) every lyric word in
  `pipeline.word_coupling_view` now gets a `status`: "gekoppeld" (has a
  link, or is bg/manually pinned - appearance unchanged),
  "vulwoord_overgeslagen" (a filler sound that could not be recovered
  through the B276 anchor window), "hallucinatie_gefilterd" (its estimated
  position - the anchor window between the nearest linked neighbours, the
  same approach as B276 - overlaps a segment filtered out by B285) or
  "geen_match" (all remaining cases, such as "Ole!"). Backing-vocal words
  (`bg`) deliberately get no marker: those are handled separately already,
  even when the user left a word unlinked on purpose. Order of precedence
  when several causes are possible: hallucination overlap first (the most
  concretely demonstrable), then filler word, otherwise "geen_match".
  `modules/koppeleditor.py` now draws unlinked lyric words with a dotted
  border in a colour of their own plus a short, deliberately untranslated
  label - orange "[vul]", red "[?]", purple "[hal]" - modelled on the
  existing "[crowd]" pattern in `timingeditor.py`. A manual selection
  (blue border) always takes precedence over the status colour, so it
  stays clear what you clicked on.
- pytest 440 green (422 + 18 new B285/B286/B287 tests in `test_v094.py`),
  pyflakes clean across modules/tools/tests (the only remaining pyflakes
  warning, `np` as a forward-ref type hint in
  `_prepared_restore_intervals`, already existed before v0.94 and falls
  outside this release). The only remaining test failure is
  `test_language_for_uses_songtekst` (language-detection library
  behaviour, independent of every change in this version).

Included in v0.95:
- **Background and approach** – the user asked for the whole codebase to
  be gone through for logic, dead code and translatability (and eventually
  English names). That review was done as four parallel sub-investigations
  (dead code, translatability, Dutch identifiers, correctness). Important
  for trusting what follows: every bug reported here was first reproduced
  with a concrete failure scenario before anything was changed, and the
  findings that did not survive that were dropped instead of being fixed
  "just in case". None of these bugs had been reported by the user; they
  were sitting there quietly.
- **B288: the filler-word priority threshold tested the wrong number** – `_filler_priority_lines`
  (B276) returns LINE NUMBERS from the karaoke text, but
  `songtekst.align_lyrics` did `if i in priority` with `i` = the index in
  the word list. Because every song has many more words than lines, the
  more lenient threshold practically never kicked in where it was meant
  to, and it did kick in for the word whose index happened to equal a
  priority line number. Now `lyrics[i].line in priority`. The docstring of
  `_filler_priority_lines` also promised "compares songtekst.txt and
  karaoketekst.txt line by line", while the function never opens
  songtekst.txt (nor does it need to: the lyrics side is tested in
  `align_lyrics`) - corrected as well.
- **B289: `lang="nl"` in a boolean field** – `timing.Syllable.lang` means
  "long held note" and drives the underlining in `video.py`;
  `timedline_from_text` filled the string `"nl"` in there, a mix-up with
  the language parameter elsewhere in the same module. A non-empty string
  is truthy, so every syllable counted as a held note as soon as the video
  was rendered from the original lyrics (and in the stress editor).
  Checked in the real `timing.json` files of all 10 projects on the
  installation: they hold `False` everywhere, so this bug lived only in
  the render and the editor and not in stored data - a code fix was
  enough, no migration.
- **B290: crash with more vocal windows than words, hidden by a safety net**
  – `timing.distribute_over_windows` clamps the word boundaries per
  window, but `max(vorige + 1, ...)` could run past the last word as
  soon as a line had `aantal_woorden + 2` or more windows;
  `woord_spans[wi]` then raised an IndexError. Measured exhaustively: 2
  words/4 windows, 3/5, 4/6, and so on. The real problem sat a layer
  higher: the call in `pipeline._apply_energy_word_timing` sits inside
  one broad `except Exception` around the whole step, so one problem
  line silently dropped the energy word timing (B234) for the complete
  song, with only a line in the log. Two fixes: surplus windows are now
  merged beforehand at the SMALLEST gap between them (this keeps exactly
  the clear pauses that B234 is about, and keeps the line's outer span
  intact), and the call is caught per line so that only that one line
  loses its refinement. Verified over 96 combinations (1-8 words x 1-12
  windows) for crashes AND for the invariants: no syllable disappears,
  times increase and do not overlap.
- **B291: `blok` and `uitgeschakeld` were lost on a text correction** – `pipeline.sync_timing_with_text_change`
  built the new `TimedLine` WITH `crowd_section` and `kwaliteit` but
  WITHOUT `blok` and `uitgeschakeld`, which therefore fell back to 0 and
  False. If you corrected a typo in a line you had disabled earlier
  (B180), that line was simply back in the video afterwards, and the block
  layout of the timing editor (B127) collapsed to block 0. The docstring
  explicitly promises that only text and syllables change; that is true
  again now.
- **B292: loose ends from v0.93/v0.94 (my own work)** – the `floor`
  parameter that was added to `_word_in_lyrics` for B285 was never called
  with anything but the default, while the docstring suggested that the
  broad song-wide check used it; that check goes through
  `_best_lyrics_match` with a threshold of its own. Anyone going by that
  docstring to adjust B285 would have changed the wrong thing. Parameter
  gone, docstring set straight. Furthermore
  `karaoke.restore_intervals_to_dicts` and `_from_dicts` (B282) were never
  called AND described a different format from what is actually stored
  (`restore_fragmenten` holds triples, not dicts) - removed.
- **B293: dead code** – gone: `fonetiek._lang_dir_name`,
  `pipeline.TrackProgressCallback`, `pipeline.detect_words` (which did
  exactly what `detect_tracks(parallel=False)` does; two entrances to the
  same step 1 means a change to the one silently passes the other by) and
  the dead `fallback_offset` parameter in `align._smooth_regions` (a
  leftover from the median fallback that was replaced by trend detection
  in B249). `gui.py` had a literally identical private copy of
  `cluster._format_time`; that is now one public `cluster.format_time`.
  The docstring of `fonetiek.generate_language` promised "built-in hints"
  that do not exist - made honest instead of dropping the parameter,
  because that is logically where they belong. With the numpy annotation
  behind `TYPE_CHECKING`, **pyflakes is now completely clean** across
  modules/tools/tests/KaraokeTool.py; that one warning had been there
  before this round.
- **B294: functions used only by tests - deliberately NOT removed** – the
  review found twelve of them. Only `detect_words` was dropped, because
  there is a demonstrably equivalent production replacement for it. The rest
  stays, on purpose: `timing.best_effort_skeleton` (plus `_cascade_spans`,
  `_build_line`, `line_assignments`) is a substantial quality cascade
  (syllable/word/line) that feeds the `kwaliteit` field used all over
  timing.json - that is a branch that came loose rather than dead code, and
  throwing it away on a hunch is worse than leaving it in.
  `timing_rules.clamp_refinement` and the constants
  `KIND_DURATION`/`KIND_REFINE` belong to the prepared (and in this document
  described) per-block vocal-onset work. `config.TrackSettings` stays
  because `tracks` is in the real `config.json`: removing it would let that
  key quietly disappear. The other candidates (`audio.duration_seconds`,
  `taal.current_language`, `ritme.count_repetitions`,
  `pipeline.export_demucs_karaoke`, `cluster.format_overview`,
  `modellen.info_text`) are small, correct and tested functions; each of
  them deserves a decision when it is used, not a sweep.
- **B295: dead translation keys** – 14 keys were still in both
  dictionaries but were called nowhere, not even via the dynamic
  `t(f"...")` patterns: `options_group`, `analyse_on`, `analyse_hint`,
  `render_audio_demucs`, `analyse_toggle_log`, `track_required_body`,
  `alignment_remade`, `mark_ok`, `mark_missing`, `open` and the four
  `video_input_*` (orphans of a dialog that was replaced by an error
  message).
- **B296: visible text outside the translation layer** – the nl and en key
  sets were neatly in balance, but there was a lot of Dutch outside `t()`
  that the user does get to see. Now translatable: all 24 `PipelineError`
  messages (which end up in a QMessageBox via `_on_failed`), the complete
  HTML cluster report (title, headings, footer, and the `lang` attribute),
  the file dialog filters, the "waveform appears after..." text, the warning
  about lines running off screen, the names of the video input items (which
  sit inside an already translated message, so they had to come along) and
  the source selector in the timing editor. That last one showed the raw
  values "origineel"/"karaoke"/"zangstem"; it now shows the translated name
  and keeps the raw key as item data, so that the lookup in `audio_paths`
  stays unchanged. There are now 320 keys per language, in balance. A
  regression test guards against a literal `raise PipelineError("...")`
  coming back.
- **B297: references to steps that do not exist** – messages spoke of
  "stap 2 (Analyse)" and "stap 3 (Uitlijnen)" while the buttons are called
  1 Detecteer woorden / 2 Woorden koppelen / 3 Analyse / 4 Karaoke
  aanpassen and a separate Uitlijnen step no longer exists (that runs
  automatically via `ensure_alignment`). `prereq_need_analyse` also
  referred to "2 Analyse" in both languages. All the texts now name the
  real button; a test guards that.
- **B298: internal bug reference on screen** – the tooltip
  `line_toggle_tip` ended in "(B180)" in both languages. A test now checks
  for any `B<number>` pattern in all visible texts.
- **B301: unchecked threshold and a misleading merged label** – `align.min_confidence`
  was the only threshold without a check in `config._validate`, while 0.0
  means that windows with confidence 0 slip through the filter and
  `np.average(..., weights=...)` then divides by a weight sum of zero. Now
  bounded (0 itself excluded), plus a fallback to the unweighted mean in
  `_build_regions` in case such a group gets there by some other route.
  And `karaoke.merge_intervals` kept only the label of the first fragment
  when merging, so a box that damped both "oe" and "woo" showed up in the
  damping editor as "oe"; the label now names all the sounds ("oe+woo",
  without repetition) and the damping becomes the strongest of the merged
  fragments.
- **B302: outdated "still open" lists** – two lists in this document named
  B139, B189, B191, B193, B194/B195, B196, B198, B201/B202 and B136 as
  open. Checked: apart from B139 (the remainder) they have all been built
  in later versions (with an implementation in `modules/`), and
  `compare_models` (B136, "can go later") has already been removed. The
  lists gave anyone reading them a wrong picture of what was still to do;
  they have now been struck through with a pointer to where the work sits.
- **Deliberately NOT included in this version** – the rename to English
  identifiers and docstrings (B299) and the accompanying in-place
  conversion of the existing JSON files (B300). Those two belong together
  and were kept apart on request, so that the bugfixes above can be tested
  without the noise of thousands of renamed lines.
- pytest 468 green (458 + 28 new B288-B302 tests in `test_v095.py`, with 4
  existing pipeline tests updated to the new error texts), pyflakes
  completely clean, nl/en key sets equal (320 each). The only remaining
  test failure is `test_language_for_uses_songtekst` (language-detection
  library behaviour, independent of these changes).

Included in v0.96:
- **B299/B300: fully English codebase, with conversion of the existing data.**
  Carried out in ten phases on request, with a green test suite and a
  restore point on the pc after each phase (the assistant's working
  environment resets on a reboot; that happened three times during this
  job and was caught every time without loss). The full work list with all
  the translation tables is in `docs/hernoeming_B299_B300.md`.
- **What has been renamed** – 13 module names; ~800 identifiers (variables,
  parameters, functions, classes); the dict keys that live only in memory;
  all docstrings and comments; and all the stored keys in `config.json`,
  `project.json`, `timing.json`, `clusters.json`, `statistieken.json` and
  the language registry, including file and folder names.
- **What has deliberately stayed Dutch** – `songtekst.txt` and
  `karaoketekst.txt` (the user creates and edits those himself and they
  appear all through the manual), the markup in them (`[crowd]`, `[bg]`,
  ...), the Dutch interface texts in `translations.py` (that is the
  translation, not code) and this documentation.
- **One deliberate departure from a literal translation** – the field
  `lang` on `Syllable` meant "long held note", not a language code. It is
  now called `held`. That exact confusion was the cause of B289 (every
  syllable was underlined because it held `lang="nl"`); with `held` that
  mistake can no longer be made.
- **Five lessons the tooling now enforces.** This job nearly stalled five
  times on the same kind of mistake; they are written down here so that a
  future rename does not have to discover them again.
  (a) *Measure collisions per scope, not globally.* `songtekst` -> `lyrics` looked
  fine until it turned out `lyrics` was already a variable 41 times: the module
  disappeared behind a local name (`lyrics.repeated_filler_lines(lyrics)`). Same
  for `taal` -> `language` (17x). They became `song_text` and `translations`.
  Inside functions the same held for ten names, e.g. `vensters` -> `windows` where
  `windows` was already the parameter.
  (b) *Rename references only, not declarations.* The first version of the
  tool also renamed the dataclass field `AppConfig.analyse` to `analysis`
  - a `config.json` key, so a completely different phase - and thereby
  broke all the `config.analyse` references.
  (c) *Keyword arguments are `ast.keyword`, not `ast.Name`.* That left
  `timing_report(bron_karaoke=...)` behind while the parameter was already
  called `source_karaoke`.
  (d) *Strings link things too.* `@pytest.mark.parametrize("n_woorden,...")`
  and `caplog.at_level(logger="modules.songtekst")` refer via a string to
  something that did get renamed.
  (e) *Know which layer owns a key.* `timing_eval.py` READS timing.json,
  so its input keys belong to the stored format and not to the internal
  report dicts. And the translation key `"origineel"` is tied to the track
  identifier, which is in turn tied to file names - one loose replacement
  of it hit `TRACK_ORIGINEEL`, `origineel.wav` and the step names in one
  go.
- **The data conversion (B300)** – `tools/migrate_b299.py` runs on the
  installation itself. It makes a `.pre_b299.bak` of every file it
  touches, is idempotent, reports unknown keys loudly instead of leaving
  them silently in place (that last part is exactly how `config.py` loses
  settings: unknown keys are ignored with only a log line), and checks
  afterwards that every value from the backup can be found again under its
  new key. Tested beforehand on a copy of the real project data: 0 lost
  values, and the new code reads the converted `config.json`,
  `timing.json`, `project.json`, `clusters.json`, `statistics.json` and
  `languages/nl.json` correctly.
- **Verification of phase 4** – that only docstrings and comments were
  changed (and no code) was not taken on trust but established
  mechanically: for each of the 33 modules the AST was compared with the
  docstrings blanked out. All 33 identical.
- pytest 468 green (1 known, unrelated failure), pyflakes clean, GUI smoke
  test fine in both languages.

Included in v0.96.1:
- **Background** – after moving to v0.96 the user reported two things: an
  error during the analysis of Lied_S, and the feeling that the coupling
  was doing worse. Those turned out to be two unrelated matters with
  different causes, and only one of them was my fault.
- **B303: a built-in function renamed (my fault).** The B299
  translation dictionary had the Dutch "map" as `map` -> `dir`. The
  renamer applied that to Python's built-in `map()` as well,
  turning `', '.join(map(str, sorted(suggested)))` in `gui.py` into
  `', '.join(dir(str, ...))`. `dir()` takes at most one argument,
  so the analysis crashed as soon as clusters were suggested. The
  damage is bounded, and that was measured, not assumed: all the
  calls to built-in functions were counted in v0.95 and v0.96, and
  the only difference was `map 1 -> 0` and `dir 0 -> 1`.

  Why no test caught this: the line sits in a GUI callback
  (`_show_analyse_results`) that only runs if the analysis actually suggests
  clusters - a path the suite does not touch. And my collision check during
  B299 only looked at whether the TARGET name was already in use, never at
  whether the SOURCE word IS a built-in name. That hole has now been plugged
  with three tests in `tests/test_v0961.py`, one of which immediately found
  a second blemish as well (a pointless identity rule `list` -> `list`).

  A distinction recorded in those tests: a source word that is a builtin
  is fatal (working code silently changes meaning, without a syntax
  error). A target word that is a builtin (`alle` -> `all`, `reeks` ->
  `range`) is less bad: that only shadows, and only within that one scope.
  Those are allowed, but a separate test guards the case where that
  shadowing actually bites.
- **CORRECTION (v0.96.2): the coupling WAS my fault after all.** The
  conclusion below ("not caused by the rename") was right for the coupling
  logic, but missed the cause a layer deeper. See the "Included in
  v0.96.2" block for the full chain. I am leaving the original reasoning
  in place because it is correct in itself and shows where the analysis
  fell short: I compared the code, but did not ask which audio file
  actually went into Whisper.
- **The coupling: not the coupling logic.** This was checked three ways
  before anything was changed. (1) The same lyrics and transcription of
  Lied_S put through v0.93, v0.95 and v0.96: all three 222
  transcription words, 225 of 257 lyric words linked, only "MUZIEK"
  filtered out, zero words with a different link. (2) The full coupling
  view including `extend_coupling` and `creative_couplings` (without the
  manual pins) is identical too. (3) For all 32 modules the function
  structure was compared with names and texts ignored: not a single
  change in the logic.

  The real cause: Whisper ran again on 10 August and gave 23 segments
  instead of the 36 of 7 August (223 against 225 words). Same model, same
  language, same `initial_prompt`, and a bit-for-bit identical source mp3
  - but a different derived wav. Segments are the anchors for the
  alignment, so 23 long segments give far less grip than 36 short ones.
  The better transcription was still complete in the diagnostics history
  and has been put back (see below).
- **B304: gap in the one-off conversion.** It renamed only folders called
  exactly `origineel`. As a result `cache/<lied>/demucs_stems_origineel`
  stayed put in five projects while the code was already looking for
  `demucs_stems_original` - so Demucs ran again from scratch, minutes per
  song. The conversion now also handles folder names ending in
  `_origineel`, via a separate `dir_target_name` function that the test
  checks directly.
- **B305: the better transcription put back.** The 36-segment run of 7
  August has been written back from
  `output/Lied_S/diagnostics/transcription_original.json` into the cache,
  with the Dutch keys converted to the English ones. The worse run has been
  kept as a backup (`.pre_b305.bak`), and `wav_sha1` in project.json has
  been set to the current wav so that Whisper does not start over anyway.

  **Measured effect, and it was disappointing**: word coupling went from
  225 to 227 of 257 words - two words gained, no more. So the difference
  between 23 and 36 segments mainly affects sentence anchoring and the
  timing (`couple_timing` uses segments as per-sentence anchors), and far
  less the word-by-word coupling. Anyone who wants to pin the complaint
  "the coupling is getting worse" on the segment count alone is
  overestimating that link; the gain is probably in the line timing.
- pytest 472 green (468 + 4 new), pyflakes clean.

Included in v0.96.2:
- **The real cause of "the coupling is getting worse" - and that was my
  migration gap, not Whisper randomness.** In v0.96.1 I concluded that the
  rename had nothing to do with it, because the coupling logic was
  demonstrably identical. That was right but incomplete: I had never
  checked WHICH audio Whisper gets. Not the mix but the Demucs **vocals**
  (`detect_track`, `wav_path = stems["vocals"]`). The chain:

  1. B304 (my migration renamed only folders named exactly `origineel`)
     left `cache/<lied>/demucs_stems_origineel` in place;
  2. the code looked for `demucs_stems_original`, found nothing, and ran
     Demucs again from scratch;
  3. Demucs is not bit-reproducible, so a different vocal track came
     out;
  4. `wav_sha1` (the hash of THAT vocal track) no longer matched, so
     Whisper ran again;
  5. that run gave 23 segments instead of 36.

  Proof, not reasoning: the sha1 of the OLD `vocals.wav` is
  `c1c3c83e...` - exactly the `wav_sha1` of the 36-segment run of 7
  August; that of the NEW one is `aa8ec41f...` - exactly that of the
  23-segment run of 10 August.
- **A mistake in my own v0.96.1 repair, found during that analysis.** At
  B305 I set `wav_sha1` to the hash of the MIX (`cache/<lied>/original.wav`)
  while the code hashes the VOCALS. The cache check would therefore have
  failed at the next analysis anyway and Whisper would have run again -
  the repair would have undone itself. The vocal track belonging to the
  restored transcription is now back in place and `wav_sha1` matches it.
  Measured across all projects: the five with a vocal track in the cache
  reuse their transcription (Lied_S with 36 segments); the other five
  have no Demucs stem in the cache at all, which was already the case and
  is unrelated to these changes.
- **B306: the "known failure" was not a bug.** `test_language_for_uses_songtekst`
  had been red for many versions and was dragged along each time as a
  "known, unrelated failure". The cause was simple: the test needs
  `langdetect`, an OPTIONAL library. Without it `_language_for`
  deliberately falls back to "auto", exactly as intended - so the test
  checked behaviour that was not there. It now skips with
  `pytest.importorskip` instead of standing red. The suite is fully green
  for the first time in ages (472 passed, 1 skipped), and a REAL
  regression in language detection will now show up against the green.
- **Lesson.** Twice in a row I drew a conclusion from a code comparison
  ("the logic is identical, so it is not my doing") while the problem sat
  in the DATA chain feeding that code. After a rebuild, a regression
  raises not only the question "did the code change" but also "is the code
  still getting the same input".

Included in v0.97.0:
- **Reason** – the user started "Lied_S" over and asked four things
  at once: why the hallucinations "Heerlijke Heer" and "SPANNENDE
  MUZIEK" still came through when the lyrics should have exposed them,
  what was detected but is not being shown, why the colour markings
  from an earlier session did not fully come back, and whether the
  la-la-las at the end could not simply be timed. With one hard
  constraint attached: **the solutions have to be generic**, not
  tailored to this one song.
- **B307: the hallucination check looks at the SPOT, not just at the
  whole song.** The check from B285 asks "does this segment resemble
  anything anywhere in the lyrics?". That is too lenient at exactly the
  spot where Whisper hallucinates most often: after a long silence, at
  the end of a track. "SPANNENDE MUZIEK" scores a perfect 1.00 song-wide
  - because "muziek" really is sung in "Ik hou van dansen en muziek",
  halfway through the first verse. The user's idea gave the key: the
  lyrics carry no times (working those out is the whole point of this
  tool) but they do carry the right word order. So the nearest coupled
  anchors before and after a segment define a window in the lyrics that
  the segment has to fit into. In that window (the outro) "muziek" does
  not occur at all and the score drops to 0.38.
  Two guards keep the check safe: a segment in which the alignment did
  couple something is never touched, and Whisper's own word confidence
  has to be low (the same safety net as B285). On top of that the
  window is widened to at least twelve words, because two anchors right
  after one another otherwise leave a window of one word that almost
  nothing matches.
  Measured on the nine projects with usable data: exactly three extra
  segments drop out - "SPANNENDE MUZIEK" (Lied_S, 197.1 s), "Thank
  you." (Lied_J, 18 s after the last real line) and "C'est parti !"
  (Lied G, confidence 0.01, 19 s after the last
  line). All three real hallucinations; the coupled word count stays
  exactly the same over all projects together (2037). The minimum window
  is deliberately twelve: from 1 through 16 words the outcome does not
  change, and only from about 25 does "Thank you." slip through again.
- **B308: "Whisper heard nothing here" is something other than
  "hallucination filtered out".** The 21 outro words were marked `[hal]`
  because a filtered-out segment happened to fall in their anchor window.
  The real cause was quite different: for 27.6 seconds nothing came out
  of Whisper at all. That is a different problem with a different
  solution, so the editor was pointing the user the wrong way. A word
  whose anchor window contains no kept segment at all and is at least
  four seconds long now gets its own status `transcription_gap` with a
  calm grey-blue marking `[leeg]`. That takes precedence over the
  hallucination marking: if there is nothing there, that is the cause.
- **B309: the filtered-out detected words are visible again - and
  couplable.** This was the unfinished half of an earlier wish ("if
  things get left out, still show them in the editor, so they can be
  coupled if it does turn out to be needed"). The bottom row already
  marked the consequences (B287), but the discarded words themselves
  were no longer in the top row at all. They are in it now, struck
  through, in the same purple as the `[hal]` marking below it;
  automatic coupling leaves them alone, and the user can still couple
  them by hand. A legend has been added as well: four markings without
  any explanation is guesswork.
  Side catch that matters more than the looks: until now the number of a
  detected word depended on what the filter decided. Every filtered-out
  segment shifted all the numbers after it, and thereby quietly moved the
  manual couplings behind it - B307 would have made that worse. The
  numbering now counts the full transcription, so filter decisions no
  longer touch the couplings. Existing projects are converted once
  (marking `layout: full` in `word_coupling`).
- **B310: timing la-las, generically.** Three separate defects propped
  each other up.
  (a) A run of filler lines at the END of a track has no anchor behind
  it, so the interpolation marched on with the median line duration.
  With short coupled lines that stops far too early: the whole outro got
  squeezed into 169-188 s while singing goes on until 204.5 s. Where the
  singing really stops is known - the end of the last vocal-active
  window - and that now bounds the last line. Deliberately not
  `active_end`: that looks for the first sustained silence AFTER the
  anchor (B277) and would stop at the first pause inside the outro.
  (b) Picking the strongest `expected` energy onsets regularly produced
  two pulses from the same note (the attack and the body, 70 ms apart),
  and thus lines of 0.07 s. There is now a minimum mutual distance of
  0.6 times the average line spacing.
  (c) If there were too few usable onsets, nothing happened at all and
  the even interpolation stayed - including lines across instrumental
  silences. The lines are now distributed proportionally over the
  vocal-active windows, with no line falling across a pause and no
  sliver of a window of a few hundredths swallowing a whole line.
  On top of that a quality gate: if the onset placement yields a line of
  less than 0.4 s it is wrong, and the whole run is spread over the sung
  time after all.
  Result on the real projects: Lied_S gets "Espagna por favor" at
  170.5-173.9 s (exactly the sustained closing line), "Ole!" on its own
  shout at 176.2 s and the seven la-la lines neatly spread over the la-la
  block from 180.2 to 204.5 s. In "Lied I" the eighteen
  "da da da" lines land on the two sung windows instead of half across
  the silence; in "Lied J" and "Lied P" four lines of 0.1 s
  disappear. Where there was nothing to improve (Lied A, 0
  unreliable lines) nothing changes.
- **What is NOT possible, and why.** Coupling the la-las to transcription
  words cannot be done: there is not a single transcription word there to
  couple to. Timing them can be done, because the singing is simply there
  in the vocal track (24.2 s of sound in the 27.6 s gap). That is exactly
  why the solution lives in the timing and not in the coupling.
- **Method.** Every threshold was measured on the real project data
  instead of chosen, and each of the four parts was checked with a
  mutation test: the line in question switched off temporarily to see
  whether a test really does go red. Two tests turned out to be idle at
  first (they passed without the fix too) and were rewritten until they
  describe the actual measured case - among them the double onset at
  180.14 and 180.21 s from "Lied I".

Included in v0.98.0:
- **Reason** – the user put the principle more sharply than the code
  did: "if the transcript can be changed in step 1, then everything
  derived from it afterwards has to go. That really goes for all the
  steps. If you change the original music, all the music, transcriptions
  and timings derived from it are no longer right either." With the
  instruction to write that chain down and keep it up to date.
- **The audit.** Mapped from source file to video: every step key, every
  project value, every file the program writes, and what its content
  depends on. Eighteen gaps found. The worst five: the cluster selection
  survived new audio (and then ducked at the timestamps of the PREVIOUS
  track); `fragment_exclusions` and `restore_fragments` kept their
  absolute times on a timeline that no longer existed; the marking
  `karaoke_from_original` survived a new original, after which the
  alignment was skipped with offset 0 while the karaoke belonged to the
  previous original; the Demucs stem cache had no source checksum
  (exactly the failure mode that wrecked v0.96, because Whisper
  transcribes the vocal track); and the old `karaoke_edit.mp3` survived
  invalidation and was then picked as the audio source for the video.
- **Two hidden couplings that explain a lot.** `karaoketekst.txt` steers
  the WORD COUPLING of the lyrics through `_filler_priority_lines`, and
  therefore the line times - your parody text partly determines which
  original words get coupled. And `songtekst.txt` sits in Whisper's cache
  key (as initial prompt), so a text change can force a complete
  re-transcription.
- **The solution is not yet another list.** The knowledge about what
  depends on what lived as hand-written key lists in three functions;
  every new step meant somebody had to add it to the right list, and
  that is exactly what kept going wrong. That knowledge now sits ONCE,
  as data, in `modules/dependencies.py`: 65 artefacts that each name
  what they are derived from. Invalidation is therefore no longer a list
  to maintain but a question to that graph - what depends, directly or
  indirectly, on what changed? All call sites now go through one
  `pipeline.invalidate(context, ["input:lyrics"])`.
- **Noticing that something changed outside the app.** There was no
  checksum at all of `songtekst.txt` or `karaoketekst.txt`: editing them
  in Notepad was completely invisible. There are now sha1 fingerprints
  of both texts and of the logo, plus a signature per settings group.
  `sync_input_changes` runs at the start of every step, so no route can
  get around it. That also closes the gap that
  `advanced.forced_alignment` was not in the transcription cache key -
  that option rewrites the word times, but switching it off changed
  nothing because the cache kept hitting. The Demucs stems get a
  `source.sha1` beside them; stems from before this version have none
  and stay usable, because throwing away a good separation costs minutes
  per track.
- **`ProjectStore.clear_meta`.** `clear_step` touches only `steps` by
  design, so the project-wide markings (`karaoke_from_original`,
  `vocal_onset_s`, `language_choice`) survived EVERY invalidation. There
  simply was no counterpart to `set_meta`.
- **What deliberately does NOT expire.** Throwing away too much costs
  handwork and is just as wrong as throwing away too little. Changing the
  parody text costs no manual word couplings (those are about lyrics and
  transcription); a fresh residual-vocal transcription costs no handwork
  on the original (which did happen: invalidation was not per track); the
  alignment survives a new transcription (it is computed from the two
  audio files, not from the text - throwing it away anyway meant redoing
  the slow offset determination for an unchanged answer); the project
  name and the video titles survive everything; and the rendered video is
  never thrown away - it costs minutes and the user decides that himself.
- **Keeping it up to date without it rotting.** Two tests carry this
  design. `test_elke_stap_en_meta_staat_in_de_keten` searches `modules/`
  for every `set_step`/`get_step`/`clear_step`/`*_meta` key and demands
  that it appear in the chain: whoever adds a step without deciding what
  it is derived from gets red instead of silently stale data six months
  later. `docs/dependencies.md` is generated by
  `tools/write_dependency_doc.py`, and a test compares the file with what
  the generator produces, so the document cannot fall behind the code.
  That is the answer to "keep this up to date": not a document that asks
  for discipline, but a test that enforces it.
- **Measured on the real projects.** All ten projects on the pc have a
  matching checksum, so the upgrade throws nothing away. Checked on a
  rebuilt v0.97 project as well: the first run after the upgrade removes
  nothing and only adds the fingerprint steps, a second run does nothing
  at all, and only an edit in Notepad makes the right six derivatives
  expire.
- **Lesson.** Three of the six red tests after the rebuild were not a
  regression but a test fixture that lied: `source_karaoke` with
  `"sha1": "x"` next to a real file. The new source watch was right. A
  fixture that asserts something which is not true on disk hides exactly
  the kind of fault you are looking for.

Included in v0.98.1:
- **B312: the dependency chain threw a fresh transcription straight
  back out.** The user started Lied_S over and ran "1 Detecteer
  woorden" (detect words). `project.json` dutifully reported 28
  segments and 207 words, but
  `cache/Lied_S/transcription_original.json` no longer existed. The
  log pointed right at it: *"Derivatives removed after change of
  whisper_original: cache:transcription_original"*.
- **Cause.** `invalidate_after_fresh_transcript` means "the transcription
  has been renewed, wipe what rested on the PREVIOUS one". The chain
  delivered everything depending on `whisper_original` - including the
  transcription file itself, which is derived from that step too. The
  missing distinction: a step and the file it writes are one thing made
  in one action - the step is the bookkeeping, the file the content.
- **Solution.** `dependencies.direct_products`: a file whose only source
  is one artefact is that artefact's own product and stays as long as the
  artefact itself is not explicitly discarded. A file with more than one
  source (`output:lyrics_alignment` follows from the coupling AND the
  karaoke text) is a real derivative and does expire. In
  `invalidate_timing`, where timing.json has to GO, `include_changed` was
  already on; nothing changes there.
- **Wider than this bug.** The test
  `test_elke_stap_spaart_zijn_eigen_product` walks every step that writes
  a file and demands that none of them wipes out its own product. Without
  that test the same fault would simply come back as soon as
  clusters.json, alignment.json or karaoke_edited.wav was up next - it
  was the same five lines of code that decided all of them.
- **Lesson.** When invalidating, "what depends on this" is not the same
  question as "what has this made stale". The answer to the first
  includes the result that was just produced. I had tested the graph on
  what did have to go and on what had to be spared on OTHER branches, but
  not on the most obvious case: the product of the step that triggered it
  all.

Included in v0.99.0:
- **Reason** – the user started Lied_S over with an empty cache.
  Whisper stopped after 134.9 s and only started again at 196.0 s: 61
  seconds without transcription, holding nothing but two hallucinations.
  The whole closing verse and the last chorus were missing. Assignment:
  take on Whisper itself, including the still unused options, and place
  the words it missed after all, measured on the vocal track.
- **What it was NOT.** Three Demucs separations from exactly the same
  source file (the same sha1) gave three different vocal tracks. Still
  the vocals are not the cause: the energy profile per five seconds is
  identical in all three to three decimals, and the "good" track differs
  from the two new ones (0.0037) about as much as those two differ from
  each other (0.0026). All three simply have singing in the gap. The
  initial prompt was byte-identical, and so were model and language.
- **B314: what it IS, read in the source of faster-whisper.** Measuring
  was impossible — the assistant's working environment may not download
  the model — but the library itself gives the mechanism away:

      should_skip = result.no_speech_prob > options.no_speech_threshold
      if avg_logprob > options.log_prob_threshold:
          should_skip = False
      if should_skip:
          seek += segment_size      # skip the WHOLE window

  A window of thirty seconds is skipped in its entirety. Our gap is
  roughly two of them. It is a threshold decision, so 3% of audio noise
  can flip it. On top of that comes the temperature ladder:
  faster-whisper decodes with sampling on fallback
  (`sampling_temperature`), and that is not seeded. Which explains
  exactly what we saw: the same button, three outcomes.
  `temperature` is therefore `0.0` only by default — greedy decoding, and
  thus repeatable. A karaoke video you cannot reproduce is useless, and
  without repeatability nothing is measurable either. The thresholds
  themselves have NOT been moved blindly: which value is right for a
  given track cannot be reasoned out. They have become settable
  (`no_speech_threshold`, `log_prob_threshold`, `vad_filter`,
  `hallucination_silence_threshold`) with `tools/whisper_probe.py`
  alongside, which puts the variants side by side on your own vocal
  track. The dependency chain (B311) notices such a change and has the
  transcription redone by itself.
  Side catch: `save_config` wrote a hand-written list of keys for
  `whisper`. The new settings were read in but never written back, so a
  change in `config.json` disappeared silently at the next save. Now via
  `asdict`, with a test that sends every field of every settings group
  around the loop.
- **B313: placing skipped words on the vocal track.** The alignment
  couples on sound; what Whisper never produced cannot be coupled. And
  after a gap the alignment grabs whatever is within reach — measured:
  "alle" and "dagen" coupled to "la," at 0.25. Both cases leave a word
  without a usable time, while the vocal track simply shows where the
  singing is.
  Per run of skipped words between two good anchors, the sung time in
  that window is distributed over the words in order (via
  `spread_over_active` from B310, so silences are skipped). Three rules
  keep it honest: a properly coupled or manually fixed word is not
  touched, the order is preserved because a run stays within the window
  of its neighbours, and the result is marked `estimated` — so an
  estimate does not quietly get the weight of a measurement in the
  reliability assessment of a line.
- **The self-correction that made B313 usable.** The first version
  squeezed 28 words into 3.5 seconds, because the hallucinated "MUZIEK"
  gave a perfect coupling (1.00) with the lyrics word "muziek" and so
  counted as an anchor. Similarity does not expose such an anchor — it is
  a perfect match in the wrong place — but the CONSEQUENCE does: nobody
  sings eight words per second. A window demanding more than six words
  per second therefore lets go of the adjacent anchor.
  That overshot in the first attempt: "serenade" and "aan" (1.00) shifted
  by a second as well and the real la-la couplings by five. The solution
  is the isolation criterion: only a LONER may let go — an anchor with no
  anchor directly before or after it. A correct coupling is rarely alone,
  a misplaced one is by definition, because there is nothing around it to
  couple to. Measured on five projects: exactly the two wrong anchors let
  go, not a single good one.
- **B315: the log lines through the translation layer.** They turned out
  to be on the wrong side of the language border: via `_QtLogHandler`
  they end up in the log pane, so the user reads them. All 185 now have a
  `log_` key in `nl` and `en`. The conversion went through AST instead of
  text replacement, and just as well: `ast` gives column positions in
  BYTES of the utf-8 encoding, not in characters, so on every line with a
  diaeresis the character-wise slicing went off and a comma vanished.
  After rolling back and redoing it on bytes everything matched.
  Three tests guard the whole: no `logger.x()` may carry a literal text
  any more, every `log_` key used has to exist, and the ordered sequence
  of `%` placeholders has to be the same in both languages — that last
  one for ALL keys, which was checked nowhere until now. An existing test
  caught something straight away, by the way: my log texts started with
  "B307:", "B313:" and so on, and internal bug numbers do not belong in
  visible text. They are in the comments now.
- **Note when upgrading.** The Whisper settings have changed, so the
  settings signature from B311 changes with them and the existing
  transcription expires: step 1 has to be run once more. That is the
  chain doing its job — a transcription made with different decoding
  settings is a different result. From that run on the outcome is
  repeatable.

Included in v0.100.0:
- **B316 – the prompt is a hint, not a source.** From the user's log: he
  saved a lyrics override (263 words) and the chain answered with
  *"Derivatives removed after change of lyrics_override:
  cache:transcription_original, whisper_original, word_coupling"*. I had
  made `whisper_original` depend on `lyrics_override` because the initial
  prompt comes from the lyrics. Technically true, but cutting one word in
  the coupling editor threw away two and a half minutes of computation —
  exactly the over-invalidation I had warned about myself. The prompt is
  already in the transcription's cache key, so anyone who deliberately
  reruns step 1 still gets a changed text along. New: a test table that
  records per source change what specifically must NOT be destroyed —
  that side of the chain I had tested too lightly.
- **B317 – the colour marks, the legend explains.** The codes on the word
  (`[vul]`, `[hal]`, `[zang]`, …) made the text harder to read and said
  nothing without an explanation. They are gone; at the top there is one
  legend with coloured blocks, built from the same `_STATUS_STYLE` table
  that does the drawing, so a new marking cannot appear on screen without
  an explanation.
- **B318 – weighting on syllables.** `spread_over_active` divided the
  sung time evenly, so "Espagna" got as much as "e". With `weights` (the
  syllable count from pyphen) that becomes proportional. Without weights
  the old behaviour stays exactly as it was.
- **B319 – the end of the singing is an anchor.** The start had been one
  since B130/B133 (`vocal_onset_s`), the end was not, while it is just as
  firmly fixed. There is now a `vocal_end_s`, and two things follow from
  it. A coupling that lies after it is released: Whisper does write
  something down after the last singing now and then (applause, fade-out,
  hallucination) and a lyrics word hanging off that pulls everything
  before it out of true — measured on Lied_S: one such coupling. And a
  run at the end is fitted from back to front when the window offers much
  more time than the words need, with a syllable duration measured on the
  track itself instead of assumed. That is where the certainty is: you
  know where such a run ends, not where it begins.
- **B320 – the rows drifted apart.** In an uncoupled stretch the bottom
  words got a column right away, while the top words only got one as soon
  as a coupled pair came past. Measured with eight uncoupled words: top
  `[0, 9, 10, …, 16]`, bottom `[0, 1, …, 8]` — a shift of 720 pixels,
  which meant you could no longer see which detected word belonged to
  which lyrics word. Both rows now advance together: eighteen columns
  became ten and everything lines up again. Coupled pairs keep their
  behaviour from B220.
- **B321 – the click landed on the wrong word.** A coupling is stretched
  automatically to adjacent detected words (B191, up to three), and such
  a group was drawn as one wide box lying across the column of the
  neighbour to its right. `_hit_row` always returned the FIRST word of
  the group inside that box: clicking "dable" in the group "formi|dable"
  gave "formi", so a coupling landed on the word left of your pointer.
  The grouping is a drawing choice and now decides nothing about what you
  can point at; inside the group there is a dotted line so you can see
  what you are aiming at.
- **B322 – the window started too small for its own content.** The layout
  asks for 789×807, the window minimum was 760×520. That minimum is there
  on purpose (B216: shrinking must be allowed), but it also let the window
  start at a size where the group boxes drew their text on top of each
  other — measured, the input block got 54 / 90 / 140 / 175 pixels at a
  window of 520 / 600 / 700 / 800, while it needs 175. The startup size is
  now raised to what the layout asks, bounded by `availableGeometry`
  (which already leaves the taskbar out). The minimum stays, so shrinking
  it yourself afterwards is still allowed.
- **Lesson.** Two of the three red tests afterwards were not a regression
  but contamination: my own test fixture replaced `rhythm.active_windows`
  directly in the module instead of via `monkeypatch`, and that
  replacement stayed in place for the tests after it. A fixture that
  changes the real module without putting it back makes the order of the
  tests part of the result.

Included in v0.101.0:
- **B326 – the hang at "2.2. Timing verfijnen".** From the log:
  `Zin-koppeling: {'high': 43, 'medium': 0, 'low': 16}` and immediately
  after it `KeyError: 'hoog'` at `pipeline.py:3624`. The coupling quality
  keys have been English since B299; in this one place it still said
  `quality['hoog']`. So it had been in there since v0.96 and only showed
  up now, because this line is reachable only through that one button — a
  branch with no test and no other path to it. Checking it over, it
  turned out not to be one forgotten line but a little group: the texts
  the pipeline hands back to the GUI (the `{detail}` of the timing, the
  video input check, the structure check of lyrics/karaoke text and the
  timing synchronisation message) were all hard-coded in Dutch. The guard
  from B315 only looked at `logger.*` calls, and these texts do not go to
  the log but to the message panel and the QMessageBox. They now run
  through `translations.py`; the new guard is behavioural instead of
  textual — it calls the functions twice, in `nl` and in `en`, and
  demands that the answers differ.
- **B326 follow-up – a comparison on a translated name.** `render_video`
  decided which missing input it was allowed to ignore with
  `name != "offset origineel/karaoke"`. In English that item is called
  "offset original/karaoke", so there the render would have refused over
  a missing offset that is in fact optional (step 1.4 aligns by itself).
  `video_input_status` now returns a language-independent key per line
  next to the name for the user, and the exception stands as
  `VIDEO_INPUT_OPTIONAL` in code instead of in a sentence.
- **B325 – the buttons carry their tab.** The eight main buttons are now
  called 1.1.–1.4. and 2.1.–2.4.; tab 1 had no dot after the digit at
  all, tab 2 did. The real work was not in the buttons but in the
  fourteen messages that named a button ("run '1 Detecteer woorden'
  first") — exactly the kind of text that lags behind at every
  renumbering, as B297 already demonstrated. A message now writes
  `{step_detect}` and `t()` fills in the current name. Other placeholders
  (`{track}`, `{file}`) stay, so the caller keeps its own `.format()`. A
  test demands that no text spells out a button name any more.
- **B323 – Stop stole the busy colour.** `_install_busy_indicator` hooks
  onto EVERY `QPushButton`, so onto Stop as well. If you clicked Stop,
  Stop became the owner of `_busy_button`, and the cleanup after the
  abort then restored Stop instead of "1.1. Detecteer woorden" — which
  stayed yellow. Three things: Stop no longer hooks on (it starts
  nothing, it ends something), a click during a running task does not
  take over ownership, and `_busy_button` has become a set so that none
  can ever be left behind.
- **B324 – the write key was the file name.** `_copy_into_input` derived
  the key with `Path(target_name).stem`, which yields `songtekst` and
  `karaoketekst`; `_refresh_inputs` and the file chooser ask for `lyrics`
  and `karaoke_text`. Consequence: for both texts the internal name was
  always shown instead of "viva espanja-origineel.txt", and the file
  chooser did not open in the last used folder. For the logo it happened
  to work, because there the stem is "logo" as well. The key is now
  passed explicitly, sits in one place as `INPUT_NAME_KEYS`, and existing
  projects are converted once when opened (`migrate_input_names`,
  idempotent, leaves an already correct value alone).
- **B327 – a label showing its own key.** The waveform editor builds its
  lane labels with `t(f"lane_{key}")`, and three of those keys
  (`origineel_tekst`, `karaoke_regels`, `zangstem`) had stayed Dutch at
  B299. `t()` falls back to the key itself, so the screen literally read
  `lane_zangstem` — in both languages, and in the source selection and
  the "not available" message too. The guard from B315 missed this
  because it matches on `t("log_...")`: literally, and only log keys. All
  `t(f"...")` in `modules/` have been checked; `model_{key}_desc`,
  `view_{mode}` and `t(track)` were fine, these three were not. The new
  test walks the `_LANE_LABELS` table and demands that no key returns its
  own name.
- **B328 – the manual described half of it.** The occasion: could more
  be cross-referenced? What was missing was mostly the handwork. The
  four editors are in it now with their mouse rules, the colour legend
  of the coupling editor (including the five status frames and the
  struck-through filtered word), and a small table for the nastiest
  difference — "Sluiten" (close) saves in the coupling and stress
  editors and discards in the waveform and ducking editors. Further the
  green "Terug uit origineel" blocks, "Regel uit/aan", the
  Blokken/Zinnen/Woorden display choice, the vocal analysis, the cache
  management, the output folder, and the render dialog that picks not
  only music but TEXT as well. Two things were no longer right: that
  render dialog, and the order on tab 2 — "2.1. Klemtoon bewerken"
  refuses to open until "2.2. Timing verfijnen" has made a
  `timing.json`. Finally the manual refers to `docs/dependencies.md`,
  which since B311 underpins the sentence that stood there as a claim.
- **Lesson.** Two bugs from this round (B326 and B327) are the same bug:
  a rename that landed on a path where no test comes past. The guard
  B315 set up for that was textual — it searched for a literal pattern
  in the source — and therefore missed everything that is built
  dynamically or does not go to the log. This round's guards check
  behaviour: call it in two languages and compare. That also finds what
  you did not think of in advance.

Included in v0.102.0:
- **The calibration set.** This round started with a measurement setup
  instead of with an idea. The user corrects `timing.json` by hand in the
  waveform editor while `timing_auto.json` keeps the automatic result;
  those two files together are a calibration point, because every line he
  has moved is a line the automation got wrong. Eight projects yielded
  130 such lines. `tools/timing_regression.py` rebuilds the input of
  `sanitize_timing` from the stored sentence coupling, runs the current
  code over it and reports two numbers: how far the moved lines were off,
  AND how many of the lines he left alone get worse from it. That second
  number is the most important one — an average that improves while good
  lines are being wrecked is not an improvement at all, however nice the
  figure looks.
- **B332 — the sentence level reasoned in syllables.** `sanitize_timing`
  divided the lines between two anchors *pro rata by syllables* and
  capped the duration at `base tempo × syllables × 3`. That reads as
  logical but it is a word-level notion, used one storey too high: a line
  of four syllables does not get a quarter of the time of a line of
  sixteen, it gets its own phrase. A sung line is a musical phrase and
  that lasts a fixed number of bars — in Lied S a new line starts every
  3.77 s, which at 129 BPM is exactly 8 beats, and 38 of the 59 manual
  line starts lie within 0.10 s of a detected beat. A rigid grid over the
  whole song does NOT work (then only 13 of the 59 land on it): the
  period is locally stable, the phase is not, because instrumental
  passages break it. `phrase_period` therefore measures it over the
  distances between consecutive reliably timed lines and returns `None`
  as soon as the spread goes above 18% - then the whole mechanism
  switches itself off and everything works as before. Deliberately
  measured over ALL lines, crowd included: in a parody a crowd line is
  often a full phrase, and filtering them out drove the spread from 6%
  to 50%.
- **B332 — the gain is in the test, not in the dividing.** Measured on
  the broken stretch of Viva: the phrase measure as a distribution weight
  brought 7.18 down to 4.53 s, but as a *validity test on the anchors*
  down to 2.09. A sentence that CANNOT be a phrase is not a credible
  anchor, and that works precisely where the duration reference has
  nothing to say — the "La la la" lines in the outro have a spread of 63%
  and thus no usable median, but spans of 0.64 and 0.80 s are impossible
  against a phrase of 3.6 s. The test rejects good anchors too (short
  half-phrase lines), but that costs 0.06 to 2.11 s while a wrong anchor
  in a gap costs 7 to 12 s, which is the argument for putting it early.
  The lower bound is critical: at 0.45 × period a real line of 1.42 s was
  lost at a period of 3.72 and everything after it shifted 2.27 s. Now
  0.25.
- **B329 — a repeated line is about the same length everywhere.** The
  user's idea, and the measurement proved him right: "E viva Espagna"
  occurs 12 times with a median of 3.60 s, and the instances of 7.66 and
  5.31 s were not held notes but the cause. Together with a third outlier
  they explained 8.8 s of the 9.4 s shift that sat in the whole tail
  afterwards. `reference_durations` builds that reference only from
  REALLY measured instances — an estimate used as a reference confirms
  its own error, and in Lied N "oehoe oehoe" is at exactly 1.99 s
  five times out of nine, which is not a truth but an even distribution.
  A text with a spread above 15% yields nothing: "Sunday Bloody Sunday"
  varies from 0.10 to 8.50 s and that is genuinely so. This is the
  generalisation of B166, which did exactly this already but only for the
  lines after the last anchor.
- **B330/B331 — the onsets inside a window.** `active_windows` gives only
  the outer edges of a sung passage. The two "Ole!" shouts in the intro
  (1.65–4.30 and 4.35–6.80) therefore melted into one window of 5.2 s,
  after which both lines were smeared evenly over that whole gap: 4.78 s
  each instead of 2.55. `rhythm.onsets` looks for rising edges INSIDE the
  window. Held against the manual timing, every line start in a gap of
  fifty seconds lay within 0.6 s of such an onset, median 0.15 s. The
  snapping happens AFTER the structure and only on estimated lines; a
  measured line is never moved.
- **The order is not a detail.** On a structure still 2 s out of true the
  snapping made the result *worse* (2.09 → 2.32) because it then grabs
  the onset of the neighbouring line. On a straight structure it brings
  the line to within a fraction. Hence the reach of 0.45 × the phrase:
  any further and it grabs the wrong one.
- **Two mistakes of my own that the measurement caught.** The first
  version of the snapping bounded the START of a moved line but not its
  END, so the measured line after it was pushed forward anyway — five
  lines that were right went wrong that way. And I had built in a branch
  that let lines run on at their own phrase across a large gap between
  two anchors instead of smearing them; it improved one song and made
  another one worse by MORE, so it is out again. Without the calibration
  set I would have left it in.
- **Result and limits.** Weighted error on the 130 moved lines: 4.60 s →
  2.98 s. Lied S from 5.38 to 0.70, Lied G from
  4.75 to 2.26, Lied J from 1.13 to 0.06, Lied P from 3.80
  to 3.26. Lied N gets slightly worse (3.48 → 3.66) and Lied T
   clearly so (7.60 → 9.26, with four untouched lines worse).
  That last song has an instrumental gap of 34 seconds in the middle of
  its la-la tail; the old even smearing happened to land better there.
  Frankly that is not a solved problem but a traded fault, and it is on
  the list.

Included in v0.103.0:
- **B333 — the coupling was right, the timing was not.** "Lied G
  " drifted monotonically: +2.2 s at the start, −7.3 s at the
  end, 52 of the 64 lines corrected by hand. The suspicion was alignment
  drift between original and karaoke, but that could not be: that karaoke
  was made from the original with Demucs, so offset 0 and one timeline.
  The measurement pointed somewhere else entirely. I laid the original
  sentence spans from the stored coupling next to the manual times:
  **median 0.34 s off**. So the coupling was simply right. What the
  timing made of it was 4.19 s off. The problem was entirely in
  `sanitize_timing`.
- **The cause: accumulated nudges.** A line shorter than its minimum
  duration gets stretched, and that pushed the next line forward via
  `start = max(starts[k], prev_end)` — even when that next line had a
  REALLY measured start. One such nudge is small (this song has six
  sentences under a second, 3.6 s short in total), but the minimum also
  depends on the syllable count of the karaoke line, and the nudges add
  up because every pushed line pushes its successor in turn. Hence the
  drift is monotonic and not erratic: it is a sum, not an error.
- **The repair, and why it needed an exception.** A measured start now
  beats the minimum duration of the line before it; that one gets
  shortened instead of pushing the next one away. That immediately broke
  an existing test (B139/B148: four repeat lines that the coupling put a
  third of a second apart may not be squashed into slivers). Rightly so:
  if the ANCHORS themselves are crammed together they cannot all be
  right, and then spreading them out is still the best you can do. The
  rule now is: shorten only if the line before it still reaches its own
  minimum afterwards. That distinguishes "one too-short sentence between
  good anchors" from "a cluster of anchors that cannot all be true".
- **The yardstick, and why it was needed.** The user pointed out that
  "Lied G" was made a while and quite a few versions
  ago. That turned out to be exactly right: the stored `timing_auto.json`
  comes from version 0.73 to 0.93 for six of the eight projects. A
  comparison against it therefore measures everything that has happened
  since and not what one change is worth — my earlier "4.60 → 2.98" was
  too flattering in that sense. `tools/timing_regression.py --vergelijk`
  now sets two runs of the tool against each other instead of against a
  stored file, and `--noteer` writes the result per version to
  `docs/metingen.md`: per project how many sentences are coupled, how
  many lines were moved by hand and how far the code still is from them.
  That keeps it visible across releases which song gets better and which
  song pays for an improvement elsewhere.
- **Measured honestly.** Against v0.101 on the same input: weighted
  4.62 s → 2.41 s over 141 manually corrected lines. Lied G
   4.62 → 0.65, Lied S 5.89 → 0.70, Lied J 1.13 → 0.06,
  Lied P 3.76 → 3.33. Lied N 3.48 → 3.71 and Lied T
   7.60 → 9.26 get worse; the latter remains the open item.

Included in v0.104.0:
- **B338 - the yardstick measured the wrong thing, and that came first.**
  The tool from v0.103 rebuilt the input of the sentence level from the
  stored sentence coupling. The user's manual corrections on the original
  lane are baked into that: at Lied G 58 of the 64
  sentences, at Lied N 58 of the 69, at Lied P 45 of the 50.
  So in my measurement the timing got an input that had already been
  straightened out by hand. It now runs the real pipeline over the stored
  transcription (the diagnostic copy of the segments, which survives an
  emptied cache) and leaves out every manual step. The weighted figure
  goes from 2.41 s to 3.37 s as a result. That is not a regression but a
  correction: I was counting handwork as a merit of the tool. The old
  rows in `docs/metingen.md` have been removed instead of left standing
  next to an honest measurement.
- **B334 - Whisper's repeat loop.** In the new project there were 34
  copies of "now," at exactly 193.500 s, and 13 times "oh yeah" at
  223.500. Confidence 0.98, and "now" really does occur in the lyrics, so
  no content check sees anything wrong with it. The shape does give it
  away: start and end are equal, so the word carries no time. It can
  therefore contribute nothing to a timing and can only become a wrong
  anchor - which makes discarding it safe. Measured over eleven projects,
  eight have no word without a duration at all, two have one, one has a
  run of three and the problem song has 34. The threshold is at four:
  removing that group of three made Lied N measurably worse (0.16 s),
  so it stays. The filter sits in the read path, so existing projects
  benefit without Whisper having to run again and without the cache file
  being touched.
- **B336 - the tail belongs where the singing is.** Where the
  transcription stops (Whisper does not write down vocalises, so a
  "na-na-na" tail yields nothing) the lines were smeared over the
  remaining playing time. That goes wrong as soon as there is still an
  instrumental passage in the tail. The vocal track shows exactly where
  singing does happen, and the window length divided by the phrase period
  says how many lines fit in it: 14.56 s = 3.90 phrases -> 4 lines,
  29.88 s = 8.01 -> 8 lines, while a little peak of 0.88 s (0.24) and a
  held note of 4.78 s (1.28) carry none. That integer test is exactly
  what separates a run of sung lines from one long note. If the total
  does not come out exactly, the rule does nothing - better nothing than
  a confident mistake. On the song it was meant for: twelve lines, on
  average 0.24 s off against 9.26 s.
- **B336 - and why that does not show up in the measurement.** That song
  dropped out of the calibration set: the user has changed the karaoke
  text since (36 lines against 40 in the stored timing), so the
  calibration points no longer line up. Of the other seven projects not
  one has a real tail after the last anchor. So the rule has been worked
  through where it belongs, but it is not in the weighted figure.
- **B337 - the lists belonged to the language, not to the code.** The
  hallucination and filler word lists were a fixed Dutch set ("muziek",
  "ondertiteling", "zang", and "en/de/het/een") while the originals are
  English and French. They now sit in the language registry B241 already
  had: next to vowels and clusters there are `hallucinations` and
  `fillers`, they travel along in `languages/<code>.json`, and the lookup
  is a UNION of shipped and collected - otherwise a collected file for a
  built-in language is silently ignored and nothing happens when you mark
  a word. An unknown language gets empty lists, so a Danish song makes
  its own `da.json` and nothing ends up in the shipped set. A test
  demands that every built-in language has both keys explicitly, so no
  language can be added without a decision.
- **B337 - at the spot, not song-wide.** The test was "does this word
  occur anywhere in the lyrics". Measured: all eight occurrences of "you"
  in Walking on Sunshine are in the first 36% of the song, and they were
  protecting a "Thank you" in the outro two hundred words further on. The
  test now uses the position window from B307 - the stretch of lyrics
  between the nearest properly coupled words. Important detail the
  measurement brought out: that test has been ADDED to the existing
  round, not put in its place. I first took the song-wide check out of
  round 1 because the position is only known in round 2; that cost Lied
  S five seconds straight away, because a segment disappeared there
  that round 1 was rightly clearing up.
- **B337 - extendable from the coupling editor.** Of the five markings in
  the legend three are a measurement ("Whisper heard nothing here",
  "timed on the vocal track", "no match") and two are a judgement. Only
  those two have become clickable: hallucination works on the top row
  (what Whisper found), filler word on the bottom one (the lyrics).
  Select, click, and the word goes into the list of the audio language;
  clicking again takes it out. A shipped word cannot be erased by hand -
  that stays a code decision.
- **Honest about the yield.** B334, B336 and B337 change not a single
  figure on the seven measurable projects: 3.37 s before and after. That
  is no coincidence but the nature of this work - it is about cases that
  do not occur in these songs (the repeat loop is in a project whose step
  2.2 has not been run yet) or about tooling that only does something
  once the user uses it. What does count: none of the 130 moved lines
  gets worse, and the "Thank you." that B337 was meant to catch turned
  out to be cleared up by the existing checks already. The word lists
  will prove themselves only on an artefact with a high confidence.

Included in v0.105.0:
- **Which songs work well - in the manual.** The occasion was "Lied F
  " (after Walking on Sunshine): choir and lead
  sing over each other at the end, with a lot of short interjections, and
  the coupling editor became unreadable there - "a long-player with a
  scratch", in the user's words. That is not a fault you have to
  rediscover per song but a property of the tool, so it is now in
  `docs/manual.md` under "Wat voor liedjes werken goed?" (which songs
  work well): what it comes down to (everything hangs on what Whisper
  makes of the vocal track), how you recognise it (many green-blue frames
  - a time, but not coupled - or pink ones, usually at the end), what the
  tool then does (put the lines on the vocal energy, which is an
  estimate) and what you can do yourself (`[bg]` for real overlap, and
  otherwise the waveform editor).
- **What the measurement under it said.** For that text the song was laid
  line by line against the manual correction, because the user had the
  idea that bits were shifting like a cumulative error. That idea is
  right, but only in the tail. The start sits at 0.00 s for eleven lines.
  The middle varies: -0.61 s to +1.67 s, six lines forward and six back -
  noise, not drift. From line 44 on it is one-sided and rising: +1.95 s
  to +16.36 s, eighteen forward against three back. The mutual distance
  of the automatic lines there is a median 1.19 s against a phrase of
  about 3 s, with four lines at exactly `_MIN_PHRASE_S` (1.00 s). That is
  the picture of lines being squeezed against their minimum duration and
  pushing each other forward.
- **Both safety nets were there and did nothing - by design.**
  `phrase_period` measures 25% spread on this song against a limit of 18%
  and returns `None`, with which B332 and B336 switch themselves off;
  that is exactly the self-off switch they ask for, because without a
  reliable period the mechanism would start guessing. And B333 steps
  aside as soon as anchors are crammed together (the B139/B148
  exception), which is the case here. So nothing is broken; the song does
  not supply the information the correction needs. Two items come out of
  it and go on the pile: **B339** - line marking/line numbers in the
  bottom row of the coupling editor, because every word already carries a
  `line` in the display data but it is drawn nowhere, and without that a
  repeating outro reads as a wall. **B340** - a run of anchors packed
  much tighter than the phrase cannot be right as a whole. Warning
  attached, from the development of v0.102: a crude variant per pair was
  tried and was worse (it wrecked half the verse anchors); it has to work
  on a *run*, and it needs a period that this song in particular does not
  supply.

Included in v0.106.0:
- **B347 - word timing at a pause inside the line.** The occasion was the
  question whether things had gone well at "Lied D" with the two
  sentences that have a pause in them ("Lightning and thunder [2.06 s]
  magic and wonder" and "Golden reflections [2.10 s] givin' directions").
  They had not: of the 282 words in that song eight have no duration at
  all, and those eight all sit in exactly those two lines, four of the
  eight words per line, stacked on the line end. In the video they light
  up all at once. Cause: `distribute_over_windows` (B234) counts the
  syllables in two ways. The stored line consists of 25 pieces ('I', 'k',
  ' g', 'i', 'ng', ...), but the function walks through it with the count
  that `split_line` takes from the word text, and that comes to 10. After
  ten pieces it thinks it is done, and the cleanup line at the end puts
  the remaining fifteen on `line.end` with start equal to end - on
  playback a word with a negative duration even came out ("jaren" from
  85.34 to 82.69). A word's share is still weighted on syllables (that is
  what B234 is about), but the pieces now come from `piece_groups`, which
  counts what is actually there. That it was visible in only two lines
  has a reason: the function bails out immediately as soon as a line has
  only one vocal window. Only a line WITH a pause gets in, and as soon as
  it got in it went wrong. Two chances, two hits.
- **B345 - past the end of the track.** Measured on a 20-second test
  song: the last line could be stretched to 80 s and dragged as a whole
  to 199.5-200.5 s, and an original sentence to 90 s. In all three drag
  modes the left side was already fixed (`max(0.0, ...)`) and the
  playhead was already bounded by the duration - the blocks had never had
  that treatment. Karaoke lines are bounded against the duration of the
  karaoke track, original sentences against that of the original.
- **B346 - passing each other.** The 2 rows on the original lane and the
  3 on the karaoke lane are purely a drawing trick (`index % 2` and
  `index % 3`), so that could not be the cause. The times could pass
  each other: line 2 at 3.0-4.0 dragged to 0.4 s landed at 0.0-1.0,
  before line 1. `clamp_span` guards *overlap* and not *order* - it
  drops the block into the nearest free gap, and a gap before its
  predecessor is just as free. Three routes to it: the ordinary drag,
  the crowd lines that are exempted from the overlap check, and the
  block view, where the check was skipped ENTIRELY because it sat behind
  `if single:`. The editor no longer uses `clamp_span` but bounds on the
  END of the previous and the START of the next; that forbids
  overlapping and passing in one grip and still lets you slide up
  against a neighbour. Agreement with the user: never overlap, crowd
  excepted - and nobody may pass, crowd included, so crowd is bounded on
  the start of the previous and the end of the next (overlapping
  allowed, jumping over it not).
- **B341 - the busy colour had been dead since B323.** Measured with a
  real click: a button that starts a task does not end up in
  `_busy_buttons` and keeps an empty stylesheet. That goes not only for
  "2.4. Video maken" but for all eight step buttons. The guard rail from
  B323 ("something is already running, so this click does not take over
  the colour") is only reached AFTER the button's own handler, and that
  has already set AND started the worker - `QThread.isRunning()` is true
  right after `start()`, measured separately. So every button stepped
  aside for its own task. The owner is now decided on "has a task been
  ADDED": `pressed` fires before `clicked` and remembers which worker
  there was, and a different worker after that belongs to this click.
  B323 stays standing. The old test did not see this because it called
  `_mark_busy_click` directly with an empty `_worker`; the new one goes
  through a real click.
- **B342 - the word cut in two at the segment boundary.** Whisper
  decodes in chunks, and a word that falls on the cut comes out twice: a
  clipped stump at the end of one segment and the whole word at the
  start of the next, with a capital (a new sentence starts there as far
  as it is concerned) and sometimes misheard, because it hears that
  piece again without the run-up in front of it - hence "Collections"
  for "reflections". Four cases measured over two projects, always the
  same shape: the stump is shorter (0.08-0.38 s) AND less certain
  (0.01-0.25) than its twin. The proof that it is one word is in the
  song itself: "dreaming" lasts 1.31 s and 1.36 s where it does not fall
  on a cut, and the two halves together span 1.29 s. They are glued back
  together in the read path now (next to B334), so the coupling sees one
  word and the timing gets the real onset. The boundary is at 0.30 s of
  gap: the measured gaps are 0.020, 0.120 and 0.201 s. The fourth case
  sits at 0.702 s and deliberately stays - merging there would stuff
  seven tenths of silence inside a word. What similarity alone may not
  do is shown by the counter-test: INSIDE a segment there are real
  repetitions everywhere ("Tickle, tickle", "niggle, niggle", "No, no,
  no", and at Woah-oh a row of forty "now,"), so the segment boundary is
  the whole signature. Over the three transcriptions whose word data
  still exists: Lied D 2 merges, Woah-oh 1, Lied S 0. Exactly the
  known cases and nothing else.
- **"amen" in the English list.** Measured: 182.140-182.249, so 0.11 s,
  confidence 0.032, in a segment of its own, 2.1 s after the singing
  stopped and with five seconds of fade-out still to go. It stayed
  because the broad check demands at least two core words (B285) and
  "Amen" is one, so only the fixed list could still catch it. Safe to
  ship because since B337 the test looks at the position in the lyrics:
  a song that really sings "amen" there keeps it.
- **Repaired by hand on request.** The `timing.json` of Lied D has
  been updated at the user's request instead of having the timing
  redone: only lines 1 and 20, the words redistributed over the two
  sung halves with the same calculation as B347, leaving the start and
  end of the line untouched. That is not code, but it is noted here
  because the file thereby differs from what v0.105 would have
  produced.
- **Still open from the Lied D analysis.** **B343** - words of twenty
  milliseconds with a confidence of 0.004 must not be a sentence start.
  Measured: of the 270 words eleven are shorter than 0.06 s, and they
  fall apart into five ghost words with confidence 0.000-0.006 and six
  ordinary short words with 0.11-0.95. Four of those five became a
  sentence start (they happen to sit on the line transition) and one
  demonstrably cost a correction of 2.11 s. **B344** - a gap in the
  middle of the song. A coupling item of 0.30 s where the same line
  lasts 1.81 s elsewhere, after which the line is glued against its
  predecessor while the singing only starts 4.1 s later. B330 cannot
  reach it (`_SNAP_MAX_S` is at 1.5 s) and B336 works only AFTER the
  last anchor. Of the fifty coupling items two were shorter than 0.6 s
  and those two were both moved by hand.

Included in v0.107.0:
- **B348 - the yardstick measured the wrong thing again, and that came
  first.** Measuring B343 did nothing, and that turned out to be right:
  the tool copied `original/segmenten.json` to the cache position, but
  that file is written by `whisper.write_outputs` before the forced
  alignment, while `save_segments` fills the cache after it. The app
  couples on the cache. Raw against aligned, measured on Lied D:
  "Lightning" 10.660 against 11.201, "magic" 12.380 (confidence 0.034,
  straight through the pause) against 14.905. Whisper's raw word times
  join up within a segment; the aligned ones have gaps where nothing is
  sung. The measurement took the worse of the two. Now the cache wins
  where it still exists, with fallback to the copy where it was emptied,
  and a "source" column saying per project which it was. What that alone
  does: Lied S 4.06 → 0.72 s, error on untouched lines 0.65 → 0.01;
  Lied D 2.18 → 2.00 with 0.51 → 0.07; Woah-oh 4.16 → 5.14 on the
  moved lines but 0.58 → 0.12 on the rest, and 51 → 54 coupled
  sentences. Six of the nine projects are still on the raw copy because
  their cache was emptied; those numbers are too high and not comparable
  with the other three. This is the third time the yardstick itself was
  the fault (after B333 and B338), and the pattern is always the same:
  the tool ran the code slightly differently than the app does.
- **B343 - ghost words of twenty milliseconds.** Of the 270 words in
  Lied D, eleven are shorter than 0.06 s. They fall into two groups
  with a wide gap between them: five with confidence 0.000-0.006 ('I',
  'I', 'I', 'of', 'I') and six ordinary short words with 0.11-0.95 ('a',
  'it', 'of'). So duration alone says nothing - 'a' of 0.040 s scores
  0.952 - and confidence alone says nothing either; the two conditions
  together do separate them. They hurt because they sit exactly on a
  line boundary, where the coupling takes the first word as the start of
  the sentence: four of those five did become a sentence start, and one
  put line 2 at 16.446 while the singing starts at 18.556 - 2.11 s the
  user had to correct by hand. They disappear in the same read path as
  B334 and B342. Measured on the same input: weighted 3.69 → 3.19 s,
  Woah-oh 7.75 → 5.14, Lied D 2.13 → 2.00, and on Lied D's
  untouched lines 0.04 → 0.07 (negligible).
- **B339 - line markers in the coupling editor.** Every word already
  carried its line number in the display data, but it was never drawn
  anywhere. Under the lyrics row there is now a thin tick with the
  number beside it at every line boundary. The trigger was the remark
  that the end of a repetitive song reads like "a record with a
  scratch": if the same four words sit under each other eight times,
  there is nothing to hold on to without a marker.
- **B340 - crowded anchors, with an honest outcome.** A run of three or
  more anchors sitting less than half a phrase apart cannot be right in
  its entirety; only the outer two stay anchors, the rest become an
  estimate in between. Deliberately on a RUN and not per pair, because
  the crude per-pair variant was already tried during v0.102 and was
  worse. And to be honest about the yield: across the whole reference
  set such a run occurs exactly once (Lied S, one anchor) and not a
  single number changes. What the measuring did turn up is an
  uncomfortable fact: `phrase_period` returns `None` for **seven out of
  ten** projects. So the whole B332 mechanism is off more often than it
  is on. That is not a bug - it switches itself off when it is not sure
  - but it does say that the phrase period rests on a narrower base
  than it looks on paper, and that B340 is therefore largely sleeping
  machinery.
- **B344 was built, measured and removed again.** The idea: a line that
  after structuring ends up in a gap in the middle of the song (no
  anchor, no singing) may travel further than `_SNAP_MAX_S` and go to
  the next vocal onset. Exactly the case of Lied D line 43: estimated
  at 154.86, glued against its predecessor, while the singing only
  starts at 158.96. Measured, it made the weighted figure worse: 3.19 →
  3.29 s at a threshold of 1.5 s of silence and 3.21 s at 3.0 s. Lied
  S paid a full second for it (0.72 → 1.62) and Lied D itself did
  not even change. So out it goes, like the "fill" branch of B332 back
  then. The problem is still there: a gap in the middle has no safety
  net at all, because B336 only works after the last anchor and B330
  reaches just 1.5 s. A next attempt should not grab the next onset but
  look at the structure of the vocal windows in that gap, the way B336
  does in the tail.

Included in v0.108.0:
- **B351 - the start behind a pause.** The trigger: on a new project
  the user had to adjust a lot of lines forward, and remarked that it
  was mostly about lines with nothing sitting just before them.
  Measured on "Lied C": of the 48 lines he moved
  seven by more than 0.3 s, **all seven forward and all seven behind a
  pause**, while of the 23 lines that join straight onto their
  predecessor he touched none at all. Average error behind a pause
  0.29 s, on a joining line 0.04 s - a factor of seven. The cause lies
  in what an anchor is: the word start from the forced alignment, and
  that sits a median 0.19 s after the onset of the voice, while the
  user puts the line a median 0.12 s before that onset. B330 cannot
  reach it, because a measured line is deliberately never moved - that
  is the rule that keeps a good line from being ruined. There is now
  exactly one exception: if there is a pause of at least a second
  before the line, the start may go back to the last vocal onset in
  that silence, but only if the anchor sits at least 0.25 s behind it.
  That threshold lies in a measured gap: the lines the user left alone
  sit 0.10-0.23 s behind their onset, the seven he corrected
  0.29-2.36 s. Backwards only, never further than 1.5 s and never
  past the end of the previous line, and the end of the line stays
  where it is.
- **B351 - why the figure over the whole set stays flat anyway.** On the
  four projects whose cache still exists (so where the measurement runs
  on the aligned input, see B348) Biertje goes from 0.71 to 0.39 s,
  Lied D from 2.00 to 1.98, and Lied S stays at 0.72. On the six
  projects whose cache has been emptied, and which are therefore
  measured on the raw transcription, the rule costs 0.2 to 0.3 s on
  lines the user had not touched. So as not to have to take that on
  faith, a controlled trial was run: same song, same rule, only the
  input differs. Aligned cache: 0.39 s on the moved lines, 0.08 s on the
  untouched ones. Raw copy: 0.39 s on the moved lines, **0.37 s** on the
  untouched - well over four times as much damage. That makes sense too:
  the whole reason for B351 (the anchor sits behind the onset) is a
  property of forced alignment, and in the raw word times the words
  simply join up within a segment. So the rule is good and the six rows
  that get worse are measuring input the app never gets. As soon as
  those projects are transcribed again their cache comes back and their
  row is right again.
- **B350 - reporting what was heard but does not appear in the text.**
  The trigger was a set of lyrics pulled off the internet in which a
  repetition had dropped out in three places at "shalalie shalala": the
  singing does the pair twice, the text had it once, and the coupling
  hung that one pair on the second sung pair - which made the karaoke
  line appear on screen 1.35 to 1.49 s too late. The tool already knows
  both sides, so it is in a position to say so. The test: a found word
  without a coupling, not filtered out as a hallucination, with
  confidence 0.5 or higher; adjacent words count as one case. If that
  same word does appear in the lyrics at that spot (phonetic similarity
  0.9 or higher) it is a **missing repetition** and the line is named
  with it; otherwise it is called unknown text. That 0.9 is deliberately
  high: "Collections" against "reflections" scores 0.80 and that is a
  misheard word, not a missing repetition. Measured over four projects
  it yields 0 to 8 reports per song, and on the project it was meant
  for exactly the three places - and zero once the user had updated his
  text. Deliberately no pop-up: it is a tip and not an error, and with
  a repetitive outro there will always be a handful of them. One
  report per lyrics line goes in the message field, the details go in
  the log file.
- **B349 - the percentage was there twice.** The progress bar already
  shows "20%" itself and the text next to it said it again in weaker
  form ("Voortgang: 20% (12 / 60 s)"). The text now keeps only the
  seconds. Two lines in `translations.py`, no code: the call still
  passes `pct` and an unused key in `format()` does nothing.

Included in v0.109.0:
- **B352 - the yardstick did not pass on the vocal windows.** While
  building B344 nothing happened, and the reason again turned out to sit
  in the tooling: `pipeline.generate_timing` calls `sanitize_timing`
  with `active_windows=_vocal_windows(context)`, but
  `tools/timing_regression.py` left that argument out. So everything
  that leans on those windows was never measured. That explains in
  retrospect the sentence from v0.104 that "B334, B336 and B337 change
  not a single number": B336 could not move along, because the
  measurement gave it no windows. Passed on now. The weighted figure
  stays at 3.11 s; only Lied B goes from 1.24 to 1.27 s
  on the untouched lines. Fourth time the yardstick itself was the fault
  (after B333, B338 and B348), and always with the same pattern: the
  tool ran the code just slightly differently than the app does. A test
  now demands that the call in the tool contains `active_windows`.
- **B344 built, measured and removed a second time.** The first attempt
  (v0.107) grabbed the next vocal onset and was measurably worse. This
  attempt followed the recipe of B336: a gap between two anchors is
  filled with the vocal windows that lie entirely inside it, each window
  carries as many lines as it is phrases long, and it only happens if
  those windows carry exactly the required number of lines - "better
  nothing than a confident mistake". Outcome of the measurement: across
  ten songs there are 32 anchor pairs with estimated lines between them,
  and the rule fires **once** (Lied B), with an outcome
  that is 0.03 s worse. And with a more forgiving period estimate as
  well (the median anchor spacing instead of `phrase_period`, which
  returns nothing for seven of the ten projects) nothing changed
  either.
- **What the measurement laid bare along the way, and that is the real
  yield.** Of the ten songs exactly one reaches the tail rule of B336
  (Lied S), and that one places nothing either. So B336 fires **zero
  times** across the whole reference set. The window approach - the
  whole-number-of-phrases test - is too strict to come into play in
  practice, and at the same time gaps between anchors are far rarer than
  the Lied D case suggested: 32 out of more than 400 anchor pairs.
  Anyone working on this further would do better to start there than
  with a new distribution rule: first measure whether the case you are
  building for occurs in the reference set at all. The case that
  prompted B344 (Lied D line 43) yields neither a reliable phrase
  period nor windows that fit, so neither variant can ever touch it.

Included in v0.110.0:
- **B353 - the video stays.** The rendered video was declared invalid as
  soon as anything upstream changed. The mp4 file was never deleted, by
  the way: `video` sits in the chain as a STEP and not as a FILE, and
  only file items go from disk. What did disappear was the bookkeeping -
  which file it was and with which audio source - and because of that
  the app had forgotten there was a video after a restart. `video` now
  deliberately hangs under nothing, in the same company as
  `display_name`, `input_names` and `video_titles`. There is a guard
  test demanding that a derivative without a source is an explicit
  exception (the B311 family); that list has been updated, because that
  is exactly where such a decision belongs. Consequence you need to
  know: the "Open video" button can now point at a stale render if you
  change the timing afterwards. That is the intended trade - stale is
  something other than invalid, and that judgement is the user's.
- **B354 - asking instead of overwriting.** The file name is
  `<titel>.mp4`, with a suffix since B271 for a deviating combination of
  music and text. With the same combination the render simply wrote over
  it without asking. Now it checks up front whether the file is already
  there, with three answers: overwrite, keep both, or cancel. With "keep
  both" the NEW render gets the sequence number (`<naam>_2.mp4`, then
  `_3`), at the user's request - that way nothing is ever done to an
  existing file. Technically the naming has been lifted out of
  `run_video` into `video_target`, so the GUI can work it out before
  rendering starts, and `run_video` now accepts a target path from the
  caller.
- **1.5. Cache vullen (fill cache, temporary).** Five projects have
  manual timing but no transcription cache any more, so for those
  projects the tool measures on the raw transcription from before the
  forced alignment (B348) - which the app never gets to see. Running
  "1.1. Detecteer woorden" again fixes that but destroys the very reason
  those projects are valuable: the cleanup chain removes `word_coupling`,
  `coupling`, `lyrics`, `karaoke` and `timing`, including the file
  `settings/timing.json`. This button therefore walks exactly the path
  from `detect_track` up to and including `save_segments` and stops
  there: no `set_step`, no `invalidate`, and the diagnostic files go to
  a temporary folder so that `original/segmenten.json` stays untouched
  as well. It looks up the projects itself - ever transcribed, no cache
  left, audio still present - shows that list and asks for confirmation.
  A test demands that this function contains no `set_step` or
  `invalidate` - that is the whole agreement. May go as soon as the
  reference set is complete again.

Included in v0.110.1:
- **1.5 tripped straight away.** Reported by the user: `Transcriptie
  mislukt: 'Event' object is not callable`. The cause was in the log
  file: `whisper.transcribe` wants a *function* for `cancelled` that
  returns `True` when it should stop, and the new button passed the
  `threading.Event` itself. The existing detect button does it right
  (`cancelled=cancel.is_set`), so this was purely a deviation in new
  code. There are now two tests: a functional one checking that what
  gets passed is callable, and one that pins down the call in the
  button itself - the second is the one that would really have caught
  it, because the fault was not in the pipeline function but in the
  caller.
- **Two at a time.** At the user's request two projects now run
  alongside each other, in the same shape as the parallel detection of
  B90: plain threads over the shared model cache of `whisper.py`. Two
  side catches that are just as worthwhile: a project that trips no
  longer aborts the whole run but is named separately at the end, and
  the projects with a hand-corrected `timing.json` are at the front of
  the queue - stop halfway and exactly the projects that give the
  measurement its value are done.

Included in v0.111.0:
- **Button 1.5 has become a panel.** The single "Cache vullen" button is
  action 1.5.1 in a checklist of ten numbered test functions, so it can
  be referred to in conversation ("run 1.5.3 for a moment"). The numbers
  belong to the action and do not shift if something drops out. Three
  agreements that hold for all ten and have tests on them: the boxes are
  ALWAYS unchecked when the panel opens (a forgotten tick on the
  ablation trial costs half an hour), every action looks at `cancelled()`
  in its loop so the Stop button works, and an action that trips does
  not stop the rest. The panel writes nothing to the projects, with two
  exceptions that say so in their own description.
- **Everything is marked as temporary, and that is guarded.** A new
  section "Decide before release" in this document, with per item what
  it is, why it is there and which question has to be asked at a
  release. A test searches `modules/` and `tools/` for files with a
  `TIJDELIJK` marker and demands that each of them is named in that
  section. Trigger: B136 was such a temporary button too (v0.65, removed
  in v0.78) and its removal was more luck than judgement - it was
  nowhere on record as an open decision.
- **The ordering question has been answered: no.** All six orderings of
  the three read-path filters give exactly 3.37 s - not approximately,
  equal to two decimals. The ablation trial explains why: of the nine
  checks only two contribute measurably (ghost words +0.47 s if you take
  them out, the anchor test +0.26), snapping and energy placement
  together +0.14, and B334, B342 and B336 yield **nothing**. If only one
  read-path filter does anything, their relative order can by definition
  make no difference. Combining makes no sense either: leaving out ghost
  words and the anchor test together costs +0.75 against +0.47 and +0.26
  separately, so they add up and do not get in each other's way.
- **What a score would yield, and why not now.** Switching off
  everything that does something costs +2.33 s, but not evenly: Lied S
  goes from 0.72 to 20.55 (the machinery is what keeps that song
  standing) while Lied P actually improves from 4.11 to 2.94
  and Lied T from 7.13 to 6.44. So the same checks are
  worth twenty seconds on one song and cost a second on another; a
  yes/no filter cannot express that difference and a weight can. That is
  the only argument for a scoring model - but it is about a second or so
  on two songs, while 89% of the error sits in four songs with their own
  identifiable problems. So not now.
- **The real find: repeated lines.** In Lied N lines 20 to 22 are
  exactly right and lines 23 to 26 - the same four texts once more - are
  +2.16, +3.09, +3.62 and +6.68 off, increasing. All of them at quality
  `high`: the coupling was certain and hung the repetition on the audio
  of the previous time. Split across all eleven projects: **0.48 s on
  unique lines against 1.89 s on repeated ones**, and for Lied N
  0.63 against 4.86 and for Lied P 0.56 against 4.17. Those two
  together carry half of all the error. This is B148, open since v0.58
  as a subclause ("with many repetitions the coupling sometimes picks
  the wrong source position") and now measurably the largest item on the
  table. It is not a timing problem - no rule in `sanitize_timing` can
  straighten out a sentence that hangs on the wrong place in the audio -
  so the next work belongs in the sentence coupling, with a design round
  of its own. Action 1.5.8 keeps track of that figure from now on.
- **B355**: the heading "Lied-project" carried the explanation
  "(projectnaam = songtitel; elk een eigen project)" with it. Gone; the
  manual already explains it.

Included in v0.112.0:
- **B356 - Stop now really stops.** The user pressed Stop and nothing
  happened for minutes. Two causes. The first: `measure()` looks at the
  abort signal nowhere, so a running project had to finish completely.
  The second and nastiest: an external program listens to nothing at
  all. `subprocess.run` waits until it is done, so a three-minute Demucs
  separation finished those three minutes however hard you pressed.
  Everything now goes through one door, `proc.run`, which registers the
  process while it runs; `proc.terminate_all()` shoots them down. The
  Stop button first makes the polite request and five seconds later sets
  `_stop_hard()` on it, which only shoots if the task is still running
  then - a just-finished abort must not take down the programs of a NEXT
  run. The video render cannot go through that door (it pumps frames
  into ffmpeg's stdin itself) and therefore registers separately.
- **B356 - and with it the cmd windows.** While testing, windows were
  flashing across the screen. All subprocesses of the app itself had
  been in order since B89; the exception was `_vocals_into_cache` in the
  yardstick, which called `ffmpeg` bare. That never showed because it
  was a command-line tool, but since 1.5.7 it runs from the GUI: one
  window per project, so eleven for the yardstick and eighty-eight for
  the ablation trial. A side problem of that same line: it looked for
  `ffmpeg` in PATH only, while the app also looks in its own folder and
  in the setting, so on another installation 1.5.7 simply did not work.
  Now via `ffmpeg.resample_to_match`. A test scans `modules/` and
  `tools/` for `subprocess.run`/`Popen` outside `proc.py` and turns red
  as soon as another bare call appears.
- **B357 - the test panel uses both lines.** Two complaints with the
  same cause: the bars stayed on "1.5.1" and "1.5.2" while those steps
  were long past, and only 1.5.1 spread its work over two workers. The
  bars were set once and never touched again; the progress went to the
  message field. There is now a shared distributor `over_projecten()`
  that farms every per-project action out over the two workers. Each
  worker reports through a signal (you must not touch a Qt widget from
  a worker thread) which project it is on; the panel puts that as a
  label above its own bar and lets the bar run from zero up to the
  number of projects. Three things come with that for free: the abort
  is checked between every project, a project that trips no longer
  stops the rest but yields a line in the result, and the result comes
  back in project order even though the workers run through each
  other.

Included in v0.113.0:
- **B358 - the big trial (1.5.11).** The ablation trial of v0.111.0
  answered one question ("what does it cost when this check goes off?")
  and left three others lying: where does a model come into its own, do
  two models work on the same lines, and does the order matter? Action
  1.5.11 does all four in one overnight run and writes
  `docs/modelmatrix.md`. Seven sections: the baseline with the error per
  project, each model switched off on its own, per model the project
  where switching off costs the most and where it does harm, the pairs,
  the orderings, the coverage of the word coupling and the word level.
  After **every** variant the report is written out - a hang at three in
  the morning must not throw away the whole night - and between every
  variant the Stop button is checked.
- **B358 - the word coupling counts too.** Until now every measurement
  was about the times, while the largest open item (B148) sits in the
  *coupling*. The coupling has therefore become a level of its own in
  the matrix, beside block and sentence: the two hallucination rounds
  (B258/B285 and B307/B337), the separate filler-word round (B213) with
  its precedence rules (B276), detaching a weak tail (B159), the manual
  couplings (B121) and the energy placement (B313) - that last one used
  to sit under "sentence" and now has its own place, because measuring
  twice gives two truths.
- **B358 - coverage instead of error.** Two couplers run only in the
  coupling window and not in the times: B191 (a chopped-up word put
  back together) and B228 (the creative 2-to-1). The yardstick by
  definition does not see those, so they would give a table of zeroes.
  They get their own measure: how many text words end up with a
  coupling, how many of those multiply, the median similarity, and
  what is left lying (energy-placed, gap in the transcription,
  filtered out, filler word, no match). More coverage at equal
  similarity is a gain; more at a lower one is a model that guesses.
- **B358 - two orderings that could matter.** For the read path it had
  already been measured that order does nothing (all six permutations
  exactly equal); for the coupling that had never been looked at. The
  trial now also runs "B307 before B285" (first the place-aware
  hallucination round, then the song-wide one) and "B313 before B121"
  (first a time from the voice, then the manual couplings over it). Zero
  difference means the code is free at that point; that is a result too.
- **B358 - the night does have to finish.** All pairs of seventeen
  models is one hundred and thirty-six times the whole reference set,
  and the ablation trial showed that half give exactly 0.00 alone. So
  only models worth at least 0.02 s on their own go into the pair
  work, and WHICH were skipped is in the report itself - a silently
  shortened table reads as "everything measured" while it is not.
- **B358 - guards on the stand-ins.** The trial works by temporarily
  overwriting real functions, and that goes silently wrong as soon as
  someone adds an argument or renames a function: the fault then falls
  an hour later, in the middle of the night. Three tests catch that:
  every target must still exist, every stand-in must be able to handle
  the required arguments of the original, and every stand-in must
  swallow the optional arguments too. A fourth test crashes the trial
  halfway on purpose and demands that all the real functions are back in
  place afterwards - if a stand-in stays behind, not only the next
  measurement but the program itself runs on fakes.

Included in v0.114.0:
- **B359 - the GUI could die silently.** The user started 1.5.9, nothing
  happened any more, and there was no CPU activity. The log ended with
  "GUI: 1.5.9 draait: Whisper-venstertest" and then nothing: no error,
  no next action, no completion. That is the nastiest kind of failure,
  because there is nothing to see - and that silence was exactly the
  trail. The chain: `whisper_probe.zangstem()` reported a missing vocal
  track with `SystemExit`, which is exactly right for a command-line
  program but not for a function the app calls. `SystemExit` inherits
  from `BaseException` and not from `Exception`, so it slipped through
  all three safety nets that say `except Exception`: the action itself,
  the loop over the actions in `_do_fill_cache`, and `_Worker.run`. That
  last one is the fatal one. If `run()` crashes on a `BaseException`,
  none of the three signals (`done`, `failed`, `cancelled`) is sent, and
  those are what set `_set_busy(False)`. So the window stayed on "busy"
  for good while literally nothing was running any more - hence zero
  CPU. Stop did not help either: the hard stop from B356 checks whether
  the task is still running, and it was not. The program had to be
  closed, and 1.5.10 and 1.5.11 were never started.
- **B359 - the repair in three places.** The last safety net in
  `_Worker.run` is now `BaseException`: better an ugly message than a
  dead window, no matter which action causes the fault. This is the most
  important of the three, because it also covers everything that gets
  added later. `zangstem()` now raises a plain `FileNotFoundError` and
  `main()` translates that into an exit code - the distinction between
  "library function" and "command-line program" belongs in `main()` and
  nowhere else. And 1.5.9 checks up front whether a project has been
  chosen at all. A guard test walks `modules/` and `tools/` with the AST
  and turns red as soon as another `SystemExit` appears outside a
  `main()`.
- **B359 - why right now.** After the restart the current project in
  `config/config.json` was empty. 1.5.9 is the only one of the eleven
  actions that works on the CURRENT project instead of on all projects,
  so it was also the only one that could trip over this: with an empty
  title the lookup path became `cache\` instead of `cache\<lied>\`, and
  there is no `vocals.wav` there. All ten other actions run over the
  project list and noticed nothing.
- **B359 - the radio buttons did nothing.** While working this out it
  turned out that the two radio buttons at the bottom of the test panel
  ("Alleen dit project" / "Alle projecten") were read nowhere; the same
  went for the `alle_projecten` flag per action. Every action simply got
  the current context and ran over all projects. They work now: the
  runner sets the scope afresh on every run (so a choice from last time
  never lingers) and `_projecten()` then yields only the chosen project.
  If no project is selected, a proper message comes up instead of an
  empty round.
- **B359 - the label stayed put.** An action that reports no progress
  itself (1.5.9 has no row of projects to walk) left the name of the
  previous action above the bar. That reads as a hang, and in this case
  it was one - but it must not be the case that you cannot tell from the
  screen what is going on. The runner now moves the label of both bars
  as soon as an action starts.

Included in v0.115.0:
- **B360 - 1.5.10 tripped over the reporter.** In B357 the reporter got
  a different shape: from `melden(naam)` to `melden(plek, naam, klaar,
  totaal)`, because every worker got its own bar. All actions came
  along, except `weglaatproef`, which kept the old shape in one place
  and so fell over on its very first variant with a `TypeError`. The
  variant name now goes to the first bar; the yardstick underneath
  already spreads its projects over both workers itself.
- **B360 - why 827 tests did not see this.** That is the real lesson,
  and it is bigger than the bug. Two things still pointed at the old
  contract. The type annotation at the top of `test_panel.py` still said
  `Callable[[str], None]` - the shape from before B357 - which meant
  EVERY action in that file was annotated with the WRONG contract. A
  type annotation that is wrong is worse than none: it actively points
  the next reader the wrong way. And the tests called the actions with
  `lambda _t: None`, a reporter with one argument. So the test confirmed
  the old contract instead of the real one and COULD not find this bug.
  On top of that, `test_rapporten_draaien_op_een_leeg_project` only
  walks 1.5.2 to 1.5.5, and those four are precisely the ones that never
  call the reporter.
- **B360 - three guards instead of one repair.** There is now one
  reporter in the tests with exactly the shape of the runner,
  deliberately without `*args` - a reporter that swallows everything
  would hide this bug. A test reads the reporter out of `_do_fill_cache`
  with the AST and pins its argument names to those of the test, so that
  a next change of shape makes the tests fall over instead of one
  forgotten action showing up. A second walks `test_panel.py` and
  `gui.py` and turns red as soon as `melden()` is called anywhere with
  fewer than two arguments. And a third runs all ELEVEN actions with
  that real reporter, instead of the four that happen never to report.
- **B360 - "hung" has come to mean something else.** Since B359 a hang
  is a different failure: a dead window without a message. 1.5.10 did
  not hang, it fell over after twenty-eight milliseconds. The messages
  now say "tripped", so that the text points the right way when you
  search.
- **B360 - the time estimates were wrong.** Measured on the reference
  set, the full yardstick takes 8.5 seconds over eleven projects, and
  1.5.1 to 1.5.9 together 41 seconds. The ablation trial was listed as
  "reckon on half an hour" and is in reality a few minutes; the big
  trial was listed as "an overnight job of hours" and is more like
  half an hour. Checked as a control whether work was being skipped
  somewhere: it is not. No action reads back an earlier result,
  `measure()` makes a fresh temporary folder per project per run, and
  the energy cache in `rhythm` hangs on path + modification time +
  size, so a changed file is always a different key. Only 1.5.1 skips,
  and that is its job.

Included in v0.116.0:
- **B361 - the model register.** Twenty ideas built into the timing and
  the coupling over the course of a hundred versions were nowhere
  together; what was known about each of them sat in temporary test
  code. That is now `modules/model_register.py`: per model a B number, a
  name, a level, a neutral stand-in and a STATE. That makes the user's
  rule executable - a model that turns out to be worth nothing goes
  **off and not away**, because the idea behind it is usually good for
  something somewhere. Switching off happens centrally with the same
  substitution table the ablation trial has used since v0.111.0, once at
  startup, and every disabled model logs itself with name and reason.
  The alternative shape - an `if` at every call site - would mean twenty
  places in five modules, each with its own idea of what "neutral" is;
  one table that both the app and the measurement read cannot get out of
  step, and getting out of step was exactly what B360 was.
- **B361 - and the matrix became symmetric.** The trial reads that same
  register. For a model that is ON it measures what switching it off
  costs, and for a model that is OFF what switching it on would yield.
  So a disabled idea keeps running along every time and reports itself
  as soon as it is worth something on new songs. The state also goes
  into the derivation chain (B311) and into the settings: a different
  model means a different timing, and then the derivatives should lapse.
- **B361 - B213 goes off first.** The big trial pointed at it as the
  only model that demonstrably DOES HARM on the reference set: -0.13 s
  on its own, and together with B343 off even 0.23 s below the baseline.
  All five combinations that scored better than the baseline contain it.
  The eight models that give 0.00 deliberately stay on: the pair work
  showed that the anchor test and the energy placement off together give
  5.66 s where 3.66 was expected, so a model that does nothing on its
  own can be a safety net that never had to catch on these eleven songs.
- **B362 - the measurement history.** Per action, project and version
  what was measured is kept, in `docs/testhistorie.json`. That lets a
  project unchanged since the previous run be skipped, and a new
  version puts its figures next to those of the previous three, so
  that a regression becomes visible in the report itself instead of in
  someone's memory. The key is deliberately more than the version: a
  version says something about the CODE and not about the DATA, so
  every entry also carries a fingerprint of the project files, the
  transcription cache and the disabled models. Change the data or a
  model and it gets measured again by itself. An "opnieuw meten" tick
  at the top of the panel ignores the memory if you want to force it.
- **B363 - word and syllable tests.** At syllable level there is no
  manual truth: dragging a line scales the syllables along linearly, so
  those times are a CONSEQUENCE of the model and not a judgement on it.
  There is something to measure anyway, and the sharpest thing had been
  lying unused for months: the forced alignment puts a start and an end
  on the voice per word, independent of the syllable model, and those
  times are simply in the transcription cache. A syllable that runs past
  such a MEASURED word boundary is demonstrably wrong. Beside that,
  tests on the shape (order, overlap, gaps within a word, a syllable of
  eight milliseconds, more than nine syllables per second, a held
  syllable that is not the last), on the audio (without duration, in a
  measured silence, distance to the onset) and on itself: a line that is
  sung twice should have the same rhythm internally, and that needs no
  truth at all. All four measure consistency and not correctness; tuning
  them takes a small piece of handwork, and for that the timing editor
  first needs a handle on an individual syllable. That stands as an open
  point.
- **B364 - faster, without more workers.** The processor was not being
  fully loaded, and that was not down to the number of lines.
  `measure()` made a fresh temporary folder per call and put the voice
  track in it again, so ffmpeg ran for every project on every variant
  - in the big trial some one hundred and ninety times the same work,
  and that is waiting time. The converted voice track is now kept once
  per project and copied with `copy2`, so that the energy cache in
  `rhythm` does not end up on a new key every time either. On top of
  that the yardstick was read in and executed again per variant; that
  now happens once. And the last two sections of the trial (coupling
  coverage and word level) ran with a plain loop over the projects and
  so used only one worker - those now go through the same distributor
  as the rest. The number of workers stays at two, on request.
- **B365 - at most ten actions under 1.5.** A list that only grows
  becomes unreadable, so there is now a ceiling of ten and small tests
  get merged. The text, filter and structure reports were three separate
  actions that all three pull a line per project out of the same files
  and together take less than a minute; those are now one action
  "Projectcontrole". That made room for the new word and syllable tests.
  Consequence: the numbering has been laid out again, and "run 1.5.7"
  means something different than last week. The yardstick is 1.5.5, the
  ablation trial 1.5.9 and the big trial 1.5.10.
- **B366 - all pairs, without a threshold.** In v0.115.0 only models
  worth at least 0.02 s on their own went along. That pruning was
  wrong, and the table under it proved so: the anchor test and the
  energy placement off together gave 5.66 s where 3.66 was expected
  from adding them up. A model that does nothing alone can be a safety
  net, and you only see that in combination. Measuring everything
  costs half an hour at eight seconds a run, and that is worth it.
- **B366 - and the similarity column works again.** In the coverage
  table it stood at 1.00 everywhere: the median was saturated and so
  blind to exactly the question the column was meant for - does a model
  couple MORE but worse? It now shows the NUMBER and the SHARE of
  couplings below similarity 0.75, plus the lowest. More coverage at an
  equal weak share is a gain; more coverage with more weak ones is a
  model that guesses.
- **B367 - the 'all' button.** At the top of the panel, and it toggles:
  everything on, clicking again is everything off, with a caption that
  moves along. The rule that nothing is ticked when the panel OPENS
  stays - this is a deliberate click and not a state that lingers.

Included in v0.117.0:
- **B368 - the second counter got stuck.** The user saw "1.5.10
  draait... 361 s" standing there while the trial still had half an hour
  to go. The counter only refreshes as long as there is no real
  percentage to show, and it derived that from
  `self._progress.maximum() == 0`. Except: that bar IS
  `self._progress_bars[0]`, the first test bar. As soon as the yardstick
  reported per project that put `setRange(0, 13)` on exactly that widget
  and the counter fell still; between variants it briefly went back to
  zero, so now and then it still jumped along until a tick no longer
  fell in that window. Hence a number that first seemed to run and then
  did not. The counter now keeps its own state instead of deriving it
  from a widget that has belonged to someone else since B357. There is a
  test pinning down that the shared bar is still shared - if that ever
  comes apart, that test may fall over and the own state can go again.
- **B369 - the result appears immediately.** The runner collected all
  the results and only logged them when the whole run was done. With
  single tests that does not show, but with 1.5.10 of twenty-eight
  minutes on the tail the user sat waiting half an hour for figures that
  had been ready all along - and on a crash everything was gone. Now
  every action writes out its result as soon as it is finished, and in
  two directions: straight to the LOG FILE from the worker thread (that
  is the part that survives a crash, because a signal to the window is
  still in the GUI thread's queue at that point), and through its own
  signal to the log window. `_log` has been split for that, otherwise
  every line would stand twice in the file.
- **B370 - the duration in the measurement history.** Per project with
  the result that is kept anyway, plus one line per action per version
  for the total duration. Without it a run is gone within a week,
  because only five log files are kept. Deliberately NO message in the
  program itself: the number is kept, and whether something moves to
  1.5.11 is a question I ask when I look at the data. The first seven
  numbers come straight from the v0.116.0 log: the ablation trial at
  134 s and 1.5.10 at 1673 s (twenty-eight minutes, just within the norm).
- **B371 - 1.5.11, the heavy bin.** The ceiling of ten still holds for
  the ordinary work; anything that takes longer than half an hour goes
  here. It NEVER takes part in "Alles aanvinken" - hours of computing
  should be a deliberate choice, even when you mean "everything" - and
  it disappears from the list entirely if there is no investigation
  under it: no empty line, no greyed-out button. Every investigation has
  its own version threshold (twenty by default) and skips itself until
  that is reached; the "Opnieuw meten" tick forces it anyway. For that
  threshold the middle version number counts, so that a repair release
  like 0.110.1 does not count as a version of its own.
- **B371 - clusters instead of exhausting.** The user worked out that
  seventeen models give 2^17 = 131,072 combinations; at eleven seconds
  per measurement that is over four hundred hours. That is not needed,
  because most models do not touch each other. Of the one hundred and
  thirty-six pairs in the matrix, nine show a real interaction, and they
  fall into two clusters: six models around the anchors and the
  hallucination filter, plus the pair B343/B213. Nine of the seventeen
  touch nobody. Within each cluster ALL combinations get measured - 2^6
  + 2^2 = 68 measurements, about twelve minutes, with exactly the same
  knowledge. The clusters come from the report of 1.5.10 and are not
  measured again; if that report is missing, the trial says 1.5.10 has
  to run first instead of betting on one big cluster.
- **B371 - searching instead of inventorying.** Anyone who wants to know
  the best state does not have to complete the map. From the current
  state, keep taking the switch that yields the most, until nothing
  helps any more; that is about 153 measurements to a local optimum, and
  a few restarts from a random state cover the risk that the climb ended
  on a lower hill. The run is repeatable with a fixed seed, otherwise
  the same measurement gives two answers.
- **B371 - and the most important step: holding songs back.** With
  131,072 possible states and 188 moved lines across eleven songs, a
  thorough search is guaranteed to find something that scores well by
  chance. That is not a better model, that is noise that has been picked
  out, and the more thoroughly you search the more certainly you overfit.
  Three songs therefore stay OUT of the search and count only at the
  check. If the gain there is less than half the gain on the search set,
  the report says overfitting is in play.

Included in v0.118.0:
- **B372 - the window trial did not even start.** The user ran
  `tools/whisper_probe.py` and got a `TypeError` out of ctranslate2
  straight away. The tool converted `device: "auto"` itself, with a
  rule of its own that passed `None` in that case - and ctranslate2
  wants a string. The app has done this right for years with
  `_resolve_device()`, which turns `"auto"` into `cuda`/`cpu` and the
  compute type into `float16`/`int8`; the tool did not use it but had
  its own version, which never grew along. Exactly B360's pattern:
  knowledge kept twice gets out of step. Now via the app.
- **B373 - the lyrics decide on a boundary doubling.** The measurement
  first, because it changes the question. Across fourteen projects and
  347 segment boundaries the FINAL WORD of a segment is on average 0.42
  certain against 0.70 for every other word, and a third of them sit
  below 0.30. That is by construction and not bad luck: on a window edge
  the decoder has no right-hand context left, so the closing word is a
  guess. That is where the doublings and the extra words come from. B342
  stacked four thresholds on it (gap, duration, certainty, similarity)
  and caught five of the twenty-two cases with them; the real catches
  lay just outside - `so`/`so` tripped over a certainty of 0.36 against
  a limit of 0.30. The lyrics solve that without a single threshold: if
  the word is not DIRECTLY doubled in the text, then two identical words
  right after each other are one word that has been cut through. If it
  is there twice, it is the singing. On the real data that holds
  everywhere: in "Lied K" `so`/`so` is now merged (218
  to 217 words), and in Lied P all six `Sunday` pairs stay
  because the text there literally sings "Sunday, Sunday" - including
  the pair with only 0.2 seconds between them, which on the thresholds I
  would have merged wrongly. Without lyrics the old, cautious test still
  applies, because the read path must not fall over on that.
- **B374 - point it out cheaply first, then measure expensively.** 1.5.8
  was the Whisper window test, but it did no more than look up the voice
  track and refer you to the tool. It is now a gap detector: lay the
  word times beside the MEASURED vocal windows and report every stretch
  of five seconds or more where the voice sings and Whisper is silent.
  That costs seconds and starts Whisper not once. Only once you know
  where the gap is is it worth trying eight settings - and that has
  become 1.5.11c, in the heavy bin, with threshold 1 so that it runs
  whenever you tick it. It automatically takes the largest gap of the
  current project. TEMPORARY: as soon as we know which setting wins it
  may go, and then 1.5.11 disappears by itself if there is nothing else
  under it.
- **B374 - what the gap detector shows straight away.** In "Lied K
  " the singing stops at 161.8 s and after that there is still
  `Thank you.` (0.15/0.03), `We'll be right back.` and twice `Just as so
  close to me` at 224-232 s. Those last two are REAL singing - four of
  their words couple at similarity 1.00 - so Whisper picked up only two
  chunks of an outro of over a minute. That is a skipped window, not a
  coupling problem.

Included in v0.119.0:
- **B375 - a `[bg]` line cut its own block in half.** The user did exactly
  what the manual says - put the backing lines that are sung along
  between `[bg]` - and watched the coupling collapse. Cause: the block
  boundary was derived from a GAP in the line numbers, and a `[bg]` line
  drops out of that list because it gets no place of its own in the
  sentence coupling. So a line left out that way produces exactly the
  same gap as a blank line. Measured on "Lied K": the
  lyrics went from 8 to 13 blocks while the karaoke kept 8, and the
  sentence coupling flipped over from 47 high-quality lines to none.
  The manual literally promised the opposite ("does not count towards
  the number of lines per block"). Skipped bg lines no longer count in
  the gap; on the same project, 8 blocks again and 42 high-quality
  lines.
- **B376 - and the warning about it was itself blind.** The structure
  check counted raw lines on the lyrics side (it knows `#` comments, not
  `[bg]`) and ran the karaoke side through the real parser. Two sides,
  two yardsticks: it reported 18 against 12 where the coupling saw 12
  against 12. That is the most annoying kind of report, because you go
  and repair a good file. Both sides now skip `[bg]`.
- **B377 - the singing voice as referee.** We knew three kinds of junk in
  the transcription and tried to tell them apart with text rules:
  invented text ("MUZIEK", "Thank you"), misheard singing, and - newly
  discovered - the PROMPT ECHO, where Whisper simply speaks out the
  lyrics we hand it as the initial prompt during an instrumental intro.
  That last one cannot be caught by any text rule: it IS the lyrics
  verbatim, so every test of the form "does this look like the lyrics?"
  answers a wholehearted yes. On "Lied K" the tail of
  the initial prompt sat at 7.4 s, literally.
  The solution did not have to come from the text. `_vocal_windows`
  already measures where there is singing - built for the timing, never
  used to filter. If a segment sits on no measured singing at all, then
  nobody is singing there. On the reference set that separates without a
  grey area: every real segment is at 50 to 100 percent words-on-vocals,
  the two false ones at exactly zero. Deliberately at word level, because
  Whisper regularly stretches the end of a segment far past the last
  note. It is an ordinary model in the register, so the trial measures
  what it is worth. What it does NOT catch: an invention with real sound
  underneath it ("We'll be right back" sits at 100 percent vocal energy).
  That needs the coupling quality, and that one is still open.
- **B378 - the cluster trial now checks whether there is anything to
  measure.** With the scope on one project without manual timing it did
  sixty-eight measurements that all came out 0.00, and put that in the
  report as a table - reading as "not a single model does anything". The
  search beside it already checked for this; now both do.

Included in v0.120.0:
- **B379 - the language rule finally has a guard.** The agreement
  ("English is the working language of this project, test names
  included") has been there since B299 and has quietly slipped for a
  hundred versions: 839 of the 852 test names are Dutch, and this week a
  complete temporary panel and five test files were added to that
  without anyone noticing. Every other agreement in this project has a
  test that turns red; this one did not. That is the difference between
  a rule and a habit. `tests/test_language_guard.py` now does two
  things: it turns red when a Dutch function or class name appears in a
  converted file, and when a file on the TODO list turns out to be
  clean. The second is the important one - that way the list can only
  shrink and never becomes a permanent exemption.
- **B379 - converted.** `tools/whisper_probe.py` in full (names,
  docstrings and the command line: `--gap`, `--variants`, `--language`,
  and the eight variant names to `current`, `wider`,
  `no_silence_threshold`, `logprob_loose`, `wider_and_loose`, `vad`,
  `hallucination_jump`, `fallback_on`), the options of
  `timing_regression` (`--compare`, `--record`, `--date`),
  `timing_eval.compare`, the two classes in the coupling editor
  (`CouplingCanvas`, `CouplingEditorDialog`) and a name in
  `rename_module`. Note: this changes the commands you type.
- **B379 - and the lesson of B303 repeated at once.** The first attempt
  went over the whole file with a regular expression and promptly
  mangled the docstrings: "Dit gereedschap draait dezelfde vocal_stem"
  and "een gap van een minuut". Exactly why the agreement advised
  against a mechanical pass. The docstrings were translated by hand
  afterwards, per file, with the suite in between - and so will the rest.
- **B379 - what is still Dutch**, on purpose and on the list:
  `modules/test_panel.py` (twenty-three names plus its Dutch docstrings,
  which is translation work and not a rename) and the nested reporter in
  `modules/gui.py`. The 839 test names are separate from that: it is the
  biggest pile and the docstrings under them carry the reasoning why a
  test exists, often with the measured number attached. Those go in a
  release of their own, with nothing else alongside, so that a
  regression stays visible.

Included in v0.121.0:
- **B380 - template timing: built, measured, and switched off.** The idea
  is the user's and it is sound: what gets sung in an outro is almost
  always a repeat of something earlier in the song, and THAT time it was
  heard correctly. So take the measurement from the place where it did
  work instead of guessing. The evidence was there too: on "Lied K
  " the line "Don't stand, don't stand so, don't stand so
  close to me" is picked up cleanly four times, and the two instances of
  eleven words last 5.38 and 5.40 s - two independent measurements, two
  hundredths apart. And 36.3 s of measured singing after the last verses
  divided by 5.39 gives almost exactly the six repeats the lyrics have
  standing there.
- **B380 - why it is switched off anyway.** `modules/timing_template.py`
  does the work well: per line text it builds a template with a duration
  AND an internal profile (the ratio per syllable, so the singer's
  rhythm stays in place instead of being smeared out evenly), it leaves
  instances that sit on silence out of the template, and it refuses a
  template whose instances disagree. But it takes those instances from
  the **output of the sentence coupling**, and in an outro that is
  exactly the step that is broken. On the real project twenty-three
  templates came out, the most important of them `4x duur 1,00 s
  spreiding 0,00` - that is not a measurement but the floor of
  `sanitize_timing`, the same bottom four times over, which looks like
  agreement. Nine others had a spread of 1.48. Repairing on numbers like
  that is worse than doing nothing: six lines became 1.00 s.
- **B380 - so off, not gone.** Per the agreement: a model that turns out
  to be worth nothing goes to `default_on=False` with the measurement as
  the reason in the register, stays in the code and keeps running in the
  big trial (1.5.11), so that it gets measured again every round. The
  next round is the source: the templates have to come from the
  **transcription times** via the coupling map, not from the coupling
  output - then you measure Whisper where Whisper got it right, instead
  of the coupling where it got it wrong.
- **B381 - the check that came out of it does stay on.**
  `timing_checks.duration_outliers` compares the duration of each line
  with the median of that same line elsewhere in the song and counts
  `odd_duration`. That was needed because "high quality" only says the
  coupling was one-to-one: on this project a line of **19.42 s** was
  marked as high, while the same text takes 5.4 s. You need no template
  to see that - the line contradicts itself.

Included in v0.122.0:
- **B382 - `modules/` and `tools/` are English; the TODO list is empty.**
  The last two files are over: `modules/test_panel.py` (twenty-three
  names, every local variable and all of its Dutch docstrings) and the
  nested reporter in `modules/gui.py`. The guard from v0.120.0 did
  exactly what it was built for: as soon as a file on the list turned
  out to be clean it went **red of its own accord** with "is clean -
  strike it from TODO". That is the difference from a manual list, which
  would quietly have stayed put.
- **B382 - how it was done, because B303 remains the lesson.** Not with a
  regular expression over the file, but with a renamer that only touches
  NAME tokens: strings and comments are left alone. F-strings needed a
  second pass for that - Python 3.11 hands back an f-string as a single
  STRING token, so what stands between the braces is code the tokenizer
  does not offer as code. The prose parts (docstrings, comments) were
  then translated by hand, block by block, with the suite in between.
  And it was needed too: one blind pass over the strings blithely turned
  "de weglaatproef" into "de omission_trial" - the same mangling as with
  `whisper_probe.py`, spotted the same day because the handwork came
  past afterwards.
- **B382 - what a renamer by definition does not see: data.** The internal
  dictionary keys of 1.5.8 (`gezongen`/`gaten`/`stil`) and of the
  coupling coverage (`woorden`, `gekoppeld`, `zwak_deel`, ...) are
  strings, not names. They were converted by hand, and that is the most
  dangerous step of the whole round: the dict is filled in one function
  and printed in another, and the only thing connecting the two is the
  spelling. A missed key gives no error message but an empty column.
  `tests/test_v0122.py` therefore writes them all down by name, on the
  building side AND the printing side.
- **B382 - the reporter shape has become a contract for the third time.**
  B357 made it `report(slot, name, done, total)`, B360 was the aftermath
  of a type annotation that still described the old shape, and this
  round renamed all four arguments at once. A rename that touches a
  contract is the same kind of change B357 was, so the shape is now
  pinned down just as hard: in the runner, in the bar on the panel side
  and in the signature of every action.
- **B382 - the guard now looks past the `def` line.** Arguments and
  assigned variables count too. That was only possible once the pile was
  gone: the last seven leftovers in the whole program (`tekst_grp`,
  `muziek_keuzes`, `grens`, `overgeslagen`, `proef`, `tekst`, `regel`)
  were all locals and parameters, exactly what a guard that only reads
  `def` lines cannot see. The other way round would have been pointless:
  a wide guard over a wide backlog is a wall of red that gets switched
  off.
- **B383 - the reason given for a template repair was in Dutch in the
  code.** `timing_template.implausible` returned "2.3x langer dan
  elders", and that goes into the log line as `%s` - so into the log
  window. Per the agreement since B315 that belongs in `translations.py`.
  Now four keys (`template_no_duration`, `template_too_fast`,
  `template_longer`, `template_shorter`), and the test beside it compares
  against the translation table instead of a literal text.
- **B382 - what is still Dutch**, and why it stays that way: the `nl`
  texts in `translations.py`, the documents here, the headings and
  column names in `modelmatrix.md` and `modelcombinaties.md` (the user
  reads those), and the level names in the model register (`blok`,
  `zin`, `koppeling`, `venster`, `woord`) - those are data that end up
  as a column in such a report, not names in the code. What does still
  have to happen: the **839 test names** with their docstrings. Those go
  in a release of their own, with nothing else alongside, so that a
  regression stays visible; they are deliberately not on the TODO list,
  because a rule that can never be struck is exactly the permanent
  exemption this guard is meant to prevent.

Included in v0.123.0:
- **B387 - "Onbekend artefact: 'config:models'": 1.1 and 1.3 fell over on
  every existing project.** Two lists that had drifted apart. B361
  (v0.116.0) put `config:models` in the settings signature of
  `_config_signature`, so that a switched-off model invalidates the
  derived timing - but nobody put that name in the dependency map.
  `dependents()` deliberately throws a KeyError on a name it does not
  know ("better a loud error than quietly invalidating nothing"), and
  that is exactly what happened.
- **B387 - why it stayed invisible for five versions.** As long as the
  stored signature did not change, the group was never reported as
  changed. v0.121.0 added B380 to the register, the signature shifted,
  and from that moment every project with an older signature reported
  "config:models gewijzigd" and then fell over. New projects had no
  trouble with it (fresh signature), and the whole 1.5.x test panel
  never calls `sync_input_changes` - which is why the suite stayed green
  for two releases while the program was broken for the user. Rebuilding
  the karaoke did not help: the cause sat in the project signature, not
  in the audio.
- **B387 - what is invalidated now, and what deliberately is not.**
  `config:models` hangs on `word_coupling`, `coupling` and `timing`.
  Emphatically NOT on the transcription: the read-path filters
  (B334/B342/B343) run when READING the cache, not when writing, so
  another model must never cost a fresh Whisper run - that would be half
  an hour for nothing. Demucs stays put too. Two tests guard exactly that.
- **B387 - the guard that should have caught this, and why it did not.**
  `test_v098` has checked for years whether every step key and meta key
  in the code stands in the chain, but to do so it reads the
  `set_step`/`set_meta` calls out of the source. The `config:` keys do
  not come from there: those sit as a dict literal in
  `_config_signature`. So a whole category of keys was never checked at
  all. `tests/test_v0123.py` closes that gap by asking the function
  itself for its keys instead of reading the source, and it checks the
  reverse side too: a `config:` artefact that is measured nowhere is a
  dead line that quietly invalidates nothing.
- **B387 - and the error that let the KeyError stand was deliberately NOT
  swallowed.** A name that really does not exist still blows up; there
  is a test for that. The problem was not the loud error, it was the
  missing line in the map.
- **Delivery mistake from v0.122.0 put right.** `tests/test_v0112.py` was
  converted in the language round but not shipped, so on the user's
  machine four tests stood red on names that no longer existed there.
  Shipped. The lesson is small but real: with a rename across several
  files, the list of files to ship is itself a place where something can
  fall away.

Included in v0.124.0:
- **B377 - measured, and the outcome is the reverse of what the number
  suggested.** The yardstick went from 3.25 s to 3.32 s when the vocal
  referee joined in, and on Lied_P it cost 0.49 s. That reads as
  a regression. Per line it is not: **45 of the 50 lines are identical**
  with the model on or off, not one gets better, and five consecutive
  lines (28 through 32) carry all of it - three of those alone account for
  19.88 of the 21.82 seconds. And what B377 throws away there is **one
  segment**: "Thank you." at 167.07-167.87, with 0 of its 2 words on
  measured singing, in the middle of a 22 second gap where nobody sings.
  That is no wrong threshold, that is the model doing exactly its job.
- **B377 - why it costs error anyway: the little lie was load-bearing.**
  With "Thank you" gone there is no transcription word at all between
  155.64 and 194.98, and the interpolation wanders: line 31 lands on
  194.98 where the hand says 180.69 - **fourteen seconds too late**. The
  false anchor was accidentally holding the whole thing up. **Decision:
  B377 stays on and the threshold stays at 0.34.** The tempting repair -
  stretching the threshold until the segment survives - would have kept
  the hallucination; there is a test on that now.
- **B392 (new, not built yet) - the anchors are already there.** Of the
  eight lines without a transcription word within a second, **four lie
  within 0.22 s of a measured vocal onset, and two within 0.03 s** - and
  those are precisely the two that wandered off furthest (180.69 against
  onset 180.65; 185.52 against 185.53). `_vocal_windows` is already
  computed for every project. So where the transcription is silent but
  the singing is measured, the answer is already lying there; it is just
  not used as an anchor. Note the other side that the measurement shows
  as well: across ALL lines a vocal onset predicts only 36% of them
  within 0.5 s. So this is emphatically a fallback for lines **without**
  an anchor of their own, not a general rule. Discuss first, then build.
- **B384 - the energy cache could never hit, and that is repaired; but the
  gain is small.** `measure()` made a fresh `TemporaryDirectory` per call,
  and the cache key in `rhythm` contains the path - so every measurement a
  miss, plus a 50 MB copy because the "is it there already?" check looked
  in that fresh directory too. Now one working directory per project
  (safe, because `_build_project` rewrites `project.json` in full every
  time) and a hard link instead of a copy. **Honest about the number: I
  first estimated a decent bite out of the 28 minutes here, and that was
  wrong.** That first measurement counted the one-off startup of librosa.
  Measured out properly with six runs after warming up: 5.85 s against
  5.59 s, so **5%** - on 1.5.10 roughly 77 seconds. It stays good work
  (the cache was meant to work and did not), but the compute time sits in
  the coupling itself and not in the reading. Whoever really wants 1.5.10
  shorter ends up at separate processes.
- **B385 - a trial that bows out counted as "ran".** A quitter returned
  its explanation as an ordinary result, and was thereby
  indistinguishable from real work: the duration was stored and the
  version threshold moved twenty versions on. That is exactly what
  happened: 1.5.11a bowed out on v0.118.0 in 0.2 s and thereby booked
  twenty versions of silence for a measurement that never took place -
  four versions later the user asked why 1.5.11 was so short. Now a
  dedicated exception `TrialSkipped`: the reason simply goes into the
  report, but the duration is not stored and the threshold does not move.
- **B386 - the window trial silently grabbed the current project.** It
  reported "no gap of any significance" about a song nobody had asked
  about, and so cost a run of 1.5.11 that answered nothing. Choosing at
  random would solve the silence but not the waste: these are eight
  Whisper runs and it only shows something where there IS a gap. So it
  now picks **the largest gap across all projects**, with the current
  project as first choice as long as that one has a gap of its own. That
  choosing costs no Whisper: it leans on the machinery of 1.5.8, which
  lays word times against measured singing. If there is no gap anywhere,
  it bows out (B385) instead of passing judgement.
- **Two translation keys cleaned up** that B386 made dead
  (`heavy_probe_no_transcription`, `heavy_probe_no_gap`): the trial now
  looks for another project itself instead of reporting that this one
  has no transcription or no gap.
- **B393 (new, not built) - there are thirty unused translation keys in
  `translations.py`** (`lane_*`, `view_*`, `model_*_desc`, `fill_cache_*`,
  `test_texts`, `test_probe`, ...), leftovers from renamed buttons and
  merged tests. They do no harm but they make the table unreliable to
  search in. There is no guard against it; there should be one, together
  with the clean-up.

Included in v0.125.0:
- **B389 - the observation is right, the proposed mechanism is not.** The
  user saw timing problems "shifting along" and proposed that on a
  collision between the end of one sentence and the start of the next
  there should be a fight on weight, with the advantage to the newer
  sentence. Measured over thirteen projects with manual timing:
  **collisions do not exist.** There is exactly one line in 643 whose
  start falls before the end of its predecessor; `sanitize_timing`
  already prevents overlap. So that fight would almost never fire.
- **B389 - but the shifting is real, and large.** 158 of those 643 lines
  (24.6%) are more than a second off, and not scattered: in **38 runs of
  4.16 lines on average**, the longest **39 consecutive lines** in a song
  of 64. Split by whether a line has an anchor of its own the picture is
  unambiguous: **17% of the lines WITH an anchor are more than a second
  off, against 75% of the lines without.** So what shifts along is not a
  collision shoving its neighbour aside - it is a whole stretch without
  anchors wandering off together.
- **B392 - a gap in the middle now gets the measured singing.** Exactly
  what B336 already did for the tail. `interpolate_spans` drew a straight
  line through a gap between two anchors and knew nothing about where
  there is actually singing; the vocal windows only went to the tail. Now
  a gap in the middle gets them too, via `windows_between`. **With the
  same refusal as B336**: one line per measured window, and nothing as
  soon as the windows do not explain the run exactly - then the old
  interpolation stands. A wrong window is worse than a straight line,
  because it looks like a measurement.
- **B392 - measured, and it recovers what B377 cost.** On Lied_P
  4.76 -> **4.39 s** (-0.37), and on Lied_Q and Lied_T
  exactly nothing (there the windows do not explain the runs, so it keeps
  quiet as it should). Weighted over those three, 0.17 s better and
  nowhere worse. As a reminder: B377 cost 0.49 s on this project by
  removing a load-bearing little lie - B392 takes the larger part of that
  back without putting the hallucination back. **Honest about the scope**:
  this is measured on three projects, not on the whole reference set;
  1.5.5 and 1.5.10 give the real number.
- **B388 - a new project opened in the folder of the previous one.**
  `input_start_dir` returned an empty string for a fresh project, and an
  empty string is not neutral: Qt fills in the last used folder of this
  program run itself. Hence the explorer window opening in the music
  folder of the previous project when starting a new one. Now the home
  folder as fallback - a real path, so Qt no longer gets in between. Note:
  `_pick_background` and `_pick_video_font` still pass an empty start
  folder; those are video preferences and not project input, but it is the
  same trap.

Included in v0.126.0:
- **B395 - the coupling recomputed the same thing thousands of times.**
  The user's question was why 1.5.10 asks so little of his machine: 15%
  on ten cores, which is exactly one core. The obvious answer was
  separate processes. The profiler gave a better one.
  `cluster._fold_repeats` is called **636,028 times per measurement with
  307 distinct inputs** - the same word folded two thousand times over.
  It is a pure text function, so one `lru_cache` line takes a measurement
  from **2.44 s to 0.426 s: a factor of 5.7**. Checked that it shifts
  nothing: the outcomes of three projects are identical to the hundredth
  before and after, because caching a pure function cannot by definition
  change an answer.
- **B395 - what that means for the separate processes.** Four worker
  processes would give a factor of three to four, at the cost of a
  multiprocessing setup that has its own pitfalls on Windows. This factor
  of 5.7 costs ten characters. The idea of separate processes stays on the
  list but drops to the bottom: only once this is in do we know where the
  new ceiling lies. And it does not just touch the test panel - this
  coupling runs every time the user presses 1.3.
- **B394 - the measurement history was losing measurements.** Found while
  reading the results of that same run: after 1.5.1 through 1.5.10 there
  were still **nine keys** in `docs/testhistorie.json` - the totals per
  action plus four of the fourteen projects of 1.5.8. Everything from
  1.5.5, 1.5.6 and 1.5.7 was gone. `remember()` does a
  read-modify-write of the WHOLE file and `across_projects` runs two
  worker threads, without any locking at all. The second writer loads
  its snapshot before the first has saved, and then writes over it. That
  undermines exactly what B362 exists for: comparing against previous
  versions only works if those previous versions are still there. Now a
  lock around the read-modify-write, with a test that demonstrably turns
  red without that lock (forty threads, most of the entries
  disappear).
- **B394 - and a note for later.** A thread lock is enough as long as one
  process writes. As soon as the measurement is spread over PROCESSES
  this has to become a file lock; that stands in the comment where the
  next reader looks, because that idea is on the list.
- **What the run itself produced.** The baseline stands at **3.10 s**
  over fourteen projects (was 3.32 over eleven; the set has grown with
  Lied L and Lied Q, so that is not a clean comparison).
  **B392 does exactly what it had to do and nothing more**: +0.37 s on
  Lied_P, zero on all the others - the refusal keeps it quiet
  where the windows do not explain the run. Weighted +0.04. **B377**
  still costs 0.04 s, but per project the picture is now two-sided: -0.49
  on Lied_P against **+0.27 on Lied Q**, precisely the
  project where the user complained about words struck off at the end.
- **And the find from the cluster trial, which really ran for the first
  time.** 1.5.11a got through 32 combinations in 505 s before the user
  broke it off, and there is an outlier among them: **B258/B285 + B313 +
  B330/B351 all OFF gives 2.07 s against a 3.10 s baseline - a third
  less error.** No single model comes close (the best is B332 with
  0.57). This is a **lead, not a conclusion**: cluster 1 has seven
  models (128 combinations) and 32 of them have been measured, and
  1.5.11b - the trial that checks with held-back songs whether such a
  find is not a coincidence - has not run. With B395 that whole cluster
  now costs about six minutes instead of thirty-four, so the answer has
  become affordable.

Included in v0.127.0:
- **B390 - the chop/merge test rig stands, and one assumption turned out
  wrong straight away.** The cheapest candidate I had pointed at -
  `condition_on_previous_text=False`, so that Whisper does not build on
  its own previous output - **was already on**, both in
  `modules/whisper.py` and in the trial. That is the textbook explanation
  for a derailing outro, and it has therefore long been ruled out here.
  The outros derail anyway. So what goes wrong at the end of a song is not
  the decoder repeating itself, and that is now written down in
  `modules/whisper_chunks.py` so nobody spends another day on it.
- **B390 - what does remain: the window layout and the prompt.**
  `modules/whisper_chunks.py` holds the parts you can think about without
  starting Whisper: WHERE you cut, which prompt a chunk gets, and how you
  merge the results back together. Cutting happens **in the silences**
  that the vocal track already points out, with thirty seconds as an
  upper bound; only where the singing does not pause within thirty
  seconds is the cut made through the singing, and then with overlap so
  that the border area occurs in two chunks. Because every cut MAKES a
  new edge, and an edge is precisely the weak spot (0.42 confidence
  against 0.70 elsewhere).
- **B390 - the prompt per chunk is the strongest part, and that only
  became clear once the prompt had been read properly.** Those 400
  characters are a GLOBAL shortage that becomes a LOCAL abundance: with
  eight chunks each chunk has its own budget and far fewer unique words
  are needed, so each chunk can get the real lines in full - running text
  with phrasing instead of a de-duplicated word list. That lets Whisper
  expect the right SENTENCE instead of only the right WORDS. The cut is
  deliberately generous (eight seconds of margin), because it leans on
  the placement of the first run and that is exactly what is wrong where
  we are looking again.
- **B390 - the merging is emphatically NOT a vote.** Two runs share the
  same initial prompt, so their agreeing can ALSO mean that they are both
  parroting the prompt - precisely the echo we want to catch. Agreement
  is therefore no proof. So a second run may only speak where the first
  says **nothing**, and even then only with words that sit on measured
  singing. The vocal track is the only witness that knows nothing of the
  text, and therefore has the veto - the same rule B377 applies to whole
  segments, here per word.
- **B390 - and the trial that has to settle it: 1.5.11d.** Runs on the
  project with the most unheard singing and puts four ways side by side:
  as it is now, twice with a shifted start (10 and 20 s, because with
  steps of ten on a window of thirty every point lies far from an edge in
  at least one run), and chopped with a prompt per chunk. The measure is
  **seconds of measured singing without a word** - the same number that
  1.5.8 reports, because a word count says nothing: a run can give more
  words and leave the same gap standing. Every variant is reported
  separately AND the merge, so that a gain can be traced back to where it
  came from.
- **B390 - the trial can now also transcribe a piece of audio.**
  `run_once` takes `start`/`end` and shifts the times back onto the
  timeline of the song, via a numpy array instead of a path. That works
  with every version of faster-whisper and does not depend on
  `clip_timestamps`.
- Nothing has been **measured yet**: this is the rig. What comes out of
  it decides whether chopping becomes a setting or whether we know the
  window edges are not the cause. Both outcomes are a gain.

Included in v0.128.0:
- **B396 - the workspaces finally use the machine.** The user has asked
  for this several times and got an explanation instead of a repair every
  time. The explanation was even correct, and that is precisely what made
  it worthless: two workspaces have existed since B357, they are real
  threads, and with pure Python the GIL lets only one of them run at a
  time. Fifteen percent of twelve logical processors is one core.
  Explaining that once more measures nothing.
- **B396 - two kinds of work, two sums** (the user's rule, and it is the
  right one because the two kinds of work look nothing alike):
  - **compute work** (the yardstick, so 1.5.10 and the cluster and
    search trials) needs **separate interpreters**. Each worker then
    keeps one core busy, so the number is cores minus a couple to keep
    the machine usable: twelve gives **nine**.
  - **Whisper work** is exactly the other way round: ctranslate2 is C++
    and releases the GIL, so there threads really do run alongside each
    other. But one run already takes about four cores, so what fits is
    cores divided by four, and two thirds of that: twelve gives **two**.
    That matches the measurement - one run sat at 33% of the machine.
- **B396 - why processes are the only way here, and not just a faster
  one.** A model variant is set on module globals with `setattr`. Two
  variants in one interpreter would read each other's models, and that is
  exactly why 1.5.10 walks its 256 rounds strictly one after another.
  Give every worker its own interpreter and that objection disappears.
  The work package is therefore made small and picklable: a project name
  plus the **full** desired model state - no callables, no context, no
  closures, because those are what made the existing distributor
  thread-only.
- **B396 - the window trial walked its variants one by one.** That was
  what the user saw on his screen: one bar that moves and one bar with a
  label that just sits there. The eight variants now go through the
  same distributor as the projects, with the Whisper number of
  workspaces. Visible from two moving bars, and from the processor
  usage.
- **B396 - with history it stays on threads.** There most of the work is
  skipped anyway (B362), and then a process pool would only add startup
  costs. The choice sits in `_yardstick_rows` and there is a test on the
  order.
- **B396 - and a fallback without any grumbling.** If starting processes
  does not work (a frozen build, a locked-down machine), it carries on
  serially with a line in the log. Better a slow answer than no answer at
  all.
- **Note when resuming**: an aborted heavy trial starts over. `heavy_trial`
  writes the report after each finished investigation and only then stores
  the duration, so a trial that is done is skipped next time - but within
  a trial there is no resume point.

Included in v0.129.0:
- **B397 - you could not see which of the four was running.** 1.5.11 is
  four investigations under one number, and the screen showed only
  "1.5.11" plus a Dutch title. That left the user unable to say which
  trial he was talking about - and those letters are there for exactly
  that. The bar now shows `1.5.11c`, the headings in
  `modelcombinaties.md` too, and the panel puts under the checkbox what
  hides behind that number (`a: clusters, b: zoektocht, c: vensterproef,
  d: knippen`). A test guards that no trial writes a bare "1.5.11" any more.
- **B397 - the window trial names its own winner.** It reads back its own
  table for that instead of keeping a second little list, so the
  conclusion underneath can never say anything other than the rows above
  it. With the warning that belongs beside it: more seconds is only a
  gain if the number of segments does not jump along, because otherwise
  the gap has been filled with inventions.

What the first COMPLETE heavy run said, and where I have to correct
myself:
- **The find of 1.02 s does not exist.** On the aborted run I read
  `B258/B285 + B313 + B330/B351` at 2.07 s against a 3.10 baseline and
  passed that on as a lead worth attention. Over all **128** combinations
  that same setting comes out at **3.31 s (+0.21)** - so it makes things
  worse. I cannot account for where that 2.07 came from; what I do know
  is that a partial table is no table and that I should not have passed
  it on as a lead. The complete run says that **not a single combination
  in this cluster beats the current setting by more than 0.04 s** - and
  that 0.04 is switching off B377, on which the decision has already been
  taken.
- **The search trial has paid for itself, and exactly as intended.** It
  found `B377 + B329/332/340 + B343 + B258/B285`: **-0.32 s on the search
  set** and on the three held-back songs from 2.79 to **10.00 s - well
  over seven seconds worse**. It reported that itself as the pattern of
  overfitting. That is exactly what `_HELD_BACK` exists for, and it went
  off on its first real run. Without those held-back songs this would
  have been an "improvement" of 0.32 s that wrecks every next song.
- **The window trial produced the only usable lead: VAD.** On the 28 s gap
  in Lied_S seven of the eight settings cover 0.9 s. **VAD covers 26.4
  of the 28 s** - with FEWER segments (12 against 26) and practically as
  many words (192 against 196). That last part is the most important:
  fewer segments with the same number of words means there is no loop in
  it. That is a different picture from "Lied K", where
  VAD invented text and dropped the outro. So VAD is song-dependent and
  deserves a measurement per project, not a switch that goes on
  everywhere.

Included in v0.130.0:
- **B398 - two lines, nine workspaces.** Since B396 the measurement runs
  over nine processes, but the panel had two bars and looked them up by
  workspace number - so workspaces 2 through 8 fell outside the list and
  were never shown. The user saw two rows while nine were running, and
  said so as well. Two lines was and remains the right number; what has
  changed is what they mean: the **first line is the run as a whole**
  (which action, how far along), the **second is who is busy right
  now**.
- **B398 - and the titles give way before the line does.** If the project
  names no longer fit on one line, then the names go out and the count
  stays standing: an honest "9 workspaces" is better than a song title
  that has been cut off halfway through. Exactly what the user
  proposed.
- **B399 - one pool for the whole action, not one per round.** The first
  version made a fresh process pool per measurement round and closed it
  again afterwards. That looks tidy and is disastrous: 1.5.10 walks 256
  rounds, so that is 256 x 9 = over two thousand process starts - and on
  Windows a start is a complete re-import of the modules, not a cheap
  fork. The work per round is seconds; the starting would have cost more
  than the measuring. Reuse is possible precisely because the work
  package is designed the way it is: a child gets the FULL model state
  with every package and therefore carries nothing over from the previous
  round. The nine workers go away as soon as an action is finished.
- **B398 - and a real bug that surfaced along with it.** The memory of the
  workspaces first stood as a mutable class attribute. That is shared by
  every window, so a second window inherited the workspaces of the
  first - which became visible when two tests got to see each other's
  project names. Now created per window.

Included in v0.132.0:
- **B403 - the test panel walked around the language determination.** The
  user suddenly saw Spanish go by in 1.5.11 and asked whether Whisper
  gets the language once or per chunk. The program itself does it right:
  `pipeline._language_for()` determines the language once from the
  **complete** lyrics - first a manual choice, then detection on the
  text, and only "auto" if that is too uncertain. But the panel never
  asked for it and handed Whisper `config.whisper.language`, which is on
  "auto" by default. So every variant detected its own language.
- **B403 - and that is no cosmetic flaw.** It pollutes precisely the
  comparison the trial exists for: a variant can differ from its
  neighbour because THAT run decided the song was Spanish, and not
  because of the setting being tested. Concretely it means the VAD result
  (26.4 of the 28 s against 0.9 for the rest) has to be measured again
  before anyone believes it.
- **B404 - with the chopping it was ten times as bad.** `run_chunked`
  passed the same language string to every chunk, but if that is "auto",
  **every chunk detects separately**. Ten chunks are then ten independent
  language decisions, and it is precisely a short chunk - a "la la la", a
  fade-out - that is the most vulnerable. The user found this BEFORE
  1.5.11d had ever run.
- **B403/B404 - the repair.** `probe_language()` determines the language
  once: what the app itself would choose, and otherwise what Whisper
  decided on the WHOLE original (that answer is already in
  `run_info.json`). If it stays "auto", the report says a language has to
  be picked by hand - a measurement whose language wanders is worth
  knowing about. Both Whisper trials put the language used under their table.
- **B402 - the top bar is the action, the blocks are the workspaces.** The
  top bar showed the progress WITHIN one measurement round: at 1.5.10 it
  said "2/17" at 11% while the run was going hard, so eight minutes of
  work looked stuck. An action counts rounds, a workspace counts projects,
  and those are different numbers - so the action has been given a channel
  of its own. The second row named the busy workspaces on one line and
  with nine that no longer fitted; now every workspace has its own block
  with the name of what it is chewing on, filled when it is busy and pale
  when it is idle. Carried through at 1.5.11 as well: there the action is
  "which of the four investigations" and the blocks are the variants.

What this day's measurements produced, for the archive:
- **1.5.10 went from 2316 s to 472 s** - v0.125.0 2316 s, v0.129.0 739 s
  (the cache of B395), v0.131.0 471.8 s (reusing the process pool, B399).
  From thirty-nine minutes to under eight, and that reuse alone was a good
  four minutes of pure process starting. Memory is no objection: about
  230 MB per worker.
- **B391 is answered, and the answer is no.** A longer initial prompt gives
  MORE segments (26 to 40), FEWER words (196 to 184) and exactly the same
  coverage of the gap. That is the warning we said we would hold to: the
  number of segments jumps along without anything being found. Those 400
  characters were not cautious but well chosen; the unused budget is no
  missed opportunity.
- **1.5.11d, the chop trial, gave the biggest find so far** - subject to
  B403/B404. On Lied_S with 188.2 s of measured singing: current 68.8 s
  unheard, offset 10 s 49.2 s, offset 20 s 42.9 s, **chopped into ten
  pieces 15.3 s**. That the offsets alone differ by twenty seconds is the
  window-edge effect, measured for the first time instead of reasoned out.
  But the chopped run yields 456 words against 197, and that has to be
  laid against the lyrics before it can be called a gain - that variant in
  particular was the most exposed to the per-chunk language detection.

Included in v0.133.0:
- **B406 - the timing stacked words on top of each other at the line end.**
  On "Lied I" fourteen words across three lines had length
  zero: "en de stemming zit erin" stood with all five of its words at
  exactly 54.064 s. `_sanitize_spans` clipped at `high`, and as soon as the
  cursor hit that ceiling every following box became `(high, high)`. The
  worst part was not that it happened but that it could not be repaired:
  stretching in the editor scales the boxes linearly, and zero times any
  factor stays zero. Now material that does not fit is squeezed
  proportionally - eight words in 1.18 s reads fast but reads - and the
  editor repairs existing flattened lines when opening, so that it only
  reaches disk when the user saves himself.
- **B408 - the coupling already had the answer, and the timing threw it
  away.** This is the find of the day and it comes out of `project.json`
  itself. `steps.coupling.original_items` holds the coupled span per
  sentence, and for the seven lines that came out more than a second too
  short the right number is sitting there: line 12 at 50.78-54.07 while
  the timing gave 50.46-51.64. Stronger still, **46 of the 59 line spans
  the user pinned down by hand are exactly the span the coupling already
  gave** - an afternoon of listening work to reconstruct a number that was
  already there. Where it disappears exactly is not yet established; it
  does NOT happen in `sanitize_timing`, because that has a floor of its
  own of `baseline x lettergrepen / 3` (1.28 s for a line of 32) and
  1.15 s came out. The suspect is `_apply_energy_word_timing`, which lays
  the line over the vocal windows again; the clue: line 12 automatically
  starts at 50.46, before the coupling. So measure first and repair after:
  the diagnostics now put the span after the coupling, after the sentence
  step and after the word step side by side per line, with a `KRIMP` flag.
- **B405 - stretching let the word grow on the wrong side.** Pull the
  right edge up against a neighbour and `_inside` held the width fixed and
  shifted the block to the left: the gain came back out on the left side.
  That shifting is exactly right when moving and exactly wrong when
  stretching; the difference is which edge the user is holding, and that
  now travels along. If there is no room, nothing moves - refusing is the
  honest answer for a stretch action, jumping is not.
- **B407 - the same change, two opposite outcomes.** Picking the karaoke
  text again through the file chooser preserved the manual timing (B99
  carries the text change through properly), but editing the same file in
  Notepad went around that arrangement to `sync_input_changes`, which
  throws away everything that depends on the karaoke text - `timing.json`
  included. That really happened this day and it cost the user almost an
  afternoon of handwork; only the backup saved it. The saving can be done
  without any memory of the old text: `timing.json` carries the text of
  each line itself, and that is the old state. With an equal number of
  lines the change is carried through over the existing span; with a
  different structure the timing goes as before.
- **B409 - the panel said two things twice and one thing not at all.**
  Above the blocks stood a line naming the same project names, only cut
  off at line width; that one is gone. The top bar read "1.5.11 1.5.11
  2/4" because the wrapper always pasted the action code in front and the
  trial already named itself that way. And the letter of the trial went to
  workspace 0, where the first project name overwrote it a beat later - it
  now stands on the action line, so "1.5.11b 2/4".
- **B410 - the test panel, after asking three times.** `_measure` still
  ran over two threads that take turns holding the GIL: at 1.5.11b that is
  240 rounds on one core out of twelve, and that is exactly what the user
  saw in the task manager. It now goes over the process pool, which became
  possible by passing model codes instead of `(module, attribuut,
  vervanging)`; a function object does not travel to a child process, a
  code does. 1.5.11c from now on measures coverage on **words** instead of
  segment edges - VAD gave twelve segments against twenty-six and scored
  26.4 of 28 s "covered" while the number of words actually dropped, and a
  bracket with no words in it is not coverage. 1.5.11d spreads its four
  runs over two Whisper slots (873 s of the 3551 s ran serially), merges
  from the **best** run instead of always from "current" (that cost 7 s of
  coverage: chopping alone got 29.3 s, the merge 36.5 s) and writes the
  heard words out to `docs/knipwoorden.txt`. The held-back songs of
  1.5.11b come from the measurable projects and spread out: the
  alphabetical tail end yielded three songs of which one had no manual
  timing, so two really counted and one of those was the worst song there
  is.

What this day's measurements produced, for the archive:
- **The language fix of v0.132.0 was not cosmetics.** Measured again with
  the language pinned down: the chopped run gives 248 words and 29.3 s
  unheard, against 456 words and 15.3 s in the polluted run. Well over
  half of those words were Spanish invention. The conclusion "chopping is
  the biggest find so far" is thereby withdrawn; what remains is a real
  but far smaller gain.
- **1.5.11a is finished and the answer is zero.** Not a single pair of
  models shows any interaction, so there is no cluster to form and the
  separate numbers of 1.5.10 are the whole story.

Included in v0.134.0:
- **B412 - the number was not in the lyrics.** The user reported that "45"
  was missing from the display while Whisper had found it, and that was
  literally the case: `load_lyrics` kept only `isalpha` per character, so
  "Another 45 miles" became "Another miles". Not uncoupled but absent -
  invisible in every view, because the word never existed. Eleven words on
  that song: 279 in the file, 268 in the coupling, and in the coupling
  report eleven times a gap of 0.89 s between "Another" and "miles". The
  galling part is that `cluster.phonetic_key` has handled numbers since
  B274 ("500" gets written out); that machinery just never got to see a
  number. While repairing it another bug came out from under it: the Dutch
  was glued together the English way, so 45 became "veertigvijf" with key
  `fetikfif`, while the sung "vijfenveertig" gives `fifenfetik`. A key
  that can never match is worse than no key, because it looks as though it
  has been taken care of.
- **B411 - one extra chorus cost the whole timing.** The rescue of B407
  only worked with an equal number of lines; above that everything went.
  That is correct for the changed lines and not for all the others, and
  with a chorus tacked on at the end everything before it is still exactly
  right. The lines are now recognised by text (`difflib`): whoever reads
  the same keeps his own syllables, whatever shifts around him. A new line
  gets the room between its neighbours, evenly divided - not right, but
  placed and repairable in the editor without starting over.
- **B413 - one folder per project.** The chooser remembered the last
  folder per input type, while the user's way of working is the other way
  round: first put everything for one song together, then point at the
  files one by one. Now the project remembers the last used folder,
  whatever the input; if a type already has a folder of its own, that one
  wins. The home folder stays the last fallback, because an empty start
  folder is not neutral (B388).
- **B414 - the empty spots in the text lane.** A click beside a block did
  nothing at all: no selection, no playhead. That is the widest spot on
  the screen and it is exactly where you are looking when you sit timing a
  line. Only the empty spots, though - hitting a block still grabs that
  block.
- **B415 - two steps, two columns.** In the first setup of B408
  `sanitize_timing` and the shifting onto the vocal onset sat together in
  the column "zinnen", and those are two steps that can both shorten a
  line. Each has its own column now.
- **B416 - 1.5.11d becomes a night trial.** Measuring one song was cheap
  and said nothing about the rest: the song with the biggest gap is by
  definition the least representative song there is, and every cut makes a
  new edge, so on a song with little to gain chopping can do damage. Now
  the four biggest gaps. And the trial reports the singing AFTER the last
  text line separately: on "Lied M" the last chorus is
  deliberately missing from the text (acoustic, played by feel, the words
  are hard to make out), and counting those seconds as "unheard" blames
  Whisper for a gap the text itself has.

What this day's measurement produced, for the archive:
- **B408 has cleared the suspect.** The new columns show that lines 6, 12,
  14, 18, 30 and 32 are already too short when they come out of the
  coupling (1.11 / 1.18 / 1.25 / 1.57 / 0.99 / 1.02 s) - so not in
  `sanitize_timing`, and certainly not in the energy word timing I was
  pointing at. While `steps.coupling.original_items` has the right number
  for those same lines (28.77-32.25 for line 6). So the loss sits in
  `couple_timing`, between the original sentence spans and the karaoke
  lines that follow from them. That is the next repair, and now a small
  piece of code instead of an afternoon of searching.
- **B406 works in practice.** The automatic timing of that song went from
  49 syllables with length zero to none.

Included in v0.135.0:
- **B418 - the hyphen was not a word boundary.** The user thought
  punctuation was already being ignored, and that is true for the key:
  `-la` and `la` both give `la`, `e-mail` and `email` both give `email`.
  What was not true is the boundary. "La-la-la-la-la," stayed one word
  with key `lalalalala` while Whisper makes five separate `la`s of it, so
  those two could never meet - the same ailment as the 45. His own
  explanation gave the solution: he writes those hyphens because the
  cluster belongs together rhythmically and counting is then easier, so
  they are separate sounds and not a compound. Counted over all seventeen
  songs: 186 words with a hyphen, 132 pure repetitions (`na-na-na`,
  `la-la-la`) and the remaining 54 are `woah-oh`, `diggi-loo`, `mm-hm`,
  `zwart-te` - sung syllables as well. Not a single real compound word.
  And his objection about "lala" written together is already covered:
  `_align_core` has `_lyric_pair_sim` (two lyric words against one
  transcript word) and its counterpart, which also catches the e-mail case.
- **B417 - the pins shift along, and this should have gone along
  yesterday.** Manual word couplings store POSITIONS in the word list.
  B412 put the digits back into that list and thereby shifted every pin
  after it, silently: on "Lied M" 268 to 279 words with the
  first number at position 65, so three of the seven pins wrong, and on
  "Lied G" five of the thirteen. Nothing was lost -
  the pins were still there, they were just read against a longer list -
  but it happened without a single line in the log, and that is the most
  annoying kind. The conversion deliberately does not count digits and
  hyphens: that would be a rule which has to be extended with every next
  change to the word splitting and goes wrong exactly once. Instead both
  lists are built - the old form from `words_before_b418`, the new one
  from `split_word` - and laid against each other. Same thought as
  `_PIN_LAYOUT_FULL`, which has been doing the same for the other side of
  the pin since B309.
- **B419 - I was measuring the tool, not the method.** The user said that
  the doubling of the transcription time would not be so bad, and he was
  right for a reason neither of us had named. Over 35 chunks of the night
  trial: **0.75 s of compute per second of audio plus 28.9 s of fixed cost
  per chunk**. A fragment of 4.3 s cost 20 s and one of 30 s cost 56 s;
  that first one cannot be decoding. The cause sits in
  `tools/whisper_probe.py`, which built a fresh `WhisperModel` on every
  call, while `modules/whisper.py` already keeps the model in
  `_MODEL_CACHE`. Of the ~450 s of a chop run, a good 290 s was loading
  models. Worked through for Viva: ten chunks, 236 s of audio including
  overlap times 0.75 is 177 s plus one load - against 208 s for the
  whole-song run. So chopping costs about the same, not double. That also
  makes every next night trial considerably cheaper.
- **B420 - "unheard" rewards a loop.** That number measures whether a gap
  is FILLED, and a Whisper loop fills a gap exemplarily; so the measure
  rewards precisely the fault it is supposed to catch. Happened twice: a
  run in Spanish that scored best, and a chop run with 456 words of which
  well over half were invented. Both times it was noticed because the user
  saw something or I counted by hand, not because the trial reported it.
  Now each variant states what share of what was heard occurs in the
  lyrics, compared on the phonetic key - the same notion of "the same
  word" that the coupling uses. And the merge picks its base run partly on
  that, because otherwise a loop automatically becomes the base and its
  inventions in particular stay standing.

What the overnight trial produced, for the record:
- **Chunking works, on all four songs.** Unheard vocals from 250.7 s
  down to 140.4 s, and with merging to 91.9 s - **63% off**, from 33.9%
  to 12.4% of the sung time. Merging from the best run instead of from
  "current" took Viva from 36.5 to 17.7 s.
- **The offset is a guess.** On Lied_O offset 10 makes it 28.5 s
  WORSE than doing nothing. The story of one song ("the offset wins back
  26 s") did not hold across four.
- **And nearly a false alarm on my side.** Lied_T jumps
  from 238 to 552 words with 349 repeats, which looks exactly like a
  loop. My first count said 31.5% in the lyrics. That was my own
  splitter: the lyrics write "La-la-la-la-la," as one word and Whisper
  writes "-la" separately. Split properly it is 95.3% - HIGHER than the
  current run. Only Lied_O drops (81.7 to 76.0), and there the
  unknown words are the nonsense syllables the song is full of anyway.

Included in v0.136.0:
- **B422 - sharing the model cost more than it gained.** The fix for
  B419 removed the 28.9 s load time per chunk and put a queue in its
  place: one `WhisperModel` with `num_workers=1` handles one
  transcription at a time, so two lanes were taking turns
  waiting. On the same overnight trial: 3902 s became 5522 s, and
  per thirty-second window 44-52 s against 20-27 s before. Exactly
  doubled, which is what taking turns looks like. The user saw it in
  the task manager as four busy cores while two lanes were running.
  The model now gets `num_workers` and `cpu_threads` from the same sum
  that counts the lanes. That those numbers happened to match the
  library's silent default (four threads) until now was luck; it is
  written down in one place now. Reassuring: the results were not
  affected - "current" on Lied_S was identical between both runs
  down to the segment.
- **B423 - the chunks go through the queue.** The user's standing
  agreement, in his words: queue as much as possible. The ten or eleven
  chunks of a chunked run ran strictly one after another, 400 to 640 s
  per song, by far the longest single item of the overnight trial.
- **B429 - a model change wiped the manual timing.** This one actually
  cost the user money: he opened Lied_Q, the program saw
  `config:models` standing differently than the previous time, and threw
  the timing away. No question asked, no log line. A model changes what
  the AUTOMATIC coupling of the song produces; it says nothing about
  where the user placed his lines by hand. The same goes for an edited
  karaoke track: different audio, same lines. The rescue from B407/B411
  only applied to a changed karaoke text and now applies to every change
  that would remove the timing, with the cause written to the log
  alongside. If the user says the timing no longer fits, 2.2 rebuilds
  it - that is now a choice instead of a notification after the
  fact.
- **B428 - muting and restoring are two different things.** Step 1.4
  demanded a cluster selection, while "terug uit origineel" (restore
  from the original) runs through `restore_fragments` and has nothing to
  do with muting. Anyone wanting to restore one horn blast had to tick
  clusters he did not want muted - and after a fresh transcription even
  go through step 1.3 again for a selection that was then thrown away.
- **B427 - the guard rejected a good run.** The purity percentage only
  counted against the lyrics. On a song where the original sings
  "na-na-na" and Whisper writes "la" the chunked run came out at 32% and
  was refused as a base, while those words had simply been heard
  correctly and only spelled differently. The karaoke text of that same
  song writes that passage as "la-la-la". Two texts for one song, and
  together they describe what may be sung; for a guard, too lenient is
  better than too strict.
- **B424/B425 - two variants for two open questions.** "chunking (global
  prompt)" chunks exactly as usual but gives every chunk the same
  deduplicated word list, so that the difference with "chunking" is ONLY
  the per-chunk prompt. That decides whether chunking has to wait for a
  first transcription, and so whether step 1.1 has to fall apart into
  two rounds or fits in one queue. "chunking + vad" is the combination
  nobody has measured yet: 1.5.11c measured VAD on the whole song,
  1.5.11d chunking without VAD, and they are not alternatives - VAD
  removes silence, chunking cuts into it.
- **B430/B431 - the panel cleans up after itself.** The lane buttons
  stayed behind after a finished action with the names of the last
  projects. The cleanup routine already existed and also runs after
  every action; the buttons were added later at B402 and had never been
  included in it. And the grey explanatory line under 2.4 is gone: what
  it said is written out more fully in `docs/video_standard.md`.

Working agreement added (from the user):
- **Queue as much as possible, heaviest task first.** With two Whisper
  lanes that is eight of the twelve cores instead of four. No fixed
  rounds with fixed jobs: a task may enter the queue as soon as its
  conditions are met, and a freeing lane picks up the next chunk by
  itself. Count on the songs not all being the same while doing so -
  with a real karaoke version (not made from Demucs) the karaoke
  transcription is not a trifle but a full run.

Included in v0.137.0:
- **B435 - the logic checks run between the models.** The idea is the
  user's and it covers a blind spot I had not seen myself: the weighted
  error only weighs line STARTS. A model can leave those alone and wreck
  everything inside the line in the meantime - syllables without a
  moment of their own, a whole word on one timestamp, times back to
  front - and that disappears into an average. Exactly the kind of
  damage the user does see in the video; B406 was found that way, by him
  and not by the measurement. Every measurement now runs
  `timing_checks.sanity` along (the shape checks only, no audio, cheap
  enough for a few hundred rounds) and every trial ends with "no model
  left a broken line behind" or with a table: project, which models were
  set differently, and what is wrong.
- **B436 - the timing measurement now knows when it is off.** The user
  had other work running on the machine and noticed the times were
  skewed. Besides the wall clock the process CPU time is now tracked; if
  the two diverge far, the trial writes in the log itself that this
  number cannot be laid next to an earlier run.
- **B437 - three counts added, and the exhausted trials switched off.**
  The counts hang under 1.5.7 and not as an eleventh action, because the
  ceiling of ten is there for a reason. What they answer: which lyric
  words never couple (twice it turned out that a whole word category
  could not match on principle - digits, hyphens - and both times we
  found it by hand), how often a syllable is held long, and whether
  blocks that come back last equally long. The second one produced
  something straight away: **1005 syllables** across fourteen songs,
  every one of them a vowel, while the field `held` - which the video
  renderer can already show - is nowhere true across all projects. So
  there is a lamp without a switch. And on the other side: seven of the
  eleven window-trial variants gave a bit-identical answer two runs in a
  row (26 segments, 196 words, 1 word in the gap) and the prompt lengths
  answered B391 with no once again. Together a good half hour per
  overnight run for knowledge that was already on paper. They are
  SWITCHED OFF, not thrown away - the same treatment as a model, so the
  idea stays readable and can come back in one line.
- **B438 - my own language debt.** The rule is clear: a file that is
  substantially modified goes over to English entirely in the same turn.
  I edited `pipeline.py`, `gui.py`, `dependencies.py` and
  `model_register.py` for four versions and left the Dutch comments
  standing - 135 lines - and nothing ever went red, because
  `test_language_guard.py` only looks at function and class names.
  Exactly the pattern that guard was built for once, and I walked into
  it myself. Translated now, with a test that guards comments too.

What the self-check produced further:
- Every build since v0.133.0 had a literal "gogo", and the interventions
  in the json files were all explicitly asked for.
- Two things I did without asking: a safety copy next to `Lied_L`
  and my own temporary archives in `C:/Muziek`. For the latter there is
  now an agreement (`_to_delete`), the first one I should have asked
  about.

## Decide before release

Here is everything that is in there **temporarily**. That is code that
was made to be able to investigate something on the user's machine, not
to travel along to a release (git or otherwise). When preparing such a
release, the question belongs per row: does this one go along, or does
it go out?

There is precedent for forgetting it: B136 was such a temporary button
too ("Modellen vergelijken", v0.65) and that it went out again in v0.78
was more luck than judgement - it was nowhere written down as an open
decision. Hence this list, plus a test that goes red as soon as a file
with a `TIJDELIJK` or `TEMPORARY` marker turns up that is not named
here. That second one was added at B465: the code has meanwhile been
converted to English and the guard only looked for the Dutch word, so it
looked straight past a temporary function in `pipeline.py` that had been
there for months.

On 25 August 2026 these decisions were taken; below is per row what it
becomes instead of what the question was. Two rows have already been
carried out because their question had been answered (B512).

**Status after v1.0.0 (B542):** the release on GitHub is there, and with
it came the question of whether this was the moment. The answer: the
test panel and everything hanging off it stay in - sixty-six of the
ninety-six test files import `test_panel`, so taking it out breaks the
test suite, and the user still needs the tooling daily. The measurement
work itself has been kept outside the repo, via `.gitignore`. The
question "does the code go out" is therefore still open for a next time;
the question "do the measurements travel along" is answered with no.

| part | file(s) | why it is there | the decision |
| --- | --- | --- | --- |
| Test panel behind button 1.5 | `modules/test_panel.py`, the button in `modules/gui.py` | Numbered test functions (1.5.1 through 1.5.10, plus the heavy batch 1.5.11) that run on the user's machine instead of mine: filling the cache, calibration-set status, project check, missing repeats, the yardstick, unique-versus-repeated, the word and syllable checks, the omission trial and the big trial. | **Out entirely on release**, with everything hanging off it. It is tooling for the build, not for the user. Until then it stays. |
| Fill the cache (1.5.1) | `modules/pipeline.py` (`projects_without_cache`) | Finds projects whose transcription cache is gone, so the measurement does not fall back on the raw transcription from before the forced alignment. | **Goes out with the panel.** |
| Measurement history | `modules/test_history.py`, `docs/testhistorie.json` | Keeps track per action, project and version of what has been measured, so an unchanged project can be skipped. | **Out on release.** Measurement work on one calibration set is not documentation; it stays with the user only. |
| Test reports | `docs/verslagen/` | The lines of every test action that ran, with time and alarms (B524), since B534 with date, time, version and scope in the name so no run overwrites the previous one. The dated copies of `modelmatrix.md` and `modelcombinaties.md` live there too. The log window sits on the user's machine and he cannot pass that text on; these files he can. | **Out on release.** Measurement work, not documentation; it never travels along in a delivery. The user empties the folder himself. |
| Report of the heavy trials | `docs/modelcombinaties.md` | Outcome of 1.5.11: all combinations within a cluster and the search for the best setting. | **Out on release**, same reason. |
| The report of the big trial | `docs/modelmatrix.md` | Outcome of 1.5.11: what each model is worth per level, per project, in pairs and in reverse order. | **Out on release**, same reason. |
| ~~Window trial 1.5.11c~~ | ~~`test_panel.window_trial`~~ | Eight Whisper settings on the largest gap. It was there to answer one question. | **Carried out in v0.146.0**: B454 had answered it three times with "no", it had been switched off since v0.144.0, and with the decision above there was no reason left to keep it. |
| ~~Refit button and 1.5.11f~~ | ~~`pipeline.refit_syllables`, `test_panel.refit_trial`~~ | The button from B497 and the measurement that was to say what it was worth. | **Carried out in v0.146.0**: the measurement gave +0 ms across eighteen projects, so button and trial are both gone. The numbers are at B512. |

## Test data (examples that were used)

- Per Spoor (NL, awkward/uneven timing).
- Freed from desire → parody "Lied T" (crowd choruses,
  separate karaoke mp3).
- Formidable (French), Oerend Hard (dialect).

Included in v0.138.0:
- **B439 - the model matrix measured nothing for ten versions.** This is
  the find of this round and it is unpleasant, because the report looked
  fine. Since B396 (v0.128.0) the yardstick measures in separate
  processes, and a child process builds its world from the model state
  it is handed. `big_trial` and `omission_trial` however still set their
  variant with `setattr` on module globals in the PARENT process, and
  `_model_state_now()` reads `model_register.enabled()` - the overrides
  dictionary, which knows nothing of that setattr. So every round asked
  for the same state. Hence `+0.00` for all twenty models, all 190 pairs
  and both orders, and hence a weighted error that stayed equal down to
  the hundredth. Not B410 but B396 broke this; B410 in fact built the
  good route (model codes, for 1.5.11b) and that was simply never
  extended here. The proof stood side by side in the reports: 1.5.11b,
  which runs through `_measure` with codes, simply gave differences
  (3.20 → 2.80), while 1.5.9 and 1.5.10 lay flat at zero. Two routes
  next to each other, one of them never moved along.
- **B439 - and why no test saw this.** There were tests on every part:
  that the replacements match the real functions, that the models get
  put back, that something is written out after every variant, that
  every loop looks at the stop button. Not one asked whether two
  variants actually differ from each other. That one is there now, and
  it is the core of this release: the trial is run with an intercepted
  `measure_rows` and the states sent along are compared - all identical
  is red. Plus a second one that checks that every model is switched
  with exactly its own code and a third that counts that the pairs
  switch two at a time.
- **B439 - an order travels as a name.** The two order trials are not
  models: they swap whole functions, and a function object does not
  survive the pickling to a child process. That is why they have moved
  to `modules/model_orders.py` and the NAME travels; the child builds
  the replacements itself. They could not stay in `test_panel.py`,
  because that file imports PySide6 at the top and a measuring process
  has no business near a widget library.
- **B439 - the serial fallback left the variant standing.** Found along
  the way: `_measure_one` is written for a child, which gets thrown
  away, and so sets the model state without putting anything back. On
  the serial route that same function runs in the PARENT process, and
  then the program carries on afterwards with the last variant it
  measured. That route only occurs on a locked-down machine, and there
  of all places it would have been impossible to find. The state around
  it is now saved and restored, with `model_register.current_settings()`
  as the counterpart of `apply_settings`.
- **B440 - a broken report must not read as a result.** 1.5.11a reads
  its clusters from the pair table of 1.5.10 and concluded from 190
  times zero that no pair touches any other. That stood as a finding in
  `docs/modelcombinaties.md` for months. The cluster trial now refuses a
  matrix in which EVERY difference is exactly zero - a real measurement
  never gives that 190 times in a row - and the report from now on
  carries the version number it was made with. The two existing reports
  have been marked invalid with a block at the top, including which
  sections do hold: the coverage and word/syllable tables run over
  threads in the same process, there `setattr` does work and there are
  real differences in them.
- **B440 - and the test suite overwrote the user's work.** While writing
  the above it stood out that `docs/modelcombinaties.md` kept coming
  back empty. Two tests walk through all the panel's actions and only
  redirected `MATRIX_REPORT`, not `COMBINATION_REPORT` - so every
  `pytest` replaced an hour of the user's compute time with the outcome
  of an empty test project, without anything reporting it. Redirecting
  per test is exactly what you forget the fifteenth time, so it now
  happens for EVERY test in `tests/conftest.py`: everything pointing at
  `docs/` is moved aside. A test that wants to read the real file does
  so via the path.
- **B441 - the held syllable, set at last.** `Syllable.held` has existed
  since B92 and `video.py` has been drawing a line under it for just as
  long, but nothing ever set the field: 1.5.7 counted exactly zero
  across 14308 syllables. The rule is the one from the inventory,
  unchanged, because that is the rule the 7.0% and the "all vowels" come
  from: a syllable counts as held at ≥0.35 s AND ≥4× the median of its
  own line. A pause does not take part - it is long by nature and is
  drawn as glowing dots.
- **B441 - derived and not stored, and that is the whole point.** The
  field is recomputed in `load_timing`, whatever the state in the file
  says. Two reasons: the stored value is false in EVERY existing
  project (the field was written out for years and never set), and it
  is a judgement about the spans - stretch a syllable in the editor and
  the marking has to move with it, which it cannot if it sits frozen in
  a file. That way all seventeen existing projects get their held notes
  straight away, without a single `timing.json` being touched.
  Recomputed on the user's real projects: 6.0% of the syllables, all
  vowels, with the 2.39 s 'a' in Lied_S at the top - exactly the case
  1.5.7 pointed out as the longest one. The editor recomputes when
  saving.
  **Note: the videos look different because of this** - a line now
  appears under a held syllable.
- **B441 - and the same line in word coupling.** There the mark does not
  come from the timing but from the transcription itself: Whisper says
  per word how long it lasted, so the question can be asked BEFORE there
  is any timing. That is exactly where it is useful - it is there that
  the user spreads the stresses over the karaoke text, and "this word is
  sung for three seconds" is what he cannot read off the text. Not a
  fill colour but a line underneath, the same one as in the render: a
  held word is usually coupled just fine, and a fill colour would push
  its real status out of view.
- **B442 - chunking goes to production.** What the overnight run of
  v0.136.0 measured, now in the program: four songs, vocals not heard
  197.7 s for the single run against 71.5 s when the chunks fill the
  gaps. Two outcomes determine the shape. The gain is in the CHUNKING
  and not in a per-chunk prompt (B424: the global prompt won on two
  songs and tied on a third), so the chunks do not have to wait for a
  first transcription - and that is exactly what makes one queue
  possible instead of two rounds. And chunking WITH VAD was worse on all
  four (B425), so no VAD. The whole run is the heaviest single task and
  starts first, the chunks follow in descending length: the user's rule.
  A chunk may only FILL - where the whole run heard a word, that word
  stays. Switchable off with `chunked_transcription`, and it hangs in
  the dependency chain like the forced alignment: switching it on or off
  gives a different transcription, and everything hanging off it has to
  go then.
- **B442 - and the new group must not wipe the existing projects.** The
  risk with a new signature group: if a group that was not there last
  time counts as "changed", seventeen projects lose their derived work
  on the first start. `sync_input_changes` only compares groups that
  already occur in the stored state, so that does not happen - but that
  is now pinned down in a test, because it is the kind of thing you lose
  one refactor later.
- **B443/B444 - recording where this runs, and what could be newer.**
  The user's request: something gets developed now and then, and when
  odd things happen you want to be able to tie that to an update or rule
  it out. At every start the versions of the app, Python and fifteen
  packages are written to `docs/pakketversies.json`, but ONLY if
  something changed - a line per start would be thousands of identical
  lines within a month and then nobody looks at it any more. What does
  change gets a readable line ("torch 2.3.0 -> 2.4.0"), disappearing and
  coming back included. Costs nothing: no network, no heavy imports. The
  update check itself is deliberately NOT in the program: pip means the
  network and a subprocess, and a start must never wait on that. The bat
  starts it in the background, it decides for itself whether it is its
  turn (at most once a day), writes to `docs/updates.json` and the
  program reads that at the NEXT start. So the news is always one start
  late, and that is better than a start that hangs on a slow mirror. A
  report older than fourteen days no longer counts.
- **B445 - the bookkeeping that belonged to nobody.**
  `output\settings\project.json` has been sitting on the user's machine
  since the end of July with the video titles of "Lied G
  " in it, and complained at every start that its structure
  was wrong (the file predates a rename and still has `stappen`
  instead of `steps`). Cause: the state before a song has been chosen
  has no song, so `settings_dir` is `output/settings` - and that
  bookkeeping was allowed to write. That is no longer allowed; reading
  is, otherwise an existing file suddenly becomes invisible. The stray
  file is named explicitly with the message that it belongs to no
  project and may go, and is otherwise left alone: a program that
  quietly cleans up files in a folder called "output" is a program you
  no longer trust.
- **B446 - language debt, second term.** `KaraokeTool.py` and
  `modules/config.py` were substantially touched this turn and are
  therefore fully converted. The guard from B438 now also looks at the
  eleven files this release touched plus the entry file, so the debt can
  only get smaller.

What this means for the measurements:
- The numbers of 1.5.9, 1.5.10 and 1.5.11a from v0.128.0 up to and
  including v0.137.0 are unusable and have been marked as such. 1.5.5,
  1.5.7, 1.5.8 and 1.5.11b through d are untouched: those run over the
  history or over model codes.
- The last valid cluster trial ran on v0.127.0. So 1.5.10 has to run
  again before 1.5.11a can say anything.
- 1.5.10 will give different numbers in the "shape" column of the Word
  and syllable section: `held_not_last` could never fire because nothing
  set `held`, and now it will. That is a diagnostic column, not an
  alarm - `timing_checks.broken()` does not look at it.

What a critical re-read of this release turned up as well (all fixed
before anything was delivered):
- **B442 - pressing Stop could have cost a project its manual timing.**
  The first version of `run_over_lanes` swallowed `CancelledError` per
  lane and simply returned what had already come in. The whole run was
  then silently missing from the result, `_transcribe_in_pieces`
  returned zero segments, and `detect_track` wrote that into the cache
  as a successful transcription, set the step to done and called
  `invalidate_after_fresh_transcript` - and that chain runs all the way
  through to `output:timing`. The rescue from B429 sits only in
  `sync_input_changes`, so it would have done nothing here. One Stop at
  the wrong moment and an afternoon of handwork was gone, while the GUI
  neatly reported "stopped". Cancellation is now passed on hard: no half
  run comes out any more, plus a safety net that refuses to return if
  the whole run is missing for whatever reason.
- **B439 - the child process set an order and never removed it.**
  Exactly the same mistake as the one this release repairs, one process
  further along. `model_orders.apply()` assumed a child gets thrown
  away, but B399 in fact keeps ONE pool alive for the whole action. The
  second order variant therefore stacked on top of the first (its
  `real_clean` had become the first order) and every later round WITHOUT
  an order silently carried on with it. The child now restores in a
  `finally`.
- **B442 - the chunking happened on the wrong timeline.**
  `_vocal_windows` projects the vocal windows onto the KARAOKE timeline,
  and that is right for everything that works with the karaoke text. The
  chunking however works on the vocals of the ORIGINAL: it cuts that
  file and it judges word times measured in that file. With an alignment
  on top both shift, so the chunking lands beside the real silences and
  correctly heard words drop out as "not on vocals". Invisible on a
  first run (the projection is the identity then) and wrong on every
  retranscription after that. There is now `_original_vocal_windows`.
- **B442 - the whole song was decoded again for every chunk.**
  `audio_slice` did a full `librosa.load` with resampling per chunk, ten
  to fifteen times per song. Measured: 1.66 s for the first chunk, 0.0001
  s after that now that the decoded audio is held on to as long as it is
  being cut.
- Smaller: a failed chunk did not count towards the progress (so the bar
  never arrived), two lanes could report their progress over each other
  which made the bar run backwards, `versions` was not in the redirect
  of `conftest.py`, and switching back to "no song" still created a
  writable bookkeeping file in the shared place in the GUI.

Included in v0.139.0:
- **B447 - the colouring sweeps, it no longer flips.** The user's report
  was "a bit too jerky", and the cause was in one line:
  `elif moment >= syllable.start: color = sung_color`. A phonetic piece
  flipped over as a whole as soon as its start time had passed. With
  short pieces that is not so bad, but a held vowel of two seconds
  stands still for two seconds and then jumps through in a single frame
  - a series of jumps of unequal size instead of an even sweep.
  Now `_sung_share` gives the elapsed fraction and `_draw_swept` draws
  the piece twice, with the right-hand strip pasted back from the first
  version. One letter in two colours, with the boundary exactly at the
  sweep position. Only the piece on the boundary pays for that;
  everything before it is entirely sung and everything after it not at
  all, and those go in one go as always.
- **B448 - fifty frames, and a shift that also starts softly.** The
  line shift already existed (B242, 0.35 s with damping), but that
  was nine frames at 25 per second - just few enough to read as
  steps. At fifty it is eighteen. And the damping was `(1 - t)²`:
  that lands softly but starts at full speed, so the first frame
  of every shift was a jolt, no matter how high the frame rate was
  set. Now a smoothstep, which slows down at both ends. The frame
  rate in an existing `config.json` stands at the old 25 and is
  lifted once, with a marker in the file so that it really is only
  once - without that marker 25 would be the only value the user
  could never save, and that is the opposite of a setting. Audio to
  256 kbps: the user indicated that file size is no objection, and
  with a source that is itself already lossy that saves a
  generation of loss.
- **B449 - the line gone, on request.** Out of the video, because there
  the colouring already does that job, and out of word coupling. What
  stays is the marking in the stress editor, and there it means
  something: there the original and the karaoke lie side by side.
- **B450 - the stress editor around the recording instead of around a
  spelling rule.** The user pointed out the mistake: po-lo-NAI-se has the
  stress on the third syllable and `apply_default_stress` says "po". That
  rule guesses from spelling, and there is no stress lexicon -
  `phonetics.py` knows vowel groups and clusters, nothing more. But in its
  own setup that is not needed either, and that is the nice part of it:
  the original has already demonstrated where the stress lies. Per line
  there are now two rows on one time bar. You click a piece of the
  original and then the karaoke piece that belongs to it; that takes over
  the time of the original and `fit_between_anchors` arranges the rest of
  the line proportionally, with a lower bound per piece and a message when
  the line is full. The word boundaries of the original come from the
  forced alignment - measured - and within a word the division uses the
  same phonetic rule the karaoke side uses. So measurement stands where
  there is measurement and a model where there is none, and the two rows
  are comparable because they are divided the same way.
- **B450 - and the stress itself stays settable by hand.** Right click.
  That is there on purpose: coupling on the left was the new function,
  but removing the old one would take away something that was in use.
- **B451 - a rescued timing.json takes its mate along.** Found while
  working out why Lied_Q had disappeared from the matrix.
  `output:timing` covers `timing.json` AND `timing_auto.json`, so an
  invalidation takes both of them; the rescue from B429 only wrote the
  first one back. The handwork survived and looked fine - but the
  yardstick needs the PAIR (it measures how far the hand shifted the
  automatic timing) and silently skips a project without one of the two.
  Lied_Q and Lied_O had disappeared from EVERY measurement
  that way without anything standing anywhere. The automatic file now
  goes through the same `carry_over` as the handwork, so the pair keeps
  fitting together; if that fails, nothing is written - a mismatched
  pair is worse than a missing one, because a missing one at least
  stands out.
- **B452/B453 - the brake out, the letters in.** The threshold of
  twenty versions in practice only held back 1.5.11a and b (c and d
  were already at 1), and it protected exactly the outcome we knew to
  be invalid: 1.5.11a last ran on v0.127.0, eleven versions back, and
  those eleven versions are exactly the period in which the matrix
  measured nothing. Out with it. What replaces it is what the user
  proposed himself and what the light actions already did: once per
  version per state, with a fingerprint over the project files, the
  transcription cache and the model state - so a new project does run,
  and a changed file too. For 1.5.11a and b the unit is the whole set,
  because those measure the set as a whole. And from now on you tick
  per letter.
- **B454 - two trials switched off, not thrown away.** 1.5.11c answered
  B391 three times with no, six of its eight variants were already
  retired, and by its own measure `current` now beats VAD (31 words /
  21.9 s against 30 / 16.0). 1.5.11d cost 3975 of the 4297 seconds of
  the whole heavy batch - 92% - to confirm every time what has been
  running in production since v0.138.0. Both off the way a model goes
  off: the idea stays readable and switching on is one word.
- **B455 - the "la la la" that was erased.** The user saw it disappear
  as a hallucination "with 50% confidence". That 50% was not Whisper's
  certainty but the best lyric match: `phonetic_key("la")` is `"la"`,
  the similarity with `"lang"` is exactly 0.50, and the floor is at
  0.65 - so "resembles nothing", and with one word below 0.6 confidence
  the whole segment goes. The cause is a gap I had half closed myself:
  at B427 I established that one song sings "na-na-na" while Whisper
  writes "la" and the karaoke text "la-la-la", and that for a guard you
  are better off too lenient than too strict. That was applied to the
  measurement at the time and not to the filter, while a wrong judgement
  here does not skew a number but erases a segment. The filter now reads
  both texts (`lyric_keys`, since B442). Plus a second rule: a segment
  that repeats one short word is singing. Whisper hallucinates plausible
  sentences, not singing; three times the same short word is enough to
  see that.
- **B456 - one level for every video.** Measured on the delivered mp4s
  they ran from −12.6 to −23.6 LUFS: eleven decibels, and so reaching
  for the knob at every video. The vocals diverge even further (−10.5 to
  −26.9, sixteen decibels) and Lied_I and
  Rood_Witte_Zangers are already ten decibels too quiet at the source.
  The user first chose −11 and let it go when the numbers came in: the
  loud tracks already squeak against 0 dBFS, so at −11 all eighteen
  would have to go through the limiter with peaks of 7.1 dB. At −16
  thirteen of the eighteen get a straight gain - untouched - and the
  other five have to give up 2.1 dB at most. Hence −16, with
  `linear=true` so ffmpeg only gets dynamic where there is no other way,
  and with the measured and the achievable value in the log so it is
  visible WHICH track had to give something up.
- **B457 - and the question underneath it, as a measurement.** Does a
  louder vocal help Whisper? The correlation between the loudness of a
  vocal and the error of that project is −0.3 - the right direction but
  far too weak - and the quietest song of them all got the BEST result
  in 1.5.11d. So an open question, and that belongs measured and not
  assumed. 1.5.11e runs the vocals at three levels along the same
  columns as 1.5.11d, and goes off as soon as it says yes or no.

What a critical re-read of this release turned up, all fixed before
anything was delivered:
- **B450 - the coupling stood back to front.** `couple_timing` builds
  `mapping` as `{karaoke line: original line}` and the two other readers
  in `gui.py` use it that way; the new editor unpacked it the other way
  round. Invisible as long as the coupling is one-to-one, and wrong as
  soon as it is not - exactly the case the editor exists for.
- **B450 - and the fitting could produce times back to front.** The
  editor lets you couple in arbitrary order, and two karaoke pieces may
  point at the same piece of the original. Neither is a mistake to
  refuse, but both gave a line with times running backwards - the one
  thing that function promises never to do. The anchors are now walked
  in order, kept inside the line, and a normalisation at the end
  enforces the promise instead of hoping for it. Checked with six
  thousand random cases: not one broken.
- **B450 - uncoupling did nothing.** Every recomputation started from
  the already recomputed times, so releasing a coupling could not go
  back. Together with "closing saves" that meant: one trial click and
  the manual timing of that line was permanently gone. The recomputation
  now always starts from the state at opening, and saving only happens
  on Save - not on Escape or closing.
- **B456 - silence gave −inf and the render died on it.** loudnorm
  refuses its own measurement back ("value out of range [-99 - 0]"),
  while this step promises to fail quietly. An unusable measurement is
  now no measurement.
- **B456 - and every video got 96 kHz.** loudnorm computes internally at
  192 kHz and passes that on; without `aresample` everything was encoded
  at 96 kHz - twice the file size for sound nobody can hear the
  difference in.
- **B448 - the frame rate was lifted at EVERY start**, which made 25
  the only value you could not save. Now with a marker, so it happens
  once.

Included in v0.140.0:
- **B458 - the la-la-la repair cost 0.56 s, and the measurement pointed
  out where.** 1.5.11a ran for real for the first time, and gave a
  baseline of 3.72 s where the matrix had given 3.16 s a day earlier. I
  could have waved that away as a different project set, but there was a
  control in the same table: with B258/B285 OFF the yardstick gives
  exactly 3.23 s in BOTH runs. Switch the filter off and nothing has
  changed; switch it on and it is 0.56 s worse. So the whole regression
  lies inside that filter, and so inside what I did to it at B455.
  The cause is that B455 did two things at once. The chant rule - a
  segment that repeats one short word is singing - is narrow and only
  looks at the SHAPE of the segment; that was the part that was needed.
  But I also let the karaoke text count in the general match threshold,
  and that is the parody with completely different words. As a result
  almost every invented segment found a match above 0.65 somewhere and
  stayed: the la-la-la saved and the hallucinations let in with it. The
  second text now only serves the chant decision - "na-na-na" in the
  original and "la-la-la" in the karaoke text are then both fine - and
  the threshold runs against the lyrics only again.
  Visible in the same table: where switching B258/B285 off COST 0.07 s
  in v0.138.0, it GAINED 0.49 s in v0.139.0. The filter had gone from
  mildly useful to harmful.
- **B459 - the level check rejected all music.** After the re-read of
  v0.139.0 I added a range check because silence gives `-inf` and loudnorm
  drags the render down with it. I demanded −99..0 for four values at
  once, among them `input_lra` - and that is not a level but a dynamic
  RANGE in LU, so positive for anything that resembles music. Consequence:
  every measurement came back as "no measurement", and with that both the
  normalisation in the video and the whole trial 1.5.11e silently did
  nothing. The user saw it from the empty columns; the videos would simply
  have stayed at their old level without a single complaint.
  What makes it worse: my own smoke test approved it. That used a pure
  sine, and that is precisely the only signal with a dynamic range of
  exactly 0.0 - the only value that got through.
  There is now a test on material with a quiet and a loud part, plus one
  that pins down that a sine was that gap.
  The ranges are now loudnorm's own, each separately: level and threshold
  −99..0, range 0..99, and the peak may be slightly above zero - "Lied M
  " peaks at +0.12 dBTP and that is a perfectly ordinary track.
- **B460 - 1.5.11e ran on one Whisper process.** The agreement has been
  two lanes since B396 and the user saw one. Rightly: I had written the
  trial as an ordinary loop, song by song and level by level. Now
  everything goes into one queue over `whisper_lanes()`, longest song
  first, and the ffmpeg work (the converted levels) happens up front so
  the lanes only have to transcribe.
- **B461 - the panel showed a selection and meant nothing.** The user
  ticked a and e, unticked b, pressed start and nothing happened. The
  letters opened ticked while 1.5.11 itself was off - heavy actions
  always start off - and on start only that one tick is looked at. So
  the panel showed "a, b, e on" and meant "nothing selected". Now the
  letters start off like the number, ticking a letter switches the
  number on, and the number pulls its letters along. With a lock in
  between, otherwise the two switch each other on in a circle.
- **B462 - "measured on 16 projects" were 14.** `_measurable_projects`
  only looked at whether there was a `timing.json`, but the yardstick
  needs the pair and returns nothing without `timing_auto.json`.
  Lied_Q and Lied_O stood in the header of the report for a
  whole day that way without contributing a single line. They are now
  named explicitly, with what can be done about it. The docstring of that
  same function incidentally boasts that it exists to prevent exactly this
  kind of counting-without-measuring - one level down it was still in there.
- **B463 - and the missing file can be remade.** The automatic timing is
  not handwork: it is what the coupling produces, and the yardstick
  recomputes it internally at every measurement anyway. So it can be
  written again too, and that happens in 1.5.1 - the step that prepares
  what the measurement needs. `timing.json` is not opened in the
  process; THAT is handwork. Refuses at a different line count than the
  manual timing: a pair that does not fit is worse than a missing one,
  because a missing one at least stands out.

What 1.5.11a produced, now that it finally could:
- One cluster of eight models, 256 combinations. The strongest single
  effects are B332 phrase period (+1.35), B329/332/340 anchor check
  (+1.18) and B329 reference duration (+0.70) - all worth switching on
  and that is how they stand.
- The interaction v0.115.0 already suspected is now hard: B313 +
  B329/332/340 switched off together gives 6.19 s where added separately
  4.22 was expected. Those two are each other's safety net.
- The best setting found was B213 + B258/B285 + B377 set differently, at
  2.99 s. B258/B285 is in there, and that is exactly the filter B458
  changes - so that outcome has to be measured again before anything is
  done with it.

Included in v0.141.0:
- **B464 - the chant rule exempted exactly the wrong shape.** At B455 I
  wrote down that Whisper invents plausible SENTENCES and not singing,
  and on that I built an exemption: a short word standing three times in
  a row is singing. That assumption is wrong. A repetition loop is in
  fact one of Whisper's signature hallucinations - on an instrumental
  passage it produces "la la la la la" without anything being sung. So I
  had made a rule that explicitly protected the most common
  hallucination.
  The yardstick pointed it out, and within each run separately, so that
  the project set did not matter: the filter was worth +0.07 s before
  B455, -0.49 after it, and -0.40 after the first repair of B458. So
  that first repair took only 0.09 of the 0.56 off; the rest was in the
  chant rule itself.
  What distinguishes the user's la-la-la from a loop is that HIS is
  repeated in the text as well - he writes "la-la-la" or "na-na-na"
  wherever a passage really is chanted, and a word that is sung once
  stands there once. Hence `chanted_keys`: only syllables that occur
  repeated back-to-back in the lyrics or the karaoke text are exempted.
  One of the two texts is enough - the original may sing "na-na-na"
  where the karaoke text writes "la-la-la" - but without a text there is
  no exemption any more.
- **B465 - remaking videos, on request.** A temporary action 1.5.12:
  every project that already has a video gets another one with the
  current settings, next to the existing one. All under the same number
  `_3`, also where a project only had one - `next_video_target` would
  take the first free number and then one project gets a `_2` and the
  next a `_3`, and then you can no longer see which files come from
  this batch. Never overwrites: if the number is already taken, the
  project is skipped and reported.
  It does not join in with "tick everything". That exception only
  existed for heavy actions; `TestAction` now has a second flag for
  slow-but-no-measurement, because one click on "everything" should
  never start rendering videos for an hour. For the same reason it
  does not count towards the ceiling of ten ordinary actions.
- **B465 - and the guard on temporary code looked straight past the
  English.** There is a test that goes red as soon as a file with a
  `TIJDELIJK` marker turns up that is not on the release list. That
  one only looked for the Dutch word, while the code was converted to
  English at B438 and B446 - so there had been a `TEMPORARY` function
  in `pipeline.py` for months that was named nowhere as an open
  decision. The guard now knows both words and the list has been
  completed.
- **B466 - say WHAT is wrong.** The refusal to build an automatic timing
  reported "different line count" and there is nothing you can do with
  that. The two counts are now given alongside, and then it is
  immediately clear: Lied_O has 55 manually timed lines against a
  karaoke text that yields 41. That is not a fault in the repair but a
  project whose handwork is older than the text, and only the user can
  solve that.
- **B467 - two clocks side by side.** The user noticed that the same run
  gave 49.2 s "not heard" in 1.5.11d and 68.8 s in 1.5.11e. Cause:
  `_vocal_windows` projects the vocal windows onto the KARAOKE timeline,
  and that is right for everything that works with the karaoke text -
  but these trials transcribe the vocals of the ORIGINAL and compare
  those word times against it. Two measurements from different clocks,
  then.
  It turned out to be broader than the two trials: 1.5.8 and the gap
  detection did it that way too. With that, the 22% unsung vocals, the
  number the whole chunking thread started with, has been measured
  against the wrong windows as well. Without alignment the projection is
  the identity and nothing changes; on every project that has run step 3
  the gaps lay beside where they really are. All four now stand on the
  timeline of the file they actually listen to. Count on the numbers of
  1.5.8 and 1.5.11 shifting because of it.

What 1.5.11e produced, and why the question is still open:
- Vocals not heard per level, across four songs: as it is now 220.2 s,
  at -16 LUFS 245.3 s, at -11 LUFS 193.5 s. So the loudest level wins on
  the total by twelve percent and on three of the four songs.
- But it is not a clean answer. On Lied_T it gets worse
  instead (47.1 -> 68.2) and "in lyrics" drops to 62%, and that is
  exactly the warning that the extra words are inventions. And -16 is
  worse on the total than doing nothing.
- The assumption the trial was built on has been refuted: Groen at
  -27.0 LUFS is by far the quietest vocal and barely changes
  (30.6 -> 27.9), while the song that benefits most sits at a perfectly
  ordinary -14.3. So level is not what makes the difference. That is why
  1.5.11e stays on for now and nothing goes to production.

Included in v0.142.0:

- **B468 - videos of the user's disappeared, and the render did it
  itself.** Reported twice ("Lied A", "Lied_P"): an
  existing mp4 was gone, while step 2.4 simply produced a result again.
  The cause was not in a cleanup action - there is no line in the whole
  chain that deletes an mp4, and `video` is deliberately a STEP without
  sources (B353), so invalidation never touches it. It was the render
  itself: `ffmpeg -y ... str(target)` writes straight to the final
  target and truncates that file the moment the process starts, so
  before there is a single frame in it. If the render then breaks, or
  the user presses Stop (`proc.terminate_all` does a hard kill, no
  SIGTERM, so no moov atom), the complete old video is irrecoverably
  gone and a fragment is left behind. Rendering now happens next to the
  target (`<name>.part.mp4`, the same folder so the move is atomic) and
  is only put in place with `os.replace` after a successful ffmpeg;
  EVERY exit cleans up the half file - a broken pipe, an ffmpeg that
  fails, and also any other error along the way (on Windows a write
  error does not always come in as `BrokenPipeError`). So the existing
  file is never touched until there is a complete replacement. If the
  move itself fails - on Windows that happens when the old video is
  still open in a player - the message says exactly that, and the new
  video stays ready as `.part.mp4` instead of being lost.
  `existing_videos` skips those half files, otherwise "Open video"
  offers a broken file.
- **B469 - a custom output folder cost all input folders at every start.**
  `prune_orphan_projects` (B112) compares the input folders with the output
  folders and had `root/"output"` hard-coded. If a custom output folder is
  set (B214), that place is empty and EVERY project looks like an orphan,
  after which `shutil.rmtree` goes over the input folder. On top of that the
  cleanup in `KaraokeTool.py` ran BEFORE that setting had been applied. The
  function now gets the output folder handed to it and the call sits after
  the paths have been built. There is a brake on it as well: if there is not
  a single project in the output folder, nothing is cleaned up. "Empty
  output folder" means "I cannot see it", not "they are all orphans" -
  without that brake the first start after moving the output folder would
  still wipe everything. Testing whether the folder EXISTS is not enough:
  the app creates it itself one line earlier. This is not the cause of B468
  (it only touches input), but it is real data loss and it stands armed,
  waiting for the first time the output folder is moved.
- **B470 - artist and original title were missing from the video in four
  projects.** They sit per project in `project.json` (B210) and only end
  up in `config.video` via `apply_project_titles`, which was called in
  exactly two places: at startup and on a project switch in the GUI. So
  every other render route - such as the batch render of 1.5.12 -
  renders with whatever titles happened to be in memory, and those get
  emptied first on a project switch. The file names did stay right (they
  fall back on `display_name`), which is why it only showed up on
  screen. `run_video` now loads them itself, so every route is correct.
  Second half of the same fault: a key missing from `video_titles` was
  skipped, which left the value of the previous project standing; a
  title this project does not have is now empty. What turned out NOT to
  be true: there is no setting for the intro duration - `INTRO_MIN_S`/
  `LEAD_IN_S` are a fixed 5 s and the intro cannot be shorter in this
  code. What the user saw was that minimum with an empty credit line
  underneath.
- **B471 - the original text was missing exactly where the coupling was
  bad.** Two causes. (1) B313 threw away the word times of a line
  without a single real coupling (`del per_line_word_spans`), with a
  good reason for the TIMING - an estimate must not become a measured
  value - but the stress editor reads that same list, and without words
  `original_pieces` falls back on (0.0, 1.0) and sticks the line at the
  front of the track. They are now kept and marked
  (`words_estimated`); the coupling still uses the filtered set, the
  editor everything. (2) If `interpolate_spans` returned nothing - not a
  single reliable time in the whole song - then the whole function
  returned `None`, and further on that means an EMPTY original lane. The
  text is there, only the time is unknown: the editor now builds that
  lane itself from `songtekst.txt`, spread evenly over the duration
  and with a proportional coupling, so that every line is visible and
  can be dragged. That safety net sits deliberately in
  `editor_originals` and not in `_original_lines_detailed`: the render
  timing already has its own way for this case (`fallback_even`) and
  must not go chasing a guess. The user's requirement was literally
  "not even with 0 or unreliable coupling, otherwise I can never get
  it in the right place".
- **B472 - a karaoke line without a coupling had none at all.** The
  mirror image of B471: `couple_timing` only set a mapping key for lines
  that came through one of the three branches. Anything falling outside
  (a stray interjection, or everything as soon as the blocks do not
  match) got no key - not `None`, simply nothing - and then the editor
  draws no coupling line for it and the line cannot be placed. Every
  karaoke line now gets a coupling: to the original of the line before
  it (an interjection belongs to the line it trails), otherwise that of
  the line after, otherwise the first. The TIMING is left untouched - an
  interjection keeps its short slot (B75).
- **B473 - two wrapped lines drew through each other.** The vertical
  positions came from a fixed table (0.34/0.56/0.70) and nobody measured
  how tall a line actually is. A line that runs over two rows through
  `_wrap_syllables` is about 104 px high, and between slot 1 and slot 2
  there is 101 px - so guaranteed overlap. The slots now stack: the
  fixed fraction is the place a line WANTS to have, and a tall line
  pushes the line below it further down. Only down, so as long as
  everything fits on one row the picture stays the same. That meant the
  smooth line shift from B242 had to come along: it computed with one
  distance for ALL lines (`slot_y(1) - slot_y(0)`), which was right as
  long as the slots were equally far apart. With a stack that is no
  longer so, and one distance for everybody made the just-sung line
  first JUMP down and then glide up - exactly the jolt B242/B448
  removed. Every line now starts where it really stood: at the place of
  the slot below it.
- **B474 - the 3-2-1 counter takes the place of the last sung line.**
  The user's suspicion was right: during an instrumental gap the three
  lines AND the counter were pressed over four evenly divided
  positions (87 px apart), and a line of two rows does not fit in
  between. His own solution is also the right one: that top line is
  done and nobody needs it any more. It disappears during the gap and
  the counter stands in its place; the lines still to come stay where
  they always stand. An exception, also named by the user: the counter
  before the very first text keeps its own place, because there is no
  sung line there yet to replace. The line only makes room at the
  moment the counter actually comes into view (the last three
  seconds); with a gap of twenty seconds there would otherwise be an
  empty area standing for seventeen seconds. And when the gap is over
  that line stays away: outside a gap the previous line is drawn along
  for the smooth shift (B242), and that would let it jump back exactly
  onto the place of the digit.
- **B475 - a crowd line simply moves along.** A short interjection was
  drawn as an EXTRA line under slot 0 and did not count towards the
  three visible lines. Because of that it stayed put where every other
  line shifts upwards and pushes the previous one out, and that reads as
  a fault. It now simply runs along in the flow; it stays red by itself,
  because that colour comes from `line.crowd` in `_draw_line` and not
  from its place on the screen. That also does away with the fixed crowd
  y of 0.45, which could collide in its own right.
- **B476 - the two rows of one line sit closer together.** It was one
  number (`ascent + descent + 2`), which on top of that stood loose in
  TWO places in the code - so measurement and drawing could drift apart.
  Now one `_row_height` with a fraction of the font height for the
  distance WITHIN a line, and a separate `_line_gap` for the space
  between lines. That way the picture shows which rows belong together.
  The space between lines is a fraction of the font height and not a
  fixed number of pixels, because the font scales with the picture: at
  4K the lines would otherwise stick against each other. For the
  distance WITHIN a line a fraction turned out not to work. Two values
  tried (0.82 and 0.90) and both collided: measured over the twenty-one
  bundled fonts, in ten of them the tail of row 1 ran through an
  accented capital on row 2 (É, Ö - ordinary Dutch), and the default
  font was the worst of them with eight pixels of overlap. What does
  work is measuring on the REAL ink of those two rows (`getbbox`): the
  bottom of the deepest letter above against the top of the tallest
  letter below, plus a bit of air. A row without tails comes up tight
  that way, a row starting with an É gets the space it needs, and that
  is right for EVERY font. With the fonts the user uses it really makes
  a difference: Oswald 97 px instead of 107, Saira 85 instead of 114,
  Baloo 81 instead of 116.
- **B477 - a thin outline around the letters of the active line.** For
  the contrast against a background photo. Every text colour has its own
  outline colour, so within one line the outline changes along with the
  sweep: the sung part carries the outline of the sung colour, the part
  still to come that of the waiting colour. By default the counter
  colour, determined on perceived brightness (0.299/0.587/0.114) with
  the boundary at half - black under a light letter, white under a dark
  one; a filled-in setting wins. The lines already sung get none, as the
  user asked: it no longer matters there, and it saves work per frame.
  In `_draw_swept` the outline runs along with the sweep and the
  pasted-back strip is widened by the outline thickness, otherwise the
  outline of the sung half stayed over the waiting half.
- **B478 - "Open video" only knew about this session.** The path sat in
  one global `_last_video` that was only set on a successful render and
  never reset, so after a project switch the button still pointed at the
  video of the previous project (screenshot: Lied_U with "Lied A
  _2.mp4" on the button) and a video from yesterday could not
  be opened at all. The button now looks in the output folder of THIS
  project. If there are several versions, a choice with the highest
  sequence number preselected - sorted on the number as a number,
  because as text `_10` comes before `_3`. The number is no longer on
  the button itself.
- **B479 - 1.5.12 is out, code and all.** The trial has done what it was
  made for. This is deliberately an exception to "a trial that yields
  nothing is switched off, not removed": that agreement is about trials
  whose outcome turned out to be worth nothing, and 1.5.12 was valuable
  but one-off. Gone are `rerender_videos`, `RERENDER_NUMBER`,
  `_numbered_target`, the flag `slow` on `TestAction` (which existed
  only for this), the six translation keys in nl and en, the row on the
  release list and the tests on it. `next_video_target` already does the
  numbered path neatly, so no reusable code went with it.
- **B480 - background images centralised.** A chosen image goes to
  `config/backgrounds` as `background_001.<ext>` and counts on from the
  highest existing number (not on the count, otherwise a new one gets
  the name of a deleted one). Choosing the same image twice yields one:
  compared on content, not on name. If there is at least one, a
  thumbnail list appears with selecting and deleting. Alongside that a
  copy goes to the input folder of the project as `background.<ext>`
  without a number, which is overwritten on a new choice - and the old
  extension is cleaned up, otherwise there are two and the render does
  not know which one to take. The render takes that project copy first,
  so a deleted central background never breaks a render. Checked as
  asked: the dependency chain does not have to do anything - an extra
  file in `input` is not in `_FINGERPRINTED`, and `video` deliberately
  hangs on nothing (B353), so nothing is invalidated wrongly. The render
  takes ONLY that project copy: the setting itself is global, and using
  it as a fallback would put the background of another song in this
  video - exactly the leak B470 above had to close for the titles. **The
  background therefore belongs to the song and no longer to the app**: a
  project that has not been given one does not have one. Watch out when
  switching over: a background that stood in the settings before this
  version applied to everything, and now has to be chosen once per
  project. Without a chosen project it refuses, incidentally, because
  `input` is then the shared folder and no loose file belongs there
  (B445). In the list the background that is switched on is selected, so
  you can see WHICH one it is; selecting does not switch it over
  straight away - otherwise a stored picture cannot be deleted without
  first changing this project's background. That is why there are two
  buttons underneath: "Deze gebruiken" (use this one) and "Opgeslagen
  achtergrond wissen" (delete stored background); double-clicking does
  the first one too. Furthermore the button is now called
  "Afbeelding verwijderen" (remove image) instead of "Terug
  naar standaard" and is only active when there is an image;
  without an image it says "Geen" and not 'standaard'. The whole
  thing sits under the row "Video-achtergrond" and no longer in a
  group of its own.
- **B481 - the waveform hint is out of the editor.** Including the
  translation key in both languages.
- **B482 - 1.5.11e left folders behind in %TEMP%.** `_at_level` made its
  own `mkdtemp` per converted file and never cleaned them up, not on the
  error route either. One scratch folder for the whole trial, cleaned up
  whatever happens. Note: that scratch folder is shared, and the vocals
  are called `vocals.wav` in EVERY project - the converted files
  therefore carry the project name, otherwise four songs write over each
  other and the whole trial measures the same track four times. Checked
  as asked: no other ordinary app function makes a temporary folder -
  the other two places are in the measurement code
  (`fill_transcription_cache` already cleans up neatly, and
  `tools/timing_regression.py` is the yardstick, which deliberately
  keeps a fixed folder so ffmpeg does not have to redo it every run).

Included in v0.142.1:

- **B483 - the line just sung turned white again in the top slot.** In
  `_draw_line` every non-active line got the waiting colour, whether it
  had already passed or was still to come. In the slot below the active
  line that is right (what stands there is still to come), in the slot
  above it is not: there stands what was just sung, and that should be
  grey. The bug has been there since the smooth line shift of B242, but
  went unnoticed because slot -1 hung at the top of the frame back then
  and was mainly visible during the 0.35 s of the shift; since the
  stacking of B473 that line sits right above the active line. A
  non-active line now looks at its own end time: past is grey, still to
  come is white. The outline stays off on a non-active line, as agreed.

Included in v0.143.0:

- **B484 - a `[bg]` tail turned the whole line into background vocals.**
  The user was missing chunks of the original text of "Lied R" in the
  editor. Measured in his own `project.json`: 43 original lines against
  55 lines with content in `songtekst.txt`, and the twelve that were
  missing all had a `[bg]...[/bg]` after the normal text
  ("Noon gam-go, ha-na, dool, set [bg]Twee-uh[/bg]"). Both text
  readers had the same bug: with `[bg]` and `[/bg]` on one line, that
  line was marked as background vocals in its entirety. In
  `load_lyrics` that set `is_bg_line` on every word of the line, in
  `parse_lines` `bg=True` on the whole `TextLine`. The docstring of
  `load_lyrics` already promised the right behaviour ("the enclosed
  words get bg=True"); the code did something else. The marking belongs
  to the words between the markers, exactly as inline `[crowd]` has
  done since B179a - so that pattern was already sitting right beside
  it. `_parse_inline` now does both markings in one pass, so that the
  word numbers of crowd and bg are counted on the same final word list
  and cannot drift apart.
  What was broken, in order: such a line had no non-bg words left, so
  it did not end up in `per_line_words`, so not in `detailed`, so not
  in `original_items` - gone from the original track. On the karaoke
  side it was pulled out of the list before the coupling, got the time
  of its predecessor via `attach_bg_lines` with `disabled=True`, and so
  disappeared from the render. And because twelve lines dropped out on
  the original side, the block sizes no longer matched the karaoke
  text, which made the one-to-one coupling fall back to the coarser
  branch. That also explains why the phonetic bits in Lied R "barely
  worked".
- **B485 - the piece stays part of its line.** Deliberate choice by the
  user between two designs: give the clipped piece its own line number
  (simpler code, but every number after it shifts and `timing.json` is
  built on those numbers - manual work gone) or keep it as part of its
  line. It became the second, in the same form as `crowd_words`:
  `TextLine.bg_words` with the word numbers, `Syllable.bg` per
  syllable. So nothing shifts and every existing `timing.json` stays
  valid; an old file without the field simply reads through
  (`syl.get("bg", False)`).
  What that piece may and may not do: it appears in both editors, it
  may lie over its neighbours in time, and it never reaches the render.
  That last one ran via `disabled` until now, and that flag is also the
  "line off/on" button - switch such a line on and you got it on screen
  after all. The render now looks at the syllables themselves
  (`_sung_syllables`), for the drawing as well as for the width, the
  height and the font choice. For the overlap to be allowed, three
  places had to stop working against it: `TimedLine.start`/`end` look
  at the sung side (otherwise the background vocals drag the whole line
  along - the full times are in `full_start`/`full_end`), `apply_spans`
  leaves bg syllables alone (the auto-fit works within the window of
  the line and would pull them back into it), and `_line_span` in the
  timing editor measures the line without that piece.
- **B486 - the piece may become an anchor.** Bg words stayed outside
  the alignment and outside the catch-up round that afterwards tries to
  match stored words after all (B276). Outside the alignment itself is
  right - that runs in order, and a bg word sounding at the same time
  as the main line would grab the transcription word of that main line
  - but the catch-up round after it costs the main voice nothing: those
  words are already claimed by then, and it only searches within the
  window between the coupled neighbours. Every hit is therefore gain:
  an extra anchor in a stretch where there was none.

What the critical re-read turned up, and what was changed for it:

- The brake from B469 could never trip: `ensure_directories` creates
  `output/settings` one line earlier, so "there is something in the
  output folder" was always true. The brake now counts only real
  project folders (`settings` does not count) and a second brake stands
  beside it: that ALL input folders are orphans at once is not a
  cleanup job but a sign of measuring against the wrong folder.
- The timing editor did not write `bg` out and did not read it back.
  Opening and saving once wiped the marking, after which the piece
  simply appeared in the video - exactly the promise this release makes.
- The energy word timing (B234) spread ALL syllables over the window of
  the sung side. That pulled the bg piece back inside and shortened the
  line by the share of that piece.
- Nothing set `bg` on a `timing.json` that already existed. Adding
  markers changes not a letter of the line (they are stripped out), so
  neither the text comparison nor the carry-over noticed a thing. The
  marking is now read back out of the text on loading
  (`mark_inline_pieces`), for the render and for both editors. That is
  at the same time the reason nothing else has to be repaired in
  existing projects.
- On the lyrics side an inline `[/bg]` closed the enclosing `[bg]`
  block, on the karaoke side it did not. The two readers contradicted
  each other; now an inline closer falls back to the block state, as
  crowd already did.
- Gluing the bg words onto the line text made the word count differ
  from the measured word windows, so the stress editor (B450) fell back
  to even distribution for exactly those lines - and it moved a bg
  piece that stood in front to the back. The line keeps its own words;
  the piece travels along as a separate field and is shown in the
  original track in square brackets behind the line.
- B472 (every karaoke line has a coupling) made the mirrored row of a
  loose interjection disappear from the original track and stretched
  the bar of the original line over it. Such a line no longer counts there.
- Smaller: `mark_held` took the bg piece into the median of the line
  and could mark it as a held note itself, and `spread_flattened`
  redistributed it along. Both now look at the sung side.

And what a third round turned up on top of that:

- `apply_phonetic_timing` passed `held`, `stress` and `crowd` on to the
  new syllables but not `bg`. That step is on by default and runs on
  EVERY fresh timing, so no file ever ended up with a marking in it at
  all - the whole change was still living on nothing but the read-back
  fix above.
- `mark_held` ran in `load_timing` before the marking had been read
  back, so the bg piece sat in the median of its line after all. After
  the read-back the held notes are weighed again.
- `full_end` read `syllables[-1]`, the last one in TEXT order. A piece
  that stands in front and lies over its neighbours fell outside that;
  it is now the last one in time.
- `_reflow_line` also spread the bg syllables over the window of the
  sung side when the length differed, so the line lost time to the
  piece. The same exception as with `apply_spans` and
  `distribute_over_windows`.
- An attached `[/bg]` was handled separately before the split loop, so
  "Tonight[/bg] my dear" became background vocals from start to finish
  and a line ending on an opening marker did not pass the block on. All
  markers now run through the same loop, on both sides; a test compares
  the two readers on nine spellings word for word.
- `apply_inline_crowd` laid the word numbers from the text down without
  checking them against the timing. If a line's word count no longer
  matches, the marking lands on the wrong word - and a word that
  wrongly becomes bg disappears from the video entirely. Such a line is
  now skipped with a message in the log.
- The second brake on the orphan cleanup logged the reason of the first.

What has to be redone after this change, and why:

- **Lied R** - eight lines sit in `timing.json` as disabled (24 through
  29, 39 and 47). That flag came from `attach_bg_lines` back when they
  were still seen as whole bg lines; now they are normal lines with a
  background tail and they belong on. This is the only thing that does
  NOT come right by itself: `disabled` is also the "line off/on"
  button, so the app cannot tell whether that flag comes from the old
  bug or from a deliberate choice. Switch those eight lines on in the
  timing editor. The line numbers do not shift, so the manual timing
  itself stays valid.
- **Lied_U** - the karaoke text has no inline `[bg]` at all, so
  nothing changes on the karaoke side and the manual work stays
  entirely intact. On the original side six lines come back (59 of 59
  instead of 53), so the coupling gets better as soon as 1.2 runs
  again.
- **Lied_R2** - no timing yet, so nothing to repair.
- **Lied_P** - two inline `[bg]` in the karaoke text, but not
  a single line in `timing.json` is disabled; so there is nothing to
  restore there.
- The other sixteen projects use `[bg]` only as a line of its own or
  not at all and are untouched.

Included in v0.144.0:

This round is the whole collected list in one go, at the request of the
user ("keep building until everything is off the list").

- **B487 - the outline is on EVERY line.** At B477 it said "only the
  active line", because the user said it no longer matters on a line
  that has already been sung. That was read too literally: on his
  screenshot of "Lied U" the green active line has a border and
  the grey line above it and the white one below it vanish against the
  background photo. Now every line gets one, in the contrast colour of
  the colour it has at that moment - grey for what is past, white for
  what is coming, red for crowd. The lighting dots of an inline pause
  too, the title in intro/outro and the credit line under it; the
  3-2-1 counter already had one. Part of that is that the two rows of a
  broken line keep room for that border: those sit deliberately tight
  (B476, measured on the real ink) and a border grows on both sides, so
  `_row_air` and `_line_gap` are never smaller than the border
  thickness on two sides plus two pixels.
- **B488 - an empty block is still a block.** With "Lied R" the
  coupling ran out of step from one line onward, with "extra couplings
  and such". The blocks are 4-8-4-4-4-8-8-4-4-4-1-2 on both sides, but
  the last block of the karaoke text consists of two lines that are
  entirely `[bg]`; those are pulled out of the list before the
  coupling, after which `[b for b in karaoke_blocks if b]` threw the
  empty block away altogether. 11 blocks against 12, so `couple_timing`
  fell back to its coarsest branch (spreading 53 karaoke lines evenly
  over 55 original lines) and skipped lines. With the empty block as an
  empty SPOT every karaoke line couples one-to-one again - recomputed
  on his own texts: 53 of 53, not a single deviation, and only the two
  "Twee uh" lines stay uncoupled because their counterparts are all `[bg]`.
- **B489 - an uncoupled original line was on a different clock.** A
  coupled line gets the time of its karaoke line in the track; an
  uncoupled one fell back to its own time from the original. With
  Lied R that is half a minute apart, so such a line visibly jumped
  forward and stood in the wrong order. It is now placed between its
  coupled neighbours, so the whole track runs on one clock.
- **B490 - "overwrite" takes the latest video.** After saving side by
  side a few times the newest one is `_3`, and then overwriting the
  first render is never what "one more time" means.
- **B491 - 1.5.11e goes off.** The question has been answered and the
  answer is no. Over four songs the harshest level wins on the total
  (193.5 s not heard against 220.2 as it stands now), but it loses
  badly on Lied_T, where "in text" drops to 62% - those
  extra words are inventions, not singing that was finally heard. And
  the assumption underneath is refuted: Groen at -27.0 LUFS is by far
  the softest voice and barely changes, while the song that gains most
  sits at a perfectly ordinary -14.3. Off, not gone - as agreed.
- **B492 - a line with a pause got cut in half.** Reported twice: "the
  line ends up on the time BEFORE the pause, I have to drag it over the
  second part by hand". B224 shortens a line that runs on into silence,
  and measured that with `active_end`. That function searches from
  right to left for the first silence gap of 0.3 s and returns the last
  active moment BEFORE it - fine when a line is stretched onto the next
  line, wrong for a line with a pause of its own in the middle, because
  then that gap is the pause itself and the second half drops off.
  There is now a `last_energy` that answers the simple question - where
  does the singing stop within this window - so that only the trailing
  silence gets clipped away.
- **B493 - the pause decides where the line splits.** `is_pause` drove
  nothing at all outside `mark_held` and the render. The distribution
  over the singing windows (B234) computed the boundary from window
  duration, and that regularly landed on a different word. If there is
  a `[pause]` in the text, that is the user saying WHERE the line falls
  apart; that now leads as soon as the pause count matches the gap count.
- **B494 - stretching scales instead of spreading out.** `_reflow_line`
  made every syllable equally wide when the length differed. That
  throws away ALL the measured fine timing, the pause in the middle
  first of all - exactly the second half of his complaint. Scaling
  keeps every ratio and puts the line just as precisely on its new window.
- **B495 - a passage in another script.** The language detection works
  on Latin words and does not see Korean. A block of Hangul is not a
  probability either but a fact, so that is recognised on the
  characters, with the user's threshold: more than two words in a row,
  or more than five in the whole song. At 1.1 it then asks which
  language Whisper should listen in, before the transcription -
  afterwards it costs a whole run again. Note: with "Lied R" the Korean
  is phonetic in Latin letters and there is nothing to see; so that
  question only comes up with "Lied_R2".
- **B496 - pulling lines back from the original.** The user wants the
  isolated "eehee's and ow's" back in the places where they belong. The
  mechanism already existed (B282: a piece of the original that
  REPLACES the karaoke there one-to-one, with a crossfade at the edges
  - exactly what he asked for, and no mixing); what was missing was the
  way to get there. In the timing editor you can now point at a line;
  that is stored per line number and, on muting, turned into a restore
  block on the timing of THAT moment - derived on purpose and not
  pinned, so the piece of original moves along when you move the line.
  In both editors such a line gets its own blue colour, so you can see
  it was not drawn in 1.4 but chosen in 2.3. On the dependency chain:
  `restore_lines` deliberately does NOT hang on the timing - they are
  line numbers, and a timing change does not invalidate the edited karaoke.
- **B497 - adjusting syllables after manual work.** The user's idea:
  once the lines are in place, that is a reliable hold for spreading
  the syllables within them. The machinery for that already existed
  (B234, the distribution over the singing windows), but it only ran
  during generation, so manual work got nothing out of it. There is now
  a button for it in the timing editor that does exactly that, with the
  line boundaries untouched.

What the critical re-read turned up on top of that (B498):

- **"Overwrite" took the newest video in the whole folder.** If next to
  `Titel.mp4`, `_2` and `_3` there is also a `Titel_voc_ori.mp4` (a
  render with a different track, B271), the question is about that last
  one but "overwrite" writes over `_3`. `existing_videos` can now
  filter on one numbered family; "Open video" keeps showing the whole
  folder, because that is what is wanted there.
- **"Restore original" wiped the line markings.** `_reset` rebuilds the
  line dicts and those do not know `restore`, so the blue lines
  disappeared from view and the next save wiped the choice. The marking
  now travels along: it says something about the AUDIO and has nothing
  to do with the timing.
- **A blue block in 1.4 could not be got rid of.** The editor let you
  drag it and delete it, but on Apply it was simply derived from the
  marking again - without a message. The line number is now in the
  label, so deleting it strikes back at the marking itself.
- **Several uncoupled lines in a row ended up in the same place.**
  Exactly the case with Lied R, where the two "Twee uh" lines at the
  end stay uncoupled: they stacked on one 0.4 s bar and could no longer
  be pointed at. They each get their own little spot now.
- **The "adjust syllables" button shifted the line boundaries.** The
  singing windows are clipped to the line, so a line whose first energy
  lies after its start got pulled inwards - exactly what must not
  happen when the user has just placed the line himself. After
  adjusting, every line goes back onto its own window.
- **`_reflow_line` fell over on a line without syllables.** That one
  sits on the save route, so a single such line brought down the saving
  of the whole timing.
- **The pause dots stayed white on a line already sung**, while the
  letters around them were grey.

What of the list is NOT in it, and why:

- A measurement at B497. The user asked "just see whether a test can be
  made for that". It can be made, but it is not meaningful without a
  reference: you measure the effect of adjusting against manual timing,
  and then you are measuring against exactly the manual work you wanted
  to improve. What can be done is measuring the effect on the projects
  that have both `timing.json` and `timing_auto.json` - ask him first what to compare.
- At B492 two amplifiers are left that need a measurement:
  `spread_over_active` and `windows_between` deliberately refuse to put
  a line across a pause (for unreliable lines), and the phrase clamp in
  `_dur_for` reckons with one phrase per line while a line with a real
  pause lasts about two. Changing either without measuring is guessing;
  the yardstick (1.5.5/1.5.10) can say what it does.

Included in v1.0.267 (the owner, 10 December, after a look at the log: "doe 1 tm 3"):

- Lyrics sites in time: every site gets `SITE_DEADLINE_S` (60 s) for a song, search and page together, in a thread of its own; a site that ran out of time is skipped on that computer for `SLOW_SKIP_S` (30 min) and asked again afterwards. Every way of asking for one song together at most `SONG_BUDGET_S` (300 s; 14 ways times every site took most of an hour for a song no site has). Per computer and site `_sites.json` beside the lyrics cache counts asked, found, empty, failed, out of time and seconds. Cause: rounds of C.15/C.17 hung 15 minutes in QQ Music and YouTube Music (3 times in 50 minutes).
- C.3 beside C.11 (`round_order.TOGETHER`): their rounds share one place in the line and take turns; C.3 stood at 0 of 47 while C.11 kept getting new portions.
- One extra lane a computer for the rounds that wait for the sites (`lyrics`, still one at a time a computer): started whatever the processor does while memory is free and the card not busy, takes those rounds first, and is not let go for the processor while more wait. 566 rounds of lyrics waited while the reading used 81-86 % of the processors and no extra lane could start. Helper 1.0.267.

Included in v1.0.266 (the owner, 10 December: "agree on C.16. check latest run of E.23 first, analyse, then build"):

- E.23 run 3 (7B, 185 words; 144 not settled by the second reader): neutral 119 right; the neutral answer equal to the second reader (and not what was read) 46 taken, 46 right - also without lyrics (14) and where both were wrong (4); the lyrics' word read by the second reader 19 of 19; neutral, gate and reader all alike 18 of 18; neutral and word-list gate without the reader 33 taken, 27 right (not safe).
- C.16 asks every open word neutrally, as measured: what was read and the lyrics' word offered, never the second reader's word, no source told. `MARKED` 4: all earlier answers are asked again. The rules of v1.0.261 (`WORD_RULES`, `_word_choice`, `judge_reply`) went, in C.16 and E.23.
- Settling stays `open_words.reader_gate`: the lyrics' word the second reader read too (no word read, a real word in the lyrics), or the model's choice equal to the second reader's word. Everything else: the model is one vote, the reviewers decide.
- C.16 no longer held.

Included in v1.0.265 (the owner, 9 December: "een nieuwe test maken met verbeteringen. E.18 afzwakken"):

- E.23 run 2 (7B, 185 words): rules 93, neutral 118, word-list gate 37 taken / 27 right. Weighted by the natural mix: neutral alone 75 % right; neutral and gate agreeing 93 % at 32 % of the words.
- E.23 set version 2: each word keeps what the second reader read on its place (`reader`) and what settled it (`source`). Measured besides: `reader_gate` (second reader read the lyrics' word, the first reading is no word), `neutral_reader` (neutral answer equals the second reader) - both only on words not settled by the second reader - and `neutral_gate`. An older set file is made anew.
- E.18 no longer asks problem words and line breaks (`llm_host.problem_words`, `line_splits` removed); it keeps same song and language. `llm_trial.problems` stays for E.21.

Included in v1.0.264 (the owner, 9 December, after E.23: "Deze 4 meteen bouwen"):

- **E.23's result** (7B on Pav, 185 real faults): the rules per word right 48/50 where OCR erred and the lyrics were right, 9/30 without lyrics, 7/50 where the lyrics differ from the disc, 4/30 both wrong, 25/25 all alike; the owner's corrector per line 45/50, 5/30, 11/50, 0/30, 25/25, sure (90 or more) at 179 of 185 with 48 % right, 18 s a line against 2 s a word. On 1,657 discs at 100 % the disputed words are 55 % OCR wrong, 42 % lyrics differing, 3 % both: weighted both ways about 59 % right - the model follows the lyrics.
- **The language model one vote** (1): its choice of the lyrics' word no longer counts as two (that would have put about 40 % of such words wrongly at 100 %); `open_words._weight` went.
- **The word list and the second reader as the gate** (2): a disc's word is settled without the reviewers when the second reader read the lyrics' word too, what the letters read is no word and the lyrics' word is one; or when the language model chose what the second reader read (`open_words.reader_gate`, `confirmed: reader_gate`). E.23 measures the word-list gate alone too (`llm_rules_trial.gate`: on the discs' mix 86 % right at 37 % taken - not enough by itself).
- **The neutral question** (3): E.23 asks the same word without saying where each option comes from (order turned for half), to measure the pull of the lyrics.
- **Per word, no corrector** (4): the corrector per line and its texts went.
- **M.14** (`modules/llm_undo.py`, once at the start; the owner: "Moeten de resultaten van c.16 worden teruggedraaid?"): the words the language model alone settled (8 words of 8 discs on 9 December 14:38, 6 then complete, 1 moved to 100 %) go back to what was read and are open again; a disc moved to 100 % comes back, its timing aside in `kt_media\_to_delete`.
- Tests: `tests/test_v10264.py`.

Included in v1.0.263 (gogo of 9 December):

- **E.23 - the two ways of asking the language model, measured** (the owner: "Zoek een mooie set uit om beide varianten te testen, deze keer graag goed opletten dat het ook nuttige en betrouwbare resultaten oplevert"; `modules/llm_rules_trial.py`): a fixed set of 185 real reading faults of discs at 100 %, kept in `nakijken\llm\e23_set.json` so every run asks the same. The right word was settled by two reviewers, a rule they taught or a second reader - never by the lyrics alone, so the lyrics are not right by construction. A word counts only where the words beside it lie on the lyrics' words beside it, the line at least four words and 70 % alike; one word a disc a kind, the same fault at most twice. Kinds: OCR wrong with the lyrics right (50), the same without the lyrics (30), read right while the lyrics differ (50), both wrong (30), all alike (25). Each word is asked both ways on Pav: the rules of 1.0.261 per word, and the owner's lyrics corrector per line (source A the OCR line, B the internet line, the lines before and after, artist and title; JSON with decision, chosen text and how sure; the lyrics slightly first in real doubt). Measured per kind how often right, and for the corrector per band (90-100 taken, 70-89 taken with a mark, under 70 to the reviewers) how often what would be taken is right; `nakijken\llm\e23.json` and `e23.csv`. Tried on the register first: 185 words in 2 minutes.
- Tests: `tests/test_v10263.py`.

Included in v1.0.262 (gogo of 9 December):

- **A test stopped alone stays stopped** (the owner: "c.16 lijkt wel aan te staan" - C.16, stopped at 14:40, began again after the install at 15:12: it had been asked again while it ran, and the stop put it at the end of the line instead of out): `test_panel.drop_running` takes it out of the line and out of the tests asked again. C.16 is held besides (`config\held_tests.json`) until E.18 has measured the new rules.
- **The lane rules of C.16 hold for every task of the language model** (the owner: "pav is extra banen aan het starten naast E.18" - "Baan regels van C.16 gelden voor alle LLM taken"): C.16 ending took the reservation of Pav away while E.18 held it, so Pav opened its extra lanes beside E.18. A task now only takes away its own reservation (`llm_trial._hold`).
- Tests: `tests/test_v10262.py`.

Included in v1.0.261 (gogo of 9 December):

- **The rules for the language model at an open word** (the owner, 9 December, after a sample of C.16's answers - where what was read differed from the lyrics the model kept what was read 2,435 times and chose the lyrics 350 times, "maI" against "man" among them: "Zo heeft de llm weinig zin ... De llm moet de opdracht mee krijgen dat dit door ocr is gelezen en dus fout kan zijn, uit de context van de zin kan die het dus aanpassen. Als er een gedownloade songtekst is kan die als 'waarschijnlijk dit' worden meegegeven. Bij alternatieve spelwijze ... wat gelezen is, is dan leading. Spelfout, niet de spelfout"): the question (`llm_host.WORD_RULES`) says the word was read by OCR and may be wrong, that the line decides and the model may correct it, that the lyrics' word is probably right, that another way to write the same word keeps what was read, and never a misspelling. The model answers `<word> | <kind>` (lyrics, variant, read, fixed); `judge_reply` holds the kind to the word. The lyrics' word and what was read as another way to write it count as two votes (straight to 100 %); a correction of its own one (the owner's choice) and is taken only when a second answer chose it too. Every answer of before (v2) is asked again (v3). E.18 measures the new question on its words with a known truth (`words_rules`, `words_rules_sure_right`). C.16 was stopped for it (the owner: "Alles moet nu waarschijnlijk toch overnieuw").
- **A stopped language-model task leaves the queue** (the owner: C.16 was stopped, Pav's helper restarted and began the task again): stopped - not paused for a restart - its task's run ends (`llm_trial.withdraw_task`).
- Tests: `tests/test_v10261.py`.

Included in v1.0.260 (gogo of 9 December; helper 1.0.260):

- **C.16's answers taken after every round** (the owner: "Kan er al wat naar 100% aan de hand van c.16 resultaten?" - "Zorg dat het programma het zelf doet na iedere ronde C.16 (als er dan wordt afgesloten, de eerst volgende keer dat er weer wordt gestart)"): the answers of the reviewers were taken every 30 minutes, but never beside C.3, which had run for days - no "Answers taken" in the logs since 5 December at least. A round of C.16 now leaves `config\settle_due.json`; within a minute (or at the next start) the answers are taken, beside C.3 too: the discs in a round that waits or is worked on are left for their pass (`cdg_watch.in_rounds`, `settle_answers(skip=...)`). The every-30-minutes taking runs beside C.3 the same way.
- **C.16 holds no update** (the owner: it goes on after a restart, no need to wait for its pause): `llm_trial.send` no longer holds the update (E.18, E.20 neither).
- **A script on one helper does not count among the three tests at once** (C.11 waited behind C.16, C.3 and C.17): C.16, E.17... (`ASIDE_HERE`) are left out of the count.
- **The helper shows when C.16's task is ready** (the window said "verwacht klaar ?"): a task carries how long it should take (`expect_s`, from the last rounds); the helper and the program use it before what they measured for its kind (`work_queue.expected_of`).
- **A test that counted through says what it still does** (the owner: C.3 stood at "47/47 (100%) ± 1 min" for a long time; "Als het nog verder gaat, laten zien waar het mee bezig is. Dat geldt voor alle tests"): once a minute the rounds in the queue are counted per test beside the window (`work_queue.rounds_by_test`); a block counted through shows "rounds: N waiting, M being worked on" (or "finishing") instead of a time that has passed.
- Tests: `tests/test_v10260.py`.

Included in v1.0.259 (gogo of 9 December, the fix of C.3 asked for):

- **Lyrics looked up without the maker's mark** (9 December, the owner asked for two of the songs not found: "Neil Diamond - Shilo [SC Karaoke]" had been asked as "Shilo SC Karaoke"): of the 9,740 songs no site had, 7,808 carried such a mark (SC 1,020, SF 875, CB 788...); 51,057 texts found anyway stood under such a name. `cdg_truth.search_names` leaves out every bracket with "karaoke" in it. **M.13** (`modules/lyrics_keys.py`, once at the start): what was kept under the old name moves to the new one - measured on the register: 24,159 found texts moved, 6,806 "nothing found" dropped so they are asked again by the right name, 26,887 marks of a song whose text was there already left alone.
- **Found another way, kept under the name asked** (the same 23: "Neil Diamond - Shilo" had been found by its other way of asking and kept under that name, but asked for under the disc's name again and again): `fetch_reference` writes the name it was found by under the name asked (`alias.json`); `is_cached`/`load_cached` follow it. M.13 writes it as well for every song in the register whose other way of asking is kept.
- **More ways to ask** (the owner: "Niet exclusief de blokhaken, er zal vast nog meer vervuiling instaan ... Zorg dat het ophalen meer opties aan kan"): besides the brackets also "feat. ..." without brackets, what follows " - " or ": " in the title, a disc code before the artist, and the title cut short to its first two words (one word for a two-word title: "Neil Diamond - Tennessee"), at most 14 ways (`MAX_VARIANTS`).
- Tests: `tests/test_v10259.py`.

Included in v1.0.258 (gogo of 9 December):

- **C.3 no longer sends the same songs again and again** (the owner: "zoek uit wat er bij c.3 fout gaat en fix"): C.3 handed the lyrics of 23 discs to the helpers at every pass - nine times since 8 December 14:51. No site has those songs; the helpers wrote that down (`nothing.json`), but C.3 (and C.15) only looked whether lyrics were kept. A song every site that is on was asked for in the last week without an answer is now left out (`lyrics_fetch.nothing_lately`); a site switched on since asks again.
- **Tests with rounds out go on together** (the owner, C.11 waiting behind C.3 while the helpers worked on C.11's rounds: "Ze moeten tegelijk gaan"): a test in line whose open run has rounds in the queue begins beside the others (at most three tests with rounds), looked at once a minute.
- Tests: `tests/test_v10258.py`.

Included in v1.0.257 (gogo of 9 December; helper 1.0.257):

- **No trial separation at every update** (the owner: "Bij een update niet iedere keer de langdurige test doen in het installatie proces"; measured at 1.0.256: 20-80 s per helper, the longest step): the installer tries Roformer only when its packages (`pip freeze`), its script or its model changed, or the model file is missing; what was tried last with success stands in `selftest_ok.txt` in the helper's folder.
- **C.16 says when it is ready** (the owner: "ik verwacht nu (eigenlijk al eerder) een tijdsindicatie van wanneer de taak klaar is"): every round that comes back is kept (`config\c16_rounds.json`: how long, how many files with open words, how many left); the next round shows on the board the time left (the middle of the last rounds, counted down every minute) and "ready around HH:MM", and when all files with open words are done at that pace.
- Tests: `tests/test_v10257.py`.

Included in v1.0.256 (gogo of 9 December; helper 1.0.256):

- **Awake through an update, handed over** (the owner: the EDE laptops fell asleep during the update to 1.0.253 and did not come back; "laat de helper een apart proces starten om de laptop wakker te houden ... Dat proces kan worden afgesloten als de nieuwe versie helper het weer overneemt. Alleen als het vinkje zo staat"): with the tick on, the helper starts a process apart (`keep_awake.ps1`, detached from the helper) before it stops for the update; it holds the computer awake as the owner's KeepAwake.ps1 does, until the new helper - awake itself - gives the signal `KaraokeToolHelperAwake` (`keep_awake.taken_over`), at the latest after four hours. The installer starts its own only with the tick on. The tick reads "Keep awake (no sleep)".
- **The next test fills what is left** (the owner: lyrics stay one at a time per helper because of time-outs, "maar c.11 zou dan wel moeten starten om de rest op te vullen"): a helper working on a round that is not heavy, with its processor under 60 %, more than 2.5 GB free and no light round waiting for its extra lanes, counts as room for the next test (`work_queue.room_left`), so C.11 begins beside C.3's lyrics rounds and its rounds fill the extra lanes. Lyrics never go to an extra lane, however light they measure (`extra_lanes.ONE_AT_A_TIME`).
- The log says "Parts loaded" (the public parts are no private ones).
- Tests: `tests/test_v10256.py`.

Included in v1.0.255 (gogo of 8 December; helper 1.0.255):

- **C.16 waits for a card** (8 December: after the install of 1.0.253 no helper had come back yet and C.16 ended in 15 s): a round of the language model looks every 30 s for up to 30 minutes for a helper with a card (`llm_trial.HOST_WAIT_S`) before it gives up.
- **Public parts** (the owner: what can go public goes public): the work queue over the internet (`relay`, with its web site and server script), the command files (`remote_start`) and the YouTube links (`youtube`) moved from `private/` to `parts/`. They load as before (`modules.plugins`, also without the private parts), travel with the code to the helpers, and go out with the program. A copy left in `private/` by an older private zip goes aside to `_to_delete` (`plugins.shadowed`). The YouTube settings keep what other parts put in the file; the channels of the private download part are its own.
- **Generic video readers** (the owner: the colour reader works on CD videos and other videos too; the OCR lessons may go public as long as they are not tied to one maker): `karafun_colour`, `karafun_wipe` and `karafun_glyphs` are now `video_colour`, `video_wipe` and `video_glyphs`, described without a maker. Next: the maker-specific tests themselves to a private part.
- **Tests start by themselves after an install** (the owner: "Start na installatie zelf de tests. Indien mogelijk altijd"): a `start.next.json` (an older program does not read it) or a `start.json` with `"from_version"` waits, left in place, until the program runs that version (`remote_start.take_next`, `version_reached`).
- **The GitHub export** (`push_to_github.bat`) was checked against the program folder: it takes the program, the documents and the public parts, never the register, the queue, the work folders or the private parts. Belt and braces: database files and their journals, half-written files, script answers and logs (`.db`, `.db-wal`, `.db-shm`, `.sqlite`, `.part`, `.out`, `.log`) and the folders `llm_cache` and `unsaved` never go out, wherever they stand.
- Tests: `tests/test_v10255.py`.

Included in v1.0.254 (gogo of 8 December):

- **Every site's text of a song, and its weight** (the owner: "Als een songtekst op meerdere sites voorkomt, allemaal downloaden en bewaren. Bij twijfelwoorden ook de eventuele andere gedownloade songteksten gebruiken. Houdt bij welke de meest betrouwbare zijn ... Alle helpers kunnen helpen hiermee"). Every site that is on was asked already and each text kept (64,902 songs with two or more versions); letras and azlyrics had no finder and are out of the settings. Now:
  - **C.17** (`modules/lyrics_versions.py`): the songs whose text was not asked of every site that is on go to the helpers in light lyrics rounds (every helper, the web helpers, the program's computer), only the missing sites asked; the new texts are put beside the old ones and the song's text chosen again over all versions (`merge`).
  - **M.12**: once a month (and at the start of C.17) every site measured against the discs at 100 % - how much of their words its texts hold (8 December: lrclib 0.85, ytmusic 0.82, qqmusic 0.80, genius 0.75, songteksten 0.73) - into `config\site_weights.json`; `lyrics_fetch.consensus` leans on it, the most trusted site first.
  - **A word in doubt** that another site's text has on its place counts as read (`cdg_survey.mark_short_words`, `other_site`).
- Tests: `tests/test_v10254.py`.

Included in v1.0.253 (gogo of 8 December; helper 1.0.253):

- **The language model on every computer that can carry it** (the owner: not Pav's - every computer with a fitting card, program or helper; not private, it will serve the transcription too; a bigger card a better model, or more at once when that saves time): a helper with an NVIDIA card of 3.5 GB or more says `llm` and `vram<GB>`; E.18/E.20/C.16 send their task to the helper with the most memory on its card (`llm_trial.choose_host`; a task still out keeps its computer), and keep that one free for it. The script (`tools/llm_host.py`, before `llm_trial_pav.py`) chooses the model by the card: 7B (4 GB, part on the processor), 14B (from 10 GB), 32B (from 21 GB); with room beside a model wholly on the card it asks up to four questions at once (`--parallel`, `side_by_side`). The open words are read from the storage's own disk only when the model runs on the computer of the storage. Not measured: there is no bigger card yet.
- Tests: `tests/test_v10253.py`.

Included in v1.0.252 (gogo of 8 December; helper 1.0.252):

- **The language model kept on Pav between rounds** (the owner: "kan llama.cpp niet worden gecached?" - every round of C.16 fetched llama.cpp and the model of 4.5 GB again): `llm_cache` in the helper's folder; the model kept whole (its size as fetched, else fetched again), llama.cpp renewed once a week (the one kept still serves when renewing fails); the round's own folder still goes. The helper takes `llm_cache` away when no round used it for 30 days (`clear_leftovers`).
- **A colour per kind of round in the helper's window** (the owner: each kind of helper task a colour of its own): the storage's tasks, lyrics, discs, videos, separating, whole songs, measures (`helper_window.colour_of`); the language model's task keeps its own.
- Tests: `tests/test_v10252.py`.

Included in v1.0.251 (gogo of 8 December; helper 1.0.251):

- **The language model's progress shown in the helper** (1.0.250 on Pav showed none): a round runs from the code of its run, not from the helper's own copy, so the script's progress file landed beside that code; now always in the helper's folder (`helper_script.phase_path`: `%LOCALAPPDATA%\KaraokeToolHelper`).
- **C.16 rounds of 4,000 open words** (8 December: a round of 10,000 ran past the three hours a script may take on a helper and was ended while it still worked): about 75 minutes with the model fetched; C.16 puts itself in line again while words are open.
- **Beside the language model Pav takes its own tasks** (the owner: M.5 did not start - "Omdat dit een pav specifieke taak is mag deze naast de LLM"): 1.0.250 closed every extra lane of a kept computer, so the storage's tasks had no lane; now one extra lane stays or comes while a task for this computer (not the script it is kept for) waits (`helper._own_task_waiting`). Helper 1.0.251.
- Tests: `tests/test_v10251.py`.

Included in v1.0.250 (gogo of 8 December; helper 1.0.250, with 1.0.249 that was not installed yet):

- **The program's computer takes light rounds beside the helpers** (the owner: "doet accerrob eigenlijk nog werk, of is die alleen maar aan het verdelen? Zou zelf ook (lichte) taken kunnen doen"; of the last 186 rounds MainPC did 0 - since v1.0.156 every round went to the helpers once two of them were there): with the helpers at work it takes light rounds (`work_queue.LIGHT_HERE`: lyrics, reading and finishing a disc, finishing a video), heavy ones stay with the helpers. Its rounds run in a process of their own (as since v1.0.26) and now below normal priority (`_below_normal`): the window and the stop button first.
- Tests: `tests/test_v10250.py`.

Included in v1.0.249 (gogo of 8 December, "bouw alles en neem mee in huidige versie"; helper 1.0.249):

- **A computer kept for one task closes its extra lanes** (the owner, picture of Pav: the language model in extra lane 2, the other lanes waiting for work): while the reservation names this computer, the helper's grower closes the extra lanes one by one (each after its round) and starts none until Pav is free; the task's own lane finishes its round.
- **The helper shows what the language model does** (the owner: globally, in the helper): the script on Pav writes what it is doing (`KT_PHASE` -> `script_phase.json` in the helper's folder: fetching llama.cpp, fetching the model, starting it, "titles 21/412", "open words 300/10000"); the window adds it to the round's line.
- **A task the computer is kept for has a colour of its own** in the helper's window (the worker's status says `exclusive`).
- **E.22: learning the timing from the program's own measurements** (`modules/timing_learn.py`; the owner, 7 December: can it learn the timing): the karaoke tracks have no singing, so not the CD/KaraFun timing - the songs measured front to back with a hand timing (JamendoLyrics 1.5.16, own projects 1.5.13): a shift learned on half the songs (one for every line, or per kind of line: heard, pause before, quality) held against the other half, and learned on Jamendo held against the own songs. Changes nothing in the program. `nakijken\timing\e22.json`.
- `work_queue.ASIDE_TESTS` (no longer read since v1.0.237) gone with this helper change.
- Not yet: the proof of cutting the letters loose (point 5).
- Tests: `tests/test_v10249.py`.

Included in v1.0.248 (gogo of 8 December, "bouw alles dat open staat, ook 4 en 5"):

- **One module to lay a text on words read or heard** (`modules/lyric_align.py`; the owner, 4 December: what was learned in the transcription for the reading and the other way round): letters a reader confuses (`SEEN`: rn/m, cl/d, I/l, O/0 ...) or sounds a listener confuses (`HEARD`: d/t, b/p, ij/ei ...) cost less, `?` nothing; a line laid on a whole text with free ends (`align`), the text's word on one place (`word_at`). The reading measures it first (E.21); the transcription keeps its aligners until 1.5.x has measured it against them.
- **E.21: the problem words by the text around them** (`modules/problem_words.py`, open since 4 December points 1-3): on the 150 words of E.19 - the line laid on the lyrics, the same line elsewhere in the song voting (a chorus), the same song read at 100 % elsewhere as the text, a combination, and the same without the lyrics. `llm_trial.problems` keeps where the word is in the disc (name, line, place, the disc's lines).
- Not in this build: the proof of cutting the letters loose (point 5) and the measure of learning the timing - both first need a look at the reading and the pipeline (see the report).
- Tests: `tests/test_v10248.py`.

Included in v1.0.247 (gogo of 8 December):

- **A reading that cannot be kept is not lost** (8 December 01:48-09:17: the storage did not answer and 7,357 discs the helpers had read were thrown away; the owner: part of it was probably his server's backup with an old password, now changed): C.3/C.11 park such a reading beside the work queue (`kt_work\unsaved\<code>`) and keep it as soon as the storage answers again (every 5 minutes, 500 at a time). The 7,357 lost ones stay "to be read" and C.11 reads them again.
- **The model's earlier answers get the lyrics' mark**: the 2,949 choices of the first C.16 were made before v1.0.245; on Pav each answer file of before then is marked where the choice is the lyrics' word (no question asked again), so they count as two votes too.
- **A much smaller register is not copied over its backup** (`song_db.shrunk`: under 95 % of the songs of the copy there): in the night the empty register was copied over the good `kt_songs.db` and the day's copy.
- Tests: `tests/test_v10247.py`.

Included in v1.0.246 (gogo of 8 December):

- **The register emptied in the night** (the owner: "waarom er niets op index.php te zien is"): from 01:44 the share on Pav timed out; at 02:35 M.5's listing (asked of Pav, not answered, then done here on the share) came back empty and was taken as every file gone - 118,207 files marked gone, every song and artist deleted (`settle` drops a song without files). The web page counts the songs: nothing. Pav was restarted by the owner and `_backup` copied to `_backup_veilig`.
  - **M.5 no longer believes such a list** (`library.too_many_gone`): more than 5 % of the files (and more than 200) gone in one look is a storage that did not answer - nothing is taken away, and it is said in the log.
  - **M.11 puts the register back** (`modules/register_restore.py`), once at the start before M.5 looks: the files gone in that run present again (their "gone" out of the history), songs and artists from the newest copy of before 02:35 that holds them (`_backup_veilig`, else `_backup`), files whose song is not in that copy placed again (`library.put`).
- **Titles cleaned wrongly by C.16 back** (113 of 188 took away more than karaoke words: "19-2000" -> "19", "Stars On 45" -> "Stars", "He Loves Me All The Way" -> "He Loves Me"): a title may lose only karaoke words, makers' codes of two letters (or a known three), disc numbers and the artist's words, with a sure karaoke word among them, never a number and never its first word (`llm_rounds.only_noise`, `clean_title`); `prune_titles` takes the others out of `titles_cleaned.json` (101 of 188 out) and M.11 puts their files back under their own name.
- 1.0.245 (the model with the lyrics two votes) comes with it: it was not installed in the night.
- Tests: `tests/test_v10246.py`.

Included in v1.0.245 (gogo of 8 December):

- **The language model choosing the lyrics' word counts as two** (the owner, asked whether it may - E.18: right 98 times in 100 where the model and the lyrics agreed; the risk: a screen that differs on purpose from the lyrics, "gonna" for "going to" - "Ja. Is goed"): on Pav an answer of C.16 that is the lyrics' word (the word that differs from what was read) is marked `"with": "lyrics"`; `open_words._weight` counts it as two votes, so it makes the word sure on its own. Another reviewer choosing otherwise still keeps it open.
- Tests: `tests/test_v10245.py`.

Included in v1.0.244 (gogo of 8 December):

- **C.16 every night** (the owner: "laat het hoofdprogramma het starten. Rond 02:00 uur is goed. Later bouwen we het proces toch anders, nu is het nog 'tests'"): the window looks every minute (`llm_rounds.watch`); between 02:00 and 06:00, once a day, C.16 is put in line (`llm_rounds.due`, `config\c16_night.json`). Not running in that time: that night is skipped.
- **C.16 goes on on Pav for now** (the owner: "Laat het nu voorlopig op pav doorlopen zodat alles wat open staat snel wordt behandeld en zoveel mogelijk naar 100% kan. Karafun heeft voorrang, daarna cdg en overig"): up to 10,000 open words a round (about 3 hours); while files are left, Pav stays kept and C.16 is put in line again. The open files of videos first, then discs, then the rest; the smallest (fewest open words) first.
- **Beside it Pav takes only its own tasks** ("Naast de llm mag pav dan alleen pav-specifieke taken oppakken zoals bewerken van opslag"): the storage's tasks are marked `exclusive`, so a Pav kept for the model still takes them.
- Tests: `tests/test_v10244.py`.

Included in v1.0.243 (gogo of 7 December):

- **E.20 looked at** (7 December 20:32, 7B on Pav): titles 94/100 (own rule 74), hearing 82/100 (guessing 31), language 95/100 (langdetect 88), misspelt artists 279/445 (always yes 343 - but a "yes" right 179 of 181), lyrics belong 151/200, turned names 84/185 (always "yes"), lines not sung 10/50, chorus 2/50. The 14 language doubts: all 14 answers right (looked over by Claude); real titles 49/50 (one made up: "Heart Of House" -> "Heart of Glass").
- **C.16: the language model's rounds for the program** (`modules/llm_rounds.py`, Pav kept for it as for E.18): titles with karaoke words and disc numbers cleaned - only when every word of the answer was in the title (`clean_title`), the song under the clean title, new files following (`config\titles_cleaned.json`, `library.put`); the language of the songs M.8 left in doubt (`language_from='llm'`, kept by `settle`); misspelt artists not looked over: "yes" into the list looked over and carried out, "no" stays for Claude; a vote on the open words of discs and videos (`nakijken_taak\answers_llm`, up to 3,000 words a round) - one vote beside the reviewers, never deciding alone and teaching no rule.
- **A site's own lines out of the lyrics** (7 December: 15,331 texts of songteksten and 6,409 chosen ones began with "17 jaar geleden toegevoegd" / "door <name>" and ended with "... voor het laatst gewijzigd"): `lyrics_fetch.site_lines` at the top and bottom of a text (in `clean_text` for every new text), M.9 (rules 2) over the register.
- Left out (E.20): turned names, lines not sung, the chorus, lyrics belonging; hearing comes with the transcription.
- Tests: `tests/test_v10243.py`.

Included in v1.0.242 (gogo of 7 December):

- **E.20: what else the language model can do** (the owner: "Nu we het model toch hebben, bedenk wat we er nog meer mee kunnen doen als verbetering" - "Test het model met alles wat je voorstelde (behalve parodie regels aanpassen, daar vanaf blijven)"): `modules/llm_more.py`, the 7B model on Pav (kept for it alone, as E.18 - the sending is shared: `llm_trial.send`), each part against a truth: do found lyrics belong to the song (its own, another of the same artist, any other); the language from the name and 12 words (discs that say the language; langdetect beside it); the misspelt artists and turned names Claude looked over; lines put in that are not sung (adverts, credits, chords); which lines "Repeat chorus" means; titles with karaoke words and disc numbers added (the program's own rule beside it); a heard word among words that sound alike. M.8's language doubts and real titles with brackets are asked too, the answers to be looked over. `nakijken\llm\e20.json`. The problem words without lyrics were measured in E.18 already (106/150); parody lines are left alone.
- Tests: `tests/test_v10242.py`.

Included in v1.0.241 (gogo of 7 December):

- **Misspelt artists looked over and carried out** (the owner: "Ik zie nog Elvis en Elivs Presley. Ik dacht dat dit soort dingen al werd opgelost"): M.10's rule wanted the right name to have 5 times the songs (504 is not 5 x 110) and counted two swapped letters as two. Claude looked over 414 candidates of a wider search: `config\artiest_tikfouten_nagekeken.txt`, "ja | name = name" (336, with "Elvis" and the JXL names) and "nee" (78 two artists, and 8 put together wrongly before: Johnny Nash, Jon Anderson, David Zowie, John Sebastian, Johnny Halliday, The Christians, Cristian, Tim Jones). M.10 (rules 4) takes the wrong ones apart again by the names of their files (`library.split_wrong`), then puts the "ja" ones together; a "nee" pair is never one, also where an alias says so; chains of aliases are followed. Swapped letters count as one (`library.osa`); sure as before at 5 times (at least 20 songs), from 2 times (at least 5) listed in `nakijken\namen\typos_new.txt` to be looked over, not put together.
- **New names checked as they come in**: a new artist a letter or two from one with 20 songs or more is that one (`library.typo_in`).
- **E.18's reservation** (7 December 14:17: renewing it failed once on "access denied" and the thread stopped; renewed by hand with the owner's yes): a failure no longer stops the renewing; where the file cannot be replaced it is written over in place, and at the end set to lapse when it cannot go.
- Tests: `tests/test_v10241.py`.

Included in v1.0.240 (gogo of 7 December):

- **E.19 looked at** (7 December 12:52, 150 words): combination 130, nearest lyric word 122, gap model 109, word list 77, **Word 0** - its suggestions came back empty in 0.06 s a word: the call on the application failed and was swallowed. Now the word is put in a document, the range set to the song's language and asked for its suggestions (`Range.GetSpellingSuggestions`); failures are counted and the first said in `e19.json`.
- **Without lyrics** (the owner: "Probeer ook zonder songtekst of de juiste uitkomst komt, voor de liedjes zonder songtekst"): E.19 also measures word list, Word and gap model with the lyrics left out; E.18 asks every problem word a second time without the lyrics.
- **A second opinion** (the owner: "Als 7b kan als 2de meting worden gebruikt"): E.18 keeps the words it chose and counts how often model and nearest lyric word agree and are right then, and who is right when they differ; E.19 the same for the lyric word and the gap model.
- **Pav idle after E.18** (7 December: the reservation stayed until 15:03 and Pav took nothing for an hour): kept half an hour at a time, renewed every 10 minutes while E.18 runs, and taking it away is tried again until the file is gone.
- Tests: `tests/test_v10240.py`.

Included in v1.0.239 (gogo of 7 December):

- **A list looked over is carried out** (the owner: "Zorg dat het wordt nagekeken, of doe het zelf. Niet alleen maar in een bestand zetten"): Claude looked over the 226 songs maybe turned round -> `config\omgedraaid.txt` (84 "omdraaien", 101 "blijft", 42 "twijfel"). M.10 (rules 3, `library.carry_out`) turns the 84 round (merged where the song is there already); kept and doubtful ones no longer come back on the list (`nakijken\namen\turned_maybe.txt` holds only what was not looked over); a new file named like a turned one goes the right way at once.
- **Orchestra versions under the real artist**: "Orkestband Back Home - Golden Earring" is Golden Earring - "Back Home (orkestband)" (`library.band_key`), in the register and for new files.
- Tests: `tests/test_v10239.py`.

Included in v1.0.238 (gogo of 7 December):

- **E.18 met itself** (7 December 09:29, the 7B run: "Permission denied ...llm_trial\llama\ggml-cuda.dll"): the update to 1.0.237 restarted the program while E.18 ran on Pav; the resumed E.18 sent a second task, which emptied the folder the first one's model server still used, and both failed (cleared on Pav with E.17). Now an update waits for E.18 as for other tasks on Pav (`update_hold`, at most its two hours); a resumed E.18 waits for its task still out (`llm_trial.open_job`) instead of sending another; on Pav every run has a folder of its own and first ends a model server left behind.
- Tests: `tests/test_v10238.py`.

Included in v1.0.237 (gogo of 7 December):

- **E.19: help for the problem words without a big model** (the owner: "Bestaat er iets dat het interpreteren van de gelezen/gehoorde tekst beter kan maken. Al is het maar word autocorrect ofzo in de verschillende talen" - "met word bedoelde ik Microsoft Word (staat op MainPC)"; proofing installed for all but Italian): `modules/word_help.py`, on this computer, on 150 words of discs at 100 % made as a reader gets them wrong: the nearest lyric word (121/150 in E.18), the nearest word of the language's word list (rapidfuzz, "?" any letter), Microsoft Word's spelling suggestions in the song's language (PowerShell COM, no package), a gap-filling model (XLM-RoBERTa base, when transformers is there) choosing among all candidates in the line, and a combination (the lyric word when a letter away at most, else the gap model). Right per way and seconds a word, which Word languages had a dictionary; `nakijken\llm\e19.json`. Begins beside the tests that run.
- **E.18 with the 7B model** (gogo before) runs on Pav; its outcome comes in the log.
- **"Title - Artist" turned the right way** (the owner: "dat een naam artiest - songtitel moet zijn, die 2 zag ik nog wel eens omgedraaid"; register 7 December: 502 such songs, 276 certain): M.10 (rules 2) merges a song whose "title" is an artist with 3 songs or more and whose "artist" has 2 at most into the song known the right way round; the others it cannot be sure of are listed (`nakijken\namen\turned_maybe.txt`). A new file named the wrong way round goes to the song known the right way (`library.turned_round`).
- **Lyrics asked in more ways** (the owner: Google shows "The Emperor's New Clothes" at once - Google itself may not be asked by a program): when no site has the song, `search_variants` also tries the title with and without "The", the apostrophe both ways, "&" as "and", and last the name turned round (10 ways at most).
- Left for the next helper build: `work_queue.ASIDE_TESTS` is no longer read (the window keeps its own list).
- Tests: `tests/test_v10237.py`.

Included in v1.0.236 (gogo of 7 December):

- **The time first in the activity lines** (the owner: "Geef in de GUI bij activiteiten ook kort de tijd van het gemelde weer, aan het begin"): `logger.GUI_FORMAT` begins with `%H:%M:%S`.
- **E.18 with a 7B model** (the owner: "Ja probeer 7B"; the 3B of 7 December: same song 133/200 as the word overlap, problem words 85/150 against 121/150 for the nearest lyric word, 1.2 s a word, the card at 86 degrees): Qwen2.5-7B-Instruct at 4 bits (4.7 GB) does not fit the GTX 1650's 4 GB whole - 22 layers on the card, else 18, else 14, the rest on the processor (two threads). The line breaks are judged by where they fall ("|" or a new line): the 3B had 0 of 100, most likely the form of its answers.
- Tests: `tests/test_v10236.py`.

Included in v1.0.235 (gogo of 7 December):

- **C.11 shows all the work left** (the owner: "Geef bij C.11 het volledige nog te doen werk. De 1000 komt van de rondes van 500"): its block counted only the portions out now (2 x 500); `test_board.after` keeps how many discs wait beyond them (C.11 tells it at every portion, the test's process passes it on) and the block says "nog N in totaal" (about 44,960 on 7 December).
- **One artist under one name** (the owner: "Elvis heeft ook wel erg veel dus ik denk dat er dubbelen staan, ontdubbellen" and "omgekeerde namen ... Gayner, Gloria"): the key of an artist (`library.artist_norm`) takes the name in order ("Gaynor, Gloria" -> "Gloria Gaynor", "Beatles, The" -> "The Beatles"; not a name of more people such as "Earth, Wind & Fire"), without "The" in front ("Beatles" = "The Beatles": 247 + 163 songs, 142 the same) and through `config\artiest_aliassen.txt`. **M.10** (at the start, once per rules) puts every song under its new key; songs that meet are one song (their files, lyrics and links together). Then misspellings - an artist a letter or two from one five times bigger with 20 songs or more ("Elivs Presley" 110 -> "Elvis Presley" 504) - are written to the aliases file, marked for the owner to look over, and merged too. Elvis himself has 500 different titles: many, not doubles. Lyrics are looked up with the name in order, and a disc that goes to 100 % gets its artist in order in its name.
- **No generic "artists" on the web site's top 20** (the owner: "Children, Standard, Christmas ... generieke dingen niet daar weergeven"): a name made only of the words of `words_generic_artist` (children, standard(s), traditional, nursery rhymes, christmas, singalong, ...) is left out there; the songs still count.
- **The web site's door** (the owner: logged in once, index.php showed the management page, not the numbers): the cookie of the key no longer decides; index.php without anything is always the page of the numbers, with a link "Naar het beheer" for who has the key; the management is `?a=beheer` (or `?k=`). Only index.php: "Serverbestanden maken" and put it on the server.
- Tests: `tests/test_v10235.py`.

Included in v1.0.234:

- **A helper's update keeps the computer awake, always** (the owner, 7 December: "Ede-I valt uit bij updaten van de helper wegens slaapstand"): `keep_awake.hold_during_update` and the installer's own keep-awake no longer ask for the tick "Slaapstand uit" (an update half done leaves a helper that does not start), and fetching the new version from the web site holds the computer awake too (`_fetch_awake`). The update to this version is still done by the old code: on Ede-I with the tick on, or awake by hand, once.
- **E.18 failed again** (7 December 05:29): the newest llama.cpp release held only `nightly-tag.txt`; the script now looks through the last 30 releases for the first with the Windows CUDA builds.
- Seen in the run: C.14 9 words in 2 of 8,317 songs; M.8 8,737 more languages (19,366 songs still without any text, for C.15); M.9 4,455 texts written out, 678 not wholly; C.15 1,057 rounds out.
- HELPER_VERSION 1.0.234.
- Tests: `tests/test_v10234.py`.

Included in v1.0.233 (the planned build of 7 December, second):

- **E.18 measures the problem words and whole lines** (the owner, 4 December: "Zet in de llm test ook een onderdeel met hele zinnen. Bij de gouden set zag dat er vreemd wordt gesplitst ook als dat niet nodig is"): from the discs at 100 % (the truth) `llm_trial.problems` makes 150 words as a reader gets them wrong (look-alike letters swapped, or a letter unknown; two readings) and 100 pairs of lines run together or cut in the wrong place. On Pav the model chooses the word with the lyrics, the lines before, the language and both readings - beside what the program does without a model (the nearest lyric word) - and sets the breaks right with the lyrics; right/wrong and seconds per word and per line in the log and `nakijken\llm\e18.json`. The target the owner set: 10,000 words a day is good; slower is said first.
- Tests: `tests/test_v10233.py`.

Included in v1.0.232 (the planned build of 7 December, first of several):

- **Lyrics written out whole** (the owner, 4 December: "Laat een check lopen over de gedownload songteksten of alles volledig is uitgeschreven"): `lyrics_fetch.expand_repeats` - a heading over a part ("[Chorus]", "Refrein:") names it; a heading with nothing under it, "Repeat chorus", "Refrein 2x" is that part again; "Repeat" the stanza before; "line (x2)" the line twice. Every new download goes through it (`_tidy`, `clean_text`); **M.9** (`modules/lyrics_whole.py`, at the start, once per rules) does the register: 3,471 songs / 4,974 texts had such marks on 4 December. What cannot be filled in (the heading was dropped when it was fetched) is listed in `nakijken\songteksten\open_marks.csv`.
- **C.15: lyrics for the songs without** (4 December: 12,904 songs with a reading had none, "The Beach Boys - God Only Knows" among them): only the discs C.3 reads were ever looked up, never the collection. C.15 (`modules/lyrics_missing.py`) has the helpers look up every song without lyrics, read ones first, 20 a round, portions of 500.
- **The capitals of C.14 on every new result** (the owner: "Het programma moet het regelen voor alle nieuw binnenkomende resultaten"; C.14 is the broom for the old): `case_rules.apply_new` in `cdg_text.save` (every CD reading and its `.txt`) and in C.9's recheck (which wrote 100 % texts without them); KaraFun's finish and the move to 100 % had them already. C.14 runs again after this build for what came in since 3 December.
- **A helper clears its own leftovers** (the owner: "alles wat niet meer nodig is en overblijfselen van de te grote kopieer actie"; on a helper the program removes, nothing aside): at its start, in its own copy (`app`) the folders a helper never needs (data, updates, beheer, nakijken, ...) and in its folder `web_src`, `web_src.zip` and `llm_trial` older than an hour (`clear_leftovers`). M.3 on the laptop: script outputs (`nakijken\scripts\*.out.json`) not touched for 30 days aside.
- **E.18 failed** ("no CUDA build of llama.cpp for Windows"): the release names are "...-bin-win-cuda-cu12.4-x64.zip" / "cudart-llama-bin-win-cu12.4-x64.zip"; any CUDA 12 build for Windows x64 is taken now, and a failure names what was there.
- HELPER_VERSION 1.0.232.
- Tests: `tests/test_v10232.py`.

Included in v1.0.231:

- **E.18 found no pairs** (its first run, 4 December 18:54): the lyrics the program chose are the lines of `reference.json` - plain texts in a list, which `song_language.text_of` did not read - so every pair was left out. The lines are read now (M.8 gets them too), the pairs take the reference first, else the first site text with 30 words, and every pair comes back with its key, the model's answer and the word overlap (no text) in `nakijken\llm\e18.json`. On the register: 200 pairs in 0.6 s; the word overlap alone misjudges 53 of them (16 same songs under 0.35, 37 other songs above).
- Tests: `tests/test_v10231.py`.

Included in v1.0.230:

- **E.18: a small language model on Pav, Pav kept for it** (the owner, 4 December: "Kan er op pav een kleine llm (qwen27 ofzo) draaien op de kaart voor lyrics check of wordt dat veel te langzaam?" and "Llm test exclusief laten draaien op pav, dus geen andere banen/taken bij die test"): a 27B model does not fit the GTX 1650 (4 GB), so Qwen2.5-3B-Instruct at 4 bits (about 2 GB) through llama.cpp's CUDA build. `modules/llm_trial.py` takes 200 pairs from the register (a disc read at 100 % with its own lyrics, or with another song's), keeps Pav (`work_queue.RESERVED`, `Queue.reserve`: Pav's lanes take only rounds marked `exclusive`; it lapses after 6 hours), waits until Pav's rounds are done, then sends `tools/llm_host.py` (task `script` with a data file, `KT_TRIAL`). Pav fetches llama.cpp and the model, asks "same song?" (and the language of the songs whose language the discs know), compares with the word overlap the program uses now, and clears everything away. Out: the log, the board and `nakijken\llm\e18.json`. Pav is free again at the end, also after a stop.
- `_write_json` tries a refused replace a few times (4 December: `order.json` refused while a helper read it).
- E.17 and E.18 begin at once beside the tests that run (`work_queue.ASIDE_TESTS`; E.17 waited an hour behind four long tests).
- M.8 judges a portion first and then writes it in one short transaction (C.11 found the register locked once while M.8 held it: "database is locked", one disc's reading not kept).
- Seen in 1.0.229's first run: M.8 gave 23,728 of 52,912 songs a language, 589 unsure, 28,595 without any text.
- HELPER_VERSION 1.0.230 (the queue changed).
- Tests: `tests/test_v10230.py`.

Included in v1.0.229:

- **M.8: the language of a song from what was read of it** (the owner, 4 December: "Maak een taak om aan de hand van de uitgelezen teksten een taal bij de liedjes te vinden voor alles waar het nog niet duidelijk is"): `modules/song_language.py`, after the library at every start: every song without a language takes the text read of its files (`reading`), else its lyrics (`lyrics`), through langdetect; set as `language_from='text'` only with at least 30 words and a chance of at least 0.9, else marked `unsure` and listed in `nakijken\taal\twijfel.csv` (tried again when its files change). Portions of 500, on the board as M.8. `library.settle` keeps a language from the text when the discs say nothing; a Dutch artist still makes his songs Dutch.
- Tests: `tests/test_v10229.py`.

Included in v1.0.228:

- **The zip for the helpers is the program again** (the owner, 4 December: "Webhelpers kunnen nog steeds site niet bereiken"; E.17 on Pav: `releases\KaraokeTool.zip` was 3.2 GB): since the register moved into `data` (1.0.218) the release took it along (1.9 GB, and its backup), with the update zips - too big to fetch, to replace, or to build in memory. Folders of the program folder a helper never needs stay out (`TOP_LEAVE_OUT`: data, updates, archief, beheer, nakijken, tests, output, input), and no file over 100 MB goes in (`RELEASE_FILE_MAX`, said in the log).
- HELPER_VERSION 1.0.228.
- Tests: `tests/test_v10228.py`.

Included in v1.0.227:

- **The web site's sync goes on when the release is refused** (4 December, 15:56 to 17:00: `releases\KaraokeTool.zip` on the storage was open somewhere and could not be replaced - the error broke off every pass of the publisher, so the web helpers got no rounds and no new version; the owner deleted the zip by hand): the refusal is said once per version, the release then goes through the site itself, and else it is tried again next pass - the rest of the pass goes on (`log_relay_release_storage`).
- **A web helper waits less** (the owner: "Ninkear... zijn webhelpers en kunnen dus nooit bij accerrob"): a helper that never found the laptop (`known.json` without `share`) scans its own networks once an hour (`SCAN_NEVER_S`), not before every try (up to two minutes each); the known places are still looked at first every time.
- **M.3 puts old K.6 copies aside**: folders `files\k6\<16 hex>` (copies of local videos for K.6 rounds) older than 7 days that no waiting or claimed round names (289 folders, 6.8 GB of 23 November).
- Folded in: the server script of 1.0.226 (replaced by hand in the running 1.0.225).
- Not in the build (done beside it): `config\nederlandse_titels.txt` filled (40 titles with sources, doubts as comments); `beheer\k6_twijfel_20261204.txt` (321 videos, 688 words neither reader read); K.1 started for the videos K.6 confirmed.
- HELPER_VERSION 1.0.227.
- Tests: `tests/test_v10227.py`.

Included in v1.0.226:

- **The web server takes the new login** (4 December: `nas_login` answered 503 after the server script ran): SME lets PHP look only where the ibay's `PHPBaseDir` says (the ibay, the storage, `/tmp`) - the spool `/var/lib/kt_relay_spool` of 1.0.224 was outside it. The server script adds it (and so sets `PHPBaseDir` again, reloading PHP). Make the server files, run `kt_server_setup.sh` once more, then "Opslaan en opnieuw verbinden".
- Tests: `tests/test_v10226.py`.

Included in v1.0.225:

- **"Stop na huidige rondes" red while it holds** (the owner, 4 December: "Laat de knop 'stoppen na huidige' on het hoofdprogramma en op de helpers rood worden als erop is gedrukt (ook als het vanuit de centrale hoofdprogramma knop wordt gedaan)"): in the program both buttons (the program's, and the one for everyone) are red while they hold and a second click takes them back (the program's was only greyed before); the helper window follows its flag `stop_after_current.flag` - set there or by the program's button - red, with "take back".
- **A stop for the helpers taken back at a new start** ("Helpers die niet bereikt worden (webhelpers die nog niet lang weg zijn) moeten geen signaal meer krijgen als het hoofdprogramma opnieuw is gestart"): a command for the helpers still there when the program starts is taken back (command ""), on the share and the web site.
- **No extra lane after a stop** ("Ik gaf 'stop na huidige rondes', probook starte daarna evengoed nog een nieuwe baan"): the lanes read the owner's command every 15 s and only then set the flag the helper looked at before adding a lane; it now reads the command itself first, adds nothing while a stop holds, and nothing in the minute after a command (`OWNER_QUIET_S`).
- The two rows of stop buttons 1 px apart (room for a second line of helpers, never forced).
- HELPER_VERSION 1.0.225.
- Tests: `tests/test_v10225.py`.

Included in v1.0.224:

- **A safe place for the login of the shares, M.7** (the owner, 4 December: "ivm verdachte activiteit moest mijn microsoft wachtwoord worden gewijzigd. Zorg dat er in instellingen een veilige plek komt waar ik usernaam en wachtwoord kan invullen, zodat shares eventueel opnieuw kunnen worden geactiveerd, ook web-server"; Pav and MainPC share with that account). Settings, "Aanmelden bij de shares": user and password; the password kept protected by Windows (DPAPI, `modules/secret_box.py`: only the owner on this computer reads it back; a file of 1.0.177 with the password as it was is protected when read). "Opslaan en opnieuw verbinden" (`modules/storage_login.py`): Windows' own credential store gets it for the server of the storage (`cmdkey`), a share that does not answer is connected at once (`net use`); the web server gets it through the web site with the main key (`nas_login`, https, POST) - the site writes it in a spool outside the storage and the web folder (`/var/lib/kt_relay_spool`), the server's watch (root, every 2 minutes) puts it in `/root/.kt_nas_credentials` and mounts again; every helper of the share gets a task for its computer (`set_login`) with the login sealed with its own key of the web site (`secret_box.seal`: SHA-256 counter stream and HMAC) - in its own credential store, for the storage and its share of the queue. The queue and the web site never hold the password as it is: the copy in the work folder of 1.0.177 went (and a copy there is removed). Never in a log. After the update: make the server files and run `kt_server_setup.sh` once more (the spool and the new watch).
- HELPER_VERSION 1.0.224 (the helper knows its home for the task; the storage group moved to the program's settings).
- Tests: `tests/test_v10224.py`.

Included in v1.0.223:

- **The songs in numbers on the web site** (the owner, 4 December: "Pas op de website de index.php aan zodat die interessante grafieken en statistieken laat zien over de huidige bestanden (zonder karafun of andere merken te laten zien). Als deze niet direct uit de database kan lezen, kan er eentje op de server maken" and "die website laten zien als er geen code wordt meegegeven aan index.php"). The server cannot read the register (on the laptop, 1.8 GB), so the program puts the counts on the site once an hour (`modules/site_stats.py`, `kt_data/site_stats.json`; the relay's publisher - at home straight on the storage). `index.php` opened without any code draws them: totals, songs and files by quality, to 100 % a day (30 days), languages, the artists with the most songs, the computers and lanes at work and the running tests. A wrong code or a question without one still gets 404. No makers (the kinds by their quality - KaraFun's videos are "karaoke-video"; an "artist" that is a maker is left out), no file or computer names. After the update: make the server files again and copy `index.php`.
- Tests: `tests/test_v10223.py`.

Included in v1.0.222:

- **The helpers in the place of the clusters** (the owner, 4 December, a picture: "helper knoppen en stop knoppen staan over elkaar"): the lines of 1.0.221 grew inside the bar of the buttons, and when the window had no room for that height the layout gave the bar less than its blocks - the helpers' lines ran over the stop buttons. Now, without a project, the helpers' row moves to the place of the sound clusters (`_helper_area`, a place the window divides itself, below the buttons) and takes only the lines that fit in it (`helper_lines_room`, at most `most_lines`, now 12). With a project, or with the fallback, the row goes back to the bar where it was.
- Tests: `tests/test_v10221.py`, `tests/test_v10222.py`.

Included in v1.0.221:

- **Without a project no sound clusters** (the owner, 4 December, a picture: the stop buttons cut off at the bottom; "In de GUI kan het klankclusters gedeelte worden verborgen als er geen project geselecteerd is. Dan krijgen de stop knoppen meer ruimte. De overige ruimte die overblijft kan worden gevuld met helper-knoppen ... Het ging eerder al eens fout met het aanpassen van de GUI lay-out zo. Denk het eerst goed na en zorg dat er een fallback naar de situatie nu mogelijk is"). The slot of the clusters and fragments is hidden while no project is chosen; a spacer below takes what is left, so nothing above grows into it. The helpers' row may then go over more lines (`chip_row.ShareLayout.lines`; `lines_for`: the fewest lines, at most 6, that let every block show its whole text), at a fixed height the program sets itself - no height asked of Qt. One line is the row exactly as it was (the same code). Fallback: `config\gui_layout.json` `{"helpers_wide": false}` - the window as before, clusters always there and the helpers on one line; `most_lines` sets the most lines.
- **A helper shows its own version** (the owner: Ede-I showed 1.0.220, the rest 1.0.216 - "Helper versie moet wel een vast nummer hebben"): the window title and the start message of a helper say `HELPER_VERSION`, not the program's; raised now with the helper changing, level with the program: 1.0.221.
- **A round of a computer that fell silent comes back after 10 minutes** (the owner: Ede-I fell asleep, the Ninkears are off at night): no beat and no status of any lane of that computer for 10 minutes (`work_queue.GONE_S`) puts its rounds back; before, 30 minutes (`STALE_S`, still for a lane that is there but silent on its round).
- Tests: `tests/test_v10221.py`.

Included in v1.0.220:

- **The last loose files of the songs in the register** (the owner, 4 December: "Kijk eerst hoe alles gaat en geef even de samenvatting, daarna gogo"). After M.6 (2:50: 39,968 CD readings, 8,617 KaraFun finishes, 53,300 songs of lyrics in; 53,085 files put aside on the storage, 61,918 here) these kept per song were files still: what K.6's readers read per video, K.1's judgement per video, what K.10 read per video, what C.8 read of a disc itself and the languages of the CDs (`languages.json`). Now in the register (places `k6_readers`, `k1_read`, `k10_colour`, `c8`; the language with the reading of each disc, column `reading.language`) through `song_store.kept`/`keep`; the library takes the language of a disc's reading where the register of the collection has none. M.6's second sweep brings the files in once and puts them aside. The learned tables (letters, labels, unknown pieces) and the fixed sets of C.13 and K.13 stay files: models and references, not what was kept of a song.
- **The day copy of the register in pieces** (`shutil.copyfile`): it read the whole file into memory every hour - 1.8 GB since M.6.
- Tests: `tests/test_v10220.py`.

Included in v1.0.219:

- **The register as the one database of the songs, step 2** (the owner, 3 December: "gogo" on step 2, with "Zorg in het stappenplan ook dat het programma, de helpers, de tests en alle andere dingen naar de juiste locatie kijken"). One way in: `modules/song_store.py`. What was read of a CD (C.3, C.11, C.9's new readings, the readings at 100 %), K.1's finishes and the lyrics of the sites are asked and kept only in the register (`reading`, by place and the file's name, with what says what it is of - size, time, reader, lines - so "is it read" opens nothing; `lyrics`, by the song's name in the cache and tied to the song). The karaoke text (`.txt`, the owner may change it), the timing at 100 % and the pictures of K.1's sheets stay files: they are products, not what was kept. `cdg_text`, `karafun_check.finish_of`/`keep_finish` and `lyrics_fetch.Box` are the only ways to them; a test fails when a module reads the places of before past them.
- **Right place everywhere:** the program through `song_store`; a helper has no register - the readings travel with its round (the final pass gets them from the register), its lyrics go back in the answer and the program keeps them; the computer of the storage leaves the readings to the program (C.11's check and K.1's CD lines do the files only, the program adds what the register says; C.13 chooses its set in the program now, `c13_choose` went); every test has a register of its own (`tests/conftest.py`). A move to 100 % takes the reading along and is an event (`moved_100`; `verplaatst.csv` went), a reading replaced or sent back is kept aside in the register (place `aside`), a gone one leaves a mark so its file of before does not come back. The owner's `config\counterparts.json` stays his setting; the register's links follow it.
- **M.6, the sweep** (once, after the first M.5 of the start): every loose file brought in where the register has nothing newer, then put aside so nothing reads it by mistake - on the storage by Pav (`pack_readings`, `set_aside`), here by the program (`_to_delete\clear_up_<date>\m6`); what v1.0.218 brought in that is no reading (tables, lists) out. Until then a reading not in the register yet is taken from its file once.
- Tests: `tests/test_v10219.py`.

Included in v1.0.218:

- **The register as the one database of the songs, step 1** (the owner, 3 December: "Ik zag dat de bibliotheek een csv bestand is. Voeg alle bestanden samen in de database en maak de juiste koppelingen. Denk eerst een goede database structuur uit", then "Zover ik kan zien is het goed voor nu. Gogo"). `kt_songs.db` holds `artist` (once, with `dutch`), `song` (artist, title, language and where it came from - `disc` or the `artist` rule -, best kind), `file` (every file of a song: kind, place, status present/gone, background, sound, timing, `double_of`), `reading` (what was read of a file, packed JSON, by place and the file's name - the same name as its row in `discs`, so complete/reason/reader/version stay in one place), `lyrics` (per song and source, packed), `link` (a song tied to a project) and `event` (in, gone, another kind, moved to 100 %, with the version). The tables of 1.0.215 come over once without looking at the files; the language of a song is read from `discs` instead of being copied. `library.csv` went (an output twice).
- **M.6, what was kept in files brought in once**: the CD readings of `cdg_text` beside the collection and `karaokecd` and the `verplaatst.csv` of the read folders (Pav packs them into one file, task `pack_readings`; the program reads it and throws the pack away), K.1's finished videos (by the name of their video), the lyrics cache and `counterparts.json`. Once (meta `m6_imported`), after the first M.5 of a start. The files go on being written beside it for now; step 2 (and the check that the program, the helpers, the tests and the rest look in the right place) is in `beheer\volgende_build.md`.
- Tests: `tests/test_v10218.py`.

Included in v1.0.217:

- **No scan at the start of a test** (the owner, 3 December: "Waarom moet bij K iedere keer de lijst worden doorgenomen. Dat zou al in de database moeten staan en bijna direct klaar moeten zijn of het begin nummer al minder moeten zijn met alleen de rest"). At every start K.6 had Pav list the storage (8 minutes waiting and 85 s on 3 December), read the finish of K.1 of all 8383 videos again and built every round anew. Now: K.6 plans a run once (`plan_<version>.json`: per video the lines to read, the stretches without a line and the words of every line; made anew only when K.1 put its finishes in the register again, meta `k1_registered`) and keeps what came back a row per video (`rows_<version>.jsonl`); a start again takes both over - an answered video is not read again for its row - and the board shows how far it is at once. The 100 % videos of `karafun_read`: one look at the folder, not a question per video.
- **The lists from the library**: the KaraFun videos (K.1, K.6, the KaraFun download, K.9-K.11) and the discs of `karaokecd` (C.3 and the tests of the CDs) come from the library (`library.paths_under`); listed only while it has none there. The look for new files (a flag, at the start) first brings the library in step (`library.sync`, not twice within 10 minutes).
- **The version of the last reading** (the owner: "Houdt ook bij met welke versie (vanaf nu) een video is uitgelezen (alleen laatste). Dit om eventuele rerun met nieuwe versie te testen/verbeteren-met-hogere-standaard"): the register keeps per disc (C.11) and KaraFun video (K.1) the program's version that read it last (`discs.version`, beside the reader's version).
- Tests: `tests/test_v10217.py`.

Included in v1.0.216:

- **The text readers on the card (HELPER_VERSION 1.0.216).** E.17 on Pav's GTX 1650 (3 December): with onnxruntime-gpu 1.22, cuDNN 9.1 and cuDNN's rule-of-thumb search without extra workspace, the models were 4.5-16x as fast; the real readers of K.6 (RapidOCR and PARSeq) 2.25x, the same words (cuDNN's default search made the card slower than the processor; the newest cuDNN failed on that card). A computer with a card installs that onnxruntime in its main environment (it works without a card too; cuDNN 9.1 for Whisper as well). In a round the mixed lane runs on the card (`KT_OCR_CARD`) every onnxruntime session of the readers gets the card with those settings (`modules/ocr_card.py`). Rounds with PARSeq count as rounds for the card there (`work_queue.card_job`).
- **Rounds for the card first on that computer** (the owner: "Rondes die op de kaart kunnen krijgen voorrang die pc"): the lane of the card takes them before the program's order.
- **Never processor and card both at full** (the owner: the temperature went too high with both at 100 %): while the card works (40 % or more) no extra lane comes, and above 70 % processor the newest goes after its round (`extra_lanes.CARD_BUSY`, `HOT_CPU`).
- E.16 went (its measurement is a script for E.17 now: `nakijken\scripts\gpu_real_readers.py`).
- Tests: `tests/test_v10216.py`.

Included in v1.0.215:

- **The library (M.5; the owner, 3 December: a list/database of every song we have, for rendering and the player later; where the files are; 100 %, cdg, KaraFun, other karaoke video, best effort from a loose mp3; 100 % and cdg take a background of our own; the language - a Dutch artist with an English song counts as Dutch; "zorg dat de bibliotheek en database zijn gekoppeld ... niet dubbel"; "als er nieuwe komen, dat alles meteen wordt verwerkt ... aanpassingen (bijvoorbeeld door verschuiving naar 100%) ... door het programma").** `modules/library.py`, in the register `kt_songs.db`: `songs` (a song once: artist, title, language, best kind) and `versions` (every file that plays it: kind, background of our own, sound and timing beside it, path). The kind from where the file is: `karaokecd_read` / `karafun_read` 100, `karaokecd` / `cd_collectie` cdg, `karaokevideo\karafun` KaraFun, the rest of `karaokevideo` other video; mp3 comes with asking for a song (later). The program tells it at once where it moves or makes a file (`library.touch`: to 100 % of a CD and of KaraFun, a KaraFun download); at every start the folders on the storage are compared with it by Pav (`lib_listing`, only what is new, changed or gone). `nakijken\library\library.csv` is an output of it.
- **E.17, a script on a helper** ("en als het nodig is, zorg ervoor dat het minder vaak nodig is"): `config\script_task.json` names a helper and a script; it runs there with the program's code (with the card visible on request), the outcome in `nakijken\scripts`. Measurements no longer need a new version.
- **The cards of the helpers** (the owner: under 5 % gain no GPU code; check new helpers for a better suited card, with the specs cuDNN needs): with M.2 each computer with a card not known yet is asked (`card_facts`, nvidia-smi) and judged: works with onnxruntime-gpu 1.22 (CUDA 12, cuDNN 9: compute 5.0+, Windows driver 528.33+), better suited than Pav's GTX 1650 (tensor cores: compute 7.0+ and no GTX 16; 6 GB+). `config\helper_cards.json` and the log.
- Tests: `tests/test_v10215.py`.

Included in v1.0.214:

- **E.16, third run (3 December):** onnxruntime-gpu 1.22 said "no CUDA-capable device is detected": the task ran on an extra lane of Pav, which hides the card from its rounds (`CUDA_VISIBLE_DEVICES=-1`). The measurement on the card now runs without that.
- Tests: `tests/test_v10214.py`.

Included in v1.0.213:

- **E.16, second run (3 December):** Pav's card is an NVIDIA GeForce GTX 1650 (4 GB, driver 621.01, compute 7.5); onnxruntime-gpu 1.32 had CUDA and loaded its libraries, yet ran every model on the processor without an error. Reading is 74 % of K.6's time (36.1 s against 12.4 s for 36 pictures). Now the environment of the card gets onnxruntime-gpu 1.22.0 (CUDA 12, with its libraries), and what onnxruntime says of CUDA on its way is kept.
- Tests: `tests/test_v10214.py`.

Included in v1.0.212:

- **E.16, first run (3 December):** of the time of K.6, 79 % is reading (52.8 s against 13.8 s taking 36 pictures out), so the card could matter - but onnxruntime-gpu fell back to the processor for every model without saying why, and the detection models got a size that is no multiple of 32. Now E.16 says the card (nvidia-smi), the version of onnxruntime, the providers it has, whether the CUDA libraries load and why CUDA does not start; the detection models get 640 x 640, the direction models 48 x 192.
- Tests: `tests/test_v10214.py` (with those of 1.0.211).

Included in v1.0.211:

- **E.16, the text readers of K.6 on Pav's card (a measurement; the owner, 3 December: "kijk of er bij pav of het nuttig is (of mogelijk is) om meer taken over de GPU te laten lopen", then "gogo" on measuring first).** Pav's card (4 GB) stood at 0-2 %; the heavy work now is K.6, whose readers (RapidOCR, PARSeq) run on onnxruntime on the processor. A task for Pav: where the time of K.6 goes (pictures taken out of 3 videos at 100 % vs read), and the readers' `.onnx` models timed on the processor and on the card in an environment of their own (`venv_gpu_measure` beside the helper, made once, `onnxruntime-gpu[cuda,cudnn]`). From both: how much faster a round of K.6 would be. Nothing changes; `nakijken\gpu\gpu_measure.json`.
- Tests: `tests/test_v10212.py`.

Included in v1.0.210:

- **C.14: the keep list keeps a capital, it gives none.** The first run (3 December, 3992 songs, 53314 words) gave every small word of the list the list's form: "la" became "LA" (of L.A.) and "y" "Y" in every Spanish song, "e" "E". Now a word written small stays small; the list only says which capitals stay. A name of more words only where it has a capital already. The words for God are still the same over the whole song.
- **Put back first**: `config\case_restore.txt` (the folder(s) a C.14 put the originals in) - C.14 puts those back (task `c14_restore`, only files that differ) before it sets right again, then takes the file away.
- Tests: `tests/test_v10210.py`.

Included in v1.0.209:

- **Downloads past a day limit (M.4; the owner, 3 December: day limits go by the external internet address; web helpers have another one; of several helpers behind one address only one should get the work).** `modules/download_route.py`: a refusal for the day is kept per service and address (`config\download_limits.json`, 20 hours); the helpers say their address (a small task `net_ip` for each computer whose address is not known or older than a day, `config\helper_ips.json`). The KaraFun download: when YouTube refused the laptop's address (googlevideo twice) - or it is refused for today already - what is left goes to the helpers, one computer per address that is not blocked, one video at a time each (task `dl_youtube`; the video comes back in the round's files and is put in place and in the archive as on the laptop). A helper that is refused blocks its address and its video goes to the next. The tasks are of the storage's kind: their code travels with them, the helpers need no new version.
- **The models looked at** (the owner: "worden ook alle modellen e.d. nagekeken op updates?" - no, only yt-dlp and ffmpeg): with M.2, once a day, every model in the Hugging Face cache (Whisper, ...) against its revision on Hugging Face; a newer one is said in the log and in `config\model_updates.json`, never fetched by itself (it would change every measurement). The Roformer models are files of a fixed name, RapidOCR and PARSeq come with their packages.
- **An extra lane starts at once** (the owner: "Bij het opstarten van een nieuwe baan hoeft er geen versie check te worden gedaan"): only the first lane of a computer looks at the versions of yt-dlp and ffmpeg (HELPER_VERSION 1.0.209).
- Tests: `tests/test_v10209.py`.

Included in v1.0.208:

- **C.14 after the first list (3 December: 4665 words with a capital inside a sentence in the songs at 100 %).** Names of more words on the keep list (`New York`, `Santa Claus`): those words keep the list's form together, alone they follow the rules ("a brand new day"). A song in German (`GERMAN`, 8 % of its words or more) is left as it is - its nouns have a capital - and not counted in the list. Every word of "I" with an apostrophe, typed or curled (I'ma, I’m, I`ve). More words for God as they stand (Hallelujah, Amen, Dios, Jah, Deo, ...).
- **The helpers no longer copy the owner's folders (HELPER_VERSION 1.0.208).** The first helper update after the folders of C:/Muziek moved into KaraokeTool (v1.0.199) mirrored `nakijken` (~107,000 files), `updates`, `beheer` and `archief` to every helper over the network, and on 3 December the helpers stood still for that long. `install_helper.bat` / `.sh` leave out nakijken, updates, beheer, archief, web, data, verslagen and karaokevideo. What the update to 1.0.207 copied of them is removed from the helper's own copy of the program (the owner: "Als robocopy teveel heeft gekopieerd, zorg dat het wordt opgeruimd").
- Tests: `tests/test_v10208.py`.

Included in v1.0.207:

- Two tasks waiting for Pav at once (K.6's listing and C.14's scan, 3 December) each shut the other out, so Pav took neither: keeping Pav free never shuts out a task of the storage.
- **A task for one computer is taken by the first lane of it that is free** (the owner, 3 December: "Het is beter als de specifieke taak direct wordt opgepakt als er 1 baan vrij komt. Dan de andere banen 'pauzeren'"). An extra lane took light rounds only, so a task for Pav waited for its main lane while 3 extra lanes stood free; now any lane takes a round meant for its computer (`work_queue.meant_for`, in the helper: **HELPER_VERSION 1.0.207**). The other lanes take nothing new meanwhile (v1.0.205) and finish what they do.
- Tests: `tests/test_v10207.py`.

Included in v1.0.206:

- **C.14, the capitals of the songs at 100 % (the owner, 3 December: the rules for 100 % sharpened - a capital only where a sentence begins; names, Jesus, places keep theirs; "God en afgeleiden, laten staan zoals het is, maar wel hetzelfde over het hele lied. Mama kan klein").** Pav looks through every `.timing.json` in `karaokecd_read` and `karafun_read` (task `c14_scan`) and lists the words with a capital inside a sentence: `nakijken\case\case_list.csv` (word, count, songs, kept, example, newest). With `config\case_keep.txt` (the words that keep their capital, as written there) it first sets every song right (task `c14_fix`; word, syllables, line and the `.txt`; the original first to `kt_media\_to_delete\case_<time>`): a capital at the start of a sentence and for I; the words of the list as the list writes them; the words for God (`GOD_WORDS`) the form most of them have in the song; every other word small. Without the list nothing changes.
- New songs at 100 % get the same rules when they are written (`cdg_done.move_complete`, `karafun_check._move_complete`; before, a CD kept a capital as it was read inside a line, and KaraFun had no rule at all).
- Tests: `tests/test_v10206.py`.

Included in v1.0.205:

- **A task for one computer keeps that computer free** (the owner, 3 December: "als je een taak voor specifiek bijvoorbeeld nu pav maakt, zorg dat de helper een melding krijgt verder niets op te pakken tot de specifieke taak is gestart. maak de time-out ook langer"). While a task of the storage waits, every other kind of waiting round is shut out for Pav (`storage_host.reserve`, through the shut-outs the helpers know already - no new helper), so the first lane of Pav that is free takes it; freed as soon as it is taken. A round for one computer goes before all in the program's order. The host has 30 minutes to take it when away (was 10), 3 hours when busy (was 1).
- After a restart a test that went first (K.6) began first and the rest of the line (C.11) waited behind it: what runs only beside the line no longer holds the line up.
- Tests: `tests/test_v10205.py`.

Included in v1.0.204:

- A test already waiting in line (put there by a resume) and asked to go first (start.json `"first": true`) moves to the front and is written down as first, so a restart keeps it (3 December: after 1.0.203 K.6 was asked first while it waited; it was skipped and `first` stayed empty).
- Tests: `tests/test_v10204.py`.

Included in v1.0.203:

- **KaraFun letters, measured right (analysis 3 December: 16094 of 21998 sure words right, 73 %).** `check_line` compared word by number, so a space missed or added shifted every word after it; now the words are lined up with the text (difflib). The size of a font goes by its small letters (x, o, n), no longer by the tallest letter: one font stood in five sizes (h11-h15) by whether a line held a capital. A line of one height (OH YEAH) teaches nothing and is not read. New file `glyphs3.json` (glyphs2 measured wrong and its sizes do not fit): K.6 learns anew - one night of K.6 gave 500 samples a letter.
- **K.6 less work a video.** First the videos not at 100 % yet (only the lines with a word other than the lyrics, as before); then those at 100 %, of which 8 lines (`LINES_AT_100`, spread, those whose colour is measured among them) instead of every line, and no looking for missing lines in stretches without one (a video at 100 % has them all).
- **A test that went first goes first again after a restart** (2 December: K.6 waited behind C.11 after each update): `tests_running.json` keeps `first`; a resume puts them in line beside what runs.
- Tests: `tests/test_v10203.py`, `tests/test_v10200.py`.

Included in v1.0.202:

- **K.6 reads the videos where they lie (the owner, 2 December: "Waarom moet er eerst een copy worden gemaakt").** The laptop copied every video from the storage into the work folder and the helper fetched it from there again: twice over the network, and the laptop the bottleneck (~200 videos an hour, 20 copies ahead). A video on the storage now goes in the round as its path there; the helper copies it to its own %TEMP% as before. A copy through the work folder only for a video on the laptop itself. With no copies, 200 rounds go out ahead (was 20). The clearing of an answered round's copy touches only a copy in `files\`, never the folder of a video on the storage.
- **The rounds of the K tests first** ("C is wel veel werk, maar K is belangrijker"): the order the program puts down for the helpers (`round_order.FIRST_TESTS`) - the helpers stay as they are.
- Tests: `tests/test_v10202.py`.

Included in v1.0.201:

- **M.3 clears up (the owner, 2 December: "Laat het vervolgens door het programma zelf doen. Als het een command krijgt en die is volledig uitgevoerd, moet die worden weggehaald").** A command carried out (start, stop, install, after_update, restart, close, no_resume) is taken away (`housekeeping.done_with`) instead of renamed to `*.taken.<time>.json`; the 250 receipts of before go. Everything else goes aside to `_to_delete\clear_up_<date>` beside the program folder: update zips older than the 2 newest versions (and their private zips), logs not written for 30 days, `c11_voorbereid.json` (old name) and folders `_parked_*` in the queue after 7 days. At every start and then once a day, on the board as M.3.
- **K.6 no longer lists the storage.** Its videos come from the register (the KaraFun videos K.1 has, not at 100 %); only while the register has none, the listing is made - as for K.1 and the other K now - by the computer of the storage (task `k_listing`), with its phase on the board.
- Tests: `tests/test_v10201.py`.

Included in v1.0.200:

- **KaraFun letters learned better (letter C of v1.0.167 rebuilt).** The 1.0.167 version only collected a mean picture per letter (lower case, every font together) and never read with it. Now: case kept; a table per font (by letter height); per piece its shape plus its height and foot against the line, so o/O and p/P stay apart; word breaks by wider gaps; per letter sure or not (close to the learned one and clearly closer than to any other; letters drawn alike such as l and I go by the letter before them). K.6 reads each line it learns from with the table too and counts how often it was right (glyph_right / glyph_read, `_measure` in `glyphs2.json`); once right 99 % over 500 words or more, the table is a third reader for K.1 beside PARSeq and RapidOCR (`glyph_read` in keep_readers).
- **K.13** chooses nothing (and fixes no empty set) while K.1 has no finished video with its key yet.
- Tests: `tests/test_v10200.py`.

Included in v1.0.199:

- KaraFun towards 100 % (the owner, 2 December):
  - A word K.1 read that a second reader (PARSeq or RapidOCR, K.6) read alike at that line is confirmed by the readers (3 letters or more). `FINISH_VERSION` 9: the videos are finished again (kept readings stay).
  - The CD lines for the comparison only of the songs of the videos, gathered by the computer of the storage (`k1_cd_lines`); before, every reading of 90,000 CDs was read.
  - Per video in the register (place `karafun`): what holds it from 100 % first (no lyrics, coverage, differs, unconfirmed, no front, no time) and the counts (`blockers`); said in the log after every K.1.
  - K.13 - the fixed yardstick of KaraFun (`karafun_yardstick`): 200 videos K.1 finished at 100 % with every word confirmed and timed by the video itself, fixed once (`config\vaste_set_karafun.txt`); every run measures K.1's kept finish against them (`measures_k13.csv`).
- C:/Muziek in the program's folder: K.8 finds the golden set in `nakijken\gouden_set`; the private zips are also found in `updates\private_backups`; the GitHub export leaves out `beheer`, `archief`, `nakijken`, `updates`, `web` and `data`.

Included in v1.0.198:

- The register of the discs (`song_db`, the owner, 2 December: doubles and the rest only when there is something new; a list on which what happened is ticked off; the songs' data in a database): one SQLite file beside the settings (`data\kt_songs.db`), a row per disc and place - size, time, double of, read or why not, complete, language, when the interim pass went over it. C.11 compares only the listing of the collection with it (and not even that when the folder did not change); only what is new or changed is looked at, by the computer of the storage (`c11_listing`, `c11_check`; the first time everything, once). A reading kept or failed is ticked off at once; the interim pass takes what was read from it and ticks off what it found. Gone: the daily recount (`c11_voorbereid.json`), the look of the interim pass on the storage (`c11t_list`), `to_read`. C.13 takes the complete discs from it.
- A copy of the register at every close of the program (also for an update) and every hour: `kt_media\_backup` on the storage (and one per weekday), else beside the file.
- An update waits for work that may not be broken off (`update_hold`: a task on the computer of the storage, the register being brought up to date), at most 2 hours.
- A task for the computer of the storage waits for it while it is there and busy (`BUSY_WAIT_S`, an hour); only when it is away does the program do it itself (2 December: Pav did a round of the interim pass and the laptop listed the collection for hours).
- `commands\status.json` says what runs: every test and action with its phase and count, what an update waits for, and whether one waits.

Included in v1.0.197:

- Memory (2 December: C.11 grew to 23 GB and fell): a run carried on no longer reads every answer of its analysis file into memory; `KeptAnswers` keeps where each answer stands and reads one when it is asked for. Readings, lyrics and tasks of the storage are slim in the analysis file (`SLIM_KINDS`: that it came, how long, whether it worked) and are not taken over (their test keeps them).
- A child that ended itself because it heard nothing of the program (`ORPHAN_EXIT`, `ChildOrphaned`) begins again, up to 3 times; the interim pass C.11T takes a pause without a fault.
- The helper as a framework (the owner): the program decides the order of the waiting rounds (`round_order`, `order.json` every 15 s, `light`/`heavy`); a helper takes the first it can (`work_queue.program_order`), without a fresh order it decides itself. New rules of handing out are made in `round_order.order`. The helper's fingerprint leaves out what only the program runs of `work_queue.py` and the comments (`tests/test_helper_files.PROGRAM_ONLY`). HELPER_VERSION 1.0.197.
- The board: an action (M.*) goes 10 minutes after it is done; M.2 shows only when it looks for updates (`tool_updates.due`).
- C.13 finds the reading beside a finished disc and that of a second disc of the song, and fills a set that came out smaller than 200 up once (`_choice.json`); what was in it stays.

Included in v1.0.196:

- C.13 - the fixed yardstick of CDs (`cdg_yardstick`, the owner, 2 December: the songs that fit their downloaded lyrics fully, with very reliable timing, fixed to hold new ideas against). Chosen once, by the computer of the storage when there is one (`c13_choose`): complete, `match_share` 100 with lyrics lines, no doubtful or filled word (every time the disc's own colour change), 8 lines or more, no duet; Dutch then English first, makers in turn (no maker over 15 percent); 200 songs. From `karaokecd_read` and the collection's discs C.11T found complete. The names in `config\vaste_set_cd.txt`, the lines and word times as they were in `vaste_set_cd\` beside the control files; nothing changes them. Every run measures the kept readings now against them: lines and words right, word starts within 0.05/0.1/0.3 s, the median (`measure_c13.csv` per song, `measures_c13.csv` per run with the version).

Included in v1.0.195:

- C.3/C.11: a reading is kept the moment its answer comes (`keep_reading` in `on_answer`); the learning beside it no longer holds it in memory. Learning more than `LEARN_BEHIND_MAX` (200) readings behind lets them go (said in the log; the last pass learns them). On 1 December the C.11 process held 10 GB.
- Runs sharing a place in the line share the lanes, not the rounds: the turns count from the rounds each run has claimed now (`Queue.busy_by_run`, `weight_order(busy=...)`). With turns per round, 20 lanes did the interim pass (15 minutes a round) and 6 the reading (1-2 minutes).

Included in v1.0.194:

- The list of the second reviewers (`open_words.second_order`) is made beside the work, at most once an hour (`second_order_later`): on 1 December C.11T stood half an hour in it, handing out nothing.
- The look of the interim pass C.11T (which discs were read, which are complete) is a task for the computer of the storage (`c11t_list`, `cd_collection.interim_list`); `final_pass(prepared=...)` takes what it found. Without it the program looks itself, as before.
- Why discs are to be read (again): `cdg_text.kept_reason` (never read, unreadable, no lines, size/time differ, old reader), counted by the start of C.11 and said in the log (`say_reasons`). The reading says at every portion how many were read and failed, and the most frequent reasons.

Included in v1.0.193:

- The interim pass C.11T no longer begins with a trial of two rounds (`run_jobs`: no Trial when `SEQ_AS` is set). It had no finished run in the history, so after every restart it was a new test: 2 rounds out, 326 taken back.

Included in v1.0.192:

- A quiet test says where it is in the log only after a minute of silence (867 lines on 30 November).
- A helper that cannot reach the store is named with the place it looked itself (`store_at` in its status); on 1 December BarWin10 was named with the program's store while it had lost the laptop.

Included in v1.0.191:

- Runs sharing a place in the line take turns (`work_queue.weight_order`): the interim pass C.11T and the reading of C.11 hand out alternately. On 1 December C.11T had 2 helpers against 18 for reading and lyrics (the lighter rounds went first), some 30 hours for its first pass.

Included in v1.0.190:

- C.11's last pass apart from the reading (the owner, 1 December): an interim pass C.11T at the start of C.11 (beginning with what was read) and every 5 portions, in a process of its own beside the reading (`cd_collection.Interim`, `test_child.run` with a target). It goes over the discs read since the one before with the glyph table as learned while reading (`final_pass(learn_first=False)`: nothing learned anew, the table not written), its rounds in the line as those of the reading (`work_queue.SEQ_AS`). Kept in `c11_interim.json` (done, complete, passes); the rows in `c11t.csv` in the control folder.
- At the end of C.11: the last pass learned anew (with the lyrics kept) over every disc of the collection read that is not complete (`cd_collection.last_pass`). `cdg_survey.run(last_pass=False)` reads only. The reading no longer writes the languages (the interim pass does).

Included in v1.0.189:

- C.3/C.11: a reading that comes back is kept and its glyphs learned by a thread of its own (`learn_all`); the log line of 1.0.187 showed the handing out stood still in `cdg_glyphs` for 10 and 30 minutes on 30 November. On a stop the readings left are kept, not learned.

Included in v1.0.188:

- The where of a quiet test goes in the log once and then every 5 minutes (1.0.187 wrote it at every change of place: a waiting loop moves every half second).
- C.3/C.11 have 200 reading rounds ready instead of 60 (`cdg_survey.AHEAD`, as K.1).

Included in v1.0.187:

- C.11 keeps its list of what is still to be read (`c11_voorbereid.json` in the queue: the portion before, the one going, the rest). A next start goes on from it in seconds; after 24 hours the collection is listed anew (on Pav, with the kept hashes some 9 minutes).
- The computer of the storage says how far a task is (`storage_progress/<round>.json`, every 15 s); the board shows "bij Pav: ..." with the count.
- The answers of lyrics rounds are kept by a thread of their own: on 30 November the handing out stood still for ten minutes. Lyrics rounds go to the helpers also when only lyrics are missing (`lyrics_fetch.is_cached`).
- The web site takes no rounds that a helper at home waiting now would take: two per web helper lane there at most (`Publisher.PER_LANE`, `idle_home`). On 30 November 24 rounds of C.11 went there while nine computers at home waited.
- A test that is silent for 20 s says in the log where it is (at once, on every other place and every 5 minutes, with the frames); a copy of a disc taking over 30 s is said.

Included in v1.0.186:

- The GitHub export stopped on 15 files that named the owner's laptop. `tools/github_export.py` has `MACHINES`: the laptop becomes MainPC in the public copy, with the case of the original (test_v10186).

Included in v1.0.185:

The owner (29 November): "Kan er een taak voor de helper op pav worden
gemaakt om via de share onderdelen van het hoofdprogramma uit te voeren.
Dit omdat de bestanden die gecheckt moeten worden toch daar staan" - the
helpers stood idle while the program read the storage over the network.

- `storage_host`: a task as a round for the computer the storage hangs
  on alone (`config/storage_host.json`: host, share, its own disk); it
  works there on its own disk and gives back what the program needs.
  Not taken within ten minutes: the program does it itself, as before.
  First task: the start of C.11 (listing, fingerprints, doubles aside,
  what is still to be read; `cd_collection.prepare`). The fingerprints
  are kept beside the collection (`_sha.json`), by folder, name, size
  and time - the same here and there.
- The lyrics the reading of the CDs needs go to the helpers as rounds
  (20 songs a round, `lyrics_fetch`); the files come back into the
  program's cache. Only when there is no reading at all they are fetched
  here, as before.

Included in v1.0.184:

- The start of C.11 (29 November, after the update at 10:41: half an
  hour and more with the helpers idle, nothing to see): the hashes of the
  discs are kept from run to run (`kt_data/cd_collection_sha.json`, by
  path, size and time) - the discs of the same size were read over the
  network at every start; and the board says what it does (reading the
  collection, our discs, doubles, what is still to be read).

Included in v1.0.183:

- A test asked again while it runs (new files) runs once more only when
  the newest file came after its run began (28 November: K.1 ran twice,
  11 hours, for 26 videos its run had taken already; `cdg_watch.newest`).
- A KaraFun video at 100 % is finished by one test (`<stem>.moving` in
  `karafun_read`); one another test moved already is no fault (39
  warnings on 28 November, K.1 and K.3 at the same videos).
- C.11 begins without a question per disc to the storage: the listing
  gives the sizes, a disc without a kept reading is not opened (the
  start took 4 hours on 28 November, ~90,000 discs).
- The server (`server_setup.sh`): nothing is made under a mount point
  that holds nothing, and the watch mounts at once when nothing is
  mounted (27 November: the storage was away at the start, the folders
  were made on the server's own disk, the watch wrote there and never
  mounted again; the site answered HTTP 500 for two days). Run the
  server's setup once to take it.

Included in v1.0.182:

The owner (28 November): "Bouw eerst alle openstaande punten. Start C.11
na K.1. Laat het automatisch naar de volgende 500 gaan als de eerste
bijna klaar is (zodat de wachtrij niet leegloopt)", and: actions like the
copy to the storage get a number and show their progress in the window.

- C.11 takes the next portion of 500 while the last rounds of the one
  before go out, in the same run (`cdg_survey.run(more=...)`, the lyrics
  fetched portion by portion, `Steps.grow`); the last pass once, after
  all. C.11 waits for K.1 in `held_tests.json` (`"after": "K.1"`).
- C.12: the CDs at 100 % whose kept reading is not of the reader of now
  read again as C.3 does, portion after portion; what is no longer
  complete comes in `nakijken_c12.csv`; nothing moves.
- M.1 (the copy to the storage and the move) and M.2 (the tools brought
  up to date) on the board of the window: the copy writes
  `logs/storage_progress.json` (phase, files, copied, GB), the program
  shows it; actions of the program are no tests (`running_count`).
- The copy's main lines are the last of the module again (the new part
  of this version stood behind them; the test of 1.0.180 found it).
- Of the open points the capitals of CDs in capitals and the screen's
  "-in'" and apostrophes were built in 1.0.158 already.

Included in v1.0.181:

The owner (28 November): "Kijk of je al goede conclusies uit de huidige
resultaten van K.10 kan krijgen, en bouw eventuele dingen op de
conclusies."

- K.10 so far (6954 videos): letters of the lyrics found (median/mean)
  K.1 95.3/91.2, colour 94.5/89.9, together 95.6/91.5; together better
  in 790 videos, worse in 150. The text gains little (+0.26 on average);
  the gain is in the lines K.1 misses (27,062 the lyrics hold) and in the
  times (45,509 lines of K.1 came more than 0.5 s off the colour). The
  worse videos are those where the colour read less than K.1 (79 against
  86 on average).
- So `karafun_colour.apply` adds the colour's lines only when the
  colour's reading of the video holds at least as much of the lyrics as
  K.1's, less `TRUST_GAP` (2 points): measured on the 6954 videos that
  keeps 758 of the 790 better ones and leaves 39 of the 150 worse ones.
  The times are taken either way. The K.1 report says what the colour
  did.

Included in v1.0.180:

- The copy to the storage ran no more from 1.0.177 on: the lines that
  start it as a process of its own stood before the new functions
  (`login`), so it fell over at once, every hour, with nothing in the log
  - and nothing moved. The main lines are the last of the module now, a
  fall is logged, and a test runs the copy as the program does.
- The web site that refused the program for helpers is tried again every
  hour until it names the version (the owner: "Website ook gewoon af en
  toe proberen").
- A held test may wait for another (`held_tests.json`: `{"K.1": {"why":
  ..., "after": "K.10"}}`): when K.10 is done, K.1 is freed and put in
  line (the owner: "Als K.10 klaar is K.1 er achteraan").

Included in v1.0.179:

- The program for helpers counts as sent once it is written (28 November
  on 1.0.178: the web site answered HTTP 500 to its own copy, the version
  was not marked and went again every five minutes); the site gets one
  try, a refusal is logged once.

Included in v1.0.178:

- The program for helpers goes on the web site once a version (28
  November: put there every five minutes from 00:15 - written on the
  storage, the site still named the old version; the owner: "1 keer lijkt
  me toch genoeg"). The version sent is kept (`relay_state.json`
  "released"); when the site does not see it on the storage it goes once
  through the site itself.

Included in v1.0.177:

- K.12 (26 November, on 1.0.176: 30 artists refused one after another
  with HTTP 429, rateLimitExceeded): 429 ends the looking as a used-up
  key does; a refused artist is not marked as searched (it comes first
  the next day); an artist of the discs counts as Dutch from two Dutch
  discs (Adele, George Ezra, "Brabant" and "Grease" were searched).
- K.12: a video YouTube will never give ("Video unavailable", blocked
  on a claim; private) goes to `config/nl_karaoke_geweigerd.txt` and is
  not tried again (six such videos were tried in every run of the night).
- K.10: at its start every copy of a video goes but those of rounds in
  the queue (27 November: 40 GB of copies, the disk 98 % full); a copy
  is made again just before its round goes out.
- The console is written by a thread of its own (27 November: the window
  stood still 5 s in the console's flush).
- The move to the storage (the owner, 27 November: the laptop's disk 98 %
  full; "Bouw alles in de update ... Als dan de opslag niet bereikbaar
  is, volgende keer programma opstarten weer proberen"):
  `config/storage_move.json` `{"enabled": true}`. After each copy of the
  media (at the start and every hour) a group whose every file is on the
  storage as it is here switches: the media (`karaokevideo`,
  `karaokecd_read`, `karafun_read`, now in the copy too) and the small
  copies of the videos (`video_clips`). The program then reads and
  writes them there (`video_trial.videos_folder`, `video_trial.prepare`),
  and what is there the same is removed here. Not reachable: the next
  copy tries again. A file on the storage gets no mirror entry; the
  relay sends it to the web helpers as `kt_data/kt_media/...` (the site
  keeps only `kt_data/`) with the round's paths changed to match.
- The storage's user and password in the settings (`Opslag (NAS)`,
  `config/storage_login.json`): the program and the helpers of the share
  log in with `net use` when the storage does not answer; the program
  puts it in its work folder for those helpers (the relay never sends
  that file); the password is never logged.

Included in v1.0.176:

The owner (26 November): "Er wordt geen voortgang getoond. Maak er een
regel van dat altijd wordt weergegeven in de gui waar het programma mee
bezig is." K.10 on 1.0.174 measured all 4012 videos again from what was
kept - over an hour - without a word.

- Rule: a test that reports nothing for 20 s shows on its last bar where
  it is in our code (`module.function`) and for how many minutes it said
  nothing (`test_child.where_now`, sent by the child, put on the bar by
  the window); its next report takes the bar back.
- K.10 says what it does while it looks for videos with lyrics and while
  it counts the videos read before, and takes their rows from the last
  overview (or from the row now kept with the lines) instead of
  measuring them again.

Included in v1.0.175:

- K.12 (its first run on 1.0.174 ended its looking at the seventh search
  term with an HTTP error and looked no further): a source YouTube
  refuses is logged with the code and YouTube's reason and left (asked
  again the next day); only a refusal of the key (403) ends the looking.
  Two pages a term again (16 terms, 30 artists: about 6,200 of the
  10,000 units a day).

Included in v1.0.174:

The owner (26 November): "stop K.1 maar totdat we meer weten van K.10";
"K.1 zet niets naar de helpers ... Helpers pakken ook niet lekker de
update op"; "Ook gaan de helpers niet lekker terug naar lokale
instellingen als de laptop even weg is geweest ... Ze moeten beide opties
blijven proberen en niet opgeven na een tijdje. Lokaal heeft altijd de
voorkeur"; "K.10 scant weer opnieuw, erg vervelend"; "K.12 ... ik had er
meer van verwacht, kijk naar meer zoek opties".

- `test_hold`: `stop.json` with `"tests": [...]` stops only those tests
  (their rounds go back, waiting ones leave the line, no resume);
  `config/held_tests.json` (`{"K.1": "why"}`) keeps a test from being
  started by the program itself (new files, start file, resume, portion);
  the owner can still start it by hand.
- Helpers: the helpers of the share that went to the web site when the
  laptop was lost (from 10:44 that morning) stopped every four minutes
  for 1.0.173 and never got it - only a helper installed from the site
  could update there. Now every helper on the web site updates there; a
  helper of the web site never switches itself off (it tried five times);
  the lane on the web site looks at every place the laptop is known by
  (name, addresses, shares) and goes back after its round; where it
  looked is logged when the laptop is not found.
- K.10: a video read before counts from what was kept, without a copy or
  a round (a restart copied all 4012 videos again, 62 GB, before it saw
  they were done); copies no round needs are taken out of the work folder.
- K.12: program terms always (16 now, Flemish in Belgium) plus the file,
  two pages; Dutch artists we know (discs read as Dutch, artists of the
  playlists) as "<artist> karaoke", 30 a day in turn; channels that gave
  Dutch karaoke kept in `config/nl_kanalen.txt` and all their uploads
  looked at; a day's answers kept (`config/nl_karaoke_dag.json`) so a
  next portion costs no quota; titles "Artist | Title" and long dashes
  read; the report counts why videos were left.

Included in v1.0.173:

The owner (26 November): "yt-dlp een update gegeven. Graag in script
inbouwen om de laatste versie te controleren via winget en up-to-date te
houden ook voor karafun", "ffmpeg heeft ook update gehad" and "Houdt bij
het hoofdprogramma en bij de helpers, de software afhankelijkheden
up-to-date en check de versies via logs. Als een helper niet up-to-date
is moet die na de huidige taak opnieuw starten".

- `tool_updates`: `winget upgrade` of yt-dlp and ffmpeg at most once a
  day (`config/tool_updates.json`), the version before and after in the
  log; yt-dlp before every download (KaraFun, K.7, K.9, K.12), both when
  the program and a helper start. The program publishes its versions
  (`kt_work/tool_versions.json`); a helper with an older tool starts anew
  after its round (the update at its start then runs whatever was looked
  at today), once a day for the same versions.
- The PO-token server of the bgutil plug-in (port 4416) is started before
  a download when it is there and not running (K.12 of 26 November: every
  download failed without it).
- FFmpeg 9.0 (August 2026) and 9.0.2: nothing the program uses changed -
  local files only (the new `tls_verify` default is for https), x264 and
  CDG as they were; 9.0.2 fixes H.264 and MP4 reading.
- The Python packages keep the versions of `requirements.txt`; what pip
  offers newer stays in the log as before.
- `HELPER_VERSION` 1.0.173 (the helper uses `tool_updates`).



The owner (26 November): "Probeer volgende grote taken wat te splitsen.
tot ongeveer max 500 bestanden (T1.1, T1.2 etc). Voor K.10 hoeft dit
niet" and "Verzin een manier om niet bij iedere nieuwe test het
hoofdprogramma opnieuw te moeten starten".

- `portions`: a test with more than 500 to do takes 500 (C.3.1, C.3.2
  ...), and puts itself in line again through `start.json` while more is
  left. C.3: the reading in portions, the last pass once after the last
  portion. C.11: 500 discs of the collection a portion. K.12: again while
  videos wait and the run fetched any.
- `hot_code`: an installation marked `"hot"` is made ready next to the
  program in `code_next/<version>` (the files of the zips; the data
  folders of the program - config, cache, helper, docs, models ... - as a
  junction to the program's own). Every test that starts from then on runs
  in its process on that code; a test the window does not know yet is
  listed from the new code (`test_child --list`) and started by its code;
  the window keeps its code until the installation proper, planned for
  when nothing runs.
- K.12: a failed download is tried once more with other clients of
  YouTube and any picture up to 720 lines; the overview says why
  (format, embedding, sign-in ...).



The owner (25 November): "Probeer het ondertitel verhaal eerst met Bare
Necessities en '101 Dalmatians - Cruella De Vil'" (the CD in the
collection, the 1961 film).

- K.11 (private, `karafun_download/film_subs`): OpenSubtitles' REST API
  with the owner's key (`config/opensubtitles.json`, a password with a
  quote in it written as JSON); per film one English and two Dutch
  subtitles (the downloads a day are few), kept in
  `logs/ondertitels_k11` with `k11.csv`: which English cues are lines of
  our CD, how many of the CD's lines, from when to when in the film, and
  the Dutch cues of that stretch. Nothing changes.
- K.11 over every Disney song of ours (the owner: "Ga na welke Disney
  liedjes we verder al meer hebben en zet die meteen op de test lijst"):
  the songs whose name carries their film (33 films, 133 songs: 33 CDs,
  the rest KaraFun; later films, musicals and other languages left out),
  the film looked up by title and year; its subtitles fetched once
  (`fetched.json`), and when OpenSubtitles says the day's downloads are
  used, the run goes on with what it has and the next run goes on there.
  The Dutch subtitles of the Dutch spoken film first (the owner: Disney
  films are nearly always dubbed): a release that says so, then those for
  the hard of hearing, then the most downloaded.
- K.11 starts itself (the owner: "vorige eindtijd +1 dag + 1 minuut
  later. Laat het even leren hoeveel ondertitels per dag mogen worden
  gedownload"): `config/k11_plan.json` keeps the next start (a day and a
  minute after a run that ran into the limit or left subtitles to fetch)
  and the downloads of the days; what a day allows is learned from the
  runs that ran into the limit. The program looks every minute and asks
  for K.11 with `start.json`. A film without subtitles in a language is
  an answer too (not asked again).
- K.12 (private, `karafun_download/nl_karaoke`; the owner: Dutch karaoke
  from YouTube playlists, and searching "karaoke nederlands" with the
  YouTube key - "De Nederlandse liedjes zijn vrij belangrijk voor het
  'einddoel'"): the playlists of `config/nl_afspeellijsten.txt` and the
  terms of `config/nl_zoektermen.txt`; a karaoke video of a song we have
  nowhere (from a search only when it says it is Dutch or comes from a
  channel of the playlists) is downloaded as the KaraFun download does,
  with an archive of its own (`config/nl_karaoke_gedownload.txt`); KaraFun
  to `karafun`, the rest to the videos folder (never over another), 40 a
  run; `logs/nl_karaoke_k12.csv`.
- Translating (the owner: a Dutch copy of a song that could be
  translated, "(Nederlands)" behind its name, or its Dutch title when
  known - "Jungle Book - Wat je van beren leren kan"; the Dutch dub of
  1979 sings "Als je van beren leren kan", as the dubbing credits and the
  Dutch soundtrack CD have it, and that is the title it gets): when the Dutch
  subtitle holds at least half as many cues in the song's stretch as the
  English one, `karaokevideo/vertaald` gets the song's sound under the
  new name, the Dutch lines (`.txt`) and where they came from (`.json`);
  never over a copy that is there. The Dutch titles: `config/
  nederlandse_titels.txt` ("English title = Dutch title"). In the settings
  window the group "Vertalen (Nederlandse versies)": the OpenSubtitles key,
  user, password (hidden) and the titles.



The owner (25 November): C.3 "is al lang aan het afronden, gaat dat wel
goed?" - 13 hours after its last round it was still fetching the lyrics
of the new discs, one at a time (about three a minute), saying nothing;
the last pass waits for them. And C.11 moved no language: it counted the
languages of our own discs too.

- C.3: the lyrics kept are taken at once; the others are asked four at a
  time (`FETCH_AT_ONCE`), and the log says how many are still to fetch
  and every 25 how far it is.
- C.11: only the discs of the collection count towards the ten of a
  language (and those already in its folder).



The owner (24 November): the collection of karaoke CDs does not fit on
the laptop; it moves to the storage, `G:\kt_media\cd_collectie` ("op 1
schijf zodat iedereen erbij kan"). "Het programma moet wel gaan
vergelijken en dubbele weghalen ... ook op basis van bestandsgrootte",
other versions of a song stay; "Ook subdirs maken voor de 'vreemde'
talen ... wel eerst uitlezen ... pas bij 10 of meer. Engels en
Nederlands dus laten staan".

- C.11 (`cd_collection`): a disc of the collection with the size and the
  bytes of one in `karaokecd` or `karaokecd_read` (and its sound of the
  same size) moves with its sound to `_dubbel` (`dubbelen.csv`); the
  folder is read once per run (tens of thousands of files).
- A portion (200, `config/cd_collection.json` "portion") is read as C.3
  reads (`cdg_survey.run(..., fonts=False)`): the helpers on the network
  read the disc on the storage itself (`Mirror.path_of` gives a path on
  the storage as it is), the others a copy per round; the text stays in
  `karaokecd/cdg_text`, nothing of the collection moves to
  `karaokecd_read`. A disc of a name we have waits.
- Languages: other than English and Dutch, from ten discs read, to a
  folder of the language (`talen.csv`). The moves are renames on the
  storage (the server moves, nothing goes over the network), done by
  the program rather than by Pav.



The owner (24 November, golden set 31 "door elkaar"): "Ik denk dat het
moet 'heen en weren' om de 'actieve' regel te herkennen. Bekijk en
identificeer de juiste kleuren die worden gebruikt. Bekijk wat verkleurd
om de volgorde en positie van regels te bepalen. Dan uitlezen." Then:
"stop alle karafun tests ... Test aan de hand van liedjes waar we
songtekst van hebben", and "ja gogo".

- `karafun_colour`: the sung colours learned per video (white letters
  turn into them; a duet has two), letters as white or sung next to the
  dark outline (a white flag is no letter), per row when a line comes,
  its colour begins (only on letters that were white: countdown blocks
  are coloured from the start), is through and goes. The order is when
  the colour begins. Each line read in its own strip at twice the size
  at its whitest moment.
- Measured on twenty KaraFun videos with lyrics (share of the lyrics'
  letters found, line by line - one long comparison of the whole text
  lost its way in the choruses and first suggested a gain that was not
  there): K.1 mean 93.4 %, colour reader 91.7 %, together 93.4 %. The
  text does not get better; the lines do: 139 lines the lyrics hold that
  K.1 does not have (Sonny & Cher: the last 27 s), 192 of 1472 lines that
  came more than 0.5 s from the time K.1 has. Golden set 31: three lines
  found, ten with their right time.
- K.10 (`karafun_colour_check`): the colour reader on the helpers for
  every KaraFun video K.1 finished whose lyrics are known; the three
  measures per video in `karafun_check/colour_k10.csv`; the lines of the
  colour in the readers' file of the video (key `colour`).
- K.1: with those lines a line gets the time the colour saw it come and
  go (`read_appear` keeps the reading's, K.6 keeps using it), and a line
  the colour found that the lyrics hold is added (`kind` "colour", its
  words timed over its colour); numbers `colour_timed`, `colour_added`,
  `colour_open`.

Included in v1.0.167:

The owner (24 November): helpers with "slaapstand uit" still fall asleep
during an update. The PowerShell of v1.0.117 was given on the command
line, its quotes inside quotes, and held at most an hour - and only when
the helper itself started the update.

- `helper/keep_awake.ps1`: a script of its own (Windows'
  `SetThreadExecutionState`, ES_CONTINUOUS | ES_SYSTEM_REQUIRED, asked
  again every 30 s) while `installing.lock` is there, three minutes after,
  at most four hours.
- The helper copies it out of the program (the installation replaces the
  program) and starts it with `-File`; `install_helper.bat` starts it
  itself right after writing its lock when `keep_awake.flag` is there -
  whoever started the installation.
- `HELPER_VERSION` 1.0.167.

The owner (24 November, golden set 31: "Er zou toch minimaal wit in de
regel moeten zitten"; "Bedenk manieren om de karafun video's beter en
betrouwbaarder uit te lezen", then "Bouw alle 'letters'"):

- Golden set 31: the page took the picture the reader read best, and a
  line that is fully coloured reads best - after it was sung. The pages
  of 31-60 now show the line halfway between appearing and its first
  word, without reading it. 17 of their 30 videos are only on the
  storage now (`gouden_set\videos_ophalen.bat` fetches them).
- A, K.8 (`golden_measure`): every line the owner answered on the golden
  pages is a line known for sure; K.8 holds the program's CDs and videos
  against them (lines and words right) and keeps a row per run in
  `gouden_set\measures_k8.csv`.
- B: K.6 reads the strip of the line again at twice the size, with a
  border (rapid finds no text in a strip cut tight).
- C (`karafun_glyphs`): a line both readers read as it stands is cut in
  its letters; when the pieces are as many as the letters they are
  learned (`kt_data/karafun/glyphs.json`). A first version: it learns
  and counts, it decides nothing yet.
- D (`karafun_wipe`): the colour running through a line measured in its
  strip at 20 frames a second. Only where the letters were white, at
  most 45 % of the strip, and the sung columns fill what lies left of
  the edge; four videos: 13 of 24 lines measured, 54 of 56 words within
  0.25 s of their timing. K.6 measures the lines K.1 timed by their line;
  K.1 gives their words those times (`timing: wipe`), and measures three
  lines of each video at 100 % to keep the score.
- E: K.6 looks first while the line is still white, and once more just
  after its last word; per reader the readings vote per word, and K.1
  believes a word of the readers when two readings have it.
- F: stretches of 5 s or more without a line are looked at again, a
  picture a second; what is no line of the video goes to
  `parseq_k6_missed.json`.
- G, K.9 (private): 20 of the downloaded KaraFun videos asked which
  subtitles YouTube has (by hand or automatic); nothing downloaded.
- H: after K.7 fetched the originals, E.7 compares the line times.
- I: `nakijken_per_video.csv` beside `nakijken.csv`: the open words per
  video, the fewest first.

Included in v1.0.166:

The owner (24 November): 3144 karaoke CDs of KaraFun songs we had no CD
of (from his collection of 93,360, Spanish and French left out) copied
into `new`; "verwerk, maak er de dingen voor, gogo en installeer". Taken
out of `new` into `karaokecd` without the brand in the name ("[SC
Karaoke]"), the flag written: C.3 reads them first.

- `karafun_check.cd_index`: the CDs by song (the key of
  `counterpart_check`): those at 100 % (every word) and the readings of
  the others (their read words).
- `karafun_check.check(cd=)` / `by_cd`: a word a CD of the same song read
  at its place in the line that fits best (60 % of the words) is marked
  `cd` and confirmed by it when nothing else did; such a word is no
  longer "other than the lyrics". The CD counts in the fingerprint of a
  finished video.

Included in v1.0.165:

The owner (24 November): "Laat K.6 dan ook over de rest lopen", and the
originals of the 40 KaraFun videos with the most words without colour,
fetched by the program with the KaraFun download mechanism but a list of
its own.

- K.6 (`video_parseq_check.rest_videos`): also the videos K.1 finished but
  has not at 100 %, only their lines with a word other than the lyrics;
  what PARSeq or rapid read as it stands is kept per video
  (`keep_readers`, `kt_data/karafun/readers`).
- K.1 (`karafun_check.check(readers=)`): such a word is no longer "other
  than the lyrics" - the readers read it on the screen; the readers count
  in the fingerprint of a finished video, so it is finished again.
- K.7 (private part karafun_download, `run_originals`): the songs of
  `config/originelen_gezocht.txt` looked up on YouTube ("official audio",
  `choose_original`: no karaoke, live, cover...; the artist and a
  "- Topic" channel count), direct links in `originelen_links.csv`, the
  sound downloaded with yt-dlp into `originelen` beside the videos, with
  an archive of its own (`originelen_gedownload.txt`). In a process of its
  own (`test_child.CODES`).

Included in v1.0.164:

The owner (24 November): the KaraFun videos matter more than the discs
(the text of a disc can go into our own videos directly). K.1 of 23
November: 201 of 8014 videos at 100 %; 6360 stopped on the lines of the
lyrics (median 10 not found, coverage 73 %), 5870 had words without a
colour front (mostly one to three lines; no video without colour all
through). The owner: a line without colour gets the timing of the line;
only a video without colour all through is timed by its lines.

- `karafun_check.check`: a line without a colour front that is kept gets
  the timing of the line, its words shared over the time it is shown
  (`timing` "line", `estimated`; `line_timed` in the numbers).
- The rule of the room (lines of the lyrics a video leaves out are no
  reason when the video has no room for them) applies always, not only
  when every word is confirmed and timed.
- `FINISH_VERSION` "8": K.1 finishes every video again.
- K.6: an answer whose reading is not of this test counts as failed (K.6
  fell over on 23 November).
- Discs: `cdg_survey.readers_confirm` - an exact word of a disc C.10 read
  again, that PARSeq or rapid read as the disc has it, is read (C.9 of 24
  November sent 3951 discs back; in 81 % of their "other than the lyrics"
  words a reader read the disc's word). Done for the discs C.10 read by
  the settling of the answers (every half hour, once per disc).

Included in v1.0.163:

The owner (23 November), after the results of C.10: "Worden de cdg niet
gecheckt met internet lyrics? Dat zou de meeste twijfel gevallen toch
moeten weghalen" - then "Gogo". C.10: 80,533 words of discs at 100 % read
by both PARSeq and rapid as the same other word; 61,800 of them were the
disc's word with one or two letters more, mostly where letters touch
("te" for "the" 11,946 times, then tt, kn, it, nn). 96 % had lyrics, and
their lines matched; but every one was "read exactly" (kept as the disc
says since v1.0.73) and confirmed by other discs or a word list.

- `cdg_text._respell`: a word a letter or two short of the lyrics' word
  at its place (`text_check.short_of`) takes the lyrics' word, also when
  read exactly (`filled` "lyrics_short", confirmed by the lyrics); lines
  close to the lyrics get only this.
- `cdg_glyphs.wide_glyphs`: the usual size of a letter is its narrowest
  size seen twice at the usual height (`_narrow_usual`) - on a disc where
  "th" came more often than "t" alone, the pair was the usual "t".
- C.9 (`take_new`): a disc still complete whose words changed takes its
  new reading in `karaokecd_read` (`.json`, `.txt`, timing; the old ones
  copied to `_to_delete`); a text the owner changed is left alone.
- `tools/self_update`: a file in use (1.0.162 failed on
  `helper\install_helper.bat`, run by a helper from the share at that
  moment) is tried again for three minutes before the update gives up.
- K.1 (the owner: "K.1 is aan het afronden. Dat had zichtbaar moeten
  zijn"): before its finishing rounds it looked up the lyrics of every
  video in a process of its own for hours, telling nothing. The lookup
  says how far it is (`LYRICS_TELL`), a block "songteksten zoeken" on the
  board.
- `self_update.start_after_update`: `after_update.json` (version, tests)
  becomes the start command once that version runs.
- `test_child`: job files of children that were ended go after a day.

Included in v1.0.162:

The owner (23 November): "Zoek de 3 nog ontbrekende regels uit (49, 56,
57). Maken lokale helpers ook sleutel op de site. Als nee, moet dat wel".

The three lines, from the kept readings and tracks:
- 57 (208 s): in the reading, without a colour front, after the last sung
  line ended - taken for the end screen. A line of the same words as a sung
  line is no title or credits now (`FINISH_VERSION` "7").
- 56 (154 s): the reader saw it, but on the waiting row it stood 35 s
  without a colour front and was joined with the same line later; not
  solved here.
- 49 (120 s): not in the reading at all (the reader never saw it there);
  not solved here.

Local helpers had no key of their own: they all used the program's
`helper_key`. `Publisher.give_local_keys` (once an hour) makes a key per
registered helper of the share with the main key (`keys` on the site,
name = the computer), offered in `kt_work/relay_helpers/<computer>.json`;
`adopt_helper_config` takes it before the shared one. A key the site
revoked (three weeks unused) is made again. `HELPER_VERSION` 1.0.162.

Included in v1.0.161:

The owner: "Ja" (K.1 in the line, so the videos get the rules of
v1.0.160). A kept finish was taken over as long as its reading did not
change: `FINISH_VERSION` "6" (and `FINISH_SINCE` 1.0.161) finishes every
video again. The golden videos 31-60 were finished again on the owner's
computer with the code of 1.0.160: 11 of the 16 missing lines are back
(31: 3, 39: 2, 43: 1, 50: 1, 58: 2, 60: 3 - one more line came that the
scan did not count); their pages show them as "nieuw".

Included in v1.0.160:

The owner (23 November): "Gogo voor 1 en 2" (one pool for helpers and web
helpers; KaraFun read per block, its lines now in the middle, now at the
top), and golden set 31: "kijk eerst ontbrekende zinnen na, los op en
daarna ook 32 tm 60 nakijken hierop".

The videos 31-60 were read again every 2 s (31: every 0.5 s) and held
against our text: 16 lines on the screen were not in it, all of them a
line sung earlier and shown again; the rest was the title, a logo or one
look. K.1 took such a line, when its colour front was not seen, for the
echo of its first time anywhere in the song.

- `karafun_check.check`: an echo stands within `ECHO_NEAR_S` (6 s) of its
  sung line with the same words.
- `karafun_check.lyric_region`: every block of two lines or more that lie
  close above one another counts in the height of the region (KaraFun's
  top block was cut off as an outlier beside the middle one).
- `text_check`: a word split at a letter with an accent is joined
  ("sensu alite", accents and apostrophes left out when the letters are
  compared); a line whose letters agree for 90 % is the lyrics' line
  however its words were split (`LINE_LETTERS`).
- Relay: the rounds for the web site in the same order as for the helpers
  at home (the run that began first first, then the lightest to send),
  and 10 more per web helper (`PER_HELPER`). One window on the one line,
  not every round uploaded.
- `HELPER_VERSION` 1.0.160 (the relay module is a helper file).

Included in v1.0.159:

The owner (23 November, a photo of EDE-JS6X0J4, a web helper): the update
failed, "The folder \\10.0.0.18\Tools\KaraokeTool holds no KaraokeTool".
Since 1.0.157 the program's version and the helper version can differ;
the installers still looked for `__version__ = <helper version>` in the
program they fetched (share, folder, web copy), so no place qualified.

- `install_helper.bat` / `install_helper.sh` look for `HELPER_VERSION =
  <their version>`; `tools/helper.share_version` reads `HELPER_VERSION`
  (older programs: `__version__`).
- The web site offers the helper version (`start_publisher(...,
  HELPER_VERSION)`), and a web helper compares it with its own helper
  version: a change of the program alone is no update for them.
- `HELPER_VERSION` 1.0.159 (helper files changed).

Included in v1.0.158:

The owner (23 November): "Ga verder met bouwen. Pas installeren als de
copy actie klaar is". C.10 and E.3 ran in their own process from 07:39
(the program went from 4 GB to under 500 MB).

- `test_child.CODES` adds C.3, C.9, K.1 and K.5.
- `media_mirror.sources_of(..., clips)`: the small copies of the videos
  (`kt_data/video/clips`) go to `video_clips` on the storage;
  `Mirror.tag_relative` for files named relative to the work folder. The
  rounds of K.1 (`video_trial`, `karafun_check`) and E.3 carry where their
  copy is, and read it from the storage on a helper on the network.

Then (the owner: "Bouw eerst alle openstaande punten ... zet het in v158.
Gogo"), from the golden set and the review of K.6:

- `cdg_text.sentence_case`: every line begins with a capital, "I" is "I",
  a word the lyrics write with a capital inside a line keeps it; a disc in
  capitals (80 % of its words) gets small letters elsewhere. At the end of
  C.3/C.9 (with the lyrics) and at every save (without).
- `cdg_text.fix_look_alike`: a word nobody confirmed, no known word, that
  is exactly one known word when i, l, I and 1 are taken for one another
  ("aii" all, "glvlng" giving, "lng" ing) becomes it (`fixed`).
- Count-downs and directions ("- - - -", "4 bar", "break", "1 2 3 4") are
  instruction lines; `karaoke_text` leaves instruction lines and words out.
- `text_check.spelled_alike` / `close_word`: K.1 takes the lyrics' word
  where the screen writes it a little otherwise (likeness 0.8, four
  letters or more; British or American too: "close"), the screen's
  apostrophe stays ("evenin'"). K.6 and C.10 count another spelling as the
  text's word, not as a doubt.
- C.9 sends every disc of `karaokecd_read` it found not complete back to
  `karaokecd` with its new reading (old reading to `_to_delete`; list in
  `karaokecd_read/sent_back_c9.csv`).

Not built (needs more than code here): named program copies for Task
Manager (a venv's python.exe starts the real python as a child, so the
name does not reach the process that works), one pool for helpers and web
helpers, subtitle sites, KaraFun read per text block, golden set 31.

Included in v1.0.157:

The owner (23 November): the main program is too busy - "subprocessen";
the order is 1 the window and the stop button, 2 handing out and taking
in rounds, also for the helpers, 3 own rounds. And: tests through the
extra storage, a copy of all CDG, KaraFun and other videos there (a
backup too, new files synced), helpers on the network reach it by IP.

- `modules/test_child.py`: the tests of the queue (`CODES`: C.10, K.6,
  E.3, E.13, E.14, E.15; `config/test_child.json` overrides) run in a
  process of their own, `python -m modules.test_child job.json
  --test=<code>`. The program writes its state every second (stop, pause,
  stop after the round, stop before, local off, install waiting, resting,
  tests running); the child sends its bars, board calls, its tail, what
  it does and whether it rests, then its result (ok, paused, stopped
  early, failed). Its log lines go to the log of the day, marked with its
  code. Without the program (input closed, or 60 s silent) the child
  pauses, and ends itself and what it started 60 s later; 30 s after a
  stop what it started is ended.
- `work_queue.OwnRoundLock`: one own round at a time across the program
  and its test processes (a locked file in %TEMP% per work folder);
  `doing_now`/`resting` include the test processes.
- `modules/media_mirror.py`: the karaoke video folder (with CDs and
  KaraFun) and `_to_delete\karafun_read_videos` copied to `kt_media` on
  the storage (`home` of relay.json, or `config/media_mirror.json`), new
  and changed files only, never removing; its own process at low priority,
  at the start and an hour after each copy ended.
- Rounds of C.3, C.10 and K.6 carry where their disc or video is on the
  storage; `local_copy.fetched` on a helper on the network reads it from
  there when size and time match, else from the work folder as before
  (a storage that does not answer is skipped for 10 minutes). Web helpers
  keep the relay.

Included in v1.0.156:

The owner (19-23 November, many messages, then "lees de vorige
commentaren en gogo"); the whole list is in volgende_build.md. Built:

- `weight_order`: the rounds of the run that began first come first
  (`seq`), within a run the weight (big computers from the top, small ones
  from the bottom). C.10 had waited behind 32,000 rounds of E.3.
- E.3: `PER_KIND` 40/30/40 (the whole set was 32,206 rounds, about 25 days
  of computing); a run carried on drops the rounds it no longer asks.
- `_run_jobs.accept_here`: the program does no round of its own while
  `HEAVY_HELPERS` helpers are there (the owner's order: 1 the window and
  the stop button, 2 handing out rounds, 3 own rounds).
- `SILENT_SHOW_S` half an hour (letting a round go stays at `AWAY_S`, 3 h).
- Relay `Publisher.WEB_AHEAD` 20 (was 6), 6 per web helper (was 2).
- `_switch_watch`: BarWin10 went to and fro between the laptop's share and
  the web site five times a night ("netjes gestopt", why "switch"), idle
  in between. `SWITCH_S` 15 min (was 5) before going to the web site, and
  back only after `SWITCH_BACK_S` (15 min) of answers on end.
- `HELPER_VERSION` 1.0.156 (the helper changed).

Included in v1.0.155:

The owner (18 November): fewer helper updates ("de werkende versie mag
blijven staan ... bij een helper update de versie weer rechttrekken"); a
helper back after more than 3 hours lets its round go; no messages or
block of a helper silent for 3 hours; K.6 with the new picture timing.
"Niet veel usage meer. K.6 en de helper dingen. Gogo".

- `modules.HELPER_VERSION`: the helper's own version, raised (to the
  program's version) only when a file the helper runs itself changes -
  `tests/test_helper_files.py` holds a fingerprint of them in
  `helper/helper_files.sha` and fails until both are set. `Queue.publish`
  gives a round `helper` (the version it needs); `too_new` looks at that,
  not at the program's version (rounds bring their own code).
- `SILENT_SHOW_S` (3 h): `silent_workers`, `silent_holders`,
  `stopped_after_update` and helpers registered but never heard.
- `AWAY_S` (3 h): the beat of a round sees the wall clock jump that far
  (asleep) - the round stops and goes back without an answer
  (`helper_job_away`); answers parked longer than that are dropped.
- K.6 `moments`: just after a line appears (+0.4 s), +1.2 s, halfway and
  just before it goes; the round takes the first picture where rapid
  finds the line (`_fit` at least `FITS`), else the best.

Included in v1.0.154:

The owner (18 November, after E.3 and K.6): "e.3 alle 3 klinkt eigenlijk
nog beter, test over de hele set"; and before: "als een helper wordt
geupdate, dat het 'dos' venster ... geminimaliseerd is. De helper gui moet
ook zijn positie bewaren ..."; "gogo".

- E.3 (`ocr_experiment`): `PER_KIND` None - every video of E.2 with a
  truth; engine "together" (`video_lyrics.TogetherOcr`): rapid1, rapid3
  and PARSeq on rapid3's lines read each picture; per line of rapid1 (its
  times were best) what two read alike, else rapid1's reading at
  `UNSURE`; a line only rapid3 found counts when PARSeq reads it alike.
  A sample: 12 pictures, 4 read otherwise than rapid1 alone, 30 s.
- `tools/helper.launch_update`: the installer's window starts minimized
  without the focus (`STARTUPINFO`, `SW_SHOWMINNOACTIVE`);
  `helper_start.bat` starts it with `/min`.
- `helper_window`: place, size and minimized kept in `window.json` beside
  the helper (half a second after a move, a resize or a change of state);
  `show_in_place` puts it back when at least 100 by 50 pixels of it are on
  a screen, minimized when it was.
- K.6 review: `C:/Muziek\nakijken_taak\k6_kijken.html` (made on the
  owner's computer, not part of the program): 50 strong doubts (the
  longest words, two per video at most), three pictures each, a choice
  per word and a box for something else; "Opslaan" gives
  `k6_antwoorden.json`.

Included in v1.0.153:

The owner (17 November): "Niet alleen voor cdg doen. Ook de karafun en
overige video's", then "Gogo" on: PARSeq for the videos, measured in E.3
first, and K.6 like C.10.

- `video_lyrics.ParseqVideoOcr` (`make_ocr("parseq")`): rapid3 (else
  rapid1) finds the lines; `cut_words` cuts a line at the `words - 1`
  widest runs of columns without letters (`letter_mask`), only when that
  is clear (the next run at most 4/5 of the narrowest taken); PARSeq reads
  each word; a line it cannot cut stays rapid's; where PARSeq and rapid
  differ the line's confidence is at most `UNSURE` (0.5, below `SURE`, so
  it is looked at again on more pictures). `refine(image, readings)` does
  it for readings already made. A sample KaraFun video: 29 of 65 lines
  cut and read word by word.
- E.3 (`ocr_experiment`): "parseq" beside rapid1/rapid3/rapid3_latin, its
  rounds need "parseq". The video reader stays rapid3 until E.3 says.
- K.6 (`video_parseq_check`): every video in `karafun_read` with its
  picture and timing on the helpers (a copy each, 20 out at most); per
  line one picture halfway between appearing and being sung, read by
  rapid3 and PARSeq on rapid3's lines; the program matches each reader's
  best fitting reading to the line's words (`matched`, at least half
  alike) and counts both/one/neither/neither alike/not found.
  `parseq_k6.csv`, `parseq_k6_doubts.json`; nothing changes. The sample
  video: 119 words, 110 both right, 1 strong doubt, 7 not found, 60 s.

Included in v1.0.152:

The owner (17 November, after E.13/E.14/E.15): "PARSeq als standaard
gebruiken als die beter is, rapidocr als tweede meter, ze gaan snel dus we
kunnen gewoon beide/meerdere doen. Bouw alle 'letters'. Gogo. Test de 100%
nogmaals met PARSeq".

- `cdg.reader()`: `_Both(_Parseq, _Rapid)` ("parseq+rapidocr") where
  `onnxtr` is there, else PARSeq or rapid, tesseract last (it read none of
  E.13's words). `_Parseq` reads each word box (`word_boxes`); `_Both`
  keeps PARSeq's word and gives it rapid's confidence when rapid read the
  same, `DISAGREE_CONF` (50, below the glyph vote's 90) when not. The
  reader version stays "4": nothing is read again for it; new discs are
  read so. Rapid stays the program's own (rapid1): the newest took 233 s
  on a disc of 360 words where rapid1 and PARSeq took 34 s together. A
  sample disc: 344 of 360 words as the final text.
- (a) Windows' reader went (E.13: 16 of 173 words read, 10 of them wrong);
  the installers take `winocr` off where 1.0.150 put it.
- (b, test) C.10 (`cdg_parseq_check`): every disc in `karaokecd_read` on
  the helpers (a copy each, 100 rounds out at most, needs ocr+parseq);
  every word read again by PARSeq and rapid1: both right, one, neither,
  neither while both read the same other word. A round where a reader is
  missing fails (another computer does it). Plus per disc the twin
  answers (c). `parseq_c10.csv` and `parseq_c10_doubts.json` beside the
  discs; nothing moves. A sample disc just come to 100 %: 340 both, 6
  PARSeq only, 14 neither (all 14 read alike by both).
- (c) `counterpart_check.twin_conflicts`: per disc at 100 % the words where
  a disc of the same artist and title had two reviewers choose otherwise
  (`said_by` split out of `predict`). Counted in C.10, nothing moves.
- (d) `Table.learn_answers`: the words settled by the answers (`confirmed`
  "task...") vote for their glyphs (`LYRICS_WEIGHT`), each word once
  (`answered`, kept in `glyphs.json`); `cdg_survey.learn` calls it first.
- (e) E.14 is not used: only measured.

Included in v1.0.151:

The owner (17 November): "Let wel op dat zware taken eerst draaien en
alleen op machines die het aan kunnen. Die staan 'bovenaan'. Kleine
machines aan kleinere taken, ook klaar zetten, die werken van onder naar
boven", then "Geen rondes op prio meer, alleen gewicht. Gogo".

- `work_queue.weight_order`: the waiting rounds by weight - the mean time
  of their class over the computers (`class_weights`; a class not timed
  is the heaviest), then the memory they need (`ramN`), then the oldest.
  `Queue.claim(..., top=)`: a computer at the top takes from the heaviest
  down, the others from the lightest up. `on_top`: the faster half of the
  main lanes (`relative_speed`); extra lanes never; one alone always.
  A check addressed to the computer (`for`) still comes first there.
- Gone: `priority` of rounds (C.3 5, K.1 3, checks 10, blends and video
  widths -1; `_priority`, `PRIORITY_KINDS`, `priority_open`,
  `Smart.waits_for_priority`) and the share per run (`fair_order`,
  `FAIR_SHARE`, `claimed_runs`). A blend still waits for its parts
  (`after`). The memory rules, `too_big` and `leave` stay: a small
  computer still leaves a big round to a much faster one that is free.
- Light rounds wait anyway beside the heavy ones (the portions of K.1,
  C.3 and C.9 are of one class each); nothing else had to be put ready.
- Window: the helpers big to small (`size_order`, from `gather_helpers`).

Included in v1.0.150:

The owner (17 November): "Wat kan er nog meer gedaan worden", "Zijn er nog
andere ocr mogelijkheden", then "Bouw alles en start de tests. Gogo".

- E.13 (`ocr_together`): PARSeq (`onnxtr`, one word box at a time) and
  Windows' own reader (`winocr`, a band; its boxes back to screen pixels)
  beside the others; the rounds need "parseq" (a capability of helpers
  and the program). The installers (helper .bat/.sh, KaraokeToolGUI.bat)
  add `onnxtr[cpu]` and, on Windows, `winocr`. Checked here: rapidocr,
  rapidocr 3 and onnxtr side by side (pip check clean); PARSeq read 22 of
  22 words of a real disc right.
- E.14 (`counterpart_check`): the same song at 100 % (`*.timing.json` in
  `karaokecd_read` and `karafun_read`) as the truth: the word at the spot
  where the words around it fit, said only when every place agrees; held
  against the words two reviewers chose alike, per medium (a KaraFun video
  for a CD, or another disc) and kind of match; the open words it would
  settle counted. A first look on the owner's data (part of it): another
  disc of the same song was wrong for 48 % of what it said (728 of 772
  disagreements from twin discs - the same pictures, the same
  misreadings, at 100 % all the same); a KaraFun video 29 of 32 right by artist
  and title. Only measured.
- E.15 (`glyph_answers`): one half of the discs with answers votes in the
  glyph table (as the lyrics do), the other half is read from its glyphs
  before and after. A first look: wrong 8,082 -> 7,161, right 5,201 ->
  5,240, not known 1,736 -> 2,618 (of 15,019). Only measured.
- `open_words.second_order`: the open files with a word answered once,
  from any folder (it was: a first reviewer and no second one); written
  again after the answers are taken.

Included in v1.0.149:

The owner (17 November): "Welke woorden hebben de taken dan gelezen als er
zo weinig over gegaan" - 12,733 words of discs answered alike by two
reviewers were still open: their answers came after the disc's last pass,
and a pass that went on skipped the discs it had done. "Zorg dat het
opschiet. Tekst lezen moet toch niet al te moeilijk zijn. Gogo".

- `open_words.waiting_answers`: the names whose open words are older than
  an answer to them. `cdg_survey.settle_answers` takes those answers from
  the kept reading of the disc (nothing read again), keeps it, and moves
  what is complete now to `karaokecd_read`; `cdg_watch` runs it three
  minutes after the start and every half hour, in a thread, never beside
  C.3 or C.9. A dry run on the owner's discs: 1,680 discs, 14,179 words,
  59 discs complete.
- `cdg_survey.answered_again`: a pass of C.3 or C.9 that goes on does the
  discs answered since again.
- `Queue.withdrawn` (17 November: MiniPC3-extra2 worked on a round of C.9
  two hours after C.9 had ended): no claim, not waiting, no answer. A
  worker that sees it twice stops the round; after the round no answer,
  only its beat goes (`drop_beat`). Not on a web helper (the relay says
  "lost" itself). Beats without their round go after an hour (was a day).
- A test asked for while a run ended (16 November: K.3 for 14 new videos
  never began while E.2 hung) begins once nothing runs (`cdg_watch`, every
  minute); asked tests dropped because everything stops are logged.
- K.1 at 0 at 100 % on 17 November is no fault: the videos at 100 % had
  moved before; of the 8,003 left 507 are read, confirmed and timed but
  leave out lines of the lyrics where the video has room.

Included in v1.0.148:

The owner (17 November): "We hebben al meerdere ocr geprobeerd, maak een
test om te kijken of een combinatie van meerdere ocr op een paar bestanden
waar ondertussen een oplossing voor is, eigen fouten/onduidelijkheden kan
opvangen". "Gogo".

- E.13 (`modules/ocr_together.py`): the truth is the words of the discs two
  reviewers chose alike (`open_words.answers`, votes >= 2); of 40 discs
  (15 words each at most, the same every time) a round per disc on the
  helpers reads every such word on its band again with rapid1, rapid3,
  rapid3_latin and tesseract (where it is there), beside the disc's own
  glyph reading. `combine`: majority, at least two alike, all alike, the
  glyphs plus one more reader. The report: per reader and per way the words,
  how often it says something ("sure"), right and wrong - of use for 100 %
  only when wrong among sure is (nearly) nothing.

Included in v1.0.147:

The owner (16-17 November): "Als er een nieuwe versie wordt gedetecteerd,
mag er op geen enkele baan meer werk aangenomen worden tot na de
installatie"; web helpers start no extra lanes; and "Gebruikersversie voor
de website. Met een wat kortere sleutel achter de ?. Alleen voor webhelper
installatie". "gogo".

- The lane that sees a new version sets `update_seen.flag` in the helper's
  folder; every lane asks it before each claim (`hold_check` of
  `work_queue.work`) and the supervisor starts no extra lanes (those there
  end). The flag goes at the start after the installation.
- A web helper gets the grower too (`_grower`; the rounds waiting on the
  site are fetched into its own jobs folder).
- The web site: a users' link with a code of 12 characters (`invite.json`,
  made on the main page, shown once; a new one ends the old). The code opens
  only `invite_page` - a name, Windows or Linux and the download of an
  installer with a key of its own (`helper_download`); every API action is
  not found for it.

Included in v1.0.146:

The owner (16 November, a photo of web helper EDE-JS6X0J4): every web
helper fell over with "RelayQueue.claim() got an unexpected keyword
argument 'stretch'" - the stretch claim of v1.0.140 - and stopped after
too many falls. `RelayQueue.claim` takes `stretch` and passes it on; a test
holds every method `RelayQueue` overrides to the queue's own arguments.

Included in v1.0.145:

The owner (16 November): the tasks refused the whole texts (12 of 38
refusals); "Vergeet codex en copilot voorlopig. We moeten hier een manier
verzinnen om het toch voor elkaar te krijgen", and helpers that stop or are
removed are reported back. "Gogo".

- No whole texts: `open_words.cd_open` returns the words only; a disc
  without lyrics also gives each word that is read but not `proven`
  (lyrics, the reviewers, learned, or `second` - the text reader read it
  alike, marked by `cdg_survey.mark_second_reading`); such a disc is
  complete when every word is proven. A video without lyrics is not
  complete any more. `whole`, `whole_ok` and the suggestions (with the
  glyph check in `cd_settle`, and its `table`) went.
- E.3 of 15 November (rapid3: 11 % faster, spaces right 94 against 90 %,
  as many words and starts on time): `video_lyrics.video_ocr` reads videos
  with the newest reader where it is there.
- E.5 went (0 of 19 YouTube subtitles fitted), with the private part
  `karaoke_subtitles`. E.8 stays: `best_separation` takes the better of
  Demucs and the difference per song (the difference won 12 of 23).
- A helper removed says so first: `Queue.say_removed` (share) or the web
  site's `leave` with the computer's name (registration away, a status
  "removed"); the program forgets it at once (`forget_removed`,
  `log_helpers_removed`). On Linux a helper stopped by the system
  (SIGTERM) still says it stopped.

Included in v1.0.144:

The owner (15 November): a laptop that lies in pieces was still reported as
"registered at the installation, never heard since"; "Na een week als
'verloren' beschouwen en data verwijderen. Als ze terugkomen weer opnieuw
neerzetten (weblinks 3 weken, dan weg inclusief sleutel)", and a web helper
installed again only gets its new key, the rest stays.

- `Queue.lost_helpers` / `forget_lost`: a computer not heard of for
  `LOST_S` (7 days; through the web site `LOST_WEB_S`, 21 days) - its newest
  status, else its registration's "at" - is lost: registration, statuses
  and its times in the speeds go, logged once (`log_helpers_lost`); looked
  for at most once an hour from `silent_workers`. A first status brings it
  back.
- The relay's registrations older than `LOST_WEB_S` are not taken over.
- The web site: `sweep_lost_keys` (at most once an hour, when the main
  computer asks) revokes the keys not used for 21 days; the installers of
  the site set only the new key and start the helper again when a helper
  is installed already.

Included in v1.0.143:

The answers of 15 November: of the open words of the discs 42,611 have one
answer, 4,568 two alike. `open_words.both_read`: a disc's word one reviewer
chose, where the disc's letters and the text reader read that same word, is
settled (`confirmed` "task_read") - two machine readings of the disc made
apart from each other and a reviewer. The owner (15 November): W.1 can go -
the check, its rounds, its texts and `relay_only` with `Queue.via_relay`.

Included in v1.0.142:

After the rule of two, C.9 found 1386 discs still complete; most open words
have one answer. The owner (14 November): second reviews matter for a
reliable 100 %. `open_words.second_order` lists the files answered once
(answers, answers_haiku) and not yet a second time (answers_haiku2, Codex,
Copilot), fewest open words first; `write_second_order` writes it as
`_tweede_volgorde.txt` beside the open files whenever the rules are counted
again, for the second reviewers to work through from the top.

Included in v1.0.141:

The owner (14 November): Codex stops soon; "je mag best strenger tegen je
taken zijn". The tasks and Codex agreed on 91% of 5,931 words, so one
answer alone is no longer enough:

- `open_words.agreed`: a word is settled only when two reviewers chose it
  alike (`AGREE_LEAST` 2; `answers()` counts the votes over all answer
  folders), or one did and a learned rule chooses the same.
- `answers_haiku2` joins `ANSWER_FOLDERS`: tasks 4-7 are second reviewers
  of files tasks 1-3 answered, without looking at those answers.
- E.7: a video more than `FAR_SHIFT_S` (10 s) off is another version and
  is not measured (Killers -86 s, Amy +28 s).

Included in v1.0.140:

The owner (14 November): "laat als er niets anders te doen is, de pc's die
eigenlijk niet zijn goedgekeurd (voor geheugen) toch meedoen. Als het niet
lukt kan een wel goedgekeurde het aan het einde ook/nogmaals doen", and
the approved ones spread over those rounds - one each first, then a
second twin each. "gogo".

- `Queue.claim(stretch=True)`: the memory need left out; the claim is
  marked `stretch`. A worker with nothing it is approved for asks that
  (`STRETCH`). When the round fails on memory it goes back with a bigger
  need (as since 1.0.134), and this worker does not take it again.
- `claim_twin`: rounds with the fewest twins first, stretched rounds
  before the others, then the longest running; a stretched round is
  always worth a twin.
- Memory: one round of E.7 that held 7.3 GB made every round of it ask
  10 GB. `note_peak` keeps the last `PEAKS_KEPT` (30) peaks per class
  (`memory_recent.json`); `Queue.peaks` takes the `PEAK_SHARE` (90 %)
  share of them once there are `PEAKS_LEAST` (5), else the most.
- C.3: discs "(No Graphics)" show no text (0 words read, every line
  missing - the lowest of the list); left out and said
  (`cdg_survey.NO_GRAPHICS`).

Included in v1.0.139:

- E.7 of 13 November stopped early: 12 rounds in a row "FileNotFoundError:
  [WinError 3]". C.8, ending meanwhile, cleared the folders under
  `files/alone` that it shares with E.7 (and C.1): `Queue.referenced`
  only knew rounds by their "mix", and these name a "folder". Now a
  round's folder counts too (`_from_files`), and `_clear_files` leaves a
  folder alone that was touched in the last `CLEAR_AFTER_S` (12 h) - a
  test may still have rounds of it to put out.

Included in v1.0.138:

The owner (13 November): a second scheduled task on Haiku (on the 100
fixed files it chose 1149 of 1425 words, 98 % alike with the first task
and 94 % with Codex where both chose); the two tasks share the work (the
first from the oldest, the second from the newest). "gogo".

- `open_words.ANSWER_FOLDERS` reads `answers_haiku` too. A word is still
  taken when one folder answered it and none differently: the two tasks
  do different files, so a rule of two alike would leave most of their
  work unused.
- The window stood still 28 times for 5 to 13 s: `test_board.known_duration`
  read the history of every test for every estimate (now kept
  `KNOWN_KEEP_S`, 10 minutes), and `remote_start.look` read and wrote
  its files on a busy disk (the status now in a thread of its own,
  `write_status`; the window waits `STATUS_WAIT_S` at most).
- QQ Music refused 318 of 525 videos in E.4 ("HTTP Error 500"): a pause
  of `QQ_PAUSE_S` (3 s) before every question and one more try after
  `QQ_AGAIN_S` (20 s) when it refuses (`_qq_json`).

Included in v1.0.137:

The owner (13 November) runs Codex beside the scheduled task: on 100
fixed files it chose a word for 1246 of 1425, every one among those
offered, and agreed with the task on 143 of the 146 words both answered.
"Doe maar" to taking its answers.

- `open_words.ANSWER_FOLDERS`: `answers` (the task), `answers_codex`,
  `answers_copilot`. `answers` merges them: a word answered in one
  folder, or alike in several, is taken; answered differently it stays
  open (`differ`). A whole text is right only when one said so and none
  said otherwise. `count_answers` counts every folder for what is
  learned (the others by folder and name).

Included in v1.0.136:

The owner (13 November): "Testen zijn klaar E.4 staat te wachten maar
doet niets. Haal de resultaten op, lees de logs, analyseer en verzin
verbeteringen. Bouw en installeer. gogo".

- E.4 did not stand still: it asked every source for all 8000 KaraFun
  videos, about one a minute, with its progress at 0 %. Now
  `sample_videos`: every video that is no KaraFun video and at most
  `KARAFUN_MOST` (300) KaraFun videos, spread; the progress is shown.
  What it asked before stays kept, so it does not ask again.
- E.4 so far (3842 videos asked): QQ Music had a timed text for 3681,
  YouTube Music for 3629, LRCLIB for 3521, NetEase for 3037, Kugou for
  59. Kugou went. QQ Music and YouTube Music are two more lyrics sites
  (`private/lyrics_sites`: `qqmusic`, `ytmusic`, on by default, switched
  off in the settings like any site): their timed text without the
  times and without the service's own lines (`parse_timed`). A finder
  may give the text itself (`lyrics_fetch.Text`) instead of a page.
- The pool's processes: the crash log held 22174 lines "child pid" and 7
  real crashes - access violations in numba under librosa's onset
  detection while processes started beside each other. Every process now
  compiles into a numba cache of its own (`_own_numba_cache`, old ones go
  after two days) and writes no line when it starts.
- The owner (12 November), the Linux installer for a normal Linux
  computer (the live CD ran out of memory): curl comes with ffmpeg; not
  with sudo; no cache of uv; no Qt and no pytest
  (`requirements_linux.txt`); the Whisper model comes with the first
  round; at least 7 GB of memory and about 10 GB on disk, checked first.
- The owner: "Zet een minimale waarde voor alle helpers van 7GB
  geheugen". `tools/helper.py` `MIN_RAM_GB` (7.0): a smaller computer
  says so and takes no work, on Windows and Linux.

Included in v1.0.135:

- The owner: a helper on a laptop with Ubuntu (26.10, live CD), "een
  simpele versie, zonder geheugen checks en windows specifieke items",
  "liefst via website". The web site's page offers a Linux installer
  beside the Windows one (`installer_sh`: the key, the program fetched
  in pieces and checked by its SHA-256 with python3, then
  `helper/install_helper.sh`). That one: ffmpeg through apt (sudo once),
  Python 3.13 through uv, the processor's PyTorch, the requirements,
  WhisperX, Demucs, the text reader, and a systemd user service running
  `tools/helper.py --headless --lanes cpu` (`headless`: the window's
  session without a window). An update from the web site runs the Linux
  installer through `systemd-run` (`_launch_linux_update`), outside the
  service it restarts. No Roformer, no card, no extra lanes, no memory
  checks. Tried here from the page to a helper waiting on the site (the
  PyTorch index cannot be reached from here).
- The owner: "Helper verwijderen daar moet ook de sleutel registratie
  opheffen op/via de site". The site's action `leave` revokes the key of
  the helper that asks (`Client.leave`); `leave_web` calls it when a
  helper with a key of its own (installed from the site, `always`) is
  removed - on Windows from `remove_helper`, on Linux from
  `install_helper.sh /remove`, which also stops and removes the service
  and the helper's folder. The helpers of the share share one key and
  never revoke it.

Included in v1.0.134:

The owner (12 November), after the report of the tests of 11 November:
"gogo ... Als Megalobiz weggaat, kijk of je nog alternatieven hebt die
wel werken, meer is beter daar".

- E.11: reading only the pictures that changed gave the same lines as
  every picture, with 17 % fewer looks and 15 % less time.
  `video_lyrics.sight_changed` is now how `read_video` reads;
  `sight_with`, `TRICKS`, the mask and the stitch went, and with them
  E.11 (`modules/reader_tricks.py`) and its texts.
- E.7: the internet text and the video text together was 24 % on time
  against 51 % and 52 % alone; `combine_texts` and the text "combined"
  went.
- E.4 (`private/synced_sources`): Megalobiz went (nothing found, 15
  errors). Asked besides, without account or cookie: Kugou
  (`lyrics.kugou.com`), QQ Music (`c.y.qq.com`) and YouTube Music
  (`ytmusicapi`, not signed in, installed the first time). A candidate
  counts only when its length is within `DURATION_S` of the song's.
  Not tried from here (the cloud cannot reach them); E.4 is the trial.
- `work_queue`: a round that failed on running out of memory
  (`memory_fault`: 20 rounds of 1.5.14 on "mkl_malloc") counts as
  crashed (another computer, more memory); one that failed on the
  network (`passing_fault`, now also a model download that failed and a
  name that did not resolve) goes back in the line, counted as a try,
  and the helper waits `PASSING_WAIT_S` (60 s).
- The owner: "hoe het is opgelost ergens doorgeven zodat het ... in het
  programma kan komen". `open_words.count_answers` counts every answer
  of the scheduled task once in `nakijken_taak/learned.json`, by the
  words offered then (`rule_key`); `rules_of` makes a rule of offered
  words answered the same way at least `LEARN_LEAST` (20) times and in
  `LEARN_SHARE` (99 %) of their answers; `learned` counts again every 10
  minutes. `cd_settle`/`video_settle` settle a word without an answer by
  such a rule (confirmed "learned"), so it no longer goes to the task.
  Of the first 2000 answers 10 sets of offered words met that; the task
  now writes a reason per answer ("how") and `answers/_werkwijze.csv`,
  `answers/_lessen.md` for the rules that need more than the words.
- C.8: 10 discs failed on "WinError 2" - those C.3 had not read yet,
  read again on the main computer. `cdg_truth.read_disc(fresh=False)`
  takes only what C.3 kept (`NotReadYet` else, "next time along"); a
  disc C.3 moved meanwhile is looked for among the discs read.

Included in v1.0.133:

The owner (11 November): "De '3 modellen samen' variant van 1.5.14
crashed te vaak. Haal die er maar uit".

- `separation_trial.WAYS`: `roformer_karaoke_trio` went, and with it
  `BIG_WAYS` (only it needed 24 GB) and its text. 1.5.14 carried on with
  the newest code takes its waiting rounds back (`drop_unwanted`).
  `KARAOKE_TRIO` stays for the card profile of 1.5.18.
- The owner: "1.5.18, als de test dan maar over iets kleins gaat dat het
  niet te lang duurt". `diagnose.card_tasks`: the three models on
  `TRIO_SECONDS` (15 s) of sound, not the minute of the other tasks.

Included in v1.0.132:

The owner (11 November): "tijd inschatting gaat bij helpers nog niet
zo als ik bedoelde. Na de eerste keer een taak (C.8 op Pav) te hebben
gedaan zou er al een inschatting voor de tweede moeten kunnen komen. Ook
bij de eerste keer een soort taak hebben we nu genoeg voorbeelden".
`speeds.json` had no round of `alone:cdg` at all: a round's time was
counted when its test took the answer, and C.8 was not running - its
rounds were done by the helpers from the line, the answers waited.

- `Queue.note_done_speeds` (from `gui.gather_helpers`, once a minute):
  the time of every answer in `done`; `note_speed(job_id=)` with
  `speeds_noted.json` (`NOTED_KEPT` 5000) counts each round once.
- `estimate`: a computer nothing is known of takes the middle time of
  the others; a kind of round nobody did takes its family (`_family`,
  "alone:cdg" -> "alone:*"), this computer's own first.

The owner (11 November): "extra banen op helpers nemen zware taken aan.
Daarom loopt K.1 uit omdat die taken dan niet worden opgepakt". Pav's
extra lanes did `sep:roformer_karaoke_trio`: a kind measured at less
than 30 % processor counted as light, and a separation on the graphics
card leaves the processor at 19 %.

- `extra_lanes.light_classes`: never a kind of `HEAVY_PREFIXES`, now with
  "mus:" (the music separations).

Included in v1.0.131:

The owner (11 November): "Is K.1 nog ergens op aan het wachten, of is
het in het hoofdprogramma zelf bezig. Het is niet duidelijk in de GUI ...
graag kijken, fixen en zorg dat dingen duidelijker en beter worden
weergegeven". K.1 #149 read its last video at 04:16 and then stood still:
no round of it waiting or out, the program idle. Its feed ended only when
"out" was not above "in"; a round fed twice (the rounds taken back at the
start come back in portions, and `take_feed` skips a round it already
has) was answered once, so the feed never ended. The window showed
"0 uitgedeeld (er komen nog rondes bij)".

- `karafun_check.run`, `cdg_survey.run`, `cdg_videos.run`: the feed ends
  when the copies are all made; the queue waits for what is still out.
- `work_queue.handing_out_text` (`DOING_LOOK_S` 5 s): what waits for a
  computer, what a helper has (per computer), what this program does, or
  that the test has to put new rounds out (`doing_waits_for_test`) or is
  finishing (`doing_rounds_done`). The helper chip of this program shows
  the whole line (160 characters) and has it in its tooltip.

Included in v1.0.130:

The owner (10 November): "Loop alle code na. kijk of dingen beter,
sneller, robuuster kunnen. Bekijk alle tests ... verzin wat er kan worden
gedaan om de cdg's en karafun video's betrouwbaar naar 100% te krijgen"
and then "Doe alles". The review is in `volgende_build.md` (10 November);
this version holds what could be done at once.

Quicker and sturdier (the watch logged 54 stalls of the window on 10
November):

- `test_panel.Steps._guess`: sums per kind of round, no
  `statistics.mean` over every round (38 of the stalls).
- `Queue._tidy_leftovers`: once an hour per folder (`_TIDIED`); the
  guard was kept on the object and `queue_for` makes a new one each time.
- `text_check._key`: the import out of the call.
- `gui_watchdog`: eight calls of a busy thread, not three.
- K.1: the program takes a reading round only for a video measured
  before (`adopt_tracks`), unless no helper can read; a whole reading
  held K.1 and an update for three quarters of an hour.

Reliable 100 %:

- `video_lyrics.voted_text`: the reading of a line seen in several
  pictures - the most common one when it has more than half, else a vote
  per word among the readings with the usual count of words (new
  readings only; kept measurements hold the old choice).
- The reader's corrections of words are gone (`corrected`,
  `ReaderSettings.corrections`, `karafun_check.learn_pairs`,
  `language_packs.safe_corrections`, the learning in
  `video_learning.learn_words`): learned in one language they spoiled
  another. `READ_VERSION` "3": every video judged again.
- `cdg_survey.mark_second_reading`: a disc's word that the lyrics do not
  confirm counts only when the text reader read the same letters there
  (`ocr_differs`). On 41 discs the reader read 6.6 % of the words the
  lyrics confirm otherwise, so it is asked only where the lyrics say
  nothing.
- `karafun_recheck` (K.5): the finished videos against their lyrics
  again, faults per thousand words; C.9 has the columns `differs` and
  `ocr_differs`.

Gone (the owner: what is superfluous goes): C.2 (the sample; C.3 reads
all) and E.12 (`pitch_trial`, no truth to hold it against). C.5, C.6,
E.1-E.3 and E.5 share code with tests that stay - a next version.

Added before it was installed (the owner, 10 November: "Als bij lezen
vaak samengesmolten letter zitten ... Linker helft letter proberen aan
linkerkant", "na het splitsen moet wat overblijft naar de scheduled
task", "bij geen songtekst mag de task best wat meer doen ... anders aan
de 'duurdere' chat doorgeven via bestand"):

- `cdg_glyphs.peel`, `split_wide`, `letter_library`, `word_by_split`: a
  glyph far wider than its letter, or not known at all, is laid out from
  left to right with the disc's own certain letters, pixel for pixel (the
  column where two letters meet left free); one way only: those are its
  letters. Halves of letters were tried first: 27 of 37 right, wrong
  where two letters share a half ("n" and "h"). Whole letters, on 3200
  discs of `karaokecd_read`: of 24103 words read shorter than the lyrics'
  word 68 % became that word, 21 % could not be split, 7 % are the disc's
  own word, 0.7 % came out otherwise (mostly "I"/"l" or the lyrics'
  spelling). `mark_short_words` asks `word_by_split` first
  (`short_split`): on 41 discs 208 of 260 short words.
- `open_words`: beside the program's folder `nakijken_taak\open` (per
  disc or video the words not read for certain, each with its line and
  the answers offered; a disc or video without lyrics whole) and
  `nakijken_taak\antwoord` (written by the scheduled task, or by the
  chat for what the task passed on in `for_chat`). An answer is taken
  only when it is one of the answers offered, or - a suggestion, on a
  disc - when the glyphs spell it; such a word is confirmed by `task`.
  `cdg_survey.with_task` (C.3 and C.9) and `karafun_check.with_task`
  (K.1) take the answers, count again and write what is still open; no
  lyrics: complete when the task judged the whole text (`whole_ok`).
  `FINISH_VERSION` "5" (`covered_enough` kept).

Not in this version: cleaning the glyph table, comparing the same song
from two sources, the set checked by hand, the tests that only look at
source text, and transcription/timing (they need measuring on the
helpers first).

Included in v1.0.129:

The owner (10 November): "Barwin10 stond stil, op werk te wachten. Ik had
daar roformer uitgezet (staat nu weer aan). Zorg dat helpers minder snel
worden uitgesloten". From v1.0.105 one failed or crashed round shut a
computer (all its lanes) out of that kind of round in the test, for three
hours (v1.0.113).

- `Queue.SHUT_OUT_AFTER` 3: the exclusion file counts the faults
  (`count`), `excluded` holds only those at 3; the helper's own `bad`
  counts too. `EXCLUDE_KEEP_S` one hour.
- `Queue.forgive`: a helper that starts is shut out of nothing.

The owner (10 November): "MainPC heeft Windows update reboot nodig ...
programma uitzetten na huidige. Tests laten hervatten na mijn handmatige
start". `remote_start.close_when_done`: `close.json` asks "stop after the
current round" once and closes the window when nothing runs any more; the
paused tests go on at the next start (`close.done.json`).

Included in v1.0.128:

The owner (10 November): "Gaat het goed met K.1? Ik zie taken dubbel gaan
en af en toe vastlopen". K.1 #149 (reading) waited from 09:53 to the
restart at 12:56 on the program's own round of one video (INXS -
Disappear, rounds before it took 3-12 s); nothing was out for the
helpers meanwhile. K.1 twice: #146 is K.1's finishing run, begun under
1.0.123, with 707 answers judged by the rules before v1.0.126.

- `work_queue`: `own_hang_s` (`OWN_HANG_TIMES` 10 times the expected
  time, at least `OWN_HANG_LEAST_S` 30 min): the program's own round
  goes back (`release`, not taken here again), `say_where` logs its
  thread's stack.
- `work_queue.run_version(..., least=)`: an open run of a version before
  ``least`` is given up like "measure again" (`log_run_too_old`); K.1's
  finishing with `FINISH_SINCE` "1.0.126".

Included in v1.0.127:

The owner (10 November): "Ede-J is nu remote via web, maar heeft geen
werk". The relay woke at 07:16 for the web helper and had not finished
its first look a quarter of an hour later (the watch: `payload_files` ->
`resolve`): 1.5.14 had just put about 235 rounds out, and every string of
every payload was looked up as a path, each new round weighed (its files
summed) in one look.

- `Publisher.payload_files`: only paths in the queue (no names, other
  drives or network paths).
- `Publisher.choose(..., can)`, `web_can`: only rounds whose `needs` a
  web helper there has; at most `WEIGH_PER_LOOK` (40) new rounds weighed
  per look, the sizes kept.
- `cdg_watch.act`: the log names the tests it asks (the KaraFun
  download's K.3 was logged as "Nieuwe karaoke-CD's gevonden ... C.3").

Included in v1.0.126:

The owner (9 November, later): "Dit is een serieuze fout. Deze hadden
nooit op 100% mogen komen ... Voorlopig geen karafun video's meer
weghalen als ze naar 100% gaan, maar ernaast bewaren ... 100% moet
betrouwbaar zijn." Of the 933 videos at 100 %, 890 failed against their
lyrics: 145 had no lyrics, 745 a word where the lyrics have another
("che" for "the" 3274 times, "nee" 424, "now" for "know" 343, "tot" for
"got" 266, "lief" for "life" 176). Their text, timing and sound went to
`karafun_read\_teruggezet_20261109`, out of the ledger; 835 of their
videos were still in `_to_delete\karafun_read_videos` and went back to
`karafun`, the other 55 out of the download archive and the download
asked.

- `text_check.differing`, `same_spelling`: a word where the lyrics have
  another one for one, not the same word written another way.
- K.1 (`check`): such a word is not confirmed (`differs`, in the review);
  complete only against lyrics (`reference_lines`). `FINISH_VERSION` "4":
  every video finished again.
- C.3 (`mark_short_words`): the same for a word confirmed by anything
  but the lyrics; complete only with lyrics (`reference`).
- `remember_and_keep`: a video at 100 % stays beside its text, timing and
  sound in `karafun_read` (a better one replacing it takes it along to
  `_to_delete`).

Included in v1.0.125:

The owner (9 November): "test c.3 ook nog eens op de al 100% cdg's of er
geen fouten zijn ingeslopen of over het hoofd zijn gezien bij het
goedkeuren. De 100% wel op hun plek houden, registreren"; then "Alle 3
... Zorg wel dat c.3 zoveel mogelijk (eerst) zelf doet. Check of K.1 niet
hetzelfde doet".

The kept readings of the 6405 discs in `karaokecd_read` held against
their lyrics: in 3722 a word lacked a letter the lyrics have ("te" 684,
"litle" 412, "beter" 360, "let" for "left" 298, "gota" 284, "tat" 149,
"kow" 136, "dow" 62), confirmed by other discs (27947 such words) or a
word list (23130). The letters are in the picture ("dow" is as wide as
four letters): two letters that touch are one glyph, learned as one
letter. KaraFun videos at 100 % (932, 788 with lyrics): 2133 of 147255
words, in 554 videos ("nee" 167, "com" 165, "now" for "know" 365).

- `cdg_glyphs.wide_glyphs` (`WIDE_SHARE` 1.6 times the width the letter
  mostly has on the disc, at its height; not hand-checked characters):
  not known while the disc is finished - the word is filled from the
  lyrics as an unknown glyph of two letters. 41 discs: 433 words became
  the lyrics' word, 53 open, 2 worse.
- `cdg_survey.mark_short_words`, `text_check.short_of`: a word confirmed
  by anything but the lyrics and short of the lyrics' word at its place
  is that word when its width fits those letters, else open
  (`short_of`).
- `text_check.correct_words`: a word only the word list knows, short of
  the lyrics' word in the best fitting line, becomes it (`short`) - K.1.
- `cdg_recheck` (C.9): every disc in `karaokecd_read` finished again on
  the helpers, nothing moved; the new reading in
  `karaokecd_read/nacontrole`, a row per disc in `nacontrole_c9.csv`.
  `finish_on_helpers(sources=)`; `withdraw_finish_rounds` takes only its
  own pass's rounds out of the line.
- `karafun_check.read_print`: with the corrections the reader uses
  (`safe_corrections`) - every K.1 video read with "the" -> "che" is
  judged again from its kept measurements (the videos at 100 % are gone
  from the share; only their text and timing are left).

Included in v1.0.124:

The owner (9 November): the download was started by hand, but he saw
little of it. It ran from 08:58 to 09:14: 34 new videos found, fetched
and placed, 10242 skipped (10084 in the archive, 91 here already, 32 as
a CD, 15 another language, 15 read already), and K.3 began on the 34 -
only lines in the log. `karafun_download.summary` keeps what a round
brought in `config\karafun_download.json` (`result`); the settings show
it under the next and the last time (`summary_text`).

The owner (9 November): "Vanaf nu pas dubbelen weghalen als er een 100%
versie bestaat. Als het een betere kwaliteit is moet het eerst naar 100%
voordat er wordt vervangen."

- `karafun_download.put_in_place`: a fetched video of a name that is
  taken stays beside it as "<name> (2)" (exactly the same file still goes
  aside); `better`, `k1_busy` and the holding in `wachtrij` went.
- `karafun_check.twin_base`, `quality` (height, bitrate, size),
  `settle_twins`: a video at 100 % takes the song's name; the other
  videos of the song go to `_to_delete` (`karafun_twins`) when worse, a
  better one stays marked (`mark_replace`) and replaces it at 100 %. Two
  at 100 %: the better stays; quality not known: both stay.
- `cdg_done.twin_base`, `settle_others`: the same for discs ("(2)", the
  bigger disc is the better).

Analysis of the tests of 9 November and the owner's answers:

- K.3 finished under K.1's code and closed K.1's finishing run while K.1
  still handed it out (1202 rounds taken out of the line, 707 put back):
  `finish_on_helpers(..., code)`; `_run_over` - a run going on in this
  program is never over.
- The window hung while C.3 finished: `unknown_pieces.keep` read and
  wrote the whole ledger per disc; now kept in memory (`SAVE_S` 60 s,
  `flush` at the report and at exit). The watch leaves sleeping threads
  out of "other work".
- C.3 (1769 discs with three open words or fewer): `mark_line_evidence` -
  an exact word in a line the lyrics hold is confirmed by the line; signs
  without a letter in a line the lyrics do not hold are no sung words
  (`sign`); an unknown glyph guessed to the lyrics' word counts like a
  twin. Counted on the discs of 9 November: about 530 more complete.
- E.11 (9 videos, "change" equal but on 4 videos a little worse): 24
  videos, half of them KaraFun's moving backgrounds, and per way how many
  videos it did worse on (`worse_than`) - taken over only at 0.
- E.10 (no clear winner for Dutch; the owner: first measure the word
  times): own Dutch songs carry `line_truth.json`, the original's lines
  with the hand timing's line starts brought back over the coupling.

The owner (9 November): the coloured words keep to a part of the
picture; a window could prevent wrong reports - test on 50 videos.
There was none (the reader reads the whole picture, only per line its
box). 50 K.1 videos with lyrics: 252 lines without a colour front were
reported (911 words) after the screens and echoes; 23 of them stood
outside the part where the lines with a front stand (credits that come
with the first line, KaraFun marks, words of a moving background), none
sung; 5 more were only a singer's name (duets).

- `karafun_check.lyric_region` (the lines with a front of two words or
  more, outer 2% left out, widened by half a line), `outside`,
  `is_singer`: such lines count as screens. Not in a line-timed video.
- Found on the way: the reader's corrections learned from K.1
  (`learn_pairs`) held for every video: "the" -> "che", "and" -> "und",
  "one" -> "une", "this" -> "thuis" (Italian, German, French, Dutch
  songs) - in 45 of the 50 videos, 986 of 13808 words read.
  `language_packs.safe_corrections`: a correction whose wrong word is a
  word of any word list here, or that has two answers, is not used (of
  the 1191 learned: 461 a real word, 172 with two answers; 686 stay);
  `settings_from` and `learn_pairs` use it.

Included in v1.0.123:

The owner (9 November): "Zowiezo de oude code niet bij de tests laten
staan". Open runs on record: E.10 #123 (code of 1.0.119), C.3 #136
(1.0.120), K.1 #138 (1.0.121) - since v1.0.115 a run carried on with the
code it began with, so E.10 would have measured the English discs again.

- `_run_jobs`: a run carried on publishes the newest code and takes it
  (`log_run_newest_code`); its version - the key of what it measured -
  stays.

Included in v1.0.122:

The owner (9 November): "E.10 verbeteren. Alleen op Nederlandse liedjes.
En zorgen dat ze ook opgepakt worden, het stopte na een tijdje. Kijk de
rest van de openstaande tests ook na, zorg dat ze doorlopen."

- E.10: the English karaoke CDs and the own songs with a timing of their
  original words went; up to 10 own Dutch songs (`DUTCH_SONGS`) and the
  Dutch originals of E.7, by their lyrics. Only the murmel rounds carry
  `for: HOSTS`; Whisper's go to every helper.
- 6 November: E.10 was paused (the program stopped after its round) with
  14 rounds to do; C.3 and K.1 were started after and the record of
  E.10 was written over. `test_panel.paused_actions`: `_start_tests`
  puts the tests a pause left after the ones started.
- 4 November: E.10 stopped "no computer left" when its three computers
  were shut out of murmel for a while. `STRAND_WAIT_S`: a test stops on
  that only when it lasts longer than a shut-out (3 h) lasts.
- 1.5.14: the karaoke trio "crashed 3 times" on the same five songs on
  8 GB computers. `Queue.mark_more_ram`: a round whose process died on
  a computer below `MORE_RAM_BELOW_GB` 16 GB asks for the next memory
  size up (`ram_over`, kept in the round, used by `with_ram_need`).

Included in v1.0.121:

The owner (9 November): the web helper's update looked only at the local
address ("Hij moet beide proberen. Eerst lokale adres, daarna webadres");
"Loop alle logs na" and analyse every test; "kijken of er echt
verkleuring is"; songs without lyrics - "kijk met een steekproef of jij
ze wel kan vinden" - and what the CSV files show.

- `install_helper.bat`: the program of this version from the first place
  that has it: share.txt, the installer's folder, "/update <folder>",
  web_src (fetched with `helper.py --fetch-web` when missing); share.txt
  keeps the laptop's address. `launch_update` names the source.
- K.1, 1161 videos "without lyrics": 815 had lyrics that did not fit
  (`wrong_lyrics`); of a sample of 400, 168 had a site text that fitted,
  161 of them the one the comparison dropped. `_other_lyrics` now tries
  every site text (`sites`, sent along by `lyrics_along`), the search
  variants, a search by the title (with the singer in brackets) and by
  the video's first sung lines; another artist's lyrics only from
  `ELSEWHERE_FITS` 50 % coverage. Tried offline on 80 videos: 37 of the
  57 with a cached text found one (median coverage 73 %).
- `video_lyrics.rescued_curve` / `scattered_out`: arrivals of one picture
  scattered over the line (a flash of a moving background) are left out;
  such a front counts only when it went through `RESCUE_COVER` 35 % of
  the letter columns. 14 KaraFun videos: front lines 777 -> 1083; E.1
  unchanged or better; videos without colour stay without.
- `karafun_check`: a video with fronts in under `LINE_VIDEO_SHARE` 10 % of
  its lines is timed by its lines (`line_times`), column `timing`.
  READ_VERSION 2 (judged again from the kept measurements), FINISH 3.
- C.3: `is_read` - punctuation at the start of an exact word, and a twin
  (I/l) word confirmed by the lyrics, count as read (about 3600 words and
  340 discs); an inner "?" of an exact word is tried as an apostrophe.
- `cdg_done.settle_twin`: a disc at 100 % of a taken name - the same or
  smaller one to `_to_delete\\karaokecd_twins`, a bigger one replaces.
- `gui_watchdog.others_busy`, `work_queue.passing_fault`,
  `lyrics_fetch.SLUG_MAX`.

Included in v1.0.120:

The owner (9 November): "Analyseer en maak verbeteringen om meer naar
100% te brengen", the KaraFun song list out of the settings (with its
files) and the download in its place, and "1.5.18 zit vast ... zorg dat
dat soort dingen niet nog eens gebeurd".

- C.3 regression: 776 discs fitted their lyrics about 36 points less
  than on 5 November. The glyph table drifted: `remember_words` ran in
  `keep`, `finish_song` and every pass, so word counts grew with every
  pass, and `learn` voted from lyrics of another song. Now a word counts
  once per disc (`remember_words` with a set), `final_pass` starts the
  counts afresh (`forget_words`) and counts each kept disc once, and
  `learn` teaches nothing below `OTHER_SONG`.
- `SEARCH_FITS` 50: a song found by the disc's own lines
  (`search_by_text`, in `lyrics_for` and `best_lyrics`) only when the
  disc fits it (5 November: 185 of 298 such finds were another song).
- Statuses `version` (60-70 % fit: repeats, other verses) and `no_text`
  (discs "(No Graphics)").
- `modules/song_catalog.py` and `private/karafun` gone; names come from
  the file (`lyrics_fetch.search_variants` already asks with the first
  artist, the singer in brackets and "X, The"). A sample of 300 KaraFun
  videos: 93 names differ from the list's, mostly duets and films; their
  K.1 finishes are made again once. `karafun_download.language_ok` tells
  the language by the title's words against the word lists.
- `karafun_download.build_group`: weekly on/off, next and last time,
  "Nu downloaden" (`ask_now`: a round at once, also when off; after it
  the week starts again, `after_round`).
- `work_queue.ENDED_RUNS`: a run without a record that ran in this
  program and ended (not paused) is over; its waiting rounds go
  (`fail_orphaned_pinned`) and its claims never come back. 8 November:
  the check of 1.5.18 for Lenovo was put back after the test had ended
  and waited 16 hours.
- Relay `server_setup.sh.in` 7b: the watch waits 60 s, mounts again only
  after 3 failed looks in a row (then every 3rd), logs going and coming
  once, `MAILTO=""`, PATH with `/sbin/e-smith`; mount `TimeoutSec=180`; a
  watch with the counter set by hand counts as good.

Included in v1.0.119:

K.1 #113 (5 November): 178 of 8393 videos at 100%; 978 more read,
confirmed and timed to the last word, but the site had over a tenth more
lines (median 9 of 34). Tried on 60 of them and 30 complete ones: 46 of
the 60 have no room where the lines left out could have been.

- `karafun_check.left_out_room`, `LEFT_OUT_S` 3 s a line: lines of the
  lyrics left out between two lines the video shows, where the video has
  the time for them; `check` makes such a video complete when it is 0.

Included in v1.0.118:

The owner (5 November): "De tests zijn klaar. analyseer en werk naar
100% liedjes". K.1 fell over twice at the finishing (AttributeError in
`apart._run_child`: `karafun_check.lyrics_along` called
`apart.run_function` without a context).

- `lyrics_along(items, cancelled, context)`; `apart.run_function` runs a
  job without a context in this process.

Included in v1.0.117:

The owner (4 November, the log of the evening: 45 rounds put back, 4
answered twice): "Zorg dat duidelijk is wat waar bezig is. Als iets wordt
teruggezet, moet het onderaan de todo lijst van die test komen om
dubbelen te vermijden"; "mocht een resultaat toch nog komen, dan moet het
wel weer uit de lijst gehaald worden"; the laptop stayed at home and on
(its lanes fell silent at 20:34 - asleep or off the network).

- **Names** (`_run_jobs.dress`): `#<run> <test> <label>`.
- **Silent lanes** (`Queue.silent_holders`, chip "stil sinds HH:MM").
- **Put back to the end** (`Queue._to_back` in `requeue_stale` and
  `release`): the claim order is by file time.
- **An answer after all** (`Queue.finish`, `_run_jobs.gather`): the round
  leaves `jobs`.
- **A round just taken** (`claim`: `os.utime` of the claim; the silent
  shortcut of `requeue_stale` only for a claim seen at an earlier look;
  the owner mark counts): 22 of the 45 were put back the moment a helper
  took them.
- **One helper per computer** (`tools.helper.replaced`,
  `REPLACED_EXIT`): Probook ran two after its update.

The owner (4 November): "ede viel uit. Die heeft de 'niet slaap' stand
nodig. Tijdens update werkt dat niet meer en die duurde blijkbaar te
lang".

- `keep_awake.hold_during_update` (from `tools.helper.launch_update`):
  with `keep_awake.flag`, a hidden PowerShell holds
  `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` while
  `installing.lock` is there and 2 minutes after, at most
  `UPDATE_MAX_MIN`; not the helper's Python, which the installation may
  replace.

Included in v1.0.116:

The owner (4 November): "Barwin10 doet nog steeds niets". After the
update of 17:18 the main lanes of BarWin10, Pav, Probook and EDE had not
taken a round 10-30 minutes after their start; the time from a lane's
start to its first round had grown during the day from 1-2 to 8-16
minutes (MiniPC3 16, LAPTOP 8). `Queue.claim` reads every waiting round
once per process (`_waiting_job`), and K.1 had 7600 out: over the share
that is the first minutes of every lane, the extra lanes included.

- **K.1** (`karafun_check.AHEAD` 200): the feed hands out at most AHEAD
  rounds beyond those answered (`fed`, `came`); the copies are made only
  that far ahead (`made` with a maximum, `hand_on`).
- **A run carried on with a feed** (`_run_jobs`): its waiting rounds are
  taken back at the start (`log_feed_taken_back`) and come again with
  the feed; `take_feed` skips a round answered in this run (`taken`).

Included in v1.0.115:

The owner (4 November, C.3 #106 given up after the update while helpers
still worked on its rounds, #107 and #108 beside them): "Het lijkt me dat
#108 moet beginnen als #107 klaar is die pas moet beginnen als #106 klaar
is"; "Zorg in ieder geval dat het niet meer kan gebeuren. C.3 en K.1 zijn
grote rondes ... dat ze programma updates/afsluiten/e.d. kunnen overleven
zonder (veel) tijd verlies"; on BarWin10 "Ik had de stop gedaan. Toen het
afsluiten te lang duurde heb ik het venster gesloten."

- **A run per part** (`run_code.open_run(kinds=)`, `run_version(kinds=)`,
  `close_runs(kinds=)` returning the records, `run_state`;
  `_run_jobs` looks for the open run of its own kinds;
  `tests_with_rounds` every open run of a test).
- **No giving up after an update**: the block of v1.0.73 in
  `cdg_survey.run` and `karafun_check._fresh_finishing` (v1.0.101) are
  gone; reading and finishing take their version by their kinds.
- **A run given up** (`work_queue.run_version(fresh=True)` ->
  `Queue.end_run`): its waiting rounds go, its claims are marked
  answered (their workers stop).
- **Requeue**: a claim of a run that is done or closed is cleared
  (`_run_over`), one a worker still reports working on stays
  (`_held_by_working`).
- **The last pass** (`cdg_survey.rounds_out`, `withdraw_finish_rounds(keep=)`):
  its rounds still out after a restart stay and are its own again; its
  folders all go when the pass is over; `FinalProgress.learned` -
  no learning again after a restart.
- **Helper**: after "stop now" `_supervise` adds no lanes any more.

Included in v1.0.114:

The owner (4 November): the message "CD niet afgemaakt in de laatste
ronde ... No such file" (26 of 1385 rounds of the day done twice, the
second time by a lane seconds after the first answered); "is er een
mogelijkheid om die [webserver] te ontlasten (zeker als er toch geen
webclients actief zijn)"; "Als er op de helper meerdere banen lopen, daar
wel de knopjes van laten zien"; "ook het test-versie-nummer vermelden
(#99)"; the KaraFun download with cookies (Firefox only: Chrome locks and
encrypts them), "minimaal een week later pas weer", looked at "bij
hoofdprogramma start (en dan iedere twee uur)"; murmel against Whisper on
the Dutch songs of the top 2000.

- **Rounds twice** (`work_queue`): `_clear_claim` tries the claim again
  and, when it stays, keeps the mark "answered"; `requeue_stale` never
  puts back a claim whose answer waits in `done` and writes every round
  put back with why (`_say_back`); `run_jobs` sets a second answer of a
  round aside (`taken`), marks a claim still held by another worker as
  answered (that worker stops), and writes a round republished. The
  cause is not known for sure; the log will say it.
- **The relay rests** (`Publisher.live`, `rest_once`, `REST_S` 300 s)
  while no web helper is there: answers, orphans, withdrawing, a start
  asked and the program for helpers only - no rounds sent or weighed, no
  mirroring, no logs.
- **The helper window**: `_supervise(on_lanes=)` tells the window the
  extra lanes; `helper_window.lane_block` - a main lane always, an extra
  lane only while it works; the blocks in a `chip_row`.
- **Run numbers**: `test_board.run_number` (from `run_jobs`), the blocks
  `K.1 #105 ...`, "Bezig:" with numbers, "<code> is run #<n>"; every
  test says "<code> draait: <name>" when it starts.
- **KaraFun download** (private): `cookie_args` (Firefox when its cookie
  database has a YouTube login - names only - else
  `config\\karafun_cookies.txt`), `LOOK_MS` two hours, the next round in
  the log; the list of links gone.
- **E.10**: `top2000_folders` - the originals of E.7 whose lyrics are
  Dutch, part "top2000".

- **No sleep** (`keep_awake`, the owner's KeepAwake.ps1):
  `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` from the
  window's thread while the tick is on (`keep_awake.flag`).
- **Connect again now**: `tools.helper._wait` writes `waiting_retry.flag`
  while it waits; the window shows the button only then.

Not in it: the Hugging Face token in the settings (only once murmel is
really used).

Included in v1.0.113:

The owner (4 November): "geen extra banen maken als er niets is te doen";
"Prio voor de volgende build. cdg naar 100%, karafun naar 100%"; murmel
"ook zeker met een nederlands liedje", EDE has a token too; "alle tests
uitzetten, het is nu een puinhoop ... bouw alles dat open staat".

- **The row of blocks** (`chip_row.Chip` a QWidget that paints its cut
  text, size hints cached; `ShareLayout` shows/hides "+N" only on a
  change): seven stalls of 5-6 s in `setGeometry`/`sizeHint`.
- **Stop all** (`work_queue.request_stop_all`, `stopping_all`,
  `NO_RESUME`): `remote_start.stop_due` stops every test and forgets them;
  the run loop takes no asked test while stopping; `_resume_tests` skips
  the resume once when `commands/no_resume.json` is there.
- **Extra lanes** (`extra_lanes.taker`, `light_waiting(accept=)`,
  `decide` -1 without light rounds); `pc_compare` makes no rounds for
  extra lanes; `fail_orphaned_pinned` fails a heavy round meant for one.
- **Shut out for 3 hours** (`Queue.EXCLUDE_KEEP_S`, also the helper's own
  memory `bad`).
- **K.1**: the videos without a kept judgement are copied first.
- **E.10** (`murmel_trial`): EDE in `HOSTS`; up to `DUTCH_SONGS` own songs
  with a Dutch original, truth their lyrics (`lyric_words`, `measure`
  without times), part "nl".
- **C.3** (`cdg_survey.lyrics_for`): no lyrics by the names - the names
  the other way round, then (last pass) by the lines read exactly.
- **K.1** (`karafun_check.fill_times`, `FINISH_VERSION` "2"): a word of a
  sung line without a time gets one between its neighbours.

Included in v1.0.112:

The owner (4 November, after the finished tests): "k.2 dus weg";
"1.5.14, dus meerdere paden maken. Voor alle de beste pakken.
Transcriptie/karaoke muziek uit origineel"; "E.8 beide doen en programma
laten beslissen"; "1.5.21 uitzoeken"; "E.6 Laat het programma kiezen";
"E.7 Kijk waar het verschil vandaan komt"; and of 3 November: new tests
first on two songs, the row of blocks in the window.

- **`modules/best_separation.py`**, separation way `best` (High and
  Normal; falls back to clean music): the original in the ways of
  `WAY_NAMES` (each in its own stems folder) and the voice by difference
  when the project has its own karaoke; Whisper on each voice
  (`difference.heard_share` of the lyrics) and on each music (words of
  the lyrics heard + `separation_trial.dip_seconds`); the best voice and
  music in `stems_original_best` with `choice.json`.
  `pipeline._separate`, `original_stems_folder`.
- **Trial** (`work_queue.Trial`, `TRIAL_SONGS`, `is_new_test`): a test
  without history hands out the rounds of two songs first and the rest as
  a feed once those came back without a fault; a fault ends it
  (`StoppedEarly`, text `trial_failed`).
- **Row of blocks** (`chip_row.ShareLayout`, `share`): divides its own
  width, minimum width 0, "+N" for blocks that do not fit.
- **Queue**: `requeue_stale` sees a claim whose files did not change for
  `STALE_S` on the wall clock (`_silent_on_disk`; 4 November 92 K.1 rounds
  lay 4-8 hours because the look came less often than `_LOOK_GAP_S`), also
  in the feeding loop of a pool; `fail_orphaned_pinned` (a round for one
  lane silent `PINNED_SILENT_S`); a round with `for` is not put in `hung`
  after one hang (the second hang fails it, v1.0.110 never got there).
- **E.4 lost by the update**: `report` of the window raises `Paused` when
  the signal is gone, so the test resumes.
- **K.2 gone**: `private/karafun_links` removed; the channel list
  (`fetch_videos`, `videos`, `norm`) lives in `private/karafun_download`.
- **1.5.21** (`video_trial.VARIANTS`, `text_check.STEPS`, `correct_words
  (off=)`, `karafun_check.check(off=, vote=)`): every step left out once.
- **E.6** (`video_on_original.choose_timing`): video or program by the
  self-score (`CHOOSE_BY`), reported beside.
- **E.7** (`sung_text`): the video's text is its sung lines once - the
  lines shown before and after, title and credits made "both together"
  16 % with lines up to 24 s off.
- 1.5.14: the three karaoke models together need 24 GB (`BIG_WAYS`).

Included in v1.0.111:

The owner (3 November): the KaraFun channels looked at once a week and
the new videos fetched "direct naar de juiste plaats met de juiste
naamgeving", as a private part, not switched on before he gives his
archive; no doubles; a better video may replace the old one, at 100 %
only once the new one is at 100 %; K.1 at once for the new songs; the
best sound and no mp3 at 100 %. And "kijk naar de lrclib meldingen".

- **LRCLIB** (`lyrics_fetch.lrclib_raw`, `lrclib_fetch`, `_lrclib_choose`;
  `FetchError.status`): the search answer holds the texts and times, so
  the hit's own address (`/api/get/<id>`) is only asked when its word
  times are missing from it. On 3 November that second question got 503
  forty times in E.4. A 503 or 429 is asked once more after 30 s; a
  search that did not answer at all is an error, not "nothing found".
  E.4 (`synced_sources.ask`) keeps no "error" (an old one is asked again)
  and says its errors in one line per run (`say_errors`).
- **K.1 keeps the sound as it was** (`karafun_check.keep_sound`,
  `sound_of`, `SOUND_SUFFIXES`; `make_mp3` and `MP3_RATE` gone): ffmpeg
  `-c:a copy`, aac as .m4a, opus as .opus; the ledger says `sound`.
  `from_hundred`, `cdg_videos` and `counterparts` read those too.
- **A better video of a song at 100 %** (`mark_replace`, `replace_old`,
  `replace.json` in `karafun_read`): `move_complete` puts the old text,
  timing and sound in `_to_delete\karafun_read_replaced` only when the
  new video is at 100 % itself.
- **K.1 over some videos** (`run(..., only=, code=)`): a run of its own
  with its own overview, for K.3.
- **`private/karafun_download`**: once a week (`next` in
  `config\karafun_download.json`; a day later when YouTube stopped it or
  more than 200 were waiting) the channels anew
  (`karafun_links.videos(fresh=True)`, now with the channel per video),
  the names by `hernoem_regels.md` (`song_name`, `song_key`), the
  languages by the KaraFun list and `bekend_in_nl.txt`, no doubles
  (`plan`, `here`), yt-dlp per video as the owner's script (`command`,
  stops after two googlevideo refusals), `put_in_place` (same -> aside,
  smaller -> aside, better -> replaces, held in `wachtrij\karafun` while
  K.1 runs), the list of links updated. K.3 (`run_read`) reads the new
  videos, K.4 (`doubles`) lists doubles in the KaraFun folder. Off until
  `config\karafun_downloaded.txt` is there and `"enabled": true`.

Included in v1.0.110:

The owner (3 November): "de knopjes wel op 1 rij houden, fit to size. de
rest van de info kan ik zien met mouseover" and "haal de tekst eronder
weg"; then the log check of the day.

- **Blocks on one row** (`modules/chip_row.py`: `make_row`, `add_chip`,
  `Chip`): a horizontal row with a stretch at its end; a block takes the
  width of its text while there is room and gives way down to
  `LEAST_WIDTH`, its text cut with "…" (`elidedText`), the whole text and
  the old tip in its tooltip. The flow layout (v1.0.100) and `fit_height`
  (v1.0.109) are gone: their next lines lay over the buttons, and from
  15:06 to 16:35 the window stood still in `heightForWidth` (213 times).
- **No status line under the buttons**: `MainWindow._status` and the
  seconds counter that only fed it (`_tick_elapsed`, `_elapsed_timer`,
  `_show_elapsed`, texts `busy_phase`, `phase_elapsed`,
  `update_waiting_status`, `memory_high_short`) are gone; what only stood
  there goes to the log view (`test_done`, the missing-files summary).
  The progress block is `Fixed` in height, so the stop buttons keep theirs.
  With the counter went what only it read: `step_times` learning how long
  a separation takes (`timed`, `expected`, `note`, `current_left`,
  `config/step_times.json`); `left_from_progress` stays for the bars.
- **A round for one computer that hung there twice fails**
  (`Queue.note_hang`, `PINNED_HANGS = 2`, text `queue_pinned_hung`):
  1.5.23's comparison on MiniPC3 hung for 15 minutes again and again and
  only MiniPC3 may do it, so the test never ended.
- E.8: numpy's "All-NaN slice" warning of `nanpercentile` is caught (the
  gain was 1.0 there already). `remote_start.look`: a held `status.json`
  (the web site sends it on) is written at the next look instead of an
  ERROR with a traceback (11 times on 3 November).

Included in v1.0.109:

- **A row of blocks as high as its blocks** (the owner, 3 November, a
  picture after v1.0.108: only "MainPC-program" in the helper row). The
  blocks were placed now, but the program's own block is wide, the others
  went to the next lines, and in a window without room the row kept the
  height of one line (the vertical layout does not ask a plain widget for
  its height for a width): the next lines lay under the buttons.
  `flow_layout.fit_height` places the blocks and sets the row's minimum
  height to `heightForWidth` of its width; the helper row and the board of
  the tests use it. v1.0.108 was built without the owner's "gogo" (his
  remark: "Lees de regels"); he then asked to finish it.

Included in v1.0.108:

- **Helper blocks in sight** (the owner, 3 November: since the extra lanes
  went from the window he saw one helper block, now none).
  `FlowLayout._place` skipped widgets that were not `isVisible()`; a block
  shown while its row was still hidden is not visible yet, so it was never
  placed and kept its first geometry (640 x 480 at 0,0) - every block on
  top of the first. Since v1.0.100 (the flow layout) that was "one"; with
  the helper row read beside the window (v1.0.106) the first look came
  while the row was hidden: "none". Now only `isHidden()` widgets are
  skipped and `_show_helpers` invalidates the layout after every change.
- **A carried-on run takes back what its test no longer asks for**
  (`work_queue._run_jobs.drop_unwanted`, `Queue.withdraw(run, keep)`): once
  a resumed run has asked for everything (the feed ended, or the jobs were
  put out), its waiting rounds outside `wanted` go. On 3 November 1.5.21
  (run 92) carried on without the KaraFun videos while some 2200 of its
  KaraFun rounds still waited.

Included in v1.0.107:

The owner (3 November) had three open-source karaoke projects looked
through for tricks (python-lyrics-transcriber, UltraSinger, VideOCR); he
chose to build I2-I4, to measure I1 and I5 on a small sample ("nieuwe
trucs/modellen niet over de hele set testen, er staat al genoeg werk"),
and that 1.5.21 leaves the KaraFun videos to K.1.

- **I2, words read run together** (`text_check.split_by_counts`, after
  VideOCR's wordninja): the split with the lowest sum of `-log` of how
  often each part is in the song's lyrics; a part only the word list
  knows costs as if it were four times rarer than the rarest word of the
  lyrics. Used after `split_in_words` (lyrics only) in K.1 and C.3.
- **I3, a line put right in steps** (`text_check.correct_words`, after
  python-lyrics-transcriber's handlers): only for words neither the lyrics
  nor the word list confirm - `repeat` (a correction made before in the
  same song), `split`, `letter` (the old `fix_words`), `sound`
  (`cluster.phonetic_key` matches exactly one word of the lyrics), then
  against the best lyrics line (`SequenceMatcher` >= 0.5): a gap of at most
  four unconfirmed words becomes the lyrics' words with as many words
  (`count`), the same letters without spaces (`joined`) or as many
  syllables (`syllables`). It returns groups of read words and their new
  words; `karafun_check.check` gives a group its read time, shared by
  letters (`estimated`), and counts `put_right_by` per step.
- **I4, the sites vote** (`lyrics_fetch.voted`): with three sites or more,
  per word of the text the most alike line of every other site (>= 0.6)
  votes; another word wins only with more votes than the text's own
  (two against one). `check` also confirms a word that two versions have.
- **1.5.21 without the KaraFun videos** (`karafun_check.is_karafun`, also
  by `makers.json`) and `VideoResult.corrected`: the coverage once put
  right as K.1 does, beside the plain one in the report.
- **A reading follows the video** (`video_learning.adopt_tracks`,
  `remember_content`, payload `content` = size and mtime of the source): a
  moved or renamed video takes over what was measured under its old name
  (the 34 moved and 37 renamed KaraFun videos of 3 November), in 1.5.21 and
  K.1; a wider reading has its own (`@width`).
- **The program ends when it closes** (`KaraokeTool.leave`: the atexit
  hooks, the logs, `os._exit`): on 3 November the update to 1.0.106 gave
  up because Python waited at its end for the pool of 1.5.21 that still
  probed videos. `tools/self_update.py` ends a program that has not gone
  after three minutes (`end_process`, its round was done) and installs.
- **E.11, the video reader reading fewer pictures** (I1,
  `modules/reader_tricks.py`, `video_lyrics.sight_with` with
  `TRICKS = ("", "change", "change_mask", "stitch")`): 9 videos of E.2,
  read start to end without kept readings; looks of the text reader,
  seconds, the truth, and the lines read as when every picture is read. A
  picture that did not change gets the readings of the last one read at its
  own moment, so grouping and fronts see the same.
- **E.12, pitch and silences** (I5, `modules/pitch_trial.py`): up to 5 own
  songs with a hand timing of the original; Demucs vocals; note starts by
  `librosa.pyin` and by SwiftF0 (`pip --target --no-deps swift-f0` in
  `%LOCALAPPDATA%/KaraokeToolSwiftF0`, numpy and onnxruntime only) through
  `note_onsets.note_starts_of`, held against the hand's syllable starts
  (50 ms); word ends on a silence start and long syllables holding a
  silence. The sixteenth-note split of UltraSinger has no truth here.

Included in v1.0.106:

- **A lane that starts no longer takes the round of another lane** (3
  November, log check: on BarWin10 31 rounds fell over at the end since 1
  November, "liep hier vast (het proces stopte abrupt)", each time just
  after its extra lane started and said "Oude testcode van deze helper
  opgeruimd: 1"). `run_code.tidy_local` took every folder in the helper's
  `code` folder that the queue has no copy of - also `.round_<pid>_<ns>`,
  the working folder of the round its cpu lane was doing; the round could
  not write `answer.json.tmp`. With v1.0.105 such a crash shuts a computer
  out of that kind for the test. Folders whose name begins with a dot
  (working folders of rounds, copies being made) are no copies now and go
  only after `ROUND_LEFTOVER_S` (two days).
- **A busy log no longer ends the look at the web site**
  (`relay.download_tree(..., skip_busy=True)` for `logs/helpers`): a log
  held on the laptop (WinError 5, three times on 2 and 3 November) is left
  for the next minute instead of ending the whole look with "web site for
  helpers not reachable". Answers are still fetched whole or not at all.
- **The window reads the helpers beside itself** (the watch showed 5-36 s
  in `active_workers` / `_tidy_leftovers`, `stopped_after_update` and
  `stopped_workers` after the update): `gui.gather_helpers` (no Qt) runs in
  a thread of its own (`MainWindow._look_helpers`, one look at a time) and
  `_show_helpers` draws the newest answer; `_log_silent_helpers` takes what
  it found. The board read the whole test history once per test every few
  seconds (`test_history._load`): it is kept while the file stays the same
  (a write reads it anew).

Included in v1.0.105:

- **A computer on which a round crashed or failed is shut out of that kind for the test**
  (`Queue.exclude/excluded/is_excluded/clear_excluded`, folder `excluded/`,
  one file per test, computer and kind; every lane of the computer counts).
  `_work` writes it when a round crashes or its answer is `failed`; a slow
  or hanging round does not (the owner, 2 November). `take` refuses those rounds; `_run_jobs` clears them when the test
  ends. One hung round is enough (the owner, 2 November).
- **No computer left, the test stops** (`stranded`, looked at every
  `STRAND_LOOK_S` in `_run_jobs`): a kind of round that waits while every
  computer that could do it is shut out of it (or stopped, or gone) ends the
  test through `early["why"]` / `StoppedEarly`, text `queue_stopped_no_helper`.
  Only where a shut-out exists: helpers that are just not there yet are not
  this.
- **Models one after another** (`separation._separate_one_by_one`): an
  ensemble (`a+b`) on a computer with under `ONE_BY_ONE_BELOW_GB` (12) of
  memory makes each model in its own process and joins them with
  `stem_blend`. The blends of the test rounds already did this.
- **Helper install**: an update of a helper whose environment stands needs
  1 GB (not 3) and is skipped, with the helper started again as it was, when
  there is less (`:skip_update`); a lock counts as running only when it or
  `logs\install_helper.log` moved in the last 20 minutes (`helper_start.bat`,
  `install_helper.bat`, `helper._installing`) - no process id, a batch file
  cannot give it reliably; `Queue.stopped_after_update` feeds a chip "waits
  for restart after update (n min)" and a log line after 30 minutes.
  A helper that skips its update tries again after every round (it sees the
  newer version again); that costs a restart, not a round.

- **The helper window's block shows the round's progress** (the owner, 2
  November; only the helper program, not the main window):
  `helper_window.lane_chip_text` gives "45% - 3 min left", past the estimate
  "99% - running over (+12 min)", without an estimate "busy for n min"; never
  above 99% while the round runs. The lane's name is the tooltip. (Before:
  "cpu 45% 3 min", which read as the processor's load.) The main window's
  chips are unchanged.

- **An installation can be planned** (the owner, 2 November): `install.json`
  takes `when` with `after_tests` (codes), `from` ("2026-11-04 06:00",
  local time) and `when_idle`; every one set must hold (`self_update.when_of`,
  `waiting_on`). Until then `Waiter.look` says `"planned"`: the program goes
  on as usual (`INSTALL_WAITING` stays off); when it holds, the old way
  begins (no new own rounds, own round done, install). A test counts as done
  when it is no longer in `tests_running.json` (`test_panel.running_codes`).
  No `when`: as before. The window has "Update plannen..."
  (`modules/update_plan_dialog.py`) with the running tests as boxes, a
  moment, "when nothing runs" and "cancel the planned update"
  (`self_update.cancel`). Kept watch on: a run goes on through an update with
  the version it began with (`run_code.run_version`), and helpers on either
  version take its rounds (`too_new`) - guarded in `tests/test_v10105.py`.

- **The window no longer stands still on the hourly look at new discs and
  videos** (2 November: `gui_watchdog` showed "Het venster reageert al 1103 s
  niet" in `cdg_watch.tick` -> `karafun_check.new_videos` -> `rglob` of the
  videos folder on an unreachable storage; every hour at :39 it had already
  stood still a few seconds). `cdg_watch.scan` (folder work, no state) runs in
  a thread (`cdg_watch_scan`), the window's thread only collects the answer
  every 3 s (`decide`, `act`); one look at a time. Then (the owner: new
  files only come when Claude takes them out of `new`) the hourly timer, the
  setting (`config/cdg_watch.json`, its checkbox and texts) and `look` were
  removed: the program looks once two minutes after the start and when
  `config/new_files.flag` appears (checked every 5 minutes, a local file; the
  program removes it). Standing rule of the owner: remove what is superfluous
  rather than keep it - build again instead of scanning for leftovers later.
  Not looked at: the private watchers (`registry.watchers` of `remote_start`
  and `relay`).

- **At home the rounds for web helpers go on the storage directly** (the
  owner, 3 November: "Thuis direct naar de opslag ... Dat scheelt drukte op
  de slappe webserver"). Before, `relay.Publisher` sent every round with its
  files and code, the program for helpers and the small files through HTTP
  to the web site, which wrote them on its network storage (`KT_DATA`).
  Now `storage_folder` derives that folder as the laptop reaches it from the
  server settings it already has (`server.nas` + `server.data` under
  `server.mount`: `//10.0.0.242/g` + `/kt_relay`), and `Storage` writes
  there with the relay's paths: under a `.tmp` name first (the relay does not
  show those), then in place with the time of its source, the record of the
  round last. `Publisher.outlet` picks per look: at home (`not away(config)`)
  and the storage there -> the storage; not at home -> the web site as
  before; at home and the storage away -> nothing is sent, the rounds stay
  here and are tried again a minute later (not through the web site: it
  works on the same storage; the owner). Claims, answers, deletes and keys
  stay with the web site (the PHP keeps those). The server mounts the share
  as `www` with `file_mode=0664` (`server_setup.sh.in`), so what the laptop
  writes there the web site can replace and remove. Helpers at home already
  work on the storage directly; reading answers directly was left out (the
  owner). Log: `log_relay_direct`, `log_relay_storage_held/_back`.
- **A test carried on takes over the answers it already had** (the owner, 3
  November: a test must be stoppable between rounds without beginning
  again; he is not happy that an update had to wait so long - the code of a
  test should stand apart from the program's version). The code of a round
  has travelled with its run since v1.0.32 and a run is carried on after a
  restart, but every answer leaves the queue when it comes (`take_answer`)
  and only lived on in the test's memory: a carried-on run published every
  round again. 1.5.21 (run #92) had 4421 answers that a restart of v1.0.103
  would have done again (some 65 hours), which is why the update waited.
  Now `keep_for_analysis` marks whether a round handed files
  (`files`, from `out/<id>`), and `_run_jobs` of a resumed run reads its
  analysis file (`kept_answers`) and hands the answers without files to
  `on_answer` again (`"replayed": True`) instead of publishing those rounds
  (fed rounds too); rounds with files (separations, CD readings) are done
  again, since their files are gone once used. Answers kept before v1.0.105
  carry no mark: those of `REPLAY_UNMARKED` (`video_read`, 1.5.21) count.
  Log `log_run_replayed`. So a stop, a restart or an update costs only the
  rounds being worked on.
- **Documentation**: the README row of 1.0.105 stands above 1.0.104 again
  and no longer speaks of an hourly look; the manuals say the same.

Included in v1.0.104:

- **Work of tests in a process of its own** (`modules/apart.py`, switched on
  by the window like `ISOLATE_OWN_ROUNDS`): `apart.run_function("module:name",
  context, report, cancelled)` writes a job, the child (`python -m
  modules.apart job.json`) rebuilds the read-only context, calls the function
  with a reporter and answers on a last protocol line (marked `\x1e`);
  cancelling ends the tree. 1.5.2 (`check_all_projects` ->
  `_check_all_projects_here`) and K.1's `lyrics_along` (`_lyrics_job`) use it.
- **K.1 keeps its judgement per video** (`read_print`, `kept_read`,
  `keep_read`): file size/time, `READ_VERSION` and the reader's corrections;
  a video with a kept judgement AND a kept finishing gets no copy and no
  round (`skip_kept`).
- **Helpers in the window** (the owner: not all show): `updating` helpers
  show (the chip text was there, the filter hid them); `Queue.silent_workers`
  and `_log_silent_helpers` log who went quiet (minutes) and who registered
  but never spoke. Registration: `Queue.register_helper/registered_helpers`
  (`kt_work/helpers`), `tools/helper.register_helper` (installer's last
  step, `--installed`), `Publisher.mirror_registrations`, the site accepts
  writes under `kt_work/helpers/`.
- **Helper:** button "try again now" (`retry_now.flag`, ends `_wait`);
  `update_from_web` and `--web-update` (the installation from the web site when
  the share's installer cannot be reached; `helper_start.bat` calls it when
  `relay.json` exists).
- **Web site:** `note_seen` (key last used), `duplicate_keys`, `dedupe_keys`
  with a confirmation; `server_setup.sh.in` mounts with `soft,echo_interval=10`.
- **Unknown pieces** (`modules/unknown_pieces.py`): `Table.apply` puts the
  unknown glyphs of a reading in `song["unknown_pieces"]` (shape, letter only
  when there is one hole and as many characters as glyphs, how: lyrics,
  other, open - never a word); `cdg_survey.keep_finished` adds them to the
  ledger `cdg_text/unknown_pieces/ledger.json`; `analyse` says general (same
  letter on 3+ discs, 80%), single, mixed or open; `apply_general` votes for
  general ones at the start of the final pass; pictures of the open ones.
  K.1's `learn_pairs` logs general (2+ songs) against once.
- **Counterpart timing** (`counterparts.adopt_timing`): at 100 %, only
  without hand timing, the disc's word timing (lead off, on the project's
  clock through the DTW map) becomes `timing_original.json`; the old file
  stays in the history; 1.5.27's report names the projects.
- **A project from a 100 % song** (`modules/from_hundred.py`,
  `from_hundred_dialog.py`, button "Van een liedje op 100 procent..."): karaoke track,
  `timing_original.json`, parody on the song's lines in `timing_auto.json`,
  `karaoke_text.txt`; nothing existing is overwritten; hand timing never.
- **Not at 100 % to the storage:** `tools/media_to_storage.py` (plan by
  default; copy, size check, original to `_to_delete`; not while tests run).
- Tests: `tests/test_v10104.py`.

Included in v1.0.103:

- **C.3's learning in a process of its own** (the owner, 2 November: the
  tasks on the program's computer apart; the window hung for hours while
  C.3 learned): `cdg_survey.final_pass` collects the discs that still
  teach something and `learn_apart` hands them, with their lyrics, to
  `python -m modules.cdg_learn_child job.json`; it keeps the table every
  500 discs and prints "<done> <total>", which the program shows on the
  board and in the log; the program loads the table afterwards. Switched
  on by the window (`LEARN_APART`), like the own rounds.
- Not in this version (still open, see volgende_build.md): 1.5.2 and
  K.1's finishing step in the program itself, unknown pieces kept for
  analysis, the unfinished videos and discs to Pav's storage, duplicate
  keys and signing in at installation, a project from a 100% song.

Included in v1.0.102:

- **The program's own rounds in a process of their own**
  (`ISOLATE_OWN_ROUNDS`, switched on by the window) and the program at
  ABOVE_NORMAL priority (`gui.raise_priority`); heavy rounds
  (`HEAVY_HERE_PREFIXES`) are left to the helpers while at least two are
  there (`_helpers_there`). The work the tests do in the program itself
  (C.3's learning, 1.5.2, K.1's finishing) is still in its process - next.
- **Where the window hangs** (`modules/gui_watchdog.py`): a beat a second;
  after 5 s without one the log gets the stack of the window's thread,
  every 30 s while it lasts.
- **Buttons whole**: as wide as their text, the status on a line below.
- **Tried again**: the store three times 5 s apart (`REACH_TRIES`); a web
  helper says the cause (`relay_cause`: key refused, server error, off,
  no connection) and tries again after 1 minute twice before 10.
- **The web server's storage watched** (`server_setup.sh.in` 7b): every
  2 minutes through /etc/cron.d a write in the data folder, else mounted
  again; `kt-relay-check` known to SME Server's configuration;
  `index.php` says "storage not mounted or not writable".
- **Idle extra lanes end** (`idle_exit_s`, `EXTRA_IDLE_EXIT_S` 300 s).
- **A block per lane in the helper's window** (`lane_chip_text`): share
  done and time left.
- Also in this version (built in v1.0.101's source, not delivered then):
  K.1's sheets read straight from the share, extra lanes look for work
  every 45 s, every stop counts for the extra lanes.

Included in v1.0.101:

- **Less network on the program's laptop** (the owner, 31 October): a
  finishing round of K.1 lets ffmpeg read the few frames of its sheet
  straight from the share instead of copying every whole video to the
  helper (5874 videos); extra lanes look for work every 45 s
  (`EXTRA_IDLE_S`) instead of 15.
- **Every stop counts for the extra lanes**: while "stop", "stop after
  current" or "stop before" is asked, no extra lane is added and those
  there end after their round.
- **K.1 finishes with the new code after an update** (31 October: after
  installing v1.0.100, K.1 carried on with its finishing run on the code
  of 1.0.99): an open finishing run of older code is given up
  (`karafun_check._fresh_finishing`); what was finished is kept per video.
- **One model load at a time** (31 October, 1.5.22: "Cannot copy out
  of meta tensor" and on every later song "Tensor on device meta"): while
  WhisperX loads its aligner, new layers are made empty for a moment, and
  the MMS model built meanwhile in another thread stayed empty. Both
  loads go through `word_alignment._LOAD_LOCK`; an empty MMS model is
  made again, and WhisperX's is loaded once more.

Included in v1.0.100:

- **K.1's finishing on the helpers, for real** (31 October: 13 videos a
  minute - no faster than the program alone; one round done four times):
  `NO_TWIN_CLASSES` (`vid:finish`, `cdg:finish`) are never twinned; the
  program puts each video's lyrics from its own cache in the round
  (`lyrics_along`, 8 at a time; a helper fetching them took 20-30 s a
  video); every page of a sheet (`sheet_pages`: `<n>_1.png`, ...) is
  kept and placed as `<video>_nakijken_<n>.png` (v1.0.99 lost them); a
  round answered twice counts once in the bars.
- **One owner per claim**: after the rename a lane makes `<id>.owner`
  exclusively; two lanes of one computer both "won" the rename.
- **Orphaned claims back sooner** (`ORPHAN_S` 180 s): silent while its
  worker says it waits or does another round (after the restart of the
  network on 31 October six rounds of K.1 waited 30 minutes).
- **Old .tmp files leave the queue** after an hour (`TMP_LEFTOVER_S`).
- **Renamed discs keep their reading** (`cdg_text.adopt_renamed`: same
  size and time, the reading of a disc that is gone); 30 October 2338
  renamed discs were read again.
- **The window**: the blocks of tests and helpers wrap (`FlowLayout`)
  instead of being cut off; done green, running yellow, waiting grey
  (`_CHIP_WAITING`), nothing else; extra lanes only while they work; the
  status line says which tests run now; both rows of buttons in one grid
  with the same names.
- **Extra lanes**: their stop is not announced nor listed as a neat
  stop; none while a lane of the computer does a heavy round
  (`heavy_busy`: Pav's rounds of E.9 stopped abruptly beside four extra
  lanes); the load is measured by the computer's own lane only, and only
  while there is work.

Included in v1.0.99:

- **Extra lanes** (the owner: take up to 100% when it can be done
  nicely; measured in v1.0.98, switched on now): `modules/extra_lanes.py`
  - `decide` starts one lane at a time while the processor stayed under
  60% (5 samples a minute apart), 2500 MB is free and more light rounds
  wait than extras run; lets the newest go above 92% or under 1200 MB
  free; at most 4 (and cores - 1). Light: `cdg:finish`, `cdg:read` and
  every kind measured under 30% in at least 30 samples
  (`load_by_class.json`). Extra lanes run BELOW_NORMAL without the card
  and stop after their round through `extra_stop_{lane}.flag`.
- **Load in the log every 10 minutes** (`LOG_EVERY_S` 600), so the
  effect of the extra lanes can be seen per computer.
- **Progress of finishing steps** (`test_board.Phase`): K.1's finishing
  loop has a block, the top bar and a log line every 200 videos.
- **Forecast at the end of a test**: a round past its own time counted
  as almost done, so the forecast fell to a minute while rounds were
  open; now it counts at least 5 minutes or a quarter of its time.
- **C.3 learns only what is new**: `Table.fully_learned` skips a disc
  whose reading, intro and near-glyph parts were learned at this stamp.
- **The right lyrics**: `lyrics_fetch.performer` takes the singer in
  brackets ("8 Mile (Eminem)"); a film or collection name alone is no
  artist to ask. K.1: lyrics that fit for less than 15% are tried again
  with the other variants, otherwise the video goes on without lyrics.
- **1.5.27 lead**: `signed_errors`/`disc_lead` (at least 5 words within
  1 s), `hand_sung`/`auto_sung` against the sung moment.
- **C.8**: a disc where the voice is heard on less than 15% is not
  counted (no voice track).
- **E.9 redesign**: the hand timing is of the owner's own text, not the
  original words; truth is now `truth.json` of 20 CD discs of the C.8
  set and `hand_original.json` of own songs; `compare` adds the best
  constant shift; schufo's `torch.stft` patched.
- **K.1 finishes on the helpers and keeps it** (the owner: the finishing
  over the helpers too; keep and recycle since the big store): K.1's
  finishing of 30 October took the program alone 8.5 hours at 11 videos
  a minute, every video again. Now `karafun_check.finish_on_helpers`
  hands out rounds of 10 videos (`karafun_finish`, class `vid:finish`,
  light - extra lanes take them); each video's outcome and sheet are kept
  in the store (`kt_data/karafun/finished`, `fingerprint` of the reading,
  the names and `FINISH_VERSION`), so a video with the same reading is not
  finished again; the program only moves and writes afterwards.
- **E.10 murmel-flash** (`modules/murmel_trial.py`): murmel-flash against
  Whisper large-v3 on the Demucs vocals of the own songs (original words)
  and 20 CDs; word error rate, words heard, starts within 0.3 s. Installed
  with `pip --target --no-deps` plus only what the program lacks (never
  torch/numpy); gated weights - "no access" until the owner has access
  and `hf auth login` on MainPC and Pav.
- **E.6/E.7 with the lead off**: `video_on_original.compare` adds the
  median difference and the share within 0.3 s with it taken off (shown
  in brackets).
- **PyTorch below 2.9 in the installers** (torchaudio 2.9 removed
  `forced_align`/`MMS_FA`; WhisperX pins torch 2.8): a new computer no
  longer gets a torchaudio without the aligner.
- **Package updates** (the owner: install what is useful, everywhere):
  `requirements.txt` asks librosa 1.0 (pyin about 4x faster for the note
  onsets; onsets, chroma, beats, MFCC, DTW and resampling identical to
  0.11 on a trial, one pyin frame of 345 voiced differently), pillow 13
  (security fixes, faster conversions), numpy 2.5.4 and ctranslate2
  4.8.4 (overflow guards); every computer takes them at its next
  installation. Held back: torch 2.15/torchaudio 2.11 (torchaudio 2.9
  removed `forced_align` and `MMS_FA`, and WhisperX pins its torch),
  PyAV 19 (breaks faster-whisper, see v1.0.33) and PySide6 6.12 (no gain
  found). The full suite passed with the new versions.

Included in v1.0.98:

- **Tests no longer fall over together** (29 October 11:09: E.8, 1.5.22
  and E.9 at once): `work_queue._tell_watchers` removed the same dead
  bar from several test threads; now under a lock.
- **C.3 towards 100%** (C.3 of 29 October: 10060 discs, 94.5% exact,
  109390 words to check - 53076 with an unknown glyph, 34627 with a glyph
  of two possible letters, 21676 read but unconfirmed):
  - `cdg_glyphs.is_read` took every word with "?" for unread; in an
    exact word a trailing "?" is the disc's question mark (10682 words,
    1066 discs only for that).
  - `counts_as_read`/`is_screen_text`: count-ins ("321"), bar counts,
    "instrumental", the maker's name and web address are no sung words
    (3540 words).
  - `cdg_text._respell`: a word not read exactly that stands where the
    found lyrics line has a word it looks like (`POSITION_ALIKE` 0.6) is
    that word (`filled="position"`, confirmed by the lyrics); the last
    pass counts the words read after the comparison.
  - The learning of the last pass (14 hours on 28-29 October) logs its
    progress every 500 discs, keeps the glyph table (so a stop does not
    begin it anew) and lets the window have its turn after every disc.
- **C.8 measures against the sung moment** (on all 13 discs measured the
  colouring ran 0.12-0.41 s ahead of the voice, median 0.26 s): the
  disc's timing moved by its own lead (`lines_sung`, `words_sung`, `lead`);
  on 13 discs 60/64% of lines/words within 0.3 s became 85/86%. C.8
  gives the language of the lyrics; WhisperX aligns a language without an
  aligner as English (`word_alignment.FALLBACK_LANGUAGE`; Whisper took Ray
  Charles for Somali).
- **K.1 towards 100%** (K.1 of 29 October: 3659 videos, 92.3% of
  881305 words confirmed, 90.6% timed, 0 at 100%; to check 68154
  unconfirmed words - 29938 of them in the 162 videos without lyrics,
  where even "the" stood unconfirmed - and 63737 without a colour front,
  "Music", "Publishing", the title): the word list of the language of
  what the video shows when there are no lyrics; lines without a colour
  front before the first sung line, after the last, or of the credits
  (`is_credits`) are the screens around the song, not counted; a video
  may miss a tenth of the lyrics' lines (`MISSING_SHARE`, as for the
  CDs), and one whose song no site has is complete when every word is
  confirmed and timed.
- **The board of tests** (the owner): `modules/test_board.py` - a block
  per test and process: yellow running (count, share, time left), green
  done, grey waiting, and "everything ready at" with "±" estimates (an
  unknown test counts `DEFAULT_S` 3 hours); "ready at" only when one thing
  runs, else "takes another". The grey chips of the old work slots are
  not shown any more.
- **The load measured** (the owner: they can work harder):
  `modules/load_watch.py` - processor, memory and card of the whole
  computer every 10 s, a log line a minute, in the status of every worker
  (shown behind the helper in the window) and per kind of round mean and
  peak in `load_by_class.json`. The next build uses it to add rounds.

Included in v1.0.97:

- **The program's "stop after current" is for the program alone** (the
  owner, 28 October: MainPC needed a reboot; the helpers should wait
  for work). `work_queue.request_pause()`/`pausing()`: `run_jobs`
  takes no own round any more and, with none running, raises `Paused`
  (a BaseException, so no `except Exception` of a test takes it); the
  rounds stay in the queue, the run stays open. The window ends the
  test without a report, keeps `tests_running.json`, starts no next
  test, and the tests go on at the next start. "Program + helpers: stop
  after current" tells the helpers and pauses the program the same way
  (before, the tests ended with what they had - C.8 "done" with 0 of 60
  measured and gone from the tests to resume).
- **A test asked again while it runs** (K.1 for the 612 new KaraFun
  videos was thrown away): `test_panel.ask_again` writes it in
  `tests_running.json` (`again`), `done_running` returns True for it and
  the window starts it once more; kept over a restart
  (`remember_running(again=)`).
- **No run holds every computer** (C.8: no round in 10 hours while 3000
  rounds of K.1, priority 3, waited; C.3's last pass kept MainPC from
  own rounds, as wanted): `fair_order` puts the rounds of a run with
  `FAIR_SHARE` (60 percent) of the computers on it after the rounds of
  the other runs (`Queue.claimed_runs`).
- **An older helper does not keep the program from its rounds**:
  `_can_take` leaves a round of a newer test to helpers of that version
  (B778), so `helper_could_take` no longer counts them.
- **1.5.27 reads a counterpart without lines itself**
  (`counterparts.read_now`): Escape still had 0 lines because the test
  waited for C.3.
- **C.8 prepares faster**: `cdg_truth.read_disc` takes what C.3 kept of
  the disc (`kept_reading`) before reading it anew (C.8 read its 60
  discs for 1 h 45 on MainPC before its first round went out).

Included in v1.0.96:

- **Discs without lines** (C.3: 70 discs read to zero lines, Escape the
  counterpart of the owner's project). Those discs draw their text in
  one go with "tile block" instructions over a picture that is already
  there, not with XOR. `cdg.read(data, redraw=True)` also takes a block
  that is drawn anew over the same shape as a change of the line;
  `read_song` tries it when the normal read finds nothing (Escape: 0 →
  91 lines). `cdg_text.is_kept` no longer counts a kept file with no
  lines as done, so C.3 reads those discs again.
- **The language from the lyrics** (1.5.22 reported "?" for every own
  song): `jamendo_trial.lyrics_language` takes the language of the
  lyrics when no language was chosen, for the report and for Whisper.
- **Why B800 changed nothing**: `_starts_on_voice` counts per song how
  many lines it looked at, had no candidate, were too small to move and
  were moved, in the log (`log_voice_start_why`).
- **A round for more than one computer**: `for` may hold a list
  ("MainPC,Pav"); `addressed_to(job, worker, here=False)` for the lists
  that are not about this computer.
- **A new address of the main program is taken at once** (the owner:
  EDE had its own local path as the main program's address; he set
  `\\10.0.0.18\Tools\karaoketool`, but it was not picked up soon
  enough and he restarted the helper). The lane's switch watch reads
  `share.txt` at every check; a changed address ends the lane after its
  round (at once while waiting) and the start takes the new one
  (`helper_share_changed` in the window).
- **No good connection: the place AND the web site** (the owner: EDE
  stood still meanwhile; after every round look at the main program's
  place first, without a round both every 5 minutes, the place first).
  `helper._live(share)`: a share counts only when a round waits or is
  taken there, or another computer said something there in the last
  `LIVE_S` (10 minutes). `session` tries the web site for a found share
  where nothing happens, and serves the share after all when the web
  site does not answer. The lanes' switch watch counts a share only
  when it is reachable AND live: a lane on the web site goes back after
  its round when the place has work (looked at every 30 s), a lane on a
  quiet place goes to the web site after `SWITCH_S` (5 minutes).
- **E.9, other singing aligners** (the owner: try every aligner that is
  allowed, only on MainPC and Pav, with how much they take). New
  `modules/aligners.py`: LyricsAlignment-MTL (Baseline, MTL, MTL_BDR),
  lyrics-aligner (Schulze-Forster, g2p_en instead of the CMU web
  service) and LyricsAlignment-Multilingual (phonemizer + eSpeak NG, on
  the Demucs voice) are installed on the helper in
  `%LOCALAPPDATA%\KaraokeToolAligners` (code from GitHub, missing
  packages with `pip --target` behind the program's own), each run by a
  runner of our own in a process of its own that reports its peak
  memory and GPU memory. The truth is the hand timing; the aligners get
  its words as their text, so word n is word n. SOFA and AutoLyrixAlign
  are only reported (no English/Dutch model; Linux and Kaldi).

Included in v1.0.95:

- **Discs towards 100%** (the owner: solve the small remains and let the
  program do it from then on). A sample of 700 discs of C.3 (27
  October) left 2140 words not read exactly, ~750 with a glyph standing
  for other letters ("everytbhing", "drllft"), 543 held words with dots,
  290 with punctuation stuck to them, 167 censored, ~1270 other.
  `text_check.forms` now finds held words, stutters, quoted words and
  British/American spelling; `confirmed` takes a censored word as the
  lyrics' word; `joined_pairs` adds two lyrics words written as one;
  `split_in_words` splits a word written without its spaces into the
  lyrics' words; a word of glyphs known for long (`TYPO_VOTES`) that is
  one letter from exactly one lyrics word is the disc's own typo
  ("disc_typo"). `Table.learn_near` (in the last pass's learning) votes
  for the letters a glyph must stand for when exactly one glyph of a
  word keeps it from a lyrics word - disc after disc that puts the
  glyph right. `lyrics_fetch.fetch_reference` asks the other ways a song
  can be called (`search_variants`) when no site had it; the old body is
  `fetch_one`.
- **Helpers in sight** (the owner: not every active helper was shown).
  BarWin10 said nothing for minutes while it looked for a round among
  2000 over the network, EDE (through the web site) for two hours during
  a long round. `work_queue.work` now has a keeper that says the last
  status again every 45 s (`Queue.refresh_status`; through the web site
  too). Leftover `.tmp` statuses and `.alive` beats without their round
  older than a day are tidied.
- **A helper that stopped neatly goes from the window** (the owner), and
  says so once in the log.
- **"Remove after stopping"** (the owner): the helper's remove button is
  a tick that goes with "stop now", "stop after this round" and "stop
  before"; it stays over an update.
- **The laptop first** (the owner: EDE was in the laptop's network but
  worked through the web site, which was off). Every helper looks for
  the laptop first, also one installed from the web site; the laptop
  tells its shares in `laptop.json` (`own_shares` from `net share`),
  which a helper of the web site learns (`remember_laptop`); a lane on
  the web site goes over to the laptop after its round when it can reach
  it.

Included in v1.0.94:

- **Quiet logs.** The first 1.5.27 (27 October, 00:21) wrote 35,000
  lines of numba's compiler at DEBUG into `logs/2026-10-27.log` (4.4 MB
  in two minutes): the root logger writes everything at DEBUG and
  librosa's chroma compiles through numba. `logger.QUIET` keeps numba,
  llvmlite, matplotlib, PIL, urllib3, h5py and fsspec at WARNING.
- 1.5.27's first run: Walking On Sunshine finished to 100% at once;
  hand timing within 0.3 s of the disc: Lied_K 86%,
  Lied_J 83%, Lied_Q 78% (the second Jailhouse disc 63%),
  Walking On Sunshine 37%, Black Or White 34%, Copacabana 29%; Escape
  has no lines read yet.

Included in v1.0.93:

- **Counterparts** (the owner: a project's song as a karaoke CD or a
  KaraFun video is its counterpart - "daar hebben we mijn timing en de
  cd versie(s)" - and those come first). `counterparts.find` matches
  every project's credits (`pipeline.song_names`) to the discs and
  KaraFun videos, also when a disc has artist and title the other way
  round ("Jailhouse Rock - Presley, Elvis"); `config/counterparts.json`
  links what the names do not show (Lied_L: "Home to Bel-Air" is
  "The Fresh Prince of Bel Air"). On 26 October: 7 projects with a disc,
  one with a KaraFun video. C.3's last pass takes their discs first
  (`final_pass(first=)`), and 1.5.27 finishes a disc that was only read
  at once, then lays the project's karaoke on the disc's music (chroma
  and dynamic time warping, two recordings of one song) and holds the
  line starts of `timing.json` and `timing_auto.json` against the
  disc's. Measured by hand that evening: Lied_Q 78% within 0.3 s
  (median 0.21 s), Lied_J 83% (0.20 s), Copacabana 29% (0.38 s).
- **An intro and an outro without a logo** (the owner: artists, title
  and the singers' legend; and the outro, so the song does not end
  abruptly). `render_video(intro=)`, on by default; without a logo the
  title, credit and legend stand in the middle and the outro shows the
  artist too. The measuring renders of E.1 keep `intro=False` when their
  style has no intro. C.4's videos made our way (no logo) get the intro
  now as well.

Included in v1.0.92:

- **E.8, the voice as the original minus the karaoke** (next step of
  better listening). `difference.find_lag` lays the karaoke on the
  original (onset envelopes, then the samples), `voice_by_difference`
  fits the karaoke's level per frequency on the quiet quarter of the
  frames and takes it off with a soft mask (the original's phase kept).
  The round (`difference_round`) makes this voice and the Demucs voice of
  the original and lets Whisper hear both; the report gives per song the
  lag, how much energy is left and the share of the lyrics' words heard
  in order on each. On a synthetic song the lag came within 10 ms and the
  error of the voice fell to under half of the original's.
- **A newer reader looks again only where it was unsure** (the owner:
  look again only where letters were not recognised). `video_lyrics.
  sight_again` reads with the given reader only the stretches with
  readings below `SURE` (0.9), keeps the sure ones; `read_video(again=)`
  uses it on the kept sightings, and K.1's "measure again" sends the
  newest reader (`rapid3`, where installed) with every round.
- **1.2: a hand link with a gap** (open since September): linking a
  lyrics word to found words 1, 2 and 4 put found word 3 far to the
  right (`top_col` `[0, 1, 2, 7, 3]`); `_relayout` now gives every found
  word inside a group its column in order.
- Checked: the intro of Lied_A - it comes from `logo.*` in the
  project's input; the project has `logo.png` now (no logo, no intro,
  since v1.0.28).

Included in v1.0.91:

- **C.8, listening against the karaoke CDs with vocals** (the first step
  of better listening and transcription: the discs with vocals as a
  truth set). 543 discs "(with vocals)" have their music beside them; a
  disc's word highlight is a hand timing on that very music, so no map is
  needed (C.1 has to lay a disc on an original first, and only 20
  originals exist). `cdg_vocals` keeps a fixed set of 60 (discs read
  completely first, then spread over the alphabet) in `c8_set.json`,
  makes their karaoke through E.7's rounds (`alone_round`) and measures
  with C.1's `measure` against `truth(song, identity)`; a disc whose
  heard words lie on another tempo than 1 (another recording) is left
  out. It also counts the share of the disc's words Whisper heard.
- **1.5.22 against the original's word timing** (v1.0.87 made it
  possible to time the original's words apart): `own_folder` writes
  `hand_original.json` from `timing_original.json` (on the original's
  clock, `o_start`/`o_end`), the round pairs the made lines with it too
  (`"original"` in the answer), and the report adds a table. A song
  without it keeps its key (no new measurement for nothing).
- **Only where letters were not recognised** (the owner: when letters of
  a CD or a KaraFun video were not recognised, look again only there,
  not the whole file; once in a final state everything can be done
  again). The picture of a disc is read once (`cdg_text`, per reader
  version) and of a video once (its tracks), so looking again is
  already only the recognition; now C.3's last pass also leaves a disc
  that was finished completely before as it is, unless "measure again"
  is ticked.
- Checked: the renaming points of 24 October (Aqua - Barbie Girl,
  Ariana Grande, Adele Brits 2011 live, Alexandra Burke) were all done on
  26 October.

Included in v1.0.90:

- **The time buttons go round** (the owner): `QTimeEdit.setWrapping`
  in `stop_before.ask` - up past 23 is 0, down past 0 is 23, the minutes
  likewise.
- **Stop before survives an update** (the owner: "Het stop voor signaal
  moet een programma update overleven"). The program kept the moment in
  memory only and a helper wiped `stop_before.json` at every start; a
  helper whose lanes ended for an update with a moment set even closed
  instead of updating. Now `stop_before.remember`/`remembered` keep the
  program's moment (and "everyone") in `logs/stop_before_program.json`,
  put back on the buttons after the start; `clear_flags(keep_before=True)`
  at a helper's start keeps a moment still to come, and `serve` updates
  when the moment has not come yet.
- **What the program does** (the owner: "MainPC laat niet zien waar die
  mee bezig is ... Ook als het alleen maar verdeel taken zijn"). On 26
  October it made K.1's copies of 600 new videos for over an hour while
  its chip said only "Geen eigen ronde". `work_queue.set_doing`/
  `doing_now` per thread: `_run_jobs` says how many rounds are done and
  out, `finishing_here(test)` names the test, K.1 counts its copies; the
  line beside the bar, the program's chip and its status file
  (`"doing"`) show it. K.1 now hands out its rounds through `feed` while
  a thread makes the copies.
- **A neat stop is reported** (the owner: helpers have to report that
  they stopped neatly, so they are not missed). `serve` writes a
  "stopped" status per lane with `why` (stop, finish, before, update,
  switch, ended) and `stopped_at`, also through the web site;
  `Queue.stopped_workers` gives them for twelve hours and the window
  shows a grey chip; `helpers_alive`/`helpers_idle` no longer count a
  stopped helper. The program writes one too when it closes for "stop
  before".
- **Rounds of a web helper that left** (the owner: with no web helpers
  the rounds on the web site must not be forgotten): `Publisher.
  return_orphans` puts a round claimed by a web helper that stopped or
  fell silent back here after three minutes and marks it on the relay,
  instead of waiting for the relay's half hour.
- `docs/hernoeming_B299_B300.md` (finished) left the docs.

Included in v1.0.89:

- **The program idle during C.3's last pass** (the owner: MainPC had
  done nothing for a while while a helper waited). `finish_on_helpers`
  ran inside `finishing_here`, so `resting()` held back every own round,
  also those of K.1 and the 1.5 tests (1816 K.1 rounds waited). The
  hand-out now runs inside `work_queue.handing_out()`, which lifts the
  rest for that thread while it only waits for the helpers.
- **Old helper statuses** (the Pav worker that was switched off): a
  status file older than `STALE_WORKER_S` (seven days) is removed by
  `active_workers`; Pav-gpu.json and Pav-cpu.json were moved to
  `_to_delete\stale_workers_20261026` by hand.
- **Tab 2 in one row**: 2.5 Open video, 2.6 Verzamelen en kopiëren,
  2.7 Karaoke-CD's naar video's (the owner could not find the last one
  at the bottom of the tab).
- **Per customer on the storage** (the owner: "Het moet per 'klant'
  bijgehouden worden ... doe maar op de opslag"). Without an output
  folder a profile's videos go to `KaraokeTool_klanten/<name>` beside
  `KT_overflow`; `write_catalog` keeps `catalogus.json`/`.csv` with the
  facts of every video that is there (artist, title, version, language,
  duet, duration, source, quality), the start for lists and a player.

Included in v1.0.88:

- **C.3's last pass after a restart** (the owner: "Het cdg niet kunnen
  vinden is ook bij lokale helpers"). Every restart of 26 October (the
  updates to 1.0.85, 86 and 87) began the last pass anew, and
  `finish_on_helpers` emptied the shared `files/cdg_finish/c3` first -
  while the rounds of the pass before still waited in line. Every helper
  that took one read "No such file" for each of its twenty discs (EDE
  280 times, PAV 82, Probook 60 that day); 531 such rounds of v1.0.86
  still waited beside the 532 of v1.0.87 and were set aside by hand.
  Now `withdraw_finish_rounds` takes the waiting rounds of an earlier
  pass out of the line and removes their files (not those of a round a
  worker is on), and every pass has a folder of its own
  (`cdg_finish/c3/<moment>`); the folder goes when the pass is done.

Included in v1.0.87:

- **The original's own word timing** (the owner: "Appart kunnen opslaan
  van de woord timing van de originele tekst (voor testen en eventueel
  maken van een karaoke versie van het origineel) en de woord timing van
  de eigen-karaoke tekst"). The editor's original lane had words only
  for show, spread evenly over the sentence; now `original_view_cells`
  draws the words an original carries (`words`), and in the word view
  `TimingCanvas._move_original_word` moves or stretches one between its
  neighbours, on the original's clock (the karaoke lines stay). Moving
  a whole original sentence takes its words along. **Save original word
  timing** writes `settings/timing_original.json`
  (`pipeline.save_original_word_timing`: the karaoke clock of the editor
  and the render, and `o_start`/`o_end` on the recording's own clock for
  tests; the previous version kept by `history`). The editor puts the
  kept words back (`attach_original_words`, by line number and text),
  and a video with the original lyrics uses them
  (`_render_timed_lines`). The hand timing of Doet_50_nou_pijn stays
  the karaoke text's.
- **K.1 keeps only the sound** (the owner: "niet de video bewaren in de
  read directory ... alleen onthouden dat die al is geweest met hash en
  kwaliteit ... alleen het geluid van de video in mp3 formaat"):
  `move_complete` writes the mp3, the text and the timing, keeps the
  video's facts in `karafun_read/read.json` (`video_facts`: name, size,
  sha256, picture and sound) and moves the video to
  `_to_delete/karafun_read_videos`; a video of a size the ledger knows
  is hashed and, when it is the same file, set aside without reading
  (`known_video`). C.4 takes the mp3 and its timing as the KaraFun
  source.
- **Priorities** (the owner: "Karafun video omzetten prio na cdg" and
  "geen hoge cdg prio meer, alleen nog voorrang"): K.1's rounds carry
  priority 3, after the CDs' 5; `PRIORITY_KINDS` is empty, so the CD
  rounds no longer keep slower computers from other tests.
- **No limit on a round here** (the owner: "Dat een test taak ronde
  langer dan de 15 minuten loopt is geen probleem, voor de update"):
  v1.0.86's `too_long_here` is gone.
- **The new folder**: 310 KaraFun videos - 87 placed, 187 the same as
  one there, 50 with a CD version (CD before KaraFun), 6 smaller than
  the one there, 1 larger (replaced).

Included in v1.0.86:

- **Updates after the current round** (the owner: "Helper updates niet
  direct, wel gewoon na huidige taak laten zodat geen tijd verloren gaat"
  and "De update na huidige taak ook voor hoofdprogramma"): the v1.0.85
  stops in the middle of a round are gone again, for the helpers and for
  this program.
- **A quarter of an hour at most** ("zorg dat alle tests in stukken van
  maximaal 15 minuten worden gedeeld"): `work_queue.too_long_here` - this
  program takes no round expected to take it longer than
  `MAX_OWN_ROUND_S` (900 s) while a helper is there, so an update waits
  at most that long. In the speeds of 26 October only one kind went over:
  `jam:baseline` on the laptop (81 minutes; 8 on the fastest helper).
  The work a test does here between rounds does not hold an update
  back: C.3's last pass and C.7 keep what they did as they go.
- **No test begun twice** (the owner: "Het gebeurt vaker dat een gelopen
  test weer begint"): `tests_running.json` was only removed when the
  whole run ended, so every restart began every test of the run again
  (C.7 three times on 26 October). `test_panel.done_running` takes a
  finished test off, `add_running` puts on a test put in line during the
  run (those were lost at a restart).
- **C.3's last pass through the web helpers**: the helper on EDE showed
  "No such file" for every disc - the readings were named in a list in
  the payload and the publisher only sent the paths at its top. Paths in
  lists and dicts are sent now, the round names its folder and the hand
  labels, and a round that finished nothing is a failure (done again
  elsewhere) instead of an answer without discs.
- **The web helpers** (the owner: "Weblinks wel prioriteit geven op
  rekenwerk met weinig netwerk verkeer"): the publisher sends the waiting
  rounds with the fewest bytes per second of work first
  (`Publisher.weight`, `choose`), and no more than `WEB_AHEAD` and two per
  web helper at a time (`room`) - before, every waiting round went up.
- **C.7 goes on where it was**: `song_tags.Done` keeps every file done
  with its size and time.
- **The server script**: a missing user is asked, a credentials file
  without a user is made again, cifs-utils is installed when missing,
  the journal is shown when the mount fails, the page is checked at
  `/<ibay>/<folder>/` unless the ibay is Primary (the 403 of 26 October),
  Primary is never made, and Primary is the default ibay.

Included in v1.0.85:

- **Switching web sites** (the owner: "Ook de mogelijkheid om van site te
  wisselen. Groenzwartereiger.nl is nu niet bereikbaar vanwege ip change
  na server upgrade ... Site wordt tolot.net/karaoketool"). The program:
  `relay.json` keeps `sites` (per name the address, keys, home folder
  and server side) and `site` (the one in use, whose settings stay at
  the top so every reader stays as it was); `known_sites`, `use_site`,
  `switch_site`. The settings show a list of sites and **New site...**;
  switching writes at once and offers the helper key to the helpers of
  the share; the program's own publisher follows at its next start.
- **The helper switches too** (the owner: "En dus ook in de helper de
  mogelijkheid om site en interne hoofdprogramma ip te wisselen").
  `helper_settings.sites` - the site in use, the kept ones and those of
  the backups an installation left; `write_web` keeps the old one among
  them. `known_shares`/`write_share` keep every address of the main
  program (`shares.json`); the window offers them in a list. The
  helper's session reads `share.txt` at every look, so a new address
  counts within a minute while it looks for the laptop.
- **Installing over a helper** (the owner: "Client herinstallatie terwijl
  het er al staat zou nieuw instellingen mee moeten nemen en oude als
  backup houden"): the installer the site gives copies `relay.json` to
  `relay.json.backup_<moment>` before it writes the new one.
- **Stopping in between for an update** (the owner: "Tests zo maken dat
  ze tussendoor te stoppen zijn. Zodat nieuwe updates niet hoeven te
  wachten tot een hele test of proces af is"). The program: while an
  installation waits (`INSTALL_WAITING`), its own round is given back to
  the queue (not counted as a try) and left running in the background
  until the program closes. A helper: every `UPDATE_LOOK_S` during a
  round its beat asks whether a newer helper waits; then the round's
  processes are stopped (`on_lost`), the round goes back and the worker
  returns `"update"`. C.3's last pass keeps what it finished as it goes
  (`FinalProgress`, `cdg_text/final_pass_<code>.json`, saved every
  minute, dropped when the pass is complete or older than 14 days), so
  after the restart it goes on with the discs not done yet.

Included in v1.0.84:

- **The tests of 23-25 October.** C.3: 4805 new discs, 4795 read,
  92.8% of the words read exactly; 26% of the discs at 100% read, 309
  read completely and moved (334 in `karaokecd_read`). Its last pass ran
  39 hours and was stopped at the owner's moment; 161 of its rounds of
  twenty discs ran on the laptop while the helpers did 1.5.25, C.6 and
  K.1 - `helper_could_take` only asks for a helper that waits. C.6: 223
  discs, 15 at 100%. 1.5.25: 76.2% of the lines within 0.3 s (69.0% on
  v1.0.79). K.1: 776 videos, none at 100%; 88.3% of the words confirmed,
  90.2% timed; 22154 words unconfirmed and 13783 lines without a front
  are what stands between them and 100% (for later; the owner: first the
  CDs).
- **C.3's last pass on the helpers only** (the owner earlier: "Maak iets
  dat het hoofdprogramma uitsluit van taken als nog rest dingen (zoals
  nu bij c.3) gedaan moeten worden"). `run_jobs(helpers_only=True)`:
  this computer takes no round while any helper is there
  (`work_queue.helpers_alive`), busy or not; only when none is there,
  or when they all wait and cannot take it.
- **Karaoke CDs to videos per person** (the owner: "voor verschillende
  mensen wat maken. Ieder met zijn eigen instellingen zoals achtergrond.
  Ook moet worden bijgehouden wat er al voor die mensen is omgezet, wat
  de bron was ... Een update knop ... Ook een 'rework' optie").
  `cdg_videos`: profiles in `config/cdg_video_profiles.json`
  (background, font, the four letter colours, quality, smoothing,
  folder; `settings_for` lays them over the video settings); a ledger
  per profile (`made.json` in its folder: per song the video, the
  source, the look key, when); `best_sources` per song (`song_key`:
  case, `in'`, `&` and punctuation do not count, brackets do): our way
  from a disc read completely (`own`) beats a KaraFun video read
  completely (`karafun`, `karafun_read`) beats straight from the disc
  (`cdg`); `plan` for update (new, better, gone), rework (also another
  look) and chosen songs. The window shows per person what was made and
  from what, and what waits. A KaraFun source copies no disc to the
  helper, only its timing and music.
- **The intro per disc** (the owner: "Houd per cdg liedje bij tot waar
  de intro logo e.d. lopen zodat de eigen intro er overheen gezet wordt
  bij de video's"): the render returns `intro_end`, `first` and `last`;
  they are kept in `cdg_text/intro.json`; an entry with `"fixed": true`
  is passed to the render as it is (`cdg_render.render(intro_end=)`).
- **C.7, the song tags** (the owner: "Cdg teksten en de mp3's hebben
  vaak tags. Haal degene weg die niets met de artiest/titel/versie te
  maken hebben. Maak het uniform"): `song_tags` - artist, title and
  version from the file name (brackets after the artist and at the end
  of the title are the version), every other tag and the picture out,
  the sound copied (`-c copy`); a file with exactly these tags is not
  touched. A sample of 150 files had album 102 times ("Karaoke
  Diversen" 68), genre 97, comment 95, artist only 38. The readings
  (`cdg_text/*.json`, `karaokecd_read/*.json`) get the same three
  fields. `cdg_truth.search_names` leaves "(with vocals)" out of the
  search for lyrics.
- **The manual in one language** (the owner: "Als ik de taal op nl heb
  staan moet de hele handleiding Nederlands. Op 'en' wil een volledige
  Engelse handleiding. Handleiding is ook niet bijgewerkt. Dat moet voor
  alles dat wordt gebouwd gebeuren"). `docs/manual.md` (English with
  Dutch button names) became `docs/manual_en.md` and
  `docs/manual_nl.md`, brought up to date: the test panel as a table of
  the tests there are now, the helpers, the karaoke CDs and KaraFun
  videos, Karaoke CDs to videos. `gui.manual_text` picks the language and
  adds a chapter per installed private part. A rule of the work from now
  on: every build updates both.
- **The private parts as plug-ins** (the owner: "Per prive onderdeel een
  aparte subdir. Ook een aparte zip bij oplevering. Echt behandelen als
  plugin"). `private/<part>/__init__.py` with `plugin.json` (titles,
  `needs`) and `manual_nl.md`/`manual_en.md`; the names to import stay
  (`private.relay` is the folder now; `web_relay` lives in it).
  `plugins._load` loads folders only, skips a part whose needs are not
  installed (`missing`), and moves the old flat files aside at the first
  start (`tidy_old_layout`, into `_to_delete`). Delivery: a zip per part
  (`KaraokeTool_private_<part>_v<version>.zip`) besides the one with all
  of them; the updater takes `--private` more than once, and an update
  from the program brings only the parts that are installed
  (`self_update.installed_part_zips`).
- **The server script** (the owner: "bij de instellingen van de
  webserver bij server bestanden ook een bash script ... specifiek op een
  sme server (ondertussen 11) ... en maak het reboot bestendig"):
  `relay.server_script` fills `server_setup.sh.in` from the settings
  (new: ibay, folder, mount point, CIFS share and user): a systemd mount
  with a credentials file, the folders for `www`, the ibay with PHP 8.1+
  (`PHPVersion`) and `PHPBaseDir`, `AllowOverride` through
  `templates-custom`, the web files from a kept copy, and
  `kt-relay-check.service` that does it at every start; `--check` only
  looks. Its messages go through `t()` (`relay_sh_*`). `.user.ini`
  carries PHP's limits.
- **The helper's settings** (the owner: "Helper heeft een kleine settings
  knop met submenu nodig"): `helper_settings` behind a ⚙ button in the
  helper's window - the main program's address (`share.txt`) and, with
  the web site part, its address and key with **Sign in** (asks the site
  with `ping`).
- **The files on the owner's computer** (by hand, not by the program):
  991 names made right after the owner's lists (with vocals, backing
  vocals, "The" at the end of an artist and to the front of a title,
  swapped first names), 125 duplicates out (9 the same disc), 30 artists
  with first names swapped back where the right name was elsewhere in
  the collection.

Included in v1.0.83:

- **C.3's final pass on the helpers.** On 22 October it did about four
  discs a minute on the laptop alone (finishing every disc: filling and
  confirming every word, searching other lyrics on the internet) - a day
  for 6282 discs, the helpers idle. `finish` is split into
  `finish_song` (anywhere) and `keep_finished` (here); `final_pass`
  learns here (saying "disc N of M", the share and when it is done,
  `_where`), then `finish_on_helpers` puts the discs out as rounds of
  `FINISH_BATCH` (20): the table of the final pass and the readings go
  along, each helper fetches the lyrics itself and sends back every disc
  finished (`run_finish_round`, kind `cdg_finish`, priority like the
  readings); the program keeps them. It takes such a round itself only
  when no helper waits that could: `work_queue.resting` no longer counts
  the asking thread.
- **The CDs to videos from a button** (the owner: "dus ook alles wat
  naar de 100% goed map was gegaan en die op onze manier gemaakt kunnen
  worden. Haal het bij test weg, en zet het als (laatste) knop op tab2";
  "Het video maken ook via helpers natuurlijk ... Laat me ook een
  uitvoer map aangeven"; earlier: "Ik moet het wel kunnen instellen met
  bijvoorbeeld de achtergrond. Ook een tijdsindicatie, kwaliteit
  instellingen om het sneller/beter te laten gaan").
  "Karaoke CDs to videos..." is the last button on the video tab; C.4
  left the test panel (`experiments.background_actions`) and runs like
  a test - beside the tests that run (first in line), or at once. The
  discs of `karaokecd_read` (with their `.timing.json`) are in the list,
  made our way (`cdg_videos.timed_lines`, `video.render_video`: our
  letters, our sweep, the singers); the others straight from the disc.
  The window has the output folder (`order["out"]`), the quality
  (`QUALITY`: fast 960x540/25, normal 1280x720/50, best 1920x1080/50 with
  a slower encoder; `Look.preset`, `render_video(preset=)`) and about
  how long it takes and when it is done (`estimate_s`: measured per
  quality where there is, `MAKING_PER_MINUTE` otherwise, over the
  computers there are). Every video is a round for the helpers.

Included in v1.0.82:

- **No rounds here while a test finishes its own work** (the owner:
  "Maak iets dat het hoofdprogramma uitsluit van taken als nog rest
  dingen (zoals nu bij c.3) gedaan moeten worden. Wel dan tests
  doorzetten naar helpers (eerst 1.5.25, dan de rest)"). C.3/C.5/C.6
  (after their rounds: the final pass, the sheets, the moves) and K.1
  (its pictures) run that part in `work_queue.finishing_here()`; while
  one does (`work_queue.resting`), this program takes no round of any
  test, inline or in its lanes. On 22 October C.3's final pass and K.1's pictures held the
  laptop for hours after the rounds.
- **Tests added during a run** (the owner: "ook de mogelijkheid om
  tijdens een test te wisselen (als we een nieuwe ronde c.3 gaan doen
  bijvoorbeeld, er komen weer veel cdg bestanden en karafun video's aan
  binnenkort)"). `start.json` while tests run no longer waits: its tests
  go in line of the run that goes on (`GUI.add_tests_by_code`,
  `cdg_watch.ask(code, first)`) - after those that wait, in their order,
  or with `"first": true` ahead of them, beginning beside what runs
  (`cdg_watch.is_first`); `start.done.json` says `added`. A test after
  the others begins as before: when computers stand idle.

Included in v1.0.81:

- **Hand out more, do less** (the owner: "Erg veel wachttijd weer,
  helpers krijgen niets of niet veel. Misschien moet met dit soort taken
  het hoofdprogramma meer doen in het verdelen en minder zelf doen. Als
  er andere oorzaken zijn door grote opslag ofzo, daar wat beter mee om
  laten gaan"). On 22 October at 10:31 seventeen answers of C.3 waited
  up to six minutes for the laptop while no round waited for the
  helpers: C.3 hands out new rounds as answers are handled, and handling
  one (learning, filling, confirming, comparing, keeping) took the laptop
  5-10 s, beside rounds of its own and K.1.
  - `cdg_survey.keep_reading`: an answer is learned from and kept as
    read; `finish` comes once, in the final pass (which did it again
    anyway). The table and the overview are kept every
    `ROUNDS_SAVE_EVERY` (100) discs.
  - `work_queue.helper_could_take`: the program takes no round of its own
    (inline or in its lanes) while a helper waits that has what a
    waiting round needs - its own round held up the answers and the
    next rounds of the test.
  - `cdg_text.is_kept`: which discs to read is told from the first 4 KB
    of the kept files (the disc's stamp and the reader's version come
    first) instead of 1.5 GB of readings (16 minutes at the start of
    C.3, the helpers waiting).
  - An answer of another run (`run`) or other code (`version`) is left to
    that run while it is open (C.3 and C.6 both read discs, and each
    took the other's answers), set aside when it is over
    (`log_stale_answer`): on 22 October C.3 took five failed answers of
    the run before as its first rounds and stopped.
  - Twins only at the end of a test (the owner: "Alleen op het einde
    testen door anderen laten overpakken. Volgens mij gebeurd het nu ook
    tussendoor omdat er niet genoeg werk is voor iedereen"). A run that
    still puts out rounds keeps a mark in `kt_work/feeding`
    (`Queue.mark_feeding`, fresh for `FEEDING_FRESH_S`); while one is
    there, a worker without work waits instead of doing a round another
    is on (`Queue.still_feeding`).

Included in v1.0.80:

- **CD rounds per test.** On 22 October C.3 stopped early: "12 rondes
  achter elkaar gaven niets bruikbaars terug (FileNotFoundError)". C.3
  and C.6 read the same discs at the same time under one job name
  (`cdg|version|disc`): the test that was done with a disc removed its
  copy while the other still needed it, and C.6's end cleared copies of
  C.3 not out yet. Now `cdg|code|version|disc`, copies in
  `files/cdg/<code>/`, and each test clears only its own.
- **B800 freer** (1.5.22 on 22 October: "Regelbegin op de inzet van de
  stem" +0 / -0). The new start may lie past the end of the first
  syllable, up to the next one (the first syllable gets at least
  `VOICE_WORD_LEAST_S`); `VOICE_MARGIN` 0.08 (was 0.15).
- **K.1 after its first run** (100 videos, 0 at 100 %; 93.8 % of the
  words confirmed, 82.4 % timed; `no_time` 4092 of 5847 rows to check):
  1668 lines had no colour front, 765 of them the line shown before or
  after it is sung (its text in a sung line) - those are left out
  (`echoes`); the others say `no_front`. 207 sung lines had fewer
  measured words than words (mostly one or two): `_word_times` matches
  the measured ones by their letters and gives the others a time between
  them by their letters (`estimated`).
- **The mp3 of a KaraFun video at 100 %** (the owner: "ook de mp3 maken
  van de video, met zo min mogelijk verlies. En bij de rest zetten").
  `make_mp3`: the sound taken over unchanged when it is mp3, else
  `MP3_RATE` (320 kbps) with its own sample rate and channels; checked
  against the video's length (1 s); made before the video moves - when
  it fails, the video stays. Videos in `karafun_read` without one get it
  at the next K.1.
- **K.2**: the videos indexed once by the words of their titles
  (`prepare`); 1086 songs against 10,500 videos took 78 s here, now
  0.01 s. `karafun_channels` is a setting of `youtube.json` (default
  `@karafunnl`, `@karafun`, the owner's channel), kept when the YouTube
  settings are saved; the kept video list is used only for the same
  channels.

Included in v1.0.79:

- **K.1, the KaraFun videos towards 100 %** (the owner: "Ook een begin
  maken van tests om de karafun video's 100% te krijgen").
  `modules/karafun_check.py`: the KaraFun videos (a `karafun` folder of
  the videos, or made by KaraFun by `video_makers`) are read with the
  rounds of 1.5.21 (`video_trial.run_round`; a video measured before is
  only judged again). `check`: every word put right by the lyrics when
  read almost right (`text_check.fix_words`), confirmed
  (`text_check.confirmed`) and timed (a colour front); complete when
  every line of the lyrics is found, every word confirmed and timed.
  `karafun_check/overzicht.csv`, `nakijken.csv` (video, line, time, read,
  now, why: unconfirmed, no_time, lines_missing, no_lyrics) and per video
  `<name>_nakijken_<n>.png`: the lines to check cut out of the video, with
  what was read under each. Pairs the lyrics put right in two songs go
  into the reader's corrections (`learn_pairs`, `video_learning`
  state). A complete video gets `.txt` and `.timing.json` and moves to
  `karafun_read`; `checked.json` keeps what was looked at.
- `cdg_watch` also looks for KaraFun videos K.1 never looked at and puts
  K.1 first (`FIRST_CODES`).
- **K.2 (private), the Dutch KaraFun songs with YouTube links** (the
  owner: "een excel met links naar die liedjes op youtube. Alleen
  Nederlandse liedjes (die we nog niet hebben). Anders via het programma
  een query doen met de youtube sleutel"). `private/karafun_links.py`:
  the Dutch songs of the KaraFun list not here yet (title and a word of
  the artist in a name of a video, disc, original or project); the
  videos of the KaraFun channels (`karafun_channels` in `youtube.json`,
  else `@karafun`) through their upload list - 1 unit per 50 videos, kept
  a week - instead of a search per song (100 units, eleven days for a
  thousand songs); `karafun_nederlands.xlsx` with a direct link or a
  search link. `openpyxl` joins the requirements.

Included in v1.0.78:

- **100 % = every word read and confirmed** (the owner: "100% bij alles
  gelezen. Gecheckt tegen internet tekst of woordenboeken (als die ook
  dingen zoals thinkin') snappen"). `cdg_glyphs.is_read`: a word is read
  when it is exact or filled, has no "?" and is confirmed
  (`text_check.confirmed`): in the lyrics, in the word list, read on
  other discs at least `SEEN_LEAST` (3) times, or a sound. A disc is
  `complete` when every word is read; `nakijken.csv` lists the others
  (`why`: unknown, twin, unconfirmed). Overview: `confirmed_words`,
  `checked_words`.
- **Word lists with the forms of their words.** The npm dictionaries
  hold Hunspell stems with affix flags; only the stems were used
  ("walk", not "walked"). `language_packs.expand` applies the prefix
  and suffix rules of `index.aff` (fetched beside `index.dic`; `FLAG
  long`/`num` too), at most `MAX_FORMS` (1.5 million) forms, kept as
  `<lang>.forms`. English: 48 262 stems, 121 275 forms; Dutch 173 370 and
  393 744.
- **Sung forms** (`modules/text_check.py`, shared): g dropped
  (thinkin'), sung words (`SUNG`: 'cause, gonna, ya, 'em, lil', 'til,
  n'...), contractions (`ENDINGS`), letters held (sooo, ooooh), sounds
  (`SOUNDS`: oh, yeah, na-na-na...), words with hyphens part by part.
- **The lessons go to the karaoke videos** (the owner: "Geleerde lessen
  gaan ook door naar de dingen van bijvoorbeeld karafun"):
  `video_on_original.song_texts` puts a word the text reader got almost
  right (one letter changed, added, left out or two swapped) right by
  the lyrics (`text_check.fix_words`), when exactly one word of the
  lyrics is that near and the word itself is confirmed by nothing.
- **New CDs by themselves** (the owner: "Ik hoop er nog meer te krijgen,
  dus de automatisering moet wel blijven"). `modules/cdg_watch.py`: two
  minutes after the start and every hour, discs in `karaokecd` without a
  reading start C.3 - at once when nothing runs, else first in line of
  the run (`ask`/`take_asked`), beside what runs while fewer than
  `MAX_TESTS_AT_ONCE` tests have rounds out. A disc that cannot be read
  does not start it again. Setting "Read new karaoke CDs by themselves"
  (`config/cdg_watch.json`), on by default.
- **Slow computers wait for the CD rounds.** `Smart.waits_for_priority`:
  while a run of CD rounds (`PRIORITY_KINDS`) has rounds out, a computer
  `SLOW_FACTOR` slower than another that is there leaves every other
  round - also one of a kind it never did (21 October: BarWin10 and
  MiniPC3 took E.7 rounds in a moment no CD round waited; 26 CD rounds
  waited for them after).

Included in v1.0.77:

- **Words filled beyond the glyphs** (the owner: "Probeer het ook buiten
  de tekenreeks op te vangen. Door vergelijking met internet teksten en
  woordenboeken"). `Table._fill`: a word with glyphs that are not
  certain becomes a pattern - its certain glyphs, a class for a shape two
  characters share, and for an unknown glyph as many characters as its
  width holds (`FILL_LOW`/`FILL_HIGH` of the disc's usual character
  width) - and is filled when exactly one word fits: from the song's
  lyrics first (`filled: "lyrics"`; the unknown glyph gets a vote), then
  the exact words of the other discs (`"discs"`), then the language's
  word list (`"lexicon"`). At least `FILL_LEAST` (2) certain letters;
  capitals stay capitals; two fitting words: nothing, to be checked.
  Words still open get `why` (`unknown` or `twin`).
- **What to check** (the owner: "duidelijk aangeven waar iets niet wordt
  herkend"; "Bij twijfel moet er worden nagekeken"): `cdg_done.
  write_review` writes `controle/nakijken.csv` (C.3) or
  `nakijken_c5.csv`/`nakijken_c6.csv`: file, line, time, word and why -
  every word not exact and not filled from the lyrics. The overview has
  `filled_lyrics`, `filled_other`, `open_words`, `done_share` and
  `complete`.
- **Done discs out of the tests** (the owner: "Dingen die op 100% staan,
  de txt maken en timing.json en verplaatsen naar tools/karaokecd_read
  en uit de testlijst halen"; "Bestaande video's gaan niet mee"). A disc
  is complete when every word is exact or filled from its lyrics.
  `cdg_done.move_complete` writes `<name>.timing.json` (lines, words,
  syllables with their times) and moves the disc, its music and its
  `.json`/`.txt` to `karaokecd_read` beside the videos folder, never
  over something there; `verplaatst.csv` keeps the list.
- **C.6**: as C.5 with five discs per font (`representatives(per_font)`),
  sheets named `<font>_<n>`, and per disc `<font>_nakijken_<k>.png` with
  the lines that hold a word to check.
- `restjes.csv` holds only glyphs not known; the shapes two characters
  share (decided by their word, 311 000 times over the discs on 21
  October) are in `tweelingen.csv`.

Included in v1.0.76:

- **Idle computers get the next test** (the owner: "Er staan er nu 2
  niets te doen. Zouden die niet taken krijgen buiten de zware om?").
  On 21 October BarWin10 and MiniPC3 (8 GB) waited beside 17 rounds of
  1.5.25 that ask for 12 GB: they did not leave those rounds as too big,
  they could not take them, so v1.0.75 did not count them; and C.5, only
  finishing its pictures here, filled one of the two places.
  `spare_waiting` now also names a waiting worker that cannot take any
  waiting round (meant for it or for anyone); `tests_with_rounds` counts
  only tests whose open run has rounds waiting or worked on;
  `MAX_TESTS_AT_ONCE` is 3 (the next in line may be big as well: 1.5.22
  after 1.5.25, then E.7 comes); after a test begun this way the program
  waits `SPARE_PAUSE_S` (5 min) so its rounds are out and taken first.

Included in v1.0.75:

Phase 1 of the owner's way to 100 percent: one song per font brought to
100 percent, then a larger set, then everything again for what is left.
On 21 October, after C.3 had read all 6330 discs, 87.2 percent of the
words were exact; of 165,855 letters in 150 discs 90.2 percent were
learned, 2.6 percent put together from known glyphs, 4.2 percent a bar
that is "I" or "l", 1.8 percent with votes that disagree, 1.1 percent
with no vote at all. The discs fall in 46 fonts; the largest 10 cover
92 percent of them.

- **Characters checked by hand** (`cdg_glyphs.load_labels`,
  `glyph_labels.json` beside the table, kept apart from it because the
  program writes the table): a checked character wins over every vote,
  "I|l" marks a shape two characters share. A word of checked glyphs
  only is `verified`; the overview counts them (`verified_words`).
- **More to learn from** (`Table.learn`, every part once per disc:
  `ocr`, `lyrics`, `intro`):
  - a word the reader was not sure of teaches its one unknown glyph,
    when every other glyph of it is certain and is what the reader read
    (`_one_unknown`, words of two glyphs or more);
  - the lyrics are learned also when they came after the reading - C.3
    fetched them for 81 percent of the discs only after reading them;
    the final pass (`cdg_survey.final_pass`) first lets every disc learn
    from its lyrics and title screen, then reads every disc;
  - the title screen (`cdg.intro_glyphs`, bands of the screens before
    the first sung line) shows artist and title in the disc's font; a
    band whose words have the lengths of the file name's words votes for
    their letters, in the case the glyph's height allows.
- **Certain in more ways** (`Table.choice`): 20 votes or more with 60
  percent of them; a shape one or two pixels from exactly one known glyph
  (`Table.nearest`); the mark of the letter with its outline
  (`cut_line(..., text)`, the 6th field of a glyph; `glyph_choice`) when
  the fill was cut wrongly. Two characters that keep 80 percent of the
  votes between them are for the word to decide (the lyrics).
- **Words**: a word gap per font (`Table.gaps`, from where the reader
  split words, `gap_from`); a bar is "I" alone or before an apostrophe
  and "l" after a small letter (`_by_place`); of several fitting words
  one five times as common wins; syllables ("to-mor-row", "to- mor-
  row", a word broken over two lines) become one word with
  `syllables` (`_join_broken`, only when the joined word is known).
- **What is not sung**: directions ("SPEAK:", "Instrumental", "x2") are
  marked `kind: instruction` and left out of the comparison with the
  lyrics; backing vocals (in brackets, or letters a quarter smaller) are
  marked. The comparison counts its differences: `diff_spelling`,
  `diff_word`, `adlib_lines`, `instruction_lines`, `backing_lines`.
- **The legend** is read from its glyphs (`legend_glyphs`) when every
  glyph is certain.
- **Other lyrics**: a disc still below 70 percent after every site's
  text is looked up by its first exactly read lines
  (`lyrics_fetch.search_by_text`, Genius' search) and held against what
  is found (`lyrics_site` "search: ...").
- **Tesseract** reads in every installed language of `cdg.LANGUAGES`.
- **Language data fetched when a language turns up** (the owner;
  `modules/language_packs.py`): every disc gets its language
  (langdetect, among the languages there is data for; `language` in the
  overview, `cdg_text/languages.json`). The word list of that language
  (the Hunspell stems of the `dictionary-<lang>` packages) is fetched
  once into `models/dictionaries` and decides shared shapes like the
  lyrics do; the exact words are kept per language as well
  (`Table.lang_words`). A language three discs have gets its Tesseract
  data (`tessdata_fast`) in `models/tessdata`, the English data copied
  beside it; Tesseract is then pointed there (`tesseract_options`), on
  this computer and - through the rounds' `languages` - on every helper.
  A fetch that fails waits a day.
- **Our own intro on CD videos** (the owner): the intro stands until
  the disc wipes its title screen to draw the lyrics (`Reading.clears`,
  `cdg_render.intro_until`). In Summer Of '69 the Sunfly title screen
  stood from our intro's end (3.0 s) to the wipe at 4.3 s.
- **CD videos: the text in the middle** (the owner; the letters stay the
  disc's until a disc is read 100 percent): the band of rows the sung
  lines use over the whole song is moved, once per song, to the middle
  of the picture (`cdg_render.centre_shift`, `shifted`); Sunfly draws
  its lyrics low on the screen (Summer Of '69: rows 86-200, moved up 36).
  A test renders a disc and checks that the first wipe in the video falls
  on the disc's moment within one frame, with our intro and the move.
- **Memory only told when it goes wrong** (the owner): measured as
  before, but logged only above half the computer's memory.
- **ffmpeg seen at once after its installation**: winget changes the PATH
  of new windows only, so an ffmpeg installed by the helper or by
  `KaraokeToolGUI.bat` was seen after a restart. The batch files now add
  winget's folder to their own PATH, and `ffmpeg.find_executable` looks
  in winget's links and packages and in the PATH as the registry has it
  now - found so, the folder is added to the program's PATH for the tools
  it starts.
- **What was on a helper's computer before**: `installed_by_helper.txt`
  also notes `present python` / `present ffmpeg`; those stay when the
  helper goes. A helper that noted nothing ("unknown") had installed both
  (the owner: so far only his own computers) - they go, as before. The
  Visual C++ runtime stays.
- **The web site for helpers in the settings** (the owner; private
  part, `relay.build_group`): on/off at once (`relay.set_enabled`: the
  publisher pauses or goes on, the helpers of the share are told through
  `relay_helper.json` with `"enabled"` and stop or start going through
  it; `read_config` gives nothing for a switched-off `relay.json`);
  address, key ("New key", "Copy key", "Open the site"), home folder,
  helper key; the server's data and store folders, the waits
  (`KT_STALE_S`, `KT_WORKER_FRESH_S`, now settable in `config.php`) and
  whether it answers at all (`KT_ENABLED`). "Make the server files..."
  writes `index.php`, `.htaccess` and `config.php` (only the hash of the
  key goes to the server). "Keep the keys" writes
  `config/relay_backups/relay_keys_<moment>.json` with this computer's
  keys and the helpers' keys the relay knows (new action `keys`, main
  key only); "Put the keys back" adds the missing ones to the relay
  again. "Guide" opens `private/web_relay/README.md`, rewritten as the
  guide to set up the server, also again after an upgrade.
- **Lyrics sites never used are gone** (the owner): Letras and AZLyrics
  (both off in his settings; Letras answers 403, AZLyrics a page without
  lyrics) - their entries, finders and parser. And the lyrics are now
  fetched from the sites the owner chose: `fetch_reference` without
  `sources` asks `lyrics_sites.active_sources()` - C.3 asked the
  program's first three, AZLyrics among them, and not LRCLIB or
  Songtexte.com. Songs fetched before are asked at the sites they missed
  the next time they are needed.
- `READER_VERSION` 4: the discs are read again where a test asks for it.
- **C.5** (`modules/cdg_fonts.py`): the font of every disc, per font the
  disc with the most words that is no duet, read again; in
  `cdg_text/controle` per font a sheet of every shape with its number and
  character (blue checked, green learned, orange put together or nearly
  known, purple one of two, red unknown) and its .csv with the keys,
  pictures of the lines with the character under every glyph (12 lines a
  picture), and `restjes.csv`/`.png`: the glyphs not known over all
  discs, the most frequent first. The overview has a `font` column.
- **Tests sooner** (the owner: "kijk of de test sneller kan"). A round
  of 1.5.16 made 18 variants (Pav 72 min a song, MiniPC3 6.8 h); it now
  makes `ROUND_VARIANTS` - all models, without two aligners, voice start -
  and 1.5.26 (`full`) adds the leave-one-out variants. The separation and
  the transcription come from the store when the same audio was done
  before (their recipe is audio and model, not the program version);
  `steps` per round (separate, whisper, coupling, timing, variants) shows
  in the report where the time goes (a separation of seconds came from
  the store).
  1.5.25 runs 1.5.16 on a quick set: 5 songs per language, chosen once
  (`quick_set.json`) from the spread of the last results.
- **Big rounds not for slow computers** (the owner: "grote taken (die
  pakken de trage pc's niet op) - kleine taken (trage pc's beginnen
  meteen aan deze ..."). `Smart.too_big`: a round of at least `BIG_S`
  (20 min) that this computer does more than `SLOW_FACTOR` (2.5) times
  slower than another one that is there is left - also when meant for
  it and after waiting; the computer takes small rounds. A computer that
  only found such rounds says so in its status (`leaving`), and the GUI
  starts the next test for it (`spare_waiting`, at most
  `MAX_TESTS_AT_ONCE` 2 tests at once). Priority work (C.3) still comes
  first.
- **The time of a round from the rounds of now** (the owner: "Tijd
  voor iedere ronde opnieuw berekenen, history alleen gebruiken voor
  initiele weergave"). 1.5.22 rounds took about 1.5 times the
  expectation: Pav's estimate was the mean of 65 rounds of all versions
  (29 min) while its rounds now take 42-67 min. `note_speed` also keeps
  the last rounds with their version (`speeds_recent.json`);
  `read_speeds()` counts per class only the newest version with rounds,
  per worker its last `RECENT_ROUNDS` (3); a worker without one is
  estimated from the others. The rounds of all time (`history=True`)
  only count until a round of the newest version is done.
- **The store no longer holds up a round** (the owner: "1.5.22 schiet
  niet op. Ik zie ook weinig gebeuren qua processor"). After every
  result kept, `_after_adding` tidied and wrote `index.json`/`index.md`,
  reading every `meta.json` of the store over the network; with a piece
  per line span the store is large. On 21 October a 12 s slice took
  Whisper 20 s and then 13 minutes went by; one own round of 1.5.22 had
  12 such pauses of 6-34 minutes. Now `index_if_due` does both in a
  thread of its own, at most every `INDEX_EVERY_S` (30 min); the
  program's store keeper looks every 5 minutes.
- **B800** (off at first, not in "all models"): a line's first syllable
  is moved onto the rise of the voice nearest to it (0.3 s back, up to
  1 s on), never before the previous line's end, and only when the voice
  rises clearly and the move is at least 0.1 s. 1.5.16 on v1.0.74: 158
  of the near misses were early, 43 late.
- First and second words: the report counts per line how far the first
  and the second word lie from the hand timing, to see whether a wrong
  line start carries on.

Included in v1.0.74:

- **C.3 slowed down to one disc per 90 seconds.** From about 28 discs a
  minute at the start, C.3 went down to one per 90 s after some 2780
  discs, with 70 answers waiting. `Table.explain` tried every unknown
  piece as known glyphs side by side - also a logo or a big title of
  192x288 pixels, which took 43 s - and forgot every outcome at the next
  disc (the cache was cleared at every `learn`), so the more glyphs were
  known, the longer every disc took. Now:
  - a piece taller than the tallest known glyph or wider than
    `MAX_PARTS` of the widest is not tried;
  - a glyph must fill the piece's first column exactly (a dot or a comma
    fitted the start of nearly anything, so the search branched without
    end);
  - a try stops after `MAX_TRIES` comparisons;
  - what was found is kept; a piece that was not explained is tried again
    only when the known glyphs grew by `RETRY_GROWTH` (10 percent).

Included in v1.0.73:

- **C.3 keeps every disc at once.** The readings came in, but C.3 wrote
  `cdg_text` only when all 5687 discs were done; until then they stood
  in memory, and every restart of 20 October threw them away (the folder
  still held the 63 discs of C.2 from 13:00). Now every answer is kept
  as it comes (`cdg_survey.finish`), the glyph table and the overview
  every `SAVE_EVERY` discs, and a disc kept is not read again. An open
  run of older code is given up (`log_cdg_run_renewed`) - C.3 kept
  reading with the code of 1.0.69 it began with - and its waiting rounds
  are taken back.
- **The time estimate counts the rounds still to come.** The forecast
  only knew the rounds in the queue; with portions (1.0.70) that is at
  most 60 of thousands, so C.3 said "4 min". `forecast` now says how many
  rounds it counted, and `Steps` takes the rest at the same pace.
- **The text read by the exact shape of the letters**
  (`modules/cdg_glyphs.py`). A CD+G font draws every letter with the same
  pixels, so a letter only has to be known once:
  - the round cuts every sung line into glyphs (pieces that touch, also
    on a corner; a dot or accent joined to what is under it), each kept
    as its pixels and its height above the baseline (`cut_line`); the
    words of the text reader get their place (`x0`, `x1`).
    `READER_VERSION` 3, so every disc is read once more;
  - the program keeps `cdg_text/glyphs.json`: a word the reader read
    with confidence 90 or more and with as many characters as it has
    glyphs votes for them; a word the lyrics corrected votes twice. A
    glyph is certain from 3 votes of which 75 percent agree. A bar that
    is "I" as well as "l" (`TWINS`) is decided by the word: the lyrics
    of the disc or the words read exactly before;
  - two letters that touch are one piece; it is read when it is exactly
    the pixels of known glyphs side by side (`Table.explain`);
  - an exact word takes its text from the glyphs and the lyrics no longer
    respell it (except a clean version, as the owner wants); the score
    is the share of exact words, measured against the disc itself.
  - At the end every disc is read once more with all glyphs known by
    then. Measured on the 15 discs here, without lyrics: 89.0 percent of
    the words exact (the 15 discs share few fonts; two fonts were seen
    on one disc only). Where the glyphs and a confident reader differ,
    the glyph was right (the reader took "h" for "n" and "f" for "t").
- **Another version of the lyrics.** A disc that fits the lyrics the
  sites agreed on for less than 70 percent is held against every site's
  own text (`lyrics_fetch.site_versions`); still below: status
  `other_song`.
- Overview columns: `exact_share`, `exact_words`, `glyph_words`,
  `unknown_glyphs`, `lyrics_site`. The report has the spread of the
  exact share.

Included in v1.0.72:

- **The memory leak of 20 October.** The memory log of v1.0.71 named it:
  everything held was made by `relay.release_zip` (`relay.py:947`),
  through `glob` and `pathlib`. At every start the program packs itself
  for the helpers on the web site when the site has another version.
  `Path.rglob("*")` listed the whole program folder and threw the
  left-out folders away only afterwards - and `helper\kt_code\<copy>`
  (the code copy of a resumed run, made at 12:36) holds junctions back to
  the program's folders, `helper` among them. On Windows `pathlib` and
  `os.walk` follow a junction as a folder, so the list went
  `helper\kt_code\<copy>\helper\kt_code\...` without end: about 600 MB
  per two minutes, up to 31 of 32 GB. The site has stood at 1.0.66 since
  12:02, so the helpers through the web site got no new program either.
  Now `filesystem.walk_files(root, skip)` walks with `os.scandir`, does
  not enter a skipped folder and never follows a link or junction
  (`filesystem.is_link`). Used by `release_zip` and `upload_tree`;
  `helper._newest_in` and the GitHub export skip junctions as well.

Included in v1.0.71:

- **Waiting jobs read once per change.** With C.3's 5610 rounds waiting
  the helpers got nothing: the cache of waiting jobs was emptied whenever
  it held 5000, so every look read every job again - over the share, by
  every helper, and in the program every 5 seconds for the forecast,
  which did not use the cache at all. Now the folder is looked at once
  (`waiting_files`, `os.scandir`: on Windows the times come with the
  listing), the cache holds up to 50 000 and forgets the jobs that are
  gone, and the forecast and the "leave it to a faster one" sum use it.
- **The memory tracer names the part of the program.** v1.0.70 showed
  where the memory was made ("glob.py", "pathlib": 1 GB of path names
  held) but not which part of the program held the lists. The tracer
  now runs from 1 GB (it costs time) eight frames deep, and the log
  names the line that made it and the line of the program that called
  it ("glob.py:456 <- work_queue.py:...").

Included in v1.0.70:

- **The memory watch measures on Windows.** v1.0.69 logged nothing: the
  handle of the own process and the sizes went to Windows without their
  types (64 bits). Now with them; the program's memory goes into the log
  every 2 minutes from the start, with what Python's own objects hold of
  it (the tracer runs from the start) - far less means the memory sits
  below Python (numpy, a library in C, the network). From 2 GB the places
  in the code that hold the most are logged. The owner saw 24 GB again
  within 15 minutes of starting C.3.
- **The CD tests in portions.** C.3 put all 5663 rounds out at once and
  copied 9.6 GB of discs for them (the disk at 54 MB/s); the bound that
  was meant (60 ahead) only bounded the copying ahead of the feed, and
  the feed took everything. Now at most 60 rounds of a C.2/C.3 run (12
  of C.4) are out at once; the next go out as answers come in. The
  owner: big series in smaller portions from now on.
- **The text reader on the program's computer.** The start installs it
  when it is missing - but the start only installs when
  `requirements.txt` changed since the last good installation, and it
  was back to what it was: `SETUP_LEVEL` 3 makes the start install once
  more.
- **Lyrics looked up without version tags.** "(Seeb Remix)", "(Clean
  Version)", "(Radio Edit)", "(Duet)", "(Eurovision 2012)" behind an
  artist and the like go before the lyrics are looked up
  (`cdg_truth.search_names`); the intro shows the full name, as on the
  disc.
- **Clean versions spelled as the lyrics.** The owner: when a clean text
  comes from an explicit song, it may go back to the explicit words. A
  clean disc (`is_clean`) takes the word of the lyrics in a matching line
  also where it is another word; the reader's own is kept under `read`;
  the overview has a column "clean".

Included in v1.0.69:

- **The program's own memory.** On 20 October the program grew to 23.8
  GB during a test (its own round runs in a process of its own, so it
  was the program itself) until the window hung; nothing in the log said
  what held it. `modules/memory_watch.py`: every 5 minutes the memory the
  program committed goes into the log; from 2 GB Python's allocation
  tracer runs and from 4 GB the places in the code that hold the most
  are logged (every 15 minutes at most); above half of the computer's
  memory the program takes no rounds of its own (`MEMORY_HIGH`) until it
  is under 40 % again - the helpers go on. Where it sat is the next
  thing to look at in the log.
- **Install after the own round.** "Update after current..." in the
  program's row (or `install.json` in the command folder, written from
  elsewhere, `modules/self_update.py`): the newest
  `KaraokeTool_v*.zip` beside the program folder, newer than the one
  running, with its private zip. The program takes no new rounds of its
  own (`INSTALL_WAITING`), finishes its round, starts
  `tools/self_update.py` and closes; that waits until it is gone,
  checks the zips (SHA-256, whole), puts the files in place by the rules
  every installation used (config, cache, venv, kt_data, kt_work, logs,
  input, output, models, bin never), keeps what it replaces in
  `_to_delete\update_backup_*` and puts it back when something fails,
  and starts `KaraokeToolGUI.bat`; the tests go on in their order. The
  log is `logs\self_update.log`.
- **The meter for a new kind of round.** The owner: the first computer
  that finishes a new kind of round gives its time, scaled to every
  other computer, and every next one makes it better. `estimate` already
  scaled by one speed index; now every other computer's time is scaled
  by how the two compare on the kinds both did (`relative_speed`, else
  through their indexes, else as long), and the median of those is
  taken; a computer with no history counts as average instead of
  "unknown". A round that began before anything of its kind was known
  gets its end time as soon as one is (`expected_left`, in the
  forecast, the helpers' chips and the own round at the end of the bar).
  The card against the processor is not told apart yet beyond each lane
  being a worker of its own (the owner: later).
- **Web helpers in the program.** A helper through the web site was busy
  and the program did not show it: the copies of their statuses were
  written once per sync, after the rounds were sent - minutes on a slow
  line - and counted as gone after two minutes. They are written at the
  start, every five rounds sent and at the end (`mirror_workers`), and
  count as long as the relay keeps them (10 minutes).

Included in v1.0.68:

- **Tests go on in the order they ran.** After a restart the program put
  the interrupted tests in the order of the test panel: C.2, started
  first, came after 1.5.16, 1.5.22 and E.7 - hours later. They now go on
  in the order they were started (`_resume_tests`).
- **The letters made smooth before they are read.** The reader of a
  karaoke CD read the blocky letters as they are, enlarged four times;
  now they are blurred at that size and cut again (`cdg._picture`,
  `SMOOTH_RADIUS`). Measured on four discs with their lyrics: with
  Tesseract 86.5 -> 91.8 % of the words in lines found in the lyrics and
  38 % fewer words in doubt; with RapidOCR (what the computers here have)
  86.3 -> 87.0 %. The reader version went to 2, so C.2/C.3 read every
  disc again; which reader read a disc no longer counts as another
  version.
- **C.4 - karaoke CDs straight into videos** (`modules/cdg_render.py`,
  `modules/cdg_videos.py`). The owner saw the trial on Islands In The
  Stream: right timing, a different look, "not very wrong", letters a
  bit wobbly (ffmpeg's xBR). The disc's own picture is drawn frame by
  frame and only its colours are ours: the background goes (our picture
  or colour shows), the waiting colour becomes "before" or the singer's
  colour, the sung colour our singing colour, the rest keeps its own.
  Two ways to enlarge: "smooth" (default) blurs the shape of the letters
  at full size, cuts it with a soft edge and puts a black rim of its own
  round them - made once per screen, every frame only colours it in, so
  it runs at about real time on two cores; "xbr" as in the trial. Before
  the first lines our own intro (title, artist, legend). In the test
  panel C.4 has "Choose...": some discs (search on artist, title or
  code) or all, a background from the store or none, 25 or 50 frames a
  second, the way to enlarge; kept in `karaokecd\cdg_videos\order.json`.
  One round per disc on the helpers (disc, music, background and font go
  along); the video goes to `karaokecd\cdg_videos`, one that is there is
  not made again; no project.

Included in v1.0.67:

- **The store at home for helpers through the web site.** MiniPC2 (a
  helper through the web site) made a Roformer separation again that the
  store at home had long had - and was stopped after 45 minutes as "not
  given a turn". Since v1.0.63 a helper through the relay had no store at
  all (`result_store.configure(None)`), on the thought that a slow line
  made computing cheaper than fetching; the owner: a slow line is for
  checks and retries, not a reason to compute what is already there. The
  relay's server mounts the same network storage, so `index.php` now
  serves the store under `store/` (`KT_STORE`, default `KT_overflow`
  beside `KT_DATA`): read for every key, and a helper may add to
  `separations/`, `transcriptions/` and `pieces/` - never over a file
  that is there. The helper keeps a copy in `relay/store` beside itself;
  `result_store` asks the relay (`KT_STORE_REMOTE`, the private
  `relay.StoreRemote`) when its copy does not have a result, fetches the
  folder (SHA-256 checked, in pieces, `meta.json` last so a half folder
  is never taken for whole, `used.txt` stays where it is) and sends what
  it made (again `meta.json` last; a file sent before an interruption is
  not sent again).
- **How far the own round is.** At the end of the running bar: "Own
  round: <song> - 65%, ~4 min left" from the time it runs against what
  that kind of round takes on this computer (the forecast's numbers);
  past it "longer than expected (+3 min)"; never timed "running 12 min";
  without an own round, when the first helper is done
  (`work_queue.round_progress`, `gui.own_round_text`).
- **The program reads text too.** C.2 began with 294 rounds that need
  the text reader, and the laptop stood idle ("MainPC-program" not
  yellow) while only Pav, on the new version, read discs: the reader
  (`rapidocr-onnxruntime`) was only installed on the helpers. The program's
  start (`KaraokeToolGUI.bat`) now installs it when it is missing - not
  through `requirements.txt`: there it was pinned at `>=1.3`, which has
  no version for Python 3.13 (1.2.3 is the newest that installs), and a
  failure there stopped the whole start. Now a failure is a note.
- **Stop buttons for the program, and for the program with every
  helper.** The bottom of the window has two rows, named: "Program:"
  (stop, stop after current, stop before - as they were) and "Program +
  helpers:" with the same three for everyone, also the helpers through
  the web site. The program writes `helpers_command.json` in the queue
  (`Queue.tell_helpers`; taken back is command `""`, never a removed
  file, as the web site would keep that), the relay carries it like the
  other small files, and every lane looks every 15 s (a helper through
  the web site fetches it every minute, also while a round runs) and
  sets what its own window would set: the stop-now flag, the
  stop-after-current flag or the stop-before moment
  (`helper.apply_command`); a command taken back takes back what it set.
  Stop now asks first. A command written before a lane began does not
  count.
- **Web helpers stay on when the work is done.** The test panel's "stop
  the helpers when all is in" no longer reaches a helper through the web
  site (`RelayQueue.helpers_asked_to_stop`): it waits for the next work;
  only the owner's own stop ends it.
- **The icon on the taskbar.** The owner saw the plain window icon for
  the program. The icon is now built from every picture there is (the
  .ico and the PNGs, for a Windows without the .ico reader of Qt), in
  the program and the helper window, and the program logs once whether
  it came out empty.

Included in v1.0.66:

- **Duets: who sings what.** The karaoke text gets singer tags: `[A]`,
  `[B]`, `[AB]` (also `[A+B]`, `[A&B]`, and `[all]`, `[alle]`,
  `[samen]`, `[both]`, `[beide]` for every singer the text knows) alone
  on a line hold for the lines below, at the start of a line for that
  line only, `[-]` ends them; `[A=Bryn]` alone on a line names a
  singer. Capitals only, so a lower-case word in brackets stays text.
  `TextLine.singer` / `TimedLine.singer` carry it; the timing file does
  not - the render takes it from the text every time
  (`karaoke_text.singers`, the `singers` option of `render_video`, set
  by `pipeline.video_render_inputs` for the karaoke text), so changing a
  tag needs no new timing.
- **Duets in the video.** A line still to come waits in the colour of its
  singer (A light blue, B pink, C orange, D lilac, E turquoise, F pale
  yellow, together gold - far from the green of singing, the grey of
  the past and the red of the crowd) with a badge (`A`, `B`, `A+B`) a
  size smaller just left of it, also while it is sung; once sung it
  greys as always and the badge goes. The intro shows the legend under
  the credit (`A Bryn   B Nessa   A+B together`, in their colours, on
  more rows when it is wide). Everything goes through the drawing calls,
  so the frame cache sees it.
- **The CD+G reader** (`modules/cdg.py`). One pass over the packets:
  tiles, XOR tiles, presets and colour tables. An XOR counts as singing
  only when every pixel it touches was text and stays text (titles drawn
  with XOR and effects do not); a line is the band of text rows around
  it, known by its mask, its top and an epoch per row that a redraw
  raises, and keeps the moment each pixel column lit up. The words come
  from Tesseract (word boxes) or, without it, the program's RapidOCR
  (the line as a whole, the words placed on the gaps of four columns or
  more between them, `word_boxes`/`spread_words`). The singer of a line
  is the colour it waited in (what was there before the wipe, without
  the sung colour and the outline). The legend: the screens before the
  first sung line (every second and at every clear, for the first 90
  s), each colour read where it covers most; a name like TOGETHER/BOTH
  makes that colour "everybody". Measured on the discs here: Islands In
  The Stream (SF278-16) Bryn/Nessa/Tom/Together, 14/16/5/78 lines;
  Shallow Lady Gaga/Bradley Cooper/Both; The Fighter and Strip That Down
  "male/female vocal"; older discs (True Love, Endless Love) have colours
  but no legend - then the letters go in the order of the song.
  `correct` puts the spelling of real lyrics over what was read; the
  times stay the disc's.
- **`tools/cdg_video.py`**: a video of our own from a disc track, with the
  program's look, on the disc's backing track; no project is made (the
  video and what was read go to `cdg_videos` beside the `.cdg`).
- **C.1 - karaoke CDs as the truth** (`modules/cdg_truth.py`, an
  experiment). For every original in `originelen` that has a disc in
  `karaokecd` the program makes the karaoke the normal way (E.7's round,
  on the helpers, in a scratch folder), and its line and word starts are
  held against the disc's. The disc is laid on the original with the
  words Whisper heard there (E.7's straight line), corrected near every
  moment by the median shift of the pairs within 20 s (a band that
  drifts). The words are paired over the whole song, the nearest copy
  within 8 s whose neighbour agrees too - a disc breaks its lines where
  the screen ends, so lines are not paired as lines. Karaoke videos of
  the song are measured against the same truth. E.7's rounds now also
  give their word starts. A dry run on the E.7 rounds of 15 Oct (line
  starts only): Dancing Queen 92% within 0.3 s, Angels 84%, Back To
  Black 82%, Go Your Own Way 80%, Push The Button 80%, Radar Love 67%,
  Smokie 62% (its disc runs at x0.912).
- **C.2/C.3 - the karaoke CDs read and compared** (`modules/cdg_survey.py`,
  `modules/cdg_text.py`, experiments). The owner: first only read and
  compare, render once a minimum share can be chosen, and keep it apart
  from his projects. C.2 takes a sample of 300 (every "(Duet)", every
  disc of C.1, the rest drawn at random, always the same draw), C.3
  all. One round per disc on the helpers (`cdg_read`, needs the text
  reader; only the `.cdg` goes along, copied at most 60 ahead and gone
  once answered), with priority 5 - before the rounds of the other tests,
  after a helper check. Here the lyrics are fetched (the cache first)
  and every line of the disc is looked for anywhere in them
  (`partial_ratio_alignment`): match, repeat (found where an earlier line
  was - a chorus once more), close (65-85, read badly) or extra (only on
  the disc: outro, ad-lib, spoken); lyrics lines no disc line covers are
  missing, except a chorus the lyrics write out again. "x2" marks go.
  Matching lines take the spelling of the lyrics (the reader's word kept
  under `read`), the times stay the disc's. Kept in `karaokecd\cdg_text`:
  per disc a `.json` (everything, with the size/time of the disc and the
  reader version, so a disc is read once) and a `.txt` karaoke text with
  singer tags - a `.txt` the owner changed is never written over -, and
  `overview.csv` (`;` and a BOM, for Dutch Excel). The report: the spread
  of the share of words in found lines (95/90/80/60) for all, duets, old
  (SF001-099) and newer discs, totals and the fifteen lowest - numbers
  and file names only. Dry run on five discs of C.1 with the cached
  lyrics: Back To Black 90%, Angels 86%, Dancing Queen 84%, Go Your Own
  Way 83%, Radar Love 62% (13 lines only on the disc: another version).
- **Backgrounds without a song.** "Add..." beside "Choose..." puts one or
  more pictures in the central store without putting one on a song;
  without a chosen song "Choose..." does the same instead of an error,
  and "Use this one" is off (`pipeline.add_backgrounds`).
- **Helpers with a card: always one mixed lane.** The owner: never a
  card lane and a processor lane side by side, also not for a big card
  and not when "gpu,cpu" is asked for (`choose_lanes`).

Included in v1.0.65:

- **What goes over the relay is checked and comes in pieces.** Every
  file is sent with its SHA-256 and the relay keeps it only when what
  came is what was sent; every file fetched is checked against the
  SHA-256 the relay gives (kept beside the file while it stays the
  same). A file that did not come whole, or a break of the connection,
  is fetched or sent again (three times, after 10, 30 and 60 seconds);
  fetching goes in pieces of 4 MB, so a slow connection far away goes on
  where it broke. The page shows per helper how often it had to try
  again (`relay_retries` in its status). The installer of the web site
  fetches the program the same way (a PowerShell script from the relay:
  pieces, resumed after a break, ten tries, SHA-256 checked, three
  rounds).
- **Helpers on the relay show in the program.** The program fetches their
  status from the relay every minute into the queue here, so the window
  shows them beside the others and the forecast counts them (17 Oct:
  MiniPC2 worked through the relay but did not show).
- **B799 - stop before a moment.** Beside "stop" and "stop after the
  current round", the program's window and a helper's window have "Stop
  before...": a time (24 hours, hours:minutes; tomorrow when it has
  passed today; a second click takes it back, as with "stop after the
  current round"). Until then only rounds that are expected to end in time
  are taken (by what rounds of that kind took on that computer,
  `work_queue.estimate`; a kind never timed counts as an hour). A helper
  closes after its last round that fits; the program closes when the
  work that ran is done. A round still running at the moment itself is
  stopped (back into the queue) and the program or helper closes
  (`modules.stop_before`; the helper keeps the moment in
  `stop_before.json` in its folder, cleared at every start).
- **The program for helpers goes first.** The program put it on the
  relay after all the rounds; a helper being installed from the web site
  waited for it (17 Oct: 404 at the first install).
- **A resume never measures again.** Tests that went on after a restart
  kept "measure again" and so gave up the run that was going on: 79
  rounds of 1.5.16 began anew beside 41 that still waited.
- Texts: the heading of a hanging round's stacks, the yes/no of
  "computes along" and the outcome of W.1 go through the translations.

Included in v1.0.64:

- **Helpers of the web site try again, then stop.** A helper installed
  from the web site that cannot reach it waits ten minutes and tries
  again, five times; then it switches itself off and says so (started
  again by hand). Its lanes end after their round when the site has not
  answered for ten minutes, so the start does the trying. A helper of
  the share keeps looking every minute (for the site and its laptop).
- **W.1 - a short check for helpers through the web site (private).**
  Four rounds of a minute (`relay_check`), marked `relay_only`: the
  program and the helpers of the share leave them, only a helper through
  the web site takes them. The report says who did each and in how many
  seconds. Private parts can now add kinds of rounds (`kinds` in the
  plug-in registry).

Included in v1.0.63:

- **B798 - the work queue over the internet (private part).** The queue
  of the helpers lives on the laptop; when the laptop was taken along,
  the helpers stood still, and no helper outside the home network could
  join. Now a relay on the owner's web site (`private/web_relay`, PHP
  8.3, its data on the network storage) holds the same queue once more:
  - the program keeps both queues in step once a minute
    (`relay.Publisher`): new waiting rounds go to the relay with the
    files and the code they name, rounds a helper took there are marked
    taken here (and back when they come free), rounds taken or done here
    leave the relay (a helper there working on one stops), answers and
    their files come back into the queue here, and the program for
    helpers goes up as a zip with every new version;
  - a helper of the share goes on through the relay when the share has
    been gone 5 minutes (`relay.RelayQueue`: the waiting rounds are
    fetched before every claim, the claim is made on the relay, the
    round's files and code come along, beats, answers, status and logs
    go there), and back to the share after its round when the share is
    there again; the program offers the relay's address and a helper key
    in the queue (`relay_helper.json`);
  - a helper installed from the web site (a page makes a key and an
    installer that fetches the program from the relay) always works
    through the relay and updates from there;
  - tests can be started on the web page too ("the main computer
    computes along" or not), and tests begun on a computer away from home
    ask that question (`work_queue.LOCAL_OFF`; `"local"` in
    `start.json`);
  - every address answers "not found" without a valid key; keys of
    helpers can be revoked on the page.
  Not through the relay: the store of separations and transcriptions,
  and twin rounds.

Included in v1.0.62:

- **1.5.16 on v1.0.60, stopped after 15 hours** (52 of 77 rounds still
  waiting): with the leave-one-out variants a round took 2.5 times as
  long (EDE: 117 to 184 minutes against 67 before).
- **B795 - a long round that still computes goes on.** On EDE a round
  was stopped after 280 minutes as "hanging"; its stacks (B788) showed it
  in the MMS aligner, computing, in the last step of the round. The time
  limit (four times the usual time) now first asks whether the round
  computed in the last 15 minutes: then it goes on, up to three times
  that limit, and the progress watch (B780) still stops it the moment it
  stalls.
- **B796 - the aligners lay a line span once per round.** Every variant
  laid all lines again with WhisperX and MMS, though most lines are the
  same in every variant. While a round measures its variants
  (`lines_laid_once` in `make_song`) the words are kept per line span;
  only spans not laid before go to the aligner. Outside a round (the
  program, the editor) every call lays anew, as before. (WhisperX
  gives a word to the span its middle falls in; with fewer spans per
  call a word on the edge of two overlapping spans can land otherwise
  than before - a small difference, the same for every variant.)
- **B797 - the tests stopped at a moment (private part).** The laptop
  with the program goes away at times. `stop.json` in
  `kt_work/commands` (`{"at": "2026-10-18 07:30"}`, empty: at once)
  stops the tests then, as the Stop button does; what was done is kept.

Included in v1.0.61:

- **B793 - the memory a round needs, as measured now.** The rounds of
  1.5.16 on v1.0.60 were made before anything was measured and kept
  asking `ram12`, so the 8 GB computers stood by. A helper now holds a
  waiting round against the memory measured at the moment it looks
  (`Queue.with_ram_need` in `claim` and `claim_twin`): once rounds of
  its class held little enough (peak + 2.5 GB), a smaller computer takes
  it. A song round of a class not measured yet (1.5.22, E.7) takes the
  most any song round held, since they all make a whole song.
- **B794 - words laid anew in the timing editor.** "Lay words anew" lays
  the words of the lines moved in the editor on the singing again, with
  both aligners, inside the new start and end (`pipeline.relay_words`,
  the same as 1.5.24 per line). Start and end stay where the owner put
  them, the marks of the pieces stay, nothing is saved until "Save".
  Not built: keeping the coupling in the store (it changes with every
  edit of the texts and costs little next to the aligners).

Included in v1.0.60:

- **1.5.16 run 25 on v1.0.59** (79 songs): lines on time 79.95% (+4.28
  against run 21 on the same computer), words within 0.3 s 87.2%. With
  every model on +0.87, the own choice per song +0.79, without the
  pause back -0.52. Without the second aligner per language: English
  -5.8, Spanish -5.7, French -3.8, German 0.0. Words laid anew inside
  lines kept where they are (B779): 79.9% -> 96.3% of the words, 78 of
  79 songs better. **1.5.22 run 24**: 71.40% (+1.45 same computer); own
  choice +1.50, every model on +1.29, without the second aligner -0.04.
  **E.6**: a karaoke video laid on the original 72.1% of the lines
  within 0.3 s of the hand, the program 78.1%, both together 74.7%.
  **E.7**: 42.2% of 481 lines on 18 of 20 originals.
- **B784 - every model off once.** "All models on" gained in both tests;
  which of them carries that is now measured: per model a variant with
  every other one on (`leave_one_out`, "all_but_<model>"). The variants
  that measured nothing for several runs are gone (lrclib, both, notes,
  beats).
- **B785 - 1.5.24 leaves the input alone.** Making the new video ran
  `sync_input_changes`, which rewrote the timing of a project whose text
  file did not parse to the same lines (Lied O: 55 -> 41 lines;
  restored from its history). `video_render_inputs(sync=False)`.
- **B786 - the test button busy also when tests start by file.**
- **B787 - the new words taken over.** "New words" beside the song: the
  newest `timing_words_<date>.json` becomes `timing.json`; the old one
  is kept as `timing_before_words_<date>.json` (never overwritten). Not
  built: laying the words anew in the editor when a line is moved.
- **B788 - where a hanging round stands.** Before a round is stopped for
  hanging, it is asked to write the stacks of all its threads to its
  output (`faulthandler`), so the log says where it stood.
- **B789 - one model in memory at a time, memory measured.** Whisper is
  let go after the transcription, before the aligners load. Every round
  measures the most memory its process tree held (`proc.tree_rss_mb`,
  every 30 s) and gives it as `peak_mb`; the queue keeps the highest per
  class (`kt_work/memory.json`). A computer says `ram<N>` for every size
  it has (4 to 64 GB), and a round asks for its measured peak plus 2.5
  GB (`ram12` while nothing is measured): the 8 GB computers take song
  rounds again once they fit.
- **B790 - E.7 with three texts.** Every original is made with the
  lyrics found online, with the text read from its karaoke video, and
  with both together (online as the base; lines the video shows
  differently and lines only the video has from the video). The program
  chooses per song by its own score (the rise); the report compares all
  three and the choice with the video.
- **B791 - the own choice in the program.** The timing is made twice
  after the coupling - as it is and with every model on - and the one
  with the higher own score (rise) is kept (`own_choice` in the project
  says which). A model of its own, on.
- **B792 - the store keeps more and looks after itself.** The words laid
  by WhisperX and by MMS are kept per song, line spans and step version
  (`kept_piece`, "pieces"), so a round after a crash or another
  computer does not lay them again. A result that cannot be written to
  the store waits in `kt_work/store_pending` and the program moves it on
  every five minutes (also what older versions left in `kt_data/store`
  while the network disk was away). A helper that cannot reach the store
  says so and the program names it in its log; its chip says "(no
  store)". When less than 5% of the store's disk is free, results
  superseded by a newer one of the same kind go first, then what was
  used longest ago (nothing used in the last hour).

Included in v1.0.59:

- **1.5.22 on v1.0.58** (22 own songs, 19 measured): lines on time
  71.1%. Without the second aligner +1.76 (12 songs better, 5 worse) -
  in Dutch the aligners moving the lines costs; the own choice per song
  +2.16 (it picked "without the second aligner" 7 times); notes +0.24,
  beats -0.09, chorus_music -0.37, sources -0.51, no_pause_back -0.73.
  Against v1.0.54 on the same computer (16 songs) -2.35. Three rounds
  failed: their process died with an access violation at the end of the
  round, on MiniPC3 and BarWin10 (8 GB) after 2.5 to 3 hours.
- **B781 - song rounds where the memory holds them.** The 8 GB computers
  crashed at the end of song rounds (Demucs, Whisper, WhisperX and the
  MMS aligner in one process) and hung on others for hours. A helper or
  the program now says `ram12` among what it can when the computer has
  at least 11 GB (`proc.total_ram_gb`), and the rounds of 1.5.16, 1.5.22
  and E.7 ask for it; the small computers keep the other work (reading
  videos, separations, renders). A round whose process died on a helper
  is no longer counted as failed: it goes back for another computer
  (this one leaves it), and after `MAX_TRIES` it ends.
- **B782 - Dutch and German lines stay where they were.** The second
  aligner (B758) moved the lines too: English +6.6, Spanish +4.8, French
  +3.3 in 1.5.16, but German -2.8 there and the owner's Dutch songs
  -1.8 in 1.5.22. In those two languages it now lays the words anew
  inside lines that keep their start and end (`keep_bounds`); the words
  gained in every language.
- **B780 - a round that hangs is seen by its progress, not its clock.**
  On 14 October EDE stood 188 minutes on an own song it does in 38: a
  round only counted as hanging after four times what the usual
  computer takes. Now the helper watches the round's progress: a round
  that says nothing for 15 minutes and whose process, with everything
  it started, computed less than 3 processor seconds meanwhile hangs
  (`run_code._stalled`; `proc.tree_cpu_seconds`: `/proc` on Linux, the
  Windows API through ctypes) and is stopped and handed on at once. A
  computer that is busy with something else still gives a working round
  tens of processor seconds a minute, so it is not taken for a hang;
  when the whole computer was over 90% busy (`proc.system_cpu_times`)
  the starved round gets 45 minutes and is then handed on as crowded
  out, not as hung. A computer that slept (standby, a Windows restart
  that was undone) is seen by the gap in the helper's own looks: the
  watch begins again and that time does not count towards the round's
  limit, which stays the far backstop. The helper's label in the window
  says "(running late)" 15 minutes past its expected end.
- **B778 - helpers on the right version.** On 14 October the helpers
  had fetched v1.0.57 when v1.0.58 went on the share, and began rounds
  of the new test on the old version: a helper only looked for an update
  when it had nothing to do, and waited two minutes for the copy to be
  complete. Now a helper begins no round while a newer installer is on
  the share, also while it is still being copied (`update_coming`): it
  says so, waits and updates. A round of a test begun by a newer program
  is never taken by an older helper (`too_new`); without a share to ask
  it is the sign to update. The window says "waiting for the update
  (1.0.58 -> 1.0.59)".
- **B778 - a round meant for a busy computer.** A round meant for the
  computer that made the song last time (B761) was left to it for 20
  minutes whenever it was there - while Pav had eight such rounds, hours
  of work, EDE stood idle. Now it is left to it only when that computer
  would begin it within 20 minutes: what it still has of its round plus
  a round for every one meant for it that waits before this one
  (`prefer_wait_s`).
- **B759 - lines onto the beat, also when they touch.** In 178 songs the
  variant "beats" moved not one line: a line was only shifted as a whole
  and never when it would touch a neighbour, and karaoke lines almost
  always touch. Now only the start moves (the end stays, the syllables
  are scaled into it), and a start that goes earlier takes the room from
  the end of the line before, as long as that keeps 0.6 s.
- **B779 - the words laid anew inside the owner's lines (1.5.24).** The
  owner times lines by hand; the words in them were laid by the program
  of the day and scaled along. Every 1.5.16 round now also puts the
  program's lines on the hand's starts and ends and lays the words in
  them anew with both aligners (`pipeline.words_within_lines`; a line's
  start and end never move, `keep_bounds`), against the words scaled
  along - both held against the hand's words. 1.5.24 reads that from the
  newest 1.5.16 and, when the new words are better by half a point or
  more, gives every project with a hand timing the new words: kept as
  `settings/timing_words_<date>.json` beside `timing.json` (which is not
  touched), and a new video numbered after the highest there is.
- **E.6 and E.7 - karaoke videos laid on the original through their
  text** (`modules/video_on_original`). Most karaoke videos play music
  made anew, so their sound cannot be laid on the original (58 of 87 own
  videos). The words Whisper heard in the original are the words the
  reader sees, so they are paired by text and the straight line most
  pairs lie on (shift and tempo, 0.85-1.18) carries the video onto the
  original. E.6: per own song, through the coupling, every karaoke line
  gets the video's start of its line of the original, held against the
  hand timing (lines only), beside the program's own timing and the two
  together. E.7: the originals in `karaokevideo\originelen` (20 songs
  without a project) made into a karaoke the normal way with the lyrics
  found online, on the helpers; its line starts held against the video.
  The videos the program rendered of own songs are no measure and are
  left out.
  Tried beforehand on the 43 videos of own songs that were read: 37
  lay on the original through their text (tempo 0.98-1.04). Their line
  starts were within 0.3 s of the hand for 59% of the lines; leaving out
  a start more than 2 s from where Whisper heard the line (a line paired
  with the wrong one of its repeats, `EXPECTED_REACH_S`) made that 72%
  on 78% of the lines - against 78% for the program made from scratch
  (1.5.22) on the same lines, and 74% for the two together. Through the
  coupling to a parody's lines the video does not beat the program; E.7
  tells what it does for a song with only its original.
- **Texts follow the timing.** For three projects the karaoke text no
  longer matched `timing.json`, where the owner had corrected words by
  hand; the texts were set to the timing (old texts in `_to_delete`).
- Tests: `tests/test_v1059.py`; `test_v1018`, `test_v1020` follow B778.

Included in v1.0.58:

- **B777 - the expected end of a round.** A helper says, when it begins
  a round, when it should be done ("began 11:20, expected done 12:05"),
  from how long this computer takes rounds of this kind (a question
  mark when it never did one and nothing is known). The same for a
  round it also does beside a slower helper, and for the program's own
  rounds in its log; the helper's label in the window shows it too.
- **B776 - the private parts packed apart.** The program's zip no longer
  carries `private/`; those parts get a zip of their own per version
  (`KaraokeTool_private_v<version>.zip`), kept as a backup, since they
  never go to GitHub. A test sees to it that no public code imports a
  private part other than through the plug-in loader.
- **Why a version of its own.** Both were first added to v1.0.57 after
  the helpers had already fetched it; a helper only fetches a higher
  version, so they came along as v1.0.58.

Included in v1.0.57:

- **B775 - a restart from afar (private part).** A file `restart.json`
  in `kt_work/commands` restarts the program once it runs nothing: it
  starts `KaraokeToolGUI.bat` anew (so a changed setup is installed
  first), writes `restart.done.json` and closes. The new window writes
  its status, with its version, at once; a `start.json` lying beside it
  is left for the new window, so an update and the next tests can both
  be asked for from afar. The new program outlives the old one: it is
  started in a process group of its own and not registered for Stop.
- **1.5.23 on v1.0.56.** With Demucs' chance fixed, Pav and Probook gave
  the same voice twice; between computers the voice still differs (every
  processor and card rounds its own way), and on the laptop (12 cores)
  even twice on one computer. Whisper in int8 then heard 50 to 74 words
  in the same 45 seconds; in float32 three computers with three
  different voices heard exactly the same 50 words at the same times.
  The int8 of the processor is what makes computers differ. Computers
  with 8 GB (BarWin10, MiniPC3) could not load a float32 model beside an
  int8 one.
- **B773 - Whisper on the processor in float32** (switchable, off until
  measured): instead of int8. It is before the coupling, so no variant
  of a round can measure it: switch it on and run 1.5.16 and 1.5.22
  once. Its transcriptions are kept apart in the store. Whisper keeps
  one model in memory at a time.
- **B772 - no round left to a computer that is late.** On 14 October
  three computers stood idle for an hour beside three waiting rounds,
  two of them meant for one of the three: they left them to Pav and
  EDE, whose time left said 0 - past their estimate, which the rule read
  as "nearly free". Now a computer past its estimate (or without one) is
  no reason to leave a round; a round meant for a computer (B761) is
  never left by it; and a computer that has left waiting rounds to
  others for 10 minutes takes them after all. The next test then also
  begins in time (it waits until nothing of the one before waits).
- **B758 on: the second aligner.** 1.5.16 on v1.0.56 (76 songs): lines
  on time 76.1% -> 79.4% with WhisperX and MMS together, words within
  0.3 s 79.1% -> 87.4%; 56 songs better, 15 worse; every language gains
  words (+5.5 to +11.2), German loses lines (-2.8). It is on now; every
  round measures the program without it (variant "no_two_aligners").
  The choice by the own score (+2.7) took it for only 18 songs; always
  taking it gives more.
- **B774 - when a round began.** The helper's window says "Bezig: <round>
  (gestart 10:25)" and "Klaar: <round> (gestart 10:25, 47 min)", and the
  label of a busy computer in the program's window shows since when it is
  on its round.
- **The second aligner quietly.** torchaudio's forced alignment warns on
  every piece that it goes in version 2.9; the warning is no longer
  shown, and without the function there is no second aligner (no
  failures).

Included in v1.0.56:

- **What 1.5.23 found.** Five computers, the same 45 seconds: the sound
  (ffmpeg) exactly the same on all five; the voice (Demucs) different on
  every one, also on two with the same processor and the same torch
  (about 0.1% in level); and from that small difference Whisper heard
  49, 51, 73, 73 and 76 words, two groups that share only 57-63% of
  their words. Where two computers heard the same word, its time was
  the same (0.00 s apart): what differs is what is heard, not when. The
  hardware does not explain the groups (the same instruction sets
  everywhere; the versions the same but on BarWin10). Demucs shifts the
  sound by a chance amount before it separates, and that chance was
  never fixed. That the score stayed the same on one computer came from
  the store giving back what was made before - Probook, which could not
  reach the store on 8 and 9 October, is the one that changed.
- **B768 - Demucs with a fixed chance.** Demucs is started with its
  chance seeded, so every computer and every run shifts the same.
  Separations kept so far stay as they are (their key is unchanged).
- **B769 - an own compute type kept apart.** A transcription asked with
  a device or compute type of its own (not ``auto``) has its own key in
  the store; 1.5.23's float32 check had got the int8 run back. The usual
  ``auto`` keeps its key: nothing kept is made again.
- **1.5.23 on one computer.** Every computer also separates once more
  with the same chance (the same voice?) and once with another chance,
  and lets Whisper hear that one: how much of what Whisper hears hangs
  on Demucs' chance alone, on that computer. That number decides whether
  hearing twice (two chances, the words heard in both counting as sure)
  is worth building.
- **B771 - tests started by a file (private part).** A file
  ``kt_work/commands/start.json`` (``{"tests": [...], "scope": ...,
  "remeasure": ...}``) starts tests as if they were ticked in the panel,
  when the window runs nothing; when busy, the file waits. The file is
  then moved aside and an answer written beside it (``start.done.json``);
  ``status.json`` says every ten seconds whether the window is busy and
  with what. Only test codes of the panel are taken. A private part may
  now watch something for the owner (``Registry.watchers``); this one
  is never published.

Included in v1.0.55:

- **The test rounds run the later models.** The rounds of 1.5.16 and
  1.5.22 made the timing up to the repair of the lines not heard; the
  word and line models after it (B756 notes, B758 two aligners, B759 on
  the beat) never ran there, and their variants measured exactly 0
  change on v1.0.54. `timing_regression.finish_for` now runs them too
  (off, they change nothing).
- **What 1.5.16 and 1.5.22 on v1.0.54 said.** The computer of the last
  time worked: 56 of 79 and 16 of 21 songs on the same one, 49 and 14
  of them with exactly the same score; the songs on another computer
  carried the whole apparent loss (-3.2 points). On the same computer
  only Probook changed (8 songs, -28.6 to +5.9): its environment
  changed, not the code. The own score per part: the rise of the voice
  at a line start goes with the real score best (Spearman 0.31 and
  0.67), the heard words least (0.30 and 0.04). Choosing per song among
  all variants by the rise alone: 77.5% against 76.3% (1.5.16) and
  73.3% against 72.4% (1.5.22), of a ceiling of 78.4% and 75.0% - about
  half of what choosing per song could give, without the hand timing.
  E.5: of 21 own songs, 19 karaoke videos with subtitles were found,
  one fitted (87% on time, as the program); not taken further.
- **B762 - the program chooses by its own score.** In every round the
  timing with the highest own score (the rise) among the program and its
  variants is measured as the variant "self_choice"; when it holds again,
  the program does so itself.
- **Words only where the hand timed words.** The owner's songs are timed
  per line; their words were only spread over the line, and comparing
  words against that measured nothing (58%). The settings list the own
  songs with a hand timing; ticked ones are word-timed and only their
  words are compared.
- **B763 - hallucinations do not go to the aligner.** Whisper's
  hallucinations (subtitle credits, "thanks for watching", lines in no
  lyrics) went to the forced aligner before the hallucination check
  dropped them, each costing time and a "Failed to align segment"
  warning. The segments the check would drop keep Whisper's times and
  are not sent; when the aligner splits or joins segments, everything
  goes as before.
- **B764 - room before a download.** BarWin10 ran out of disk on 29
  September halfway a Roformer model; the cut-off file spoilt every
  Roformer round after it (B754). Now a model download (Roformer, MMS)
  or a package install that would not leave 2 GB free is not started:
  the part is skipped on that computer and said once; the installer
  needs 3 GB to install and 8 GB for Roformer. Every helper says its
  free space in its status, and its label in the window shows it when
  below 5 GB. A variant that could not run for want of room is left out
  for that song instead of counting as no change.
- **B765 - the end of a test.** A free computer now also does a round
  whose computer is past its own estimate (its time left says 0), a
  round of over 20 minutes when it does not know its own speed for it
  yet, and two computers may join one round (three on it at most), the
  longest-running round first. The first answer counts; the others stop
  by themselves, as before.
- **B766 - tests one after the other, overlapping.** The next selected
  test begins as soon as the one before has no rounds waiting any more
  (only rounds being worked on) and this computer has no round of it
  running; each test still writes its own report when its last round is
  in. This computer does one round at a time across the tests.
- **B767 - 1.5.23, the computers compared.** Every lane does the same 45
  seconds of the same song, step by step (sound, voice, Whisper as set,
  the aligner, Whisper on the processor in float32), and keeps a
  fingerprint per step beside what the computer is (processor and
  instruction sets, cores, memory, card, compute type, threads,
  versions). The report shows per step which computers give exactly the
  same and where they part.
- **Quicker rounds.** A round makes the timing a dozen times on one
  coupling (the variants); the heard words, the chroma of the karaoke and
  its beats are now worked out once per song instead of once per
  variant.

Included in v1.0.54:

- **Why some songs score low, and always the same ones.** Analysis of
  the rounds of 1.5.16 (79 songs, v1.0.47/52/53) and 1.5.22 (22 own
  songs, v1.0.44-53): the songs keep their place (Spearman 0.70-0.94
  between runs; 79-100% of the worst quarter is in every run's worst
  quarter). Not the language (es 82%, en 79%, fr 77%, de 74%), not the
  genre, and songs with backing vocals do better, not worse. What goes
  with a low score: few lines placed with certainty (quality "high",
  +0.52), little of the text heard by Whisper (+0.46); in the own songs
  many lines (-0.52) and repeats (-0.30), with "not heard" the cause of
  45% of the lines of the worst quarter against 7% in the best.
- **The computer matters as much as most ideas.** The same song on the
  same code gives exactly the same score on the same computer, and on
  another 2.4 points apart (median; 17 of 79 songs more than 5 points).
  No computer is better: it differs per song. The variants of one round
  share a computer, so they are fair; versions against each other were
  not.
- **B761 - a song to the computer of the last time.** A round carries
  the computer that made that song last (`prefer`); others leave it to
  that computer while it is there, and take it only when nothing else is
  left and it waited 20 minutes. The report shows this run beside the
  one before, on the same computer and on another.
- **B760 - the program's own score.** Ideas that help some songs and
  hurt others: a variant's best-per-song is +1.4 points (all models,
  1.5.16) where its mean is +0.5. Whether the program can tell for
  itself which timing is better is measured first: for the program and
  every variant an own score without the hand (line starts near a word
  Whisper heard of the line, near an onset of the voice, where the
  voice rises), and in the report per variant how often it moves the
  way the hand does, and what choosing per song by it would give -
  beside always the program, always the variant and the best per song.
  Only when that holds does the program choose per song itself.
- **Words per variant.** B752 moves words, not lines; the variants
  "sources" and "sources_words" had the same line starts and so the
  same score. Words within 0.3 s are now reported per variant too.
- **B756 - syllables on the notes of the voice** (`modules/note_onsets`).
  The pitch of the voice stem is followed (`librosa.pyin`, already
  there); where voicing begins or the pitch steps (0.8 semitone, held
  60 ms) a note begins, and a syllable start within 0.1 s moves onto it.
  Off; measured (variant "notes").
- **B757 - the offset karaoke/original by a time warp** (`align.
  _dtw_windows`): a dynamic time warp of the whole song (librosa,
  cosine, about 0.19 s a step) and its offset read per 8 s, instead of a
  correlation per window - for karaoke versions locally faster, slower,
  or with a bar left out. It changes the coupling, so the variants of a
  round cannot measure it: switch it on and run 1.5.16 once.
- **B758 - a second aligner** (`modules/mms_align`): every line's words
  laid on the voice by WhisperX and by MMS (torchaudio's multilingual
  aligner, already installed with WhisperX; its model, about 1.2 GB, is
  fetched once per computer). Where they place a word within 0.3 s,
  their middle. Off; measured (variant "two_aligners").
- **B759 - a doubtful line onto the beat**: a line placed with doubt
  (not heard well, or laid on) whose start is within 0.15 s of a beat or
  half beat of the karaoke moves onto it. madmom does not build on
  Windows; librosa's beats are used. Off; measured (variant "beats").
- **E.5 - karaoke videos on YouTube with subtitles** (private part).
  Per own song with a hand timing: a search (the owner's key, once per
  song) for karaoke videos with subtitles their maker uploaded, the
  subtitles of the first three fetched with yt-dlp (never the video),
  held against the song as E.4 holds a source; per channel how often it
  fits.
- **Measured, not built: a fixed offset per model.** Of the 3,072 lines
  of 1.5.22 on v1.0.47 the program's median error is -0.007 s, and the
  best fixed shift (-0.04 s) adds 0.1 point. Nothing to learn there.
- **B753 on the existing results**: 1,548 pairs of repeated lines in
  the owner's songs give a hand margin of 0.10 s per line start (two
  songs above 0.15 s); 0.3 s as "on time" is fair to the hand.

Included in v1.0.53:

- **B752 - the words of a line a source placed, laid on the voice
  again.** A line the chorus (B741, B750) or LRCLIB (B740) put elsewhere
  has a fairly exact start and end, but its words were only scaled into
  it. Now the forced aligner lays the line's words on the voice within
  that line (and 0.15 s around it); the line's start and end stay.
  Off; measured in every round as the variants "sources" (the three
  sources) and "sources_words" (the same with their words laid again).
- **B753 - the margin of the hand timing.** The owner's hand timing is
  not exact either. Two lines in a row that come back later in a row (a
  chorus) have the music's time between them, both times the same; the
  difference between the two is the hand's (or a singer singing it
  differently - so it is an upper bound). From all such pairs: the
  hand's error per line start (robust, one sigma), per song and for all
  songs, and how many lines the program puts within the song's own
  margin (at least 0.3 s, else twice the margin). A table in the reports
  of 1.5.16 and 1.5.22.
- **B754 - a broken model file set aside.** A Roformer model whose
  download was cut off made every separation on BarWin10 fail
  ("failed finding central directory"); the file is now moved aside as
  `.broken`, so the next separation fetches it anew.
- **B755 - music dips where the voice sings alone are left out.** 52
  warnings in two days that the music falls away while the original plays
  on - mostly bars sung (nearly) alone, which is the song, not the
  separation. A dip where the voice stem is within 4 dB of the original
  is no longer said.
- **Fewer repeated warnings.** A setting older versions wrote
  (`separation`) is dropped silently; a store place that cannot be
  reached is said once per run.

Included in v1.0.52:

- **Tests keep out of `cache/`.** A test that asked LRCLIB (and found
  nothing) wrote its "nothing" into the program's own
  `cache/reference_lyrics`; the cache folder of lyrics is now pointed at
  a throwaway folder in every test.

Included in v1.0.51:

- **LRCLIB's version of the original's length.** LRCLIB keeps several
  versions of a song with times (Copacabana: seven, 237 to 346 s; Black or
  White: seven, 256 to 383 s), and the program took the first with the
  right name. Now every hit is fetched (by artist and title, and as free
  text) and the timed version within 3 s of the original's length is
  taken (`lyrics_fetch.lrclib_page(duration=)`); times of another length
  are not used (`synced_lyrics.fits`, `get`). That is a likely reason why
  LRCLIB looked rough (only 51% of its lines within 0.3 s).
- **The project's own names.** `pipeline.song_names` takes the credits the
  owner filled in for the project (`video_titles` in its store) before the
  original's title tag, which is often polluted ("… lyrics", "(Official
  Video)", a cut-off "[Official Video") or lacks the artist. `clean_title`
  also strips a bracket cut off at the end and a part that is only such
  words.
- **E.4 asks by better names, tells errors from nothing, and does the
  videos.** E.4 on v1.0.50 found LRCLIB for 7 of 19 songs, NetEase for 9,
  Musixmatch and Megalobiz for none - while LRCLIB has eight timed
  versions of Jailhouse Rock that the package's own LRCLIB search missed.
  Now LRCLIB goes through the program's own search (by length), the other
  sources through their providers directly (an exception is an "error",
  apart from "none"), every song is asked by its credits and by its
  cleaned file name, and the karaoke videos are asked too, each source's
  times laid on the lines the reader saw begin (hit against chance).
  Musixmatch is no longer asked (its times need a paid plan). Asked
  anew (`kt_data/synced_sources/v2`).
- **B749 - the helpers in the window.** Below the progress of a test, one
  label per computer taking part: yellow with what it is on while busy,
  faint while waiting; a computer that said nothing lately is left out.
- **B750 - a chorus not heard, found by its music** (`line_repair.
  place_by_music`, `pipeline._chorus_by_music`). Of the 308 lines of the
  owner's songs that are off (1.5.22 on v1.0.49), 107 were not heard -
  81% of them repeated lines, 56% in the last third: choruses at the end.
  A run of lines not heard whose ORIGINAL lines are a run that was heard
  elsewhere: the karaoke's music of that heard run is looked for within
  20 s of where the run sits (chroma, cosine likeness at least 0.80 and
  0.04 above the best place a second away), and the run takes the heard
  run's timing there. Off; measured in every round (variant
  "chorus_music").

Included in v1.0.50:

- **B747 - a round hangs no longer for hours because one helper is slow.**
  A round counted as hanging after four times what the SLOWEST worker
  takes for its class: BarWin10 takes two hours for an own song, so a
  round on the Probook (39 minutes usually) could stand for eight hours
  (1.5.22 on v1.0.49 waited on one). Now four times what a usual worker
  takes (the median of the workers), the slowest one its own time and a
  half; an idle worker takes a round over at twice the usual time.
- **B748 - E.4, timed lyrics online compared** (private part,
  `private/synced_sources.py`). Through the package `syncedlyrics`
  (installed the first time) LRCLIB, Musixmatch (with word times),
  NetEase and Megalobiz are asked for every own song with a hand timing,
  and each source is held against it the way LRCLIB was (B740): paired
  with the original's lines by text, laid on with a shift and a tempo,
  then how exact it is, how often it is on time against the hand, and
  what it does as a safety net on the kept automatic timing. What the
  sources gave stays in `kt_data/synced_sources`. The private parts can
  now add experiments to the test panel (`Registry.tests`).

Included in v1.0.49:

- **B746 - heard, judged on what the original sings.** The karaoke text of
  the owner's songs is mostly another text than the original's: in the
  kept transcripts 86-98% of what Whisper hears is in `lyrics.txt`, but
  4-50% in the karaoke text. The cause "not heard" held Whisper's words
  against the karaoke line and so said "not heard" for lines that were
  on time. Now a line is judged on the lyrics line it is coupled to
  (`coupling["mapping"]`, `original_items`): in the trials' diagnosis
  (`sung_by_hand`), in B741 (`_sung_texts`) and in the heard check of a
  round (`in_original` beside `in_text`).
- **B740, second form - LRCLIB as a safety net.** LRCLIB's entries of the
  owner's songs are the originals (75% of their lines pair with
  `lyrics.txt` by text) - the first form held them against the karaoke
  text and found nothing in common. Now an LRCLIB line is paired with the
  original's line by text, in order (`pair_with_original`), shift and
  tempo are fitted on the pairs that agree, and a karaoke line goes to
  the LRCLIB time of its original's line only when the program put it
  3-12 s from there (`lrclib_safety_net`): LRCLIB itself is rough - of its
  lines only 51% lie within 0.3 s of the line as heard in the original
  (median 0.29 s, a quarter more than 1.3 s off), so as a replacement it
  made 72% on time into 60%. Checked on the kept automatic timings of 14
  own songs: 13 lines moved, 12 better and 1 worse; 70.0% to 71.3% on
  time, lines more than 2 s off 16.3% to 15.0%. Off until the rounds of
  1.5.22 and 1.5.16 confirm it.
- The run of 1.5.22 on v1.0.48 took the test set (9 songs): on those 9,
  61.2% on time with v1.0.44 against 65.3% now, lines more than 2 s off
  18.6% against 13.3%. Variants: LRCLIB (first form) 63.4% (+5/-13), the
  chorus moved nothing (it leaned on "heard"), no move back after a pause
  63.4% (+8/-21: B351 stays), all models 67.7% (+34/-46).

Included in v1.0.48:

- **B740 - lines not heard on LRCLIB's line times** (`line_repair.
  place_on_lrclib`, `pipeline._lrclib_anchors`). LRCLIB's line times laid
  on the lines Whisper heard (a shift and a tempo within 2%, believed
  only when they fit clearly); a line not heard moves to the LRCLIB start
  nearest it within 2 s. The first estimate on 1.5.22 (63% to 77% on time
  in ten songs) took the lines to move from the hand timing; simulated
  with only what the program itself knows it moved as many lines the
  wrong way as the right way (81 lines: 36 better, 41 worse). Why: the
  LRCLIB entries of the owner's songs are the songs whose tune they
  follow - the texts are alike for 0-29% of the lines - so the times fit
  the tune, not line for line. Off (model register), measured in every
  round (B742).
- **B741 - a chorus not heard takes the timing of one heard**
  (`line_repair.copy_heard_runs`, `pipeline._copy_heard_repeats`): a run
  of lines not heard that is, line by line, a run heard elsewhere, laid
  between the heard lines on either side of it (a tempo within 10%). Off,
  measured in every round.
- **B742 - variants in every round of 1.5.16 and 1.5.22.** The steps
  after the coupling (`timing_regression.finish_for`) are made once more
  per variant on the same coupling: LRCLIB on, the chorus on, both, no
  move back after a pause (B351 off - 1.5.16 shows lines after a pause
  15-20% too early against 3-5% too late), and all models on as the
  rounds were until now. The report has a table: on time, error, lines
  more than 2 s off, lines better and worse than the program as it is.
- **B743 - what Whisper heard, checked.** For the owner's songs the cause
  "not heard" said 30% of the lines; but the share of a line's words
  heard near it is below 0.3 for 670 of the 745 lines that are on time,
  and near zero in whole songs - while a project's own transcript holds
  98% words of its lyrics. That cause is therefore no explanation for the
  own songs (it is for JamendoLyrics: 3%). A round now keeps how many
  words Whisper heard, how many are words of the text, and the shift
  between them and the hand lines that makes the most of them meet - a
  time line that is off shows there.
- **B744 - a round runs the program's models.** The round runner never
  switched off the models that are off in the program (B602-B605, B633-
  B635, B651, B258/B285, B380): every helper round ran them all. Now it
  does (`model_register.apply_disabled`); the variant "all models" ties
  the new figures to the old ones (for the steps after the coupling).
- **B745 - E.2 holds a kind of video against its own settings.** A kind
  (a maker) was held against the general settings, so it took whatever
  beat those - KaraFun went from 0.544 to 0.491 and 0.479 while every
  round said it improved. Now its own settings are the measure, and
  nudges of them are tried too (`STYLE_CANDIDATES`).
- E.3: a line truth's starts are its "on time" (the column was empty) and
  a text's lines found are counted as 1.5.21 counts them (the column said
  0%). Maker names: "duration", "services", "records" and the like are
  general words.

Included in v1.0.47:

- **B738 - LRCLIB's times.** LRCLIB, the open lyrics database the program
  already asks, often has a time per line of a song (LRC), sometimes per
  word (enhanced LRC, or its newer `lyricsfile` with `hasWordSync`), and
  the duration of the recording they belong to. `synced_lyrics` reads all
  three forms; LRCLIB's hits with times now come before hits without
  (word times first), and a song kept before is asked again for times
  only. Uses:
  - E.2: a video of a song that has no hand timing (the owner's KaraFun
    videos), or one the sound and the harmony could not lay on, gets
    LRCLIB's times laid on the moments the reader saw lines being sung: a
    straight line (the intro as shift, a tempo within 5% for a
    re-recording), refined on the lines that hit, believed from a hit rate
    of 0.5 that is at least twice what a random shift gives. With word
    times it is a full word truth, else a line truth; the text still
    teaches the misread words. Tried on 60 of the owner's videos with
    LRCLIB times: 19 believed (median hit 0.74 against chance 0.24, tempo
    0.965-1.017); at 0.4, 31 - several only just, at an odd tempo.
  - E.2's report holds LRCLIB against the owner's hand timings: per song
    with a hand timing whether LRCLIB has times and how many of its lines
    fall within 0.3 s of a hand line once laid on
    (`video/learning/lrclib_vs_hand.json`). That measure decides whether
    LRCLIB's times may help the program's own timing (as anchors in 2.2)
    - built when they prove good enough, not before.
- **B739 - apostrophes.** File names lose their apostrophes ("nexistais");
  the song list's names now lose them too: 56 of the 59 KaraFun videos
  and 131 of the 152 others are named from the list (were 54 and 128).

Included in v1.0.46:

- **B735 - parts for home use kept apart.** Some parts serve the owner at
  home but may not be published: the readers of lyrics sites whose terms
  forbid fetching by a program (songteksten.net, Genius, Letras,
  Songtexte.com, AZLyrics), links found with the owner's own key, a
  maker's song list. They now live in the folder `private` beside
  `modules`; `modules/plugins.py` loads every module there that has a
  `register(registry)` (sites with their finders and readers, link
  providers, groups for the settings tab). The GitHub export and its
  `.gitignore` leave the folder out; the helpers get it with the code of a
  run. Without it the program works with LRCLIB (an open database) and
  search links; a site of the private parts is then not marked as asked,
  so it is asked when they are back. `KT_NO_PRIVATE=1` tests the program
  without them (the tests of the private parts skip then).
- **B736 - a karaoke video of a song.** A button "YouTube" beside the
  project gives a link to a karaoke video of the open song. Without
  anything it is a search on YouTube (nothing fetched; the owner clicks).
  With the private part and the owner's YouTube Data API key (settings
  group "YouTube", or `config/youtube.json` by hand, with a short guide in
  English) the song is searched once and the video that fits is kept in
  `cache/youtube_links.json`: every word of the title and "karaoke" in
  its title, never "in the style of", never an avoided channel (Zoom
  Karaoke records the music anew), preferred channels first. A search
  costs 100 of the 10,000 units a day; the program keeps to its own
  daily number and stops for the day when YouTube says the quota is used
  up - search links meanwhile. The 1.5.21 report lists the projects that
  have no video in the folder yet, each with a link (nothing is searched
  for the report). The settings group "KaraFun song list" tells where the
  list is published and what list is in the videos folder.
- **B737 - more names from the song list.** A video name that holds every
  word of a song's artist and title ("Sweet Caroline Neil Diamond
  KaraFun") now finds it too - the song with the most words, when no
  other with as many is in it. Of the owner's 152 videos the KaraFun list
  (89,667 songs) now names 128, before 95.

Included in v1.0.45:

- **B729 - a video laid on the karaoke track by its harmony.** Of the
  owner's videos of songs with a hand timing, those with another recording
  than the original (most karaoke videos are made anew) could not be laid
  on the original and gave E.2 nothing. Now the chroma of the video and of
  the project's karaoke track (the music without the voice, like the
  video) are followed with dynamic time warping (subsequence), and the
  straight line most of that path lies on (at least 60%, speed 0.85-1.18)
  gives the time map (`chroma_map`). It is believed only when the line
  starts it gives fall on the moments the reader saw lines being sung,
  clearly more often than at a random shift (`check_with_fronts`: hit
  rate at least 0.4 and twice chance). Tried on 8 videos that had failed:
  6 laid, hit 0.45-0.76 against chance 0.20-0.37. A truth that failed
  before is made again once (`chroma_tried`).
- **B730 - E.3, the text readers compared.** On 632 pictures RapidOCR 3
  (PP-OCRv6 small) found as much text as RapidOCR 1.2 and read the spaces
  between words in 98% against 90% of the lines - a word run together
  with the next gets no time of its own. E.3 reads the videos of E.2
  (10 JamendoLyrics, 8 own with a hand timing, 10 own with the text of
  the sites) with `rapid1`, `rapid3` and `rapid3_latin` on the helpers that
  have both ("ocr3": the installer adds `rapidocr>=3.4`), and reports
  line starts and word times on time, words found, spaces read and seconds
  per video per reader.
- **B731 - a maker's song list.** A `.csv` with "catalog" in its name in
  the videos folder (e.g. the song list KaraFun publishes for home and
  private use, close to 90,000 songs) tells artist and title of a video
  without a project (`song_catalog`, token-sorted score 90+, clearly better
  than the next song). Nothing is downloaded by the program.
- **B732 - a folder on a network disk.** Putting a finished transcription
  or separation in its place in the store is a folder rename; on a
  network disk Windows often refuses it for a moment ("access denied",
  seen on EDE-JS6X0J4 and Probook). Now tried again with waits up to 4 s,
  then the files are moved one by one, the file that marks the folder
  complete last (`filesystem.settle_folder`).
- **B733 - a round's warnings in the helper's log.** Lines of a round that
  start with WARNING/ERROR were only shown in the helper's window; now
  they are written in its log too (other lines at DEBUG), and so reach
  the laptop.
- **B734 - where the colour leaves a word.** The reader always gave a word
  an end (where the colour front reaches 85% of the word, `word_end`), but
  only the starts were held against the hand timing. Now the ends are too
  (`ends_on_time`, `median_end_error`; in E.1 and E.3), and they count for
  a fifth of a video's score in E.2, so `word_end` is learned as well.
- E.2: `event_share` may go from 0.03 to 0.6 and `word_start` from -0.15
  (both sat at a bound).

Included in v1.0.44:

- **B723 - a round that hangs.** In the first full 1.5.21 three rounds hung
  for hours (MiniPC3 from 22:06, BarWin10 from 00:31, PAV from 02:09)
  while two helpers had nothing to do from 03:00: the round's own process
  stood still (most likely out of memory: a line was followed in whole
  pictures, and a watermark that stays a whole song at 1280 wide is
  gigabytes), the helper went on saying it was busy, and nobody noticed.
  Now (1) a line is followed in its own strip - ffmpeg cuts it out
  (`read_frames(crop=...)`), a few megabytes, and ffmpeg itself gets 15
  minutes at most; (2) a round may take four times as long as rounds of
  its class take the slowest worker, at least 30 minutes (3 hours while
  nothing is known yet) - then its worker stops it, hands it back, and
  leaves it to the others (`round_limit`, `too_long`, after three tries
  it is reported failed); (3) at the end of a test an idle worker does a
  round that has taken twice as long as usual too - before, a hanging
  round said it had 0 s left, and nobody would ever take it on
  (`overdue`, `twin_worth_it`); (4) a line of a round that sounds like
  an error is also written in the helper's log, which goes to the laptop.
- **B724 - a line read in pieces.** While the colour runs through a line
  the text reader often sees the sung and the unsung part as two texts.
  A piece inside a line read whole at the same time goes (its word times
  go to the whole line when that has none); pieces side by side on one
  row become one line (`_pieces_together`). On 111 videos of 1.5.21: 89 to
  76 lines read per video, the share of lines read that are lyrics +3
  points.
- **B725 - a fair count of the lines a video breaks up.** A video often
  breaks the text into shorter lines than a site does; such a line read
  counted as "not in the song" (30% of all lines read in 1.5.21 were
  pieces of a reference line). Now a piece of a reference line is lyrics,
  and a reference line whose pieces were read is found; lines are also
  compared on their letters (the reader often misses a space). The
  figures of 1.5.21 on 111 videos: lines found 59% -> 75%, lines read that
  are lyrics 34% -> 70%. That is the yardstick being fair, not the reader
  being better.
- **B726 - a line that fades in.** The colour of a line was held against
  how it looked when it first stood still - for a line that fades in, a
  moment it was still half there, so every column "changed" before the
  singing started and no front was found. Now the look is taken once the
  letters stop growing (`PLATEAU_RISE`). On 14 videos of 1.5.21: words
  with a time 56% -> 68%, nothing else lost; E.1 unchanged. What was
  measured is measured again (`MEASURE_VERSION` 3; the readings of the
  text reader are kept, so only the following is redone - in the strip
  of B723 that is about 30-120 s a video on two processor cores here).
- **B727 - what the sites put around a text.** Of the texts kept from the
  sites, songteksten.net put a heading, "artist - title" and a permission
  notice in every text, and Genius gave its own translations (Turkish)
  for 12 of 82 songs, which the comparison dropped. Now lines that name a web
  site, "... | Genius Lyrics", a line that is just the artist and title,
  section marks and the phrases sites add go (`clean_text`, also when a
  kept text is read again - the files stay as they were fetched), and
  Genius' translation pages are no hits. When the sites' versions fit
  what the reader saw almost equally (within 0.03), the sites' choice
  stays (`CHOICE_MARGIN`).
- **B728 - the store elsewhere.** The settings have a place for the store
  of separations and transcriptions: a folder on a network disk, by its
  network address (`kt_data/store_location.txt`); the laptop and every
  helper read the same choice and each uses it when it reaches it, else
  the store beside the data. A link made with mklink in `kt_data` is not
  followed by the helpers (Windows does not follow a link on a share to
  another share unless every computer is told to), so the address is
  given directly.
- **Reading wide is off.** On 111 videos reading at up to 1280 wide found
  1-2 points more than at 640 and cost nearly twice the work - and the
  rounds that hung were wide ones. It is done only when asked
  (`config/video_trial.json`: `{"read_wide": true}`).
- **The makers.** Misreadings of one name are one maker (one or two
  letters off: "xarafun" / "karafun"), names shown in the same videos are
  one maker ("zoom" and "entertainments"), a year in front of a name goes,
  and no name is a general word run together ("inthe"), a misreading of a
  general word ("karauke"), a word of the songs' names, or - for a name
  seen with few songs - lyrics run together; a maker is seen with three
  songs at least. The general words are in the translation table
  (`words_video_maker_noise`, `words_function`).
- **Other OCR, looked at.** On 632 pictures of 14 videos: the text reader
  of now (RapidOCR 1.2, PP-OCR v3/v4) and the newest (RapidOCR 3.9 with
  PP-OCRv6 small) find as much lyrics (55% and 53% of the texts, 4006 and
  3971 line sightings); the newest reads the spaces far better (98% of
  the lines of three words or more against 90%) and is a third slower;
  Tesseract finds little more than half as much. Together the two
  RapidOCRs see 1.5% more than one. Not changed yet: the Latin model of
  PP-OCRv5 (accents) could not be fetched here; to be tried on the
  helpers.

Included in v1.0.43:

- **B721 - helpers did not see 1.0.42.** The check of B714 (is the new
  version complete on the share and left alone) walked through every
  folder of the program on the share, also `helper/kt_code`: the copies
  of code of test runs there hold links into the laptop's own folders,
  which cannot be followed from another computer - the walk failed, and
  "not ready" came out for ever. Now the folders beside the program
  (`kt_work`, `kt_data`, `kt_code`, `_to_delete`, `.git`, `__pycache__`)
  are not entered at all, links are not followed and a file that cannot
  be read is passed by (`helper._newest_in`). To let the helpers of
  1.0.41 and 1.0.42 through, the one copy in `kt_code` (of the finished
  run of E.1) was moved to `_to_delete`; a new run makes its copy again.
- **B722 - sites that refuse the program start off.** Letras answers the
  program with 403 and AZLyrics with a page without the lyrics, on the
  owner's laptop; both are now off at first (`Site.default_on`) and can be
  switched on in the list (`on` in `config/lyrics_sites.json`). "Try" now
  says what the page was called when it held no lyrics - often a check
  whether a person asks.

Included in v1.0.42:

- **B715 - the lyrics sites in the settings.** The settings tab lists the
  sites the original lyrics are fetched from (`modules/lyrics_sites.py`,
  kept in `config/lyrics_sites.json`, which an update never touches): their
  order, each on or off, and sites of the owner's own - a name, a search
  address with `{query}` (or `{artist}`, `{title}`) and what the address of
  a song page holds (plain text, or `re:` and a regular expression); the
  text on such a page is found like on any lyrics page. "Try" asks one site
  for one song at once. New built-in sites: LRCLIB (an open database with a
  search for programs, often with a time per line, kept as `lrclib.json`
  beside the text), Letras (address from the names) and Songtexte.com
  (through its search). A song in the cache is asked of a site added
  later, and only of that one; a song no site had is not asked again for a
  week (`nothing.json`). In the first run of 1.5.21 on the new videos
  AZLyrics gave nothing at all (it refuses automatic fetching); it stays in
  the list, last.
- **B716 - the version that fits what was seen.** When the sites give
  versions of a song that differ, the one that fits what the text reader
  saw in the video is taken (`lyrics_fetch.choose_version`,
  `evidence_score`: the share of the words seen that a version holds in
  their order, less a price for its words nowhere seen) - per video, in
  1.5.21 and E.2. The report says how often that chose another version than
  the sites among themselves. The same works with what Whisper heard
  (`by="whisper"`); the program does not fetch lyrics for a project of its
  own yet, so there it has no use today.
- **B717 - the helpers start at once.** 1.5.21 made a copy of every video
  one at a time and fetched every text before the first round went out
  (with 152 videos, some 30 minutes). Now a video goes into the queue as
  soon as its copy is made, three copies at a time, and the texts are
  fetched meanwhile (`run_jobs(feed=...)`: rounds handed over while a test
  runs). A song with artist and title the other way round is the same song.
- **B718 - the resolution.** Every video's own width, height and bit rate
  are kept, and a video wider than 640 is also read at its own width up to
  1280 (after the others, `vid:wide`). The report groups by height and
  shows both readings, so it shows whether small letters gain by more
  pixels.
- **B719 - the makers.** A word in the intro (first 25 s) or in the picture
  most of the video, that is no word of the song and no general karaoke
  word, and that turns up in the videos of two different songs, is a
  maker's name (`modules/video_makers.py`, kept in
  `kt_data/video/makers.json`). The report has a table per maker; E.2 treats
  a maker with six videos or more as a kind of video of its own.
- **B720 - one installation at a time.** An update does not start while an
  installation runs on that computer (by hand, say: PAV being installed
  again): `update_waiting` and `launch_update` look at `installing.lock`,
  and the installer itself stops when another one started less than three
  hours ago (asked first when started by hand). A helper still running on
  the computer is asked to stop before its files are changed, and waited
  for (at most three minutes).

Included in v1.0.41:

- **B714 - a helper does not fetch a version that is still being put on
  the share.** The helpers are usually on when an update is installed on
  the laptop, and a helper looks for a newer installer after every round:
  it could fetch the program while its files were still being copied
  there, half old and half new, and not start again. Now a helper takes
  an update only when the program on the share says the version the
  installer offers and none of its files changed in the last two minutes
  (`helper.share_ready`, `QUIET_S`); and the installer checks that what it
  fetched is that version (`findstr` on `modules\__init__.py`), or tries
  again in ten minutes. The installer also keeps robocopy's own result
  (`COPIED`): the check after the two `rd` lines looked at theirs. When an
  update is put on the share by hand, the installer goes last.

Included in v1.0.40:

- **B707 - a fair score for the video reader.** E.1 paired every line read
  with the hand line it looked most like, so a line read four times (it
  moved up the screen) was paired four times and "words found" came out
  above 100%; the bare noise background scored best for it. Now every hand
  line is paired with one line read at most - of those that look like it,
  the one sung nearest in time - or with the two rows a long sentence was
  shown on (`video_learning._likeness`, also on the letters, for readings
  without spaces). Lines that look like lyrics but are not paired are
  copies, no noise. New figures: `starts_on_time`, `copies`, and per hand
  line a `detail` row for the analysis. On the E.1 measurements of
  v1.0.36 the fair score gives 28% of the line starts within 0.3 s.
- **B708 - lines that slide into their place.** The reader looked at the
  change from one picture to the next; a soft colour wipe changes a pixel
  only a little per picture and was missed, while a line sliding up the
  screen changed everything and looked like a front (36% of the times
  were more than a second early). Now a line is measured while it stands
  still (`steady_span`), against how it looked when it came to stand
  still (`drift`, `settled_arrival`); a picture in which most of the line
  changes at once is no front (`_before_whole_change`); the front is the
  longest run of columns that never goes back (`settled_curve`); words
  sung while the line was still sliding in are followed back at the
  front's own speed, at most half a second (`EXTEND_SHARE`, `SLIDE_S`);
  and the copies of a line in its other places are merged even with other
  lines in between, keeping the reading with the most words (`_merge`).
  Tracks carry `measure: 2`; older ones are measured again (the readings
  of the text reader are kept, so only the following is redone).
  Checked here on ten E.1 videos: see the version notes.
- **B706 - own songs in E.1.** Every project with a hand timing becomes a
  song for E.1 too (`video_experiment.own_songs`, in
  `kt_data/jamendo_video/own`, never exported); its truth is per word
  (`as_words`), source `rendered_own`. The report groups by source,
  background, intro, language and letter type.
- **B709 - small E.1 videos.** Videos are kept 640 wide (the reader shrinks
  every picture to that anyway); the moving noise is coarse and changes
  five times a second. Videos of more than 100 MB made before are shrunk
  once at the start of E.1 (`shrink_big`): the 79 took 41 GB.
- **B710 - measured while the laptop was away.** Two E.1 videos failed with
  "no picture to read": they had been read, but the laptop was away a
  moment when the measurement was to be kept. Now the round judges what
  it measured all the same (`measured_into`, answer `tracks_lost`), and
  the text says what happened (`err_video_not_measured`).
- **B711 - where and why 1.5.16 goes wrong.** Per line: the hand start, the
  start made, the error, the coupling quality, the share of its words
  Whisper heard near it, the pause before it, its speed, how often it
  occurs; and its cause, the first that fits: not heard, guessed, wrong
  repeat, early after a pause, carried-over error, fast lyrics, just off,
  far off, no line made (`jamendo_trial.diagnose`). The word starts are
  compared too. The report shows the causes per language, the words, and
  the ten worst songs with their main cause.
- **B712 - every test keeps what it found, and stops when it finds
  nothing.** Every answer of every test that goes through the work queue
  is kept with its round in `kt_data/analysis/<test>/run_<n>.jsonl`. A
  test whose first five rounds give nothing usable, or twelve in a row,
  stops, takes its rounds back, closes its run and says why
  (`StoppedEarly`, shown in the panel); a test can say what usable is for
  it (`useful=`: 1.5.16 and 1.5.22 want line starts, E.1 a made video or
  lines read).
- **B713 - 1.5.22, the own songs front to back through the helpers.** What
  1.5.13 did on the laptop alone, the program as it is, with the causes
  of B711, through the work queue (the round of 1.5.16 on a copy of the
  song in the queue's files). 1.5.13 itself stays retired: its variants
  were answered. The other retired tests (1.5.15, 1.5.19, 1.5.20) stay off
  too - their questions were answered and their rounds already keep their
  answers for analysis when they are switched on.

Included in v1.0.39:

- **B704 - videos in subfolders.** The owner keeps every new load of
  karaoke videos in a folder of its own (`karaokevideo\top100van2000`).
  1.5.21 and E.2 now look through the subfolders too
  (`video_trial.list_videos`, skipping `_to_delete` and half-downloaded
  `.part.mp4` files). A video goes by its path inside the videos folder
  (`video_trial.video_key`); one in the folder itself keeps its plain
  name, so what was measured of it before is used again.
- **B705 - E.2 learns words from the text of the sites.** A video
  without a hand-timed project gets the song's text from the sites
  (`lyrics_fetch.fetch_reference`, cached) as a truth of kind `text`
  (`video_learning.text_truth`). It has no times, so the reader's
  settings are still judged only on videos with times (`TIMED`); the text
  helps with the words read wrongly and the texts that are no lyrics
  (`WORDS_FROM`). With care, because the sites can hold another version
  of the song: a misread word or a text that is no lyrics must now be seen
  in the videos of two different songs (variants of one song count once);
  a line the sites lack that is mostly words of the songs is not counted
  as no lyrics; and a video whose text from the sites fits less than 40%
  of the lines read (`TEXT_MATCH_SHARE`, another song) teaches nothing.
  The report says how many videos had only the text of the sites.

Included in v1.0.38:

- **B703 - a slow computer is not the last one busy.** MiniPC3 takes far
  longer for a round than the others. Before a worker takes a round it
  now works out when the other workers would be done with everything
  that waits (every round to whoever of them finishes it first, counting
  what they are on now, by their speeds), and leaves the round when it
  would itself be done more than five minutes after that
  (`Smart.others_done`, `_LATE_SLACK_S`). With plenty of work waiting it
  helps as before. A worker whose speed for a kind of round is not known
  yet, from that kind or from how it compares on others, does its first
  round, or its speed would never be known; a round none of the others can
  do is never left to them. The twin at the end (v1.0.19) stays.
- Tests: `tests/test_v1038.py`.

Included in v1.0.37:

- **B701 - an experiment goes on after a restart.** The laptop had to
  restart during E.1, and KaraokeTool did not go on with it: the list of
  running tests was kept, but at the start only the codes of the tests
  were looked for, and E.1 stands among the experiments since v1.0.34 -
  nothing was left and the list was thrown away. The experiments count
  now (`test_panel.runnable_actions`).
- **B702 - the helper's installation copied the data next to the queue.**
  `robocopy /MIR` left out `kt_work` but not `kt_data` (the data sets,
  the videos, the store) and `kt_code`: MiniPC3's update stopped on a
  video that was being made at that moment, and other helpers may have
  copied gigabytes they never use. Both are left out now, and what an
  earlier installation copied of them is removed again. The GitHub copy
  leaves them out as well.
- Tests: `tests/test_v1037.py`.

Included in v1.0.36:

- **B698 - the video reader can be told how to read**
  (`video_lyrics.ReaderSettings`). The dozen numbers that decide the
  colour front, the words and the logos were set by hand on two videos;
  they are settings now, with what is learned besides (texts that are no
  lyrics, words the text reader misreads). A line is measured once
  (`measure`: per picture how much of the letters is there, per picture
  and column the share of the letters that changed) and judged with any
  settings (`judge`); the measured lines of a video are kept
  (`kt_data/video/tracks/<video>.npz`, a few hundred kB), so a video read
  before is not read again, only judged - in under a second instead of
  minutes. The search for the front is worked out per column with numpy
  (the same answer as before, checked on 200 random cases). On the two
  real videos of v1.0.30 the reader finds exactly what it found then
  (99 lines, 86 with word times; 77 and 56).
- **B699 - experiment E.2: the reader learns** (`modules/video_learning.py`).
  The videos with a true timing are the JamendoLyrics videos of E.1 (the
  word times exactly) and the owner's own karaoke videos of songs with a
  hand timing: their audio is laid against the project's original (every
  speed from 10% slower to 10% faster tried on the whole song, then checked
  piece by piece), and the line starts of the hand timing put on the
  video's clock - only the lines count there, the words of a project may
  be a parody. Videos that are not measured yet are read first (also the
  rounds of 1.5.21 keep what they measure). Then, three rounds a run,
  24 candidate settings - the current ones, nudges of them, a few far
  away - are judged by the helpers on every video (job kind
  `vlearn_eval`); one is taken when it does better on the half of the
  videos it learns from and no worse on the other half. A kind of video
  (how many rows of lyrics, small or large letters; a moving background
  could not be told from the measured lines) gets settings of its own
  from six videos on. Words misread in two videos and
  texts that are no lyrics seen in two videos are remembered. Everything
  is kept with its history in `kt_data/video/learning/state.json`, and
  every read of a video (1.5.21, E.1) uses what was learned for its kind.
- **B700 - messier JamendoLyrics videos in E.1**: half of them get an
  intro and outro with a made-up channel logo and the title (the song
  starts later, which the truth beside every video - `<video>.truth.json`
  - takes into account), and two thirds a moving background (noise, or a
  slowly shifting gradient laid behind the text with ffmpeg); the render
  counts down before the singing by itself. Still only readable looks:
  the text against both colours of a moving background.
- Tests: `tests/test_v1036.py`; the tests of v1.0.30, v1.0.31 and v1.0.34
  follow the new reader.

Still open: learning from the variants of one song without a true timing
(their texts and timings held against each other) is not built yet; the
first runs show whether the truth from the own videos is good enough.

Included in v1.0.35:

- **B697 - one store of separations and transcriptions**
  (`modules/result_store.py`). A Roformer separation costs an hour a
  song on a processor and a Whisper transcription minutes, and the
  tests, the helpers and the ordinary work made the same ones again and
  again. Every separation (Demucs, Roformer, a blend and its parts) and
  every Whisper transcription (a whole track or a piece of one) is now
  kept in `kt_data/store` next to the work queue on the laptop, and asked
  for there before it is made: by `separation.separate_way` (the tests),
  `separation.separate_cached` (the projects), `whisper.transcribe` and
  `whisper.transcribe_slice`. The program sets the store at its start,
  every helper lane at its start (through the share), and a round in a
  process of its own inherits it.
- What decides that a result is the same: the audio itself (its
  checksum, never its name) and the way - for a separation its tag (the
  models) and the Demucs version where Demucs takes part; for a
  transcription the model, the language, the prompt, the decoding
  options, the part of the audio and the faster-whisper version. Beside
  every result a `meta.json` says that and more (file, program version,
  when, which computer, size); `index.md` and `index.json` list
  everything, written anew at every addition. Stems are kept as 24-bit
  FLAC (the stem store of v1.0.22).
- **The laptop's disk**: below 500 MB free on the store's disk it is
  said, in the program's log window at the start and in the log at every
  addition (at most every ten minutes) - the owner's wish; no shortage is
  expected.
- Tests: `tests/test_v1035.py`; `test_v0148` knows the store reads a kept
  transcription itself, as the cache hit of `detect_track` does.

Included in v1.0.34:

- **B693 - the laptop in the check of the helpers (1.5.18).** The
  program's own installation gets the same check, in the program, beside
  the helpers' checks, and its report stands first. Helpers of any
  version are checked (the check brings its own code since v1.0.32).
- **B694 - no temperature rules any more.** The check of a helper waited
  after every card task until the card was below 70 °C (at most ten
  minutes a task): Pav runs close to 100 °C as a matter of course and
  hardly ever got there, so its check took the better part of an hour.
  The tasks now run one after the other. The heat guard of the lanes
  (B642: no new round above 80 °C until below 70 °C, a round stopped
  after a minute above 88 °C) is gone as well: the computer slows itself
  down - the owner's choice, as in v1.0.24 for the mixed lane.
  `modules/heat_guard.py` is removed.
- The mixed lane said "this round on the processor" for the check, which
  then tested the card: it now says the round tests the card and the
  processor itself.
- **B695 - experiment E.1: the video reader against a hand timing**
  (`modules/video_experiment.py`, `modules/experiments.py`). The owner's
  karaoke videos cannot tell how exact the word times read are; the
  JamendoLyrics set has every word timed by hand. E.1 makes a karaoke
  video of every Jamendo song with the program's own render and that
  timing, each in a look of its own - font, colours before, while and
  after singing, background, picture size - chosen at random but the
  same for the same song, and only when readable (WCAG contrast 4.5 for
  the text, a clear difference between sung and still to sing). The
  helpers with processor time make the videos (job kind
  `jamvid_render`), the helpers with the text reader read them (after
  their video, `after`), and the program pairs the words read with the
  hand words: lines found, words paired, the median error of the word
  starts and the share within 0.3 s - per video, per font and for light
  or dark backgrounds. Everything is kept in `kt_data` (the songs with
  1.5.16, the videos, the readings, the results), so a next run only
  does what is missing.
- An experiment has a box of its own in the test panel, below the tests:
  never ticked with "all", not among the visible tests and their counts,
  and it lives in one module and one line of `modules/experiments.py`, so
  it can be taken out again in one go.
- **B696 - no Dutch in the code.** The words cut from the names of videos
  and songs ("met tekst", "zonder zang" ...) are in the translation table
  now (`words_title_noise`, `words_title_trail`, `words_video_noise`, a
  list per language, all languages used); a failed round on Windows is
  recognised by the error number, not by Windows' Dutch text. The tests
  of v1.0.30 to v1.0.33 use invented English lines and neutral names
  instead of lines and titles of real songs.
- Tests: `tests/test_v1034.py`; the check test of v1.0.21 follows the
  new rules.

Included in v1.0.33:

- **B690 - a helper that repairs itself** (`modules/helper_health.py`).
  On 6 October BarWin10 failed eleven video rounds within a second each
  (the text reader was installed but did not load) and every
  transcription (PyAV 19 no longer takes `metadata_errors`, which
  faster-whisper asks for), and Windows blocked DLLs of the Python
  environments on the Probook (application control); those rounds
  counted as results. Now a lane really tries its parts at the start -
  Whisper decodes a bit of sound and the libraries of the measuring load,
  the text reader starts, Roformer separates its trial tone - and a round
  that fails on the environment (a DLL that does not load or is blocked,
  a missing module, packages that do not fit) is no result: it goes back
  into the queue, not counted as a try.
- The first time a part fails, the helper repairs it: `repair.flag` in its
  folder names the environment (the program's, Roformer's, the text
  reader), the next start sees it as an update waiting, and the installer
  removes that environment and builds it again. When the same part fails
  again after a repair: in a round, or the program's own environment at
  the start, the helper takes no new rounds and says why (the owner fixes
  it and starts the helper again; a fault that comes back stops it at
  once); an optional part (Roformer, the text reader, Demucs) failing at
  the start is switched off on that computer - with its box in the
  helper's window - and the helper goes on with the rest. A new version
  of the helper starts with a clean slate.
- **B691 - a note of every repair**, as the owner asked: on the laptop in
  `logs/helper_repairs.log` (when, which computer, what and why), in the
  helper's window and log, and in the check of a helper (1.5.18, under
  "Repairs").
- **B692 - PyAV that fits faster-whisper**: `av>=11,<19` in
  `requirements.txt` and in the helper's installation.
- Tests: `tests/test_v1033.py`.

Included in v1.0.32:

- **B687 - the code of a test travels with its work**
  (`modules/run_code.py`, `tools/round_runner.py`). A round used to be
  tied to the exact version of the program that made it: after the
  update to 1.0.31 the helpers (now 1.0.31) left the 87 rounds of the
  running test 1.5.14 (1.0.29) alone, and only the laptop did them. Now
  every run of rounds puts a copy of `modules` in the queue (`code/<id>`,
  named by its content, so equal code is one copy) and every round says
  which copy it belongs to. A helper takes a round of any version,
  fetches the copy once to its own disk (`<helper>\code\<id>`, with
  links to the folders of its own program: tools, bin, models,
  environments) and does the round in a process of its own with that
  code. The program and the helpers can be updated at any moment; a
  test that is going on keeps the code it began with. The copy goes when
  no round, no answer and no open run refers to it; the helper clears
  the copies the queue no longer has.
- **B688 - the helper has no test code in it any more.** `tools/helper.py`
  does not know a single kind of round (`run_code.SnapshotKinds`): no
  `queue_jobs`, no trial module. A round of an older program, with no
  copy, is done with the helper's own code in a process of its own, so
  the test that is running while this version is installed carries on.
- **B689 - every test has a run number and carries on.** The record of
  each run (`runs/run_0001.json`: number, test, version that began it,
  copy, state) gives the test its sequence number, shown in front of
  every round (`#17 song - way`) in the program, the helper windows and
  the logs. A test that is started again while its run is not finished
  (the program was closed, or updated, or the owner stopped after the
  current round) carries on with that run: the same copy, the same
  version label for keys and results, the rounds still in the queue and
  the answers that stayed there are picked up, and this computer does its
  own rounds with the copy too, not with its newer code. The run is done
  when every round is answered; "measure again" (`REMEASURE`) gives it
  up, and so does a run nobody touched for 14 days or whose copy is gone.
  Tests 1.5.14 to 1.5.21 all ask for their own run.
- The end time counts the waiting rounds of every version
  (`forecast`), and the check of a helper (1.5.18) finds the helper's
  folder from a copy too.
- Tests: `tests/test_v1032.py` (the copy, the runs, a round in a process
  of its own with a stop, a crash, an answer, the helper without test code,
  a run carried on by a newer program); the tests of v1.0.18 follow
  the new rule that a round is taken of any version.

Still open: the program does its own rounds of a new run in-process (the
code is the same as the copy then); only a carried-on run goes through the
copy on this computer too.

Included in v1.0.31:

- **B682 - the computer that runs the program always takes part.** No
  exception after a crash and none for WhisperX: a round that crashed
  here is released without counting as a try (`crashed_here`, said once
  in the log) and goes to a helper; a round that needs the aligner runs
  in a process of its own (`ISOLATED_NEEDS`), so a crash cannot take the
  program down. The owner's rule: what runs here must not change what
  the tests measure.
- **B683 - a helper with little disk room.** `no_roformer.txt` and
  `no_ocr.txt` in the helper's folder keep the Roformer environment and
  the text reader off that computer: the installer leaves them out and
  takes them away when they are there, `capabilities()` does not offer
  them. The text reader is also skipped below 4 GB free
  (`tools/setup_check.py --free-gb`).
- **B684 - the same switches in the helper's window**
  (`modules/helper_options.py`). Two boxes, Roformer and the text reader:
  switching off writes the marker and takes the environment away at
  once (what is in use is taken away by the installer); switching on
  removes the marker and leaves `reinstall.flag`, which the next start
  counts as an update waiting - the installer puts the environment back
  and deletes the flag.
- **B685 - the video trial through the work queue** (test 1.5.21, job
  kind `video_read`, needs `ffmpeg` and `ocr`). The program makes a
  small copy of each video (640 wide, in `kt_data/video/clips`), a helper
  with the text reader reads it (the sightings cache is named by the
  real video, so a second run does not read again), the answer is the
  reading as plain data (`VideoLyrics.from_dict`), and the program
  fetches the real text once per song and compares. The helper takes
  `ocr` as a capability when `rapidocr-onnxruntime` imports. The videos
  are looked for in `tools\karaokevideo`, else `karaokevideo` next to
  the program folder.
- **B686 - the end time.** A round that comes `after` others cannot start
  before they are done: `forecast` counts them one after the other (and
  does not hang on a circle); `speed_index` says in one number how slow a
  computer is against the others, which `estimate` uses for a class it
  has not done yet.
- Tests: `tests/test_v1031.py`; the tests of v1.0.26 and v1.0.27 follow
  the new rule for the laptop; the tests that count the panel's actions
  know 1.5.21.

Included in v1.0.30:

- **B679 - reading a karaoke video** (`modules/video_lyrics.py`). The
  owner collects karaoke videos of songs he also has as projects; the
  trial is whether such a video can be read for its text and timing, so
  the lyrics need not be typed in. A text reader (RapidOCR, an optional
  package, handed over so tests run without it) looks at the picture once
  a second; readings of the same text at the same place become one
  occurrence; logos that stay for 45 seconds and texts read once with
  little confidence are dropped. Each occurrence is then followed ten
  times a second inside its box: the frames in which the letters are
  really there give the moment the line comes and goes, and the colour
  that runs through it while it is sung gives the time of every word.
  Measured on two of the videos: a KaraFun video (colour per syllable
  over a moving background) read 86 of 99 lines with word times, an SA
  Karaoke video (two lines, colour per word) 56 of 77; most of the rest
  is text the reader saw wrong or lines that are only waiting.
- How the front is found, and what did not work: comparing every picture
  with the line before it is sung failed on a moving background and on
  lines that are typed in first; the sung colour taken from the end
  failed when the line was put away in yet another colour. What works
  is the *event*: a picture in which a good part of the letters of a
  column change, with the pictures in which nearly every column changes
  at once (a line that comes, goes or is put away) left out. The columns
  that have such an event are joined into one chain that never goes back
  and does not jump far ahead (a small dynamic programme: the longest
  such chain is the front, a block of background noise is not), and
  that chain is smoothed into a curve that does not go back. A line
  that is typed in and then sung gives the colour, not the typing.
- **B680 - the real text of a song** (`modules/lyrics_fetch.py`).
  songteksten.net (search page, then the page of the song), genius.com
  (its search answer, then the marked lyrics) and azlyrics.com (the
  address follows from the names, the lyrics sit behind a comment). A
  page that gives nothing is read as its densest run of short lines. The
  sites are compared with each other: the text that resembles the others
  most is the reference and a text that is not near it (another song
  under the same name) is left out. A pause of 1.5 seconds between
  requests, a refused site is skipped. What came is kept in
  `cache/reference_lyrics`, a folder the GitHub export never takes - the
  texts are the songwriters', kept here to measure with, which the owner
  takes responsibility for. Not checked against the real sites from the
  build machine (two of them could not be reached from here): the
  parsers follow what the pages are known to look like, and the first
  real run will show whether one needs adjusting.
- **B681 - the trial** (`modules/video_trial.py`, `tools/video_trial.py`,
  `tools/video_trial.bat`). Per video: the project it belongs to (the
  title and artist in the original audio of the project against the name
  of the video; two projects that do equally well are not guessed, and
  `video_matches.json` in the folder of the videos names the right one),
  the real text, and the reading compared with it: how many real lines
  were found, how many lines read are in the song, how many words got a
  time, and how many lines came out of the order of the song. The report
  is written to `logs/video_trial.json` after every video. What the text
  reader saw is kept per video in `cache/video_read`, so a second run
  does not read the pictures again (about four minutes a video).
- The text reader is installed by `tools\video_trial.bat` when it is
  missing (`rapidocr-onnxruntime`, about 90 MB with OpenCV), on the
  laptop only: it is not in `requirements.txt` and no helper takes it.
- Tests: `tests/test_v1030_video.py` (pictures drawn by the test: a
  front, a line that only shows, a fade, a moving background, a line
  typed in, a video through ffmpeg), `test_v1030_lyrics.py`,
  `test_v1030_trial.py`.

Still open: the trial runs from the command line only; it takes the
laptop four minutes a video. Whether it becomes a test in the panel, with
rounds for the helpers, depends on what the first measurement says.

Included in v1.0.29:

- **B678 - the GitHub copy is the program again.** `push_to_github.bat`
  took long, and would have failed: `tools/github_export.py` skipped
  `venv` but not `venv_separator` (34,000 files), `models` (the Roformer
  models, 9.4 GB, single files up to 1.7 GB - GitHub refuses files above
  100 MB, and a `.ckpt` was even read and rewritten as text) or
  `_to_delete`; and it walked every file of every folder, `venv`'s
  53,000 over the share included, before throwing the skipped ones
  away. Now `_sources` walks with `os.walk` and never enters a skipped
  folder (nor any folder whose name starts with `venv`); `models`,
  `venv_separator` and `_to_delete` are skipped and in the
  `.gitignore`; a file above `MAX_BYTES` (20 MB) stays out and is
  named; model files count as binary. What the helpers keep (the queue
  with their speeds, their logs) was skipped already.
- The export stopped on the laptop's computer name in two tests
  (`test_v1023`, `test_v1024`, written in v1.0.23/24): they use
  `laptop1` now.
- Tests: `tests/test_v1029.py`.

Included in v1.0.28 (one build, the owner's "build as much as you can"):

- **Separation per stand.** 1.5.14: the Demucs blend a little better
  than the plain way (most line starts hit, least singing unheard) at
  about twice the time; Roformer with two models for clean music the
  same timing with the cleanest music (fewest dips, least singing left
  in the music after plain Demucs) at about 1.5 times the blend. The
  owner: clean music for High and Normal - "certainly for making from
  the original" - Quick plain. New method `music_clean`
  (`separation.BLENDS["music_clean"]`, max_spec of the two models);
  `separation.FALLBACK` goes clean music -> Demucs blend -> standard to
  the first that is installed, and a project keeps the way its stems
  are made with.
- **1.5.14 again, two new ways** (the others are kept): the Demucs blend
  with clean music, and (B667) the Demucs blend with its dips repaired -
  `stem_blend.repair_dips`, algorithm `avg_wave+repair`: where the
  joined music falls 6 dB below the loudest part while that part plays,
  the music is that part's there, at its own level, with 50 ms fades.
- **1.5.15 and 1.5.20 done.** No block model a clear gain on the
  complete run of 5 October; the text between the heard lines moved 8
  lines, all further away.
- **numba's cache** in `%TEMP%\KaraokeTool_numba\<version>`
  (`NUMBA_CACHE_DIR`, set before librosa is imported): the cache next to
  librosa killed every onset search on the laptop.
- **B662 - the bar moves.** The program's own round runs in a thread
  beside the look at the queue: answers of helpers come in, stale rounds
  go back, and `work_queue.watch` tells the top bar (`Steps.refresh`, at
  most every 5 s) at every look. The forecast is read every 5 s.
- **B661 - an end time where nothing is known yet.** A round no worker
  has a speed for, but one can take, counts at its class's mean over all
  computers (or of everything measured); the bar then says "about ...
  (partly guessed)". (The trial separation as a speed index and the
  order of "after" rounds are not in yet.)
- **B657.** `proc.run` reads output as UTF-8 with replacement, and every
  child gets `PYTHONIOENCODING=utf-8` and `TQDM_DISABLE=1`.
- **B658 - no flashes.** Demucs and the Roformer environment run under
  `python.exe` with `CREATE_NO_WINDOW` (`proc.hidden_console_python`):
  the ffmpeg and worker processes they start share that hidden console.
  Under `pythonw.exe` each of them opened a window - the flash when a
  helper began a round. The helper's probe goes through `proc.run`.
- **B659.** The program writes its language into `laptop.json`; the
  helper follows it (`follow_language`, remembered in `language.txt` for
  the window before the laptop is found); its three log literals go
  through `t()`.
- **B660.** Every batch file speaks English (rule: where no language
  can be chosen, English); the prompts are `[Y/N]`. The language guard
  reads all of a batch file, and the helper's and tools' too.
- **B665.** A sign every 5 minutes (`HEARTBEAT_S`), 30 minutes without
  one counts as stopped (`STALE_S`); the status is still written every
  30 s (`STATUS_S`). An answer the share cannot take is kept in
  `parked\<lane>` on the helper and delivered when the share is back,
  also after a restart. "Stop after current rounds" in the program
  (`work_queue.request_finish`): the rounds nobody took are taken back,
  the ones being worked on - here and on the helpers - are finished and
  counted, and the tests end with what they have.
- **B666.** A tick in the test panel: when everything is in, the helpers
  get `stop_helpers.json` and stop once there is nothing left; a next
  test clears it.
- **B673.** `logs\tests_running.json` while tests run; a program that
  closed or fell over goes on with them four seconds after its next
  start (the queue keeps every answer that came in).
- **B664.** The logo is optional: without one the video has no intro and
  no outro and no silence in front.
- **B663.** The test set builds itself: every yardstick leaves its
  baseline's error per song in `config\song_errors.json`; the set is
  proposed from the newest of those every time and offered once there
  are two songs per group. A set the owner saves is pinned, and so is
  one chosen by hand before (the set of 27 September, with Lied R for
  its [bg] lines and Lied S for its crowd); "Automatic" lets it go.
- **B668.** "Make karaoke from the original" says in the log where the
  music falls away while the original plays on (kept as `music_dips`).
- **B669.** README: karaoke videos with the original lyrics or your own;
  `push_to_github.bat` (outside the program) sets the repository's
  description.
- `clean_logs` keeps `crash.log`.
- Tests: `tests/test_v1028.py`.

Included in v1.0.27 (step 3 of a build in small steps):

The analysis of the run of 5 October (v1.0.26: 1.5.15, 1.5.19, 1.5.20 on
all 22 songs). The program stayed up (B674 worked), but the laptop's
process pool fell over within seconds in 1.5.15 and in 1.5.19, and each
round after that died in its fresh process too: every round the laptop
took brought no measurement. The tables had gaps, and the mean per round
ran over other songs per round - "B633 0.06 s -0.27" in 1.5.19 is only
the four hard songs missing from that round.

- **1.5.19 done.** Per song, where both measured: B635 changes nothing,
  B633 (also 0.2 s) and B634 cost a little on almost every song, B633
  0.06 s is the baseline. All stay off.
- **B605 measured, stays off.** 1.5.20 (complete, 1071 lines): 0.87 ->
  1.03 s, 108 lines closer, 337 further away; worse on 19 of 22 songs.
  Its rounds are gone from 1.5.15 (no round there needs WhisperX now) and
  from 1.5.20.
- **B675 - B651 moved nothing.** `pipeline.stretches` took lines of
  quality `syllable`/`word` as anchors, but at the coupling a line is
  `high`, `medium` or `low`: no anchor, the whole song one stretch, too
  long for the aligner (90 s), nothing laid on. The tests built their
  lines with `syllable` and so did not see it. `STRETCH_ANCHORS` is now
  `("high",)`; "B651 strong" is gone. 1.5.20 is baseline against B651.
- **B676 - gaps with a reason.** `block_trial.note_missing` /
  `coverage_text`: under the reports of 1.5.15, 1.5.19 and 1.5.20 the
  mean error of every round on only the songs all rounds measured, and a
  table of rounds without a measurement (round, song, computer, reason).
- **B677 - a dying round goes to a helper.** When a round's fresh
  process dies on the laptop and a helper can do it, the round goes back
  to the queue (not counted against it) and the laptop takes no more
  rounds of that test - unless the helpers all wait and cannot take
  them. The processes of a pool enable faulthandler into the program's
  `logs/crash.log` (`KT_CRASH_LOG`), so the next time says why they die.
- 1.5.15: B602 is the baseline on every song both measured; B603 mixed
  (better on Lied G and Lied M, worse on
  Doet 50 nou pijn and Lied S); B604 about the baseline. To be run
  again for full tables.
- Tests: `tests/test_v1027.py`; the B651 tests use coupling qualities.

Included in v1.0.26 (step 2 of a build in small steps):

KaraokeTool closed itself twice on 5 October (13:00 and 13:17), in the
middle of 1.5.15, right after B605 was switched on for a round: the log
just stops, no traceback - a native crash or memory running out in the
WhisperX aligner (wav2vec2), which ran inside the program after B672
sent the rounds of a fallen pool to the program itself.

- **B674 - the aligner away from the program.**
  `work_queue.program_capabilities()` takes `whisperx` out of what the
  program accepts when a living helper (not the program's own status,
  `helper_can()`) has it; 1.5.15 and 1.5.20 use it. A round of a run
  with more than one local lane (meant for a process of its own) runs,
  after the pool fell over, in a fresh one-process pool
  (`_isolated_round`); when that dies, the round is answered as failed
  and the program goes on. `KaraokeTool.py` enables `faulthandler` into
  `logs/crash.log` (all threads), so a next native crash leaves its
  Python stacks.
- Tests: `tests/test_v1026.py`; `test_v1025` follows the isolated round.

Included in v1.0.25 (step 1 of a build in small steps):

The analysis of the night of 30 September (1.5.14, 1.5.15, 1.5.19,
1.5.20 on all 22 songs). 1.5.14 measured all ten ways on all 22 songs
and is done. The other three were not valid: 1.5.15 fell over, and
1.5.19 and 1.5.20 measured one song.

- **B671 - the yardstick measures every song again.** It demanded
  `output/<song>/original/segments.json`, the diagnostics copy, although
  it measures on the cache (`transcription_original.json`) first - and
  since the rename of B558 (v1.0.5) only projects transcribed after it
  have that file: one of the owner's 22 (Doet 50 nou pijn). Every round
  of the other 21 returned "no measurement" in half a second, so 1.5.19
  and 1.5.20 reported one song, and no yardstick test through the queue
  since v1.0.19 measured more. The cache is enough now, and the old name
  `segmenten.json` counts where nothing newer is there.
- **B672 - a fallen process pool no longer stops a test.** 1.5.15 stopped
  on `BrokenProcessPool`: one of the laptop's measuring processes died
  and took the test with it. Now what the pool held goes back into the
  queue (no try counted) and the laptop goes on one round at a time.
- **1.5.14 done.** Switched off, not deleted, like 1.5.13.

Included in v1.0.24:

Built after v1.0.23 was installed on 30 September, while 1.5.14, 1.5.15
and 1.5.20 ran on the test set. 1.5.18 measured Pav's GTX 1650 (4 GB):
Roformer fits (3.3 GB, 1.8 GB in smaller pieces) and goes about three
times faster than Pav's processor, the card holds itself at 86-89 °C by
slowing down and running into its 50 W; Whisper large-v3 in float16 does
not fit. The owner: a task that goes faster on the card is always worth
trying, but with the heat not a second one on the processor beside it -
and since the card slows down by itself, no temperature rules of ours on
top of that.

- **B646 - the card or the processor, one round at a time.** A card
  under 6 GB gets one lane (`mixed`, in `lanes.txt` also `gpu-or-cpu`):
  a round that separates (it needs Demucs or Roformer) runs on the card,
  every other round - a render, the yardstick, a check - on the
  processor with the card hidden, and never two at once. Whisper takes
  `int8_float16` on such a card (half of float16's memory). A round the
  card cannot take (out of memory, a CUDA error) runs once more on the
  processor at once, and rounds of that kind go to the processor from
  then on. The lane has no heat guard: the card slows itself down, and
  what made Pav switch itself off - hours of the card lane and the
  processor lane at full load together - is gone. A card of 6 GB and
  more keeps its two lanes and the rules of B642.
- **B653 - no console.** The shortcut starts `pythonw` with
  `helper.py --start`: the helper's window at once, and in it what
  `helper_start.bat` did in its console - finding the laptop (every
  minute while it is away, and "stop" works while it looks), fetching a
  newer version (the installer opens in a window of its own and starts
  the helper again when it is done), starting the lanes, and after an
  update of the lanes starting over. A helper that stops by itself
  leaves its window open, to be read. `helper_start.bat` stays as the
  way in by hand and for a computer where the window cannot start.
- **B654 - onnxruntime and the short tone.** The Roformer environment of
  a helper with a card installed `onnxruntime-gpu`, built for CUDA 13
  against the card PyTorch's 12.6: a page of warnings about DLLs at
  every trial separation, for the `.onnx` models the program never uses
  (the Roformer models run on PyTorch, on the card). It gets the
  processor's `onnxruntime` now; what an older helper has of the other
  goes. The trial separation leaves out the library's warnings that its
  three-second tone is shorter than ten seconds.
- **B655 - "Helper verwijderen".** A third button in the window (and
  `install_helper.bat /remove`, `helper.py --remove`): after a question
  that lists what goes, the helper stops - its rounds go back into the
  queue - and takes itself off the computer: its folder (the program,
  both environments, the Roformer models, its settings and logs), the
  shortcut, what is left of its old name, its folder in %TEMP%, the
  Whisper, aligner and Demucs models it fetched into the caches of
  Hugging Face and PyTorch, its status in the queue, and ffmpeg and
  Python 3.13 when it installed them itself - the installer writes that
  down from now on (`installed_by_helper.txt`); a helper from before
  kept no count, and then they go too (the owner). When the program
  itself runs on the computer - the laptop's own helper - Python,
  ffmpeg and the models stay. The logs on the laptop and its speeds in
  the queue stay, should it come back. The folder it runs from goes in a
  batch file in %TEMP% that waits until the helper has stopped.
- **B656 - the card profile, whole.** The lane's heat guard stopped the
  check on Pav halfway (a task above 88 °C for a minute): Demucs and the
  trio were never measured, and the table gave a warning of onnxruntime
  as the outcome of the task it cut off. The check now measures the card
  as it is, heat and all, and is not stopped by the lane (`own_heat`);
  a task says why it ended (done, its time limit, or its error - the
  line that says error); and Whisper is measured in `int8_float16` too.

Included in v1.0.23:

Built, like v1.0.22 (which is part of it), while 1.5.14 and 1.5.15 ran
on v1.0.20; installed after those tests. Pav switched itself off in the
night of 28 September - its card lane had run three Roformer models on a
4 GB laptop card, at 84 °C while idle the day before - and the owner:
assume the card is too weak for this work; make the tasks smaller or use
the card only where it can. And the helper in a small window with the
icon, with a way to stop after the round it is on.

- **B640 - the helper's window.** `helper_start.bat` starts the helper
  with `pythonw` and `--window` (`modules/helper_window.py`): the lanes
  with their state, round and time left (from their status in the
  queue), the lines they write (their output comes through a pipe now,
  under `python.exe` without a console), and two buttons. "Stoppen na
  huidige taak" writes `stop_after_current.flag` in the helper's folder;
  every lane asks for it before it takes a round (`work(...,
  finish_check=...)`), so the round that runs is finished and answered,
  and then the lane ends; clicked again it is taken back. "Nu stoppen"
  writes `stop_now.flag`, which each lane watches: the round goes back
  into the queue and what runs under it is stopped. A lane that ends
  after either is not started again; the helper ends with code 4 and the
  start file closes without waiting for a key. Closing the window asks
  which of the two. The flags go at every start. The shortcut carries
  the icon and opens the start file minimized; the taskbar shows the
  icon (an AppUserModelID of its own). Without Qt the helper runs in the
  console as before.
- **B641 - the card only where it can.** The card test notes the card's
  memory; below 6 GB (`cuda.MIN_CARD_GB`) the helper gives it no lane,
  and the program itself does not use it either (`cuda.for_the_program`,
  in `config/cuda.json`). `lanes.txt` in the helper's folder (`cpu`,
  `gpu,cpu`) overrides it per computer - the owner's choice beats the
  size. Pav's GTX 1650 has 4 GB: from now on its processor works alone.
- **B642 - the heat** (`modules/heat_guard.py`). On a computer with
  `nvidia-smi` every lane reads the card's temperature (on a laptop the
  card and the processor share one cooler, so it says how hot the
  machine is): above 80 °C it takes no new round until the card is below
  70 °C (its status says "cooling"); a round that keeps the card above
  88 °C for a minute is stopped and goes back into the queue for another
  computer (not counted as a try), and that lane cools down for at least
  a quarter of an hour. A round that got done all the same keeps its
  answer. A computer without an NVIDIA card has nothing to read and is
  not watched.
- **B643 - smaller rounds.** The three Roformer combinations of 1.5.14
  (clean music, clean voice, the karaoke trio) are blends of their
  single models now (`max_spec`, `min_spec`, `avg_wave`): every model
  is a round of its own through the queue, which keeps its stems, and
  the blend round comes after them - a round may name the rounds it
  comes after (`after`), and it is not taken while one of them waits or
  is worked on. A part that is a way of its own in the same run (the
  first karaoke model is) is made by that way's round. A task is one
  model instead of three, and the three can run on three computers. The
  blend is the program's own, close to the library's but not the same,
  so these three are measured anew under new tags (on the test set);
  what the library's combinations measured stays kept.

- **B645 - what Pav's card can take, measured before it gets work.**
  The owner set "no system memory" in the NVIDIA settings on Pav, and
  since then its card lane's separations stop on "out of memory" and
  run on the processor - the proof that the card memory ran full. Before
  a small card gets work of its own again (B646, after this), 1.5.18
  measures it: the card at rest, then on a minute of sound Whisper
  large-v3, one Roformer model with its own pieces and with smaller ones
  (`roformer_separate.py --segment`, the library's piece size), Demucs
  in pieces of 4 s and the three karaoke models together, each with the
  card read every five seconds (temperature, clocks, power, memory,
  load, what holds it back); between the tasks the card cools below
  70 °C, at most ten minutes, and how long that takes is in the table.
  So which tasks fit in 4 GB, and where the heat rules have to lie, come
  from this card's numbers. It replaces the trio-only load trial of
  B639.
- **B647 - a round's input fetched once.** The owner: when work is
  handed out, a copy of the data on the helper first - rather twice a
  lot, fetching and handing in, than the network the whole time - in a
  folder of its own under %TEMP%, cleaned up afterwards. Every round
  that reads a song or files from the work folder - a separation for the
  program, a render (ffmpeg read the audio, logo, background and font
  over the network for minutes), the rounds of 1.5.14 and their parts,
  the stems of 1.5.19, 1.5.16 and 1.5.17 - copies them first into
  `%TEMP%\KaraokeToolHelper\<round>` (`modules/local_copy.py`), works
  there, hands its result in once, and the folder goes when the round is
  done, also when it fails; what a crash left there goes at the next
  start of the helper (older than a day). On the laptop the work folder
  is on its own disk and nothing is copied. The yardstick rounds (1.5.15,
  1.5.19) already read their copy of a project once into a work folder
  of their own; the kept stems are read and written once per round.
- **B648 - the helper's first round, and a quiet window.** EDE-JS6X0J4
  spent its first round fetching Whisper large-v3 (three gigabytes), and
  its window filled with every request to Hugging Face and the warning
  that Windows without developer mode cannot make symbolic links. The
  installer now fetches the model of the rounds right away (`helper.py
  --prefetch-whisper`; a model that is there already is not fetched
  again, a failed download leaves it to the first round as before). The
  lanes run with `HF_HUB_DISABLE_SYMLINKS_WARNING` and without progress
  bars (which came through the window's pipe as one endless line), and
  the lines of `httpx`, `huggingface_hub` and the like go to the log
  file only, from a warning up to the window too.
- **B649 - PyTorch that does not load.** On Probook every package was
  installed, yet the Roformer trial separation failed and `torch` stopped
  on `c10.dll` (WinError 126, later 1114): Microsoft's Visual C++ runtime
  was missing, and after its installation still too old -
  `vcruntime140_threads.dll` and `msvcp140_atomic_wait.dll`, which torch
  2.14 loads, only came with 14.4x (winget brought it to 14.51.36247).
  The helper said it could separate with Demucs all the same, and would
  have failed every Demucs round it took. The installer now tries
  `import torch` in both environments; when it fails and runtime files
  are missing (`setup_check.py --vc-runtime`, which names them in the
  log), winget brings `Microsoft.VCRedist.2015+.x64` up to date (or
  installs it again) - for the whole computer, so Windows may ask for
  permission - and torch is tried again; otherwise it says what to
  install by hand. A lane only says it can do Demucs when torch really
  loads, tried once in a process of its own
  (`separation.torch_problem`); otherwise it leaves those rounds to
  another computer and says why.
- **B650 - the work folder in the helper folder.** The owner: `kt_work`
  belongs under the helper folder, not in `Tools`. The queue is now
  `KaraokeTool\helper\kt_work` (`work_queue.queue_folder`), next to
  `install_helper.bat`; the helpers find it in the program folder on the
  share. `install_helper.bat` does not copy it to the helper (robocopy
  `/XD kt_work`), and the GitHub export leaves it out. The bridge to the
  old place works as the one to `kt_werk` did: helpers of v1.0.20 to
  v1.0.22 that still work in `Tools\kt_work` have their answers taken
  over, are told there is a newer version, and the old folder goes when
  nobody works in it any more. `kt_werk` of v1.0.18/v1.0.19 is gone
  (the owner cleared it away on 29 September) and so is the code for it.
  At the installation the queue of the tests moves along, rounds and
  all.
- **B651 - the text laid on the voice between the heard lines.** The
  owner asked for an alternative to Whisper worth trying. The text is
  known, so the forced aligner only has to find WHERE a word is sung,
  not WHAT. The program did this in two small ways already (WhisperX on
  what Whisper heard; B575, the known text in stretches without a heard
  word); B605 lays every line on at most 0.75 s around where the
  coupling put it. B651 (`pipeline._lyrics_between_anchors`, in the
  register and off) takes every run of lines whose coupling is weak -
  quality `sentence` or `even`, or laid on - and lays their words on in
  ONE piece, in the whole room between the heard line before and the
  heard line after (`stretches`; at the edges of the song three seconds
  more). A line the coupling put seconds off can come back to where it
  is sung. The heard lines are the anchors and stay; the found words go
  back to their lines by their letters (`split_found`), so a skipped
  word does not shift the rest onto the next line; a word placed with
  less certainty than 0.3 keeps its time (`lay_words` of B605). A
  stretch longer than 90 s, or with more than eight syllables a second,
  is left alone. It runs before B605, which can then fine-tune.
- **B652 - test 1.5.20, and WhisperX on the helpers.** The yardstick's
  way, through the queue, on the test set: the baseline, B605, B651,
  B651 with only `syllable` lines as anchors ("B651 strong") and
  B651+B605; besides the numbers of 1.5.15, how many lines each moved
  from the baseline and how many of those came closer to the hand
  timing and how many went further. Found on the way: the helpers never
  had WhisperX (the laptop's launcher installs it, the helper installer
  did not), and `_lyrics_first` does nothing without it - so every B605
  round of 1.5.15 a helper did measured the baseline under B605's name.
  The helper installer now installs WhisperX as the laptop does (before
  Demucs, it pins its PyTorch) and fetches its Dutch and English models;
  a lane says `whisperx` among what it can when WhisperX is there and
  PyTorch loads; every round of 1.5.20 and the B605 rounds of 1.5.15
  need it, the baseline of 1.5.20 too, so both sides of a comparison
  come from computers that time alike. The 1.5.15 that runs now on
  v1.0.20 still has the old rounds: its B605 numbers only count where
  the laptop measured them.
- **B644 - ffmpeg through winget after all.** The owner: winget needs no
  rights - its ffmpeg package installs for the user - and it brings
  updates. So B637's copy in `bin` is not made: the program looks in the
  PATH first again (`bin` stays the fallback, and an old copy there never
  wins over winget's), and the launcher's setup and every helper
  installation - so every update of a helper - bring the winget package
  up to date (`winget upgrade -e --id Gyan.FFmpeg`). At the installation
  the leftover `bin\LEESMIJ.txt` goes to `_to_delete`.

A review before delivery made it sturdier: the program taking a part
round itself no longer stops 1.5.14 (its progress asked the part for a
way it does not have); the owner's stop goes before an update, which is
then found at the next start; the window reads the lanes' state on a
thread of its own, so a share that is away never makes it hang; a
helper that cools down counts as there, so the program on the same
computer does not take its rounds, and as idle for the program's
take-over; `lanes.txt` is read as Notepad and PowerShell write it; "carry
on after all" starts a lane again that had already ended on the flag;
too hot also stops what listens to a stop (Whisper), and during the
cool-down an unreadable card still waits; a part round frees the card of
the last Whisper model first, as other rounds do; "stop now" leaves
putting the round back to the worker loop; at a Windows shutdown the
window does not ask but stops at once; the window shows itself even
though the start file runs minimized; an error of the helper under
pythonw goes into its log; a card PyTorch cannot use is sized by its
driver; and the card is read once a minute while a lane waits.

Included in v1.0.22:

Built while 1.5.14 and 1.5.15 ran on v1.0.20 with the helpers, so
delivered as a zip only, like v1.0.21 (which is part of it).

- **B630 - a test set instead of every song.** The owner's words: from
  now on test on a smaller set of his songs, good, medium and problem
  cases; later the whole set and the data sets again. The panel has a
  third scope and opens on it: the test set (`modules/test_set.py`,
  kept in `config/test_set.json`), three groups the owner may change in
  a window of its own ("Testset kiezen…", with each song's error in
  the last 1.5.13 night beside it). Without a file the program proposes
  one from that night: the songs ranked by their mean start error, from
  the best and the middle third three spread evenly, and the three
  worst. The first set was chosen by hand from the night of 27
  September: good Lied B (0.03 s), Lied J (0.11 s),
  Lied M (0.19 s); medium Lied S (0.25 s, 22 crowd
  lines), Lied R (0.31 s, the only song with `[bg]`), Lied G
   (0.39 s, 53 % within 0.3 s); problem Lied P
  (0.58 s), Lied N (0.66 s) and Lied U (0.66 s), each with
  twelve lines more than 2 s off or 97 s of unheard singing. Every test
  that walks the projects follows the scope; the report names the set.
- **B631 - blends of separations.** The owner: blend Demucs now, keep
  in mind that it may become a blend of Roformer models, or of both
  Demucs ways and one or more Roformer models for High performance. So
  a blend knows nothing of what it blends (`modules/stem_blend.py`): a
  `Way` with backend `blend` holds its parts, which are ways of their
  own, and an algorithm - the mean of the waveforms (with weights), the
  median, or per frequency and moment the loudest or quietest part -
  and every stem all parts have is joined, brought to the rate,
  channels and length of the first, written as float. In a project each
  part goes through the cache of its own way, so a project with Demucs
  stems only makes the careful ones. `separation.BLENDS` has the Demucs
  blend and, for later, `high` (both Demucs ways and both Roformer
  voice models), which nothing uses yet. The setting value
  `demucs_blend` exists; no profile uses it until the owner decides.
  1.5.14 measures the Demucs blend, after its parts (priority -1), and
  1.5.17 holds it against the real stems.
- **B632 - all the stems, and stems kept for later.** Demucs runs
  without `--two-stems` and keeps drums, bass and the rest beside the
  voice; the music is their sum, made here the way Demucs made it. The
  stems a project already has are left alone: `separation.extra_stem`
  adds the drums beside them where a model needs them. A helper sends
  every stem back. In 1.5.14 the rounds of a blend's parts, and the
  blend rounds, keep their stems in `_to_delete\kt_separation\stems`
  (`modules/stem_store.py`: 24-bit FLAC, a stem above full scale
  turned down with its factor beside it and given back at its level),
  reached by the helpers through the share; a blend round takes its
  parts from there and makes only what is missing.
- **B633-B635 - three models on the other stems** (`modules/
  stem_models.py`, all off in the register until 1.5.19 has measured
  them). B633: a line start pulled onto the grid of the drums (beats and
  half beats) within 0.12 s, never before the line in front of it ends.
  B634: a line start inside singing moves to the end of the nearest
  pause of the lead voice within 0.5 s (a silence of at least 0.15 s
  below 6 % of its peak), and the line before it ends where the pause
  begins. B635: a whole `[bg]` line starts at the nearest start of the
  choir within 1 s and ends where that stretch of choir ends; an inline
  piece keeps its length and moves to the choir's start within 0.6 s.
  They run after the snapping to the vocal onsets, in the app and the
  yardstick alike. The stems: the drums of the standard Demucs way; the
  lead voice of the Roformer karaoke model; the choir is that model's
  music split by Demucs once more. The program makes them only for a
  model that is on, at the timing step; a report makes nothing.
- **B636 - 1.5.19, the three against the hand timings.** On the test
  set, the yardstick's way on copies next to the queue: first a round
  per song that makes the stems as mp3s in the copy (from the kept
  stems where they are), then per variant and song a yardstick round:
  the baseline, B633 at 0.06, 0.12 and 0.2 s, B634, B635, the three
  together. The rows now also carry which hand lines are `[bg]` and
  where the inline pieces begin, so the report gives the error of the
  `[bg]` lines and pieces apart - only Lied R has them, and the report
  says how few.
- **B637 - ffmpeg with the program** (v1.0.23: replaced by B644 before
  it was installed - winget after all). The owner: another tool works by
  copying the ffmpeg folder, put a copy beside the batch files under
  KaraokeTool, which is shared. The program looks in its `bin` folder
  before the PATH, the launcher and the helper installer too; the
  helpers get `bin` with the program, so no rights are needed and every
  computer uses the same ffmpeg. winget, the last resort, installs for
  the user only. At the installation the two exe's come from
  `C:/Muziek\2-265\ffmpeg\bin`; `bin` stays out of the zip and out of
  GitHub.
- **B638 - Python 3.12 gone.** It is uninstalled on every computer, so
  the fallback in `find_python.bat`, the choice kept in
  `python_choice.txt`, the removal of 3.12 in the launcher and in the
  helper installer and `setup_check.py --made-with` went, and the
  migration of the helper of v1.0.18 (all moved long ago). An
  environment of another Python is still made anew.
- **B639 - the helpers' logs under their own name, and Pav's card under
  load.** The check of 1.0.20.1 showed BarWin10's logs in a folder
  `LAPTOP-1VM4EIM2`, which reads like the laptop: that is its
  `%COMPUTERNAME%`, while the helper list shows its host name. The
  logs go under the host name now, in the batch files (`hostname`) and
  in the helper. And the check found Pav's card fine on three seconds
  (15 s with it, 53 s without) while its card lane took nine hours over
  the karaoke trio on a song its processor lane does a model of in an
  hour, at 84 °C while idle. So 1.5.18 now also puts the card under
  load: a minute of sound through the trio, with temperature, clocks,
  power, memory and what holds the card back read every five seconds,
  and the card memory the separation took at most (the Roformer tool
  prints it). A full card memory (Windows then lays the rest in
  ordinary memory) or heat - the numbers will say which. Only when the
  card lane of that computer is not working, so run it when no test
  runs.

A review before delivery made it sturdier: a start the drums or a breath
move never makes a line shorter than the timing's own least length
(which would push its end into the next line) and never passes the next
line; a long tag of a blend or ensemble is cut with a hash of the whole,
so two ways never share a folder and the path stays short; a blend
whose part could not be kept in its fixed place moves that part aside
before the next part empties the work folder, and any error of the
blend is a separation error the pipeline falls back on; the kept stems
of 1.5.14 are named after the song's audio and the Demucs installed, so
a new original never gets old stems; the choir and the stems for the
models go with the original when it changes; the models' stems are
only made with separation switched on, with Whisper off the card
first; 1.5.1 and 1.5.12 are jobs and take every project even when the
test set is chosen; a song in two groups is measured once; the load
trial reads the card with the field name of today's drivers (and the
old one for older drivers) and keeps half an hour of readings.

Included in v1.0.21:

Built while 1.5.14 and 1.5.15 ran on v1.0.20 with the helpers, so
delivered as a zip only: installed now, the helpers would update after
their round and no longer take the rounds of v1.0.20.

- **B626 - the helpers' logs on the laptop.** The owner's wish: what a
  helper shows, what its installation and its start file do, on one
  central place, and the logs from before too. Everything a helper
  writes stays in `%LOCALAPPDATA%\KaraokeToolHelper\logs` and is put in
  `KaraokeTool\logs\helpers\<computer>` on the share
  (`helper.mirror_logs`: every file that is new or changed, the old ones
  on the first run): at its start, every five minutes while it runs,
  and when it stops. The messages of its window are in the logs now
  (the lanes' and the supervisor's, at DEBUG so the window does not
  show them twice); `helper_start.bat` writes what it says to
  `helper_start.log`; both batch files copy the logs to the laptop with
  robocopy (newer files only) - the start file at every start, before
  an update and when it stops, the installer at its end and on an
  error. Logs older than 30 days go, on the helper and in its own folder
  on the laptop. The program's own log clean-up only looks at the top of
  its log folder, so it leaves the helpers' folder alone.
- **B627 - videos through the queue.** The render, the second longest
  step, goes to a helper when one waits that is expected to take at most
  80 % of this computer's time (`shared_work.render`), the way a
  separation does: the audio, logo, background and font copied next to
  the queue, the timed lines as plain data (every field, so the video is
  the same), the video back beside its target and then in its place.
  `pipeline.video_render_inputs` gathers what a render needs; run_video
  and 1.5.12 both use it. 1.5.12 puts all its renders in the queue at
  once, so every helper renders beside this computer, and only a video
  that came back puts the old ones aside (the order that keeps a
  finished video safe). 1.5.1 needs nothing more: its separations
  already go to a faster helper through the shared separation.
- **B629 - a check of a helper through the queue.** The owner asked to
  send Pav a task through the queue to see what its card lane is up
  to. The queue could not address one computer, and a helper only runs
  kinds of round it knows, so this needs a version of its own: a round
  can now be meant for one computer (``for``: only a lane of that
  computer takes it) and go before the others (``priority``). 1.5.18
  (`modules/diagnose.py`) sends every helper that is there such a
  check: `nvidia-smi` (the card, its memory and load, and the processes
  on it), the card test of `modules.cuda` in the program's environment,
  PyTorch and ONNX Runtime in the Roformer environment (version, CUDA,
  the card's memory and compute capability), the three-second trial
  separation with the card and without, timed, what the lanes of that
  computer are doing, and the last lines of both lanes' logs. The
  children see the card even when the processor lane took the check.
  The report goes into the test report and `logs\helpers\<computer>`.
  Checked before delivery: a check is never left to another computer
  nor twinned, and its time is no speed of the helper; while the card
  lane of that computer is working the check leaves the card alone (the
  card test and the trial with the card are skipped, nvidia-smi still
  shows what runs on it); a missing model is fetched untimed first; a
  trial stops after ten minutes and 1.5.18 waits three hours at most;
  it asks only helpers that are there on this version; a lane reads the
  waiting jobs once per change instead of after every round; and a
  priority that is no number does not take a lane down.
  What the queue already said about Pav while 1.5.14 ran: its card lane
  was over four hours on a round of three Roformer models that the
  laptop does on the processor in two and a half, and its processor lane
  takes about twice the laptop's time - as if the card lane separates on
  the same processor instead of on the card.
- **B628 - the bridge for the helpers of v1.0.18 is gone.** All three
  moved, so `tools/hulp.py` and its texts went; the old work folder is
  still read (and removed when nobody works in it). A round of 1.5.14
  made by v1.0.18 counts under its way, as the rounds of now do, so
  those first speeds are not lost for the forecast.

A review before delivery made it sturdier: this computer only takes
its own round of ordinary work (a render or separation left waiting by
a program that was closed halfway is not rendered once more with the
new song's lines), and such leftovers go at the program's start; a
render is made on the worker's own disk and put next to the queue
under a name of its own, so twins of a round never write into one file
and ffmpeg does not write to the share for minutes; the video that
comes back is put in place after the queue is done with it, and a
video open in a player says so the usual way; a share that is full
leaves the render here; renders go to processor lanes only (the card
lane would only take the cores from the lane beside it); a font that
is a name, not a file, travels as a name; 1.5.12 lists the videos it
did not make after a Stop and always clears its copies; a long
`helper_start.log` starts anew past a megabyte; and the helper's
folder on the laptop is named as the batch files name it
(`%COMPUTERNAME%`).

Included in v1.0.20:

v1.0.19 was delivered as a zip but never installed (1.5.14 and 1.5.15
were running on v1.0.18 with three helpers); everything of it is in
this version.

- **B620 - a helper keeps itself up to date, under English names.** The
  owner's wish: a helper that sees a new version after a job runs its
  installer and closes; the installer starts it again at its end - an
  update loop. Both helper batch files carry `HELPER_VERSION` (the
  program's version, a test holds them equal). After every job, and
  every minute while it waits, a lane asks `update_waiting(share)`:
  the installer on the share carries a NEWER version than
  `installed_version.txt`. Then the lane ends (exit 3) after its job,
  the helper ends when all its lanes did, `helper_start.bat` copies the
  installer next to itself and starts the copy with `/update` in a
  window of its own, and ends. The installer (no questions; a question
  with a time limit at most) fetches the program, brings Python,
  PyTorch, Roformer and the trial separation up to date, writes the
  version and starts `helper_start.bat` again; a failed update tries
  again after ten minutes. This replaces v1.0.19's setup stamp and its
  self-swapping start file, which never reached a helper.
  Everything of the helper is English now: `helper/install_helper.bat`,
  `helper/helper_start.bat`, `tools/helper.py`,
  `%LOCALAPPDATA%\KaraokeToolHelper`, the shortcut "KaraokeTool
  helper", the logs, the translation keys (`helper_*`), the program's
  lane (`program`) and the work folder (`kt_work`). The file-name guard
  knows the Dutch words now (`hulp`, `werk`, `keuze`, `vorige`,
  `programma`); `roformer_keuze.txt` and `install_vorige.log` became
  `roformer_choice.txt` and `install_previous.log`, the first moved
  over by the launcher.
  The helpers of v1.0.18 are bridged. Their old start file runs
  `tools\hulp.py` after fetching the program; that file (on the name
  guard's list until no helper uses it) hands over: it copies the new
  installer into the new home and starts it; the installer takes the
  Roformer models along and removes the old folder and shortcut. The
  program reads their answers from the old work folder `kt_werk`, does
  not put out a round one of them holds, puts back a round of one that
  fell silent, puts a marker job of the new version there so that they
  stop and update, and removes the folder when nobody works in it.
- **B621 - Python 3.13, with 3.12 as the fallback.** `tools/find_python.bat`
  looks for 3.13 first (the py launcher, the usual folders, PATH), and
  installs it with winget when asked (the launcher asks once and keeps
  a no in `config\python_choice.txt`; an updating helper installs it
  without asking). `setup_check.py` notes the Python in the stamp and
  tells from `pyvenv.cfg` whether an environment was made with another
  one; such an environment is set aside in `_to_delete` (the launcher)
  or removed (a helper's own folder) and made anew. When everything
  runs on 3.13, the download cache of pip is emptied and the launcher
  asks once whether Python 3.12 may go: through winget when winget
  installed it, otherwise its folder goes into `_to_delete`. Checked
  before: every package has Windows wheels for 3.13 (two pure-Python
  sdists), WhisperX allows up to 3.13 (not 3.14, which is why not
  3.14), and the whole suite passes on 3.13. librosa is kept below 1.0,
  on which the measurements were made; on 3.13 it brings the stand-ins
  for the audio modules Python 3.13 removed.
- **B622 - the NVIDIA card in the program.** The program took the card
  the moment Whisper's library counted one, without the CUDA libraries
  and with half precision an older card cannot do: on a computer with a
  card the first transcription could stop. `modules/cuda.py` (the card
  test the helpers had) is now shared: the launcher installs PyTorch
  from the cu126 index (it still carries older cards) next to the
  ordinary one, the CUDA libraries for Whisper and the gpu kind of
  audio-separator, and writes what the card test found to
  `config\cuda.json`. The program reads that at its start: Whisper on
  the card only when a second of Whisper worked there, with the compute
  type the card does well; Demucs and Roformer only when PyTorch
  computed on it (otherwise they run with the card hidden). Should
  Whisper still fail on the card with a CUDA error, it drops its models
  and listens on the processor for the rest of the session. Before a
  separation Whisper lets go of the card. Without a card nothing
  changes. WhisperX is installed before Demucs now, since it pins
  PyTorch.
- **B623 - ordinary work on a helper, only when sooner done.** The
  owner found the helper system worth having for ordinary work too.
  The longest step, separating a song, goes through the queue
  (`modules/shared_work.py`) when a helper waits that says it can do
  that way (helpers write what they can in their status now) and is
  expected to take at most 80 % of this computer's time; otherwise it
  runs here as always and its time is noted. Once out, the queue's
  rules apply (this computer takes it back when the helper got busy).
  Work inside a round of a test is never shared again. Whisper stays
  here: what it hears depends on the whole project.
- **B624 - how long things still take.** A test through the queue
  forecasts its end over all workers taking part
  (`work_queue.forecast`): each waiting round goes to the worker that
  would be done first, counting what each still has of its current
  round; the program's own lane writes its status and beats while it
  works, so it counts too. Without known speeds the old estimate is
  shared over the lanes. Ordinary steps show the time left: from the
  progress bar (Whisper, the render), and for a separation from the
  seconds per second of audio it took before (`config\step_times.json`).
- **B625 - where a helper's time goes.** The card lane of one helper
  took hours over rounds the laptop does in one. A 1.5.14 round now
  says how long its separation took and where Whisper listened, and the
  report lists per computer the minutes per round, the share spent
  separating and the Whisper device.

A review before delivery made it sturdier: Python 3.12 stays when a
helper on the same computer still runs on it; a helper whose Python is
gone installs anew instead of looking for the laptop for ever; the old
helpers are told about the new version at every start of the program,
not only when a test runs, and the listening copies of their answers
come along; a helper that knows its share updates only for a newer
installer, not for a newer job alone (another copy of the program on
the share would restart it over and over); windows started for an
update close when they end (``cmd /c``); a second installation does not
start while one runs (a lock of at most three hours); the models of
the old helper are merged into the new folder even when part was moved
before; a shared separation takes only its own answer, never one of an
earlier song that was stopped; Whisper moved to the processor takes a
processor compute type; a separation that fails on the card with a
card error runs once more on the processor, and the session stays
there; and the program's lane says "standby" when a helper on the same
computer does its work, so nobody leaves a round to it.

Not in it:

- The missing intro of "Lied_A": not reproduced. The newest
  render on the laptop (Doet 50 nou pijn, 25-09) and a fresh render of
  Lied_A from its own timing both show logo, title and credit
  for five seconds; the logs hold no render of Lied_A since
  31-08. Asked which video it was.
- 1.5.1 and 1.5.12 still run on the laptop alone.

Included in v1.0.19:

- **B613 - the queue shares out by speed.** The owner's wish: a slow
  helper should not get the last round and keep the end of a test
  waiting. The program notes from every answer how long the round took
  that worker, per class of round (`kt_werk/speeds.json`); a worker it
  knows nothing of yet on a class is estimated from the others' times
  and how fast it is on the classes they share. A worker writes in its
  status how long its current round still has. `work_queue.Smart`: while
  more rounds wait than there are workers that would be done with one
  sooner - their remaining time counted - everybody takes work; then a
  slow one leaves them to those. When nothing waits at all, an idle
  worker that would be done with a round another holds well before (at
  most 80 % of that one's remaining time) does it too, as a twin (one
  per round, an `O_EXCL` marker); the first good answer counts, marks
  the round answered, and the holder's heartbeat sees that and stops
  what runs under it. A failed twin changes nothing. The mark stays
  while the holder still beats, so that it sees it; when the holder is
  gone the claim is cleared instead of put back.
- **B614 - every test goes through the queue.** `work_queue.run_jobs`
  is the one way a test shares out its rounds: it puts them out, takes
  every answer as it comes (also one a helper finished after an earlier
  run was stopped), notes the speeds, works on the queue itself unless a
  helper runs on the same computer, takes over after a minute when
  helpers wait while work waits, and takes back what nobody took when
  the test is stopped. 1.5.15 goes through it too: every project is
  copied once into `kt_werk/files/proj/<id>` as an installation of its
  own (the language collection with it, so a helper times the same as
  the laptop), and on the laptop its light rounds run side by side in
  processes of their own as before. With no helper running, the laptop
  does everything itself. `modules/queue_jobs.py` names the handler of
  every kind of round.
- **B615 - a helper finds the laptop itself.** The owner's DNS is not
  reliable, so the helper is not tied to an address: `hulp.py --find`
  looks first at the folder the installation came from, then at the
  laptop by name and its last known addresses (the program writes them
  in `kt_werk/laptop.json`), and at last over its own networks, many
  addresses at once with a time limit. What works is kept
  (`share.txt`, `known.json`).
- **B616 - a helper brings itself up to date.** `hulp_start.bat` finds
  the laptop, fetches the program, and when the installation belongs to
  an older setup (`hulp.py --needs-setup`: a stamp of the setup level,
  `requirements.txt` and the install files) runs `install_hulp.bat
  /update` - PyTorch, the Roformer environment and its trial
  separation, without questions. A newer start file waits next to the
  running one as `hulp_start.new` and takes its place at the next start,
  in one line so the running file is never read half old, half new. A
  start file of v1.0.18 cannot swap itself; the helper says so and
  `install_hulp.bat` has to run once more.
- **B617 - one launcher.** `install.bat` went up in `KaraokeToolGUI.bat`:
  at every start `tools/setup_check.py` compares a stamp in the virtual
  environment (setup level, `requirements.txt`, the Roformer choice) and
  only when it differs runs the setup - the long first-time pause only
  the first time, Roformer asked once and kept in
  `config\roformer_keuze.txt`, everything in `logs\install.log`.
- **B618 - "Make full karaoke".** For a song without a karaoke version
  and without lyrics: the music from the original (the project's way of
  separating), the words heard without a text, and a text made of them
  (`pipeline.text_from_words`: a new line at a pause of 0.6 s, or at a
  small pause once a line has nine words, and at fourteen words anyway;
  a new block at a pause of 2.5 s) as both lyrics and karaoke text. The
  one pause is a window to check it (`modules/text_review.py`): mark
  [bg] and [crowd], start a block, play the line the cursor is in (its
  heard time). Saved, it listens once more with the text as hint - the
  prompt is part of the transcription's cache key, so this is a new
  transcription - and makes the timing and the video with the ordinary
  choices. Texts a project had are set aside, not lost, and are no hint
  for the first listening. The warning about equal lyrics and karaoke
  text is not given for such a project; choosing a text by hand makes
  it an ordinary project again.
- **B619 - two tests on other people's material.** 1.5.16 runs the 79
  songs of JamendoLyrics (four languages, every word timed by hand) the
  way the full-karaoke path makes a song, with the song text given, and
  counts line starts like 1.5.13, per language. 1.5.17 holds every way
  of separating of 1.5.14 against the real voice and accompaniment of
  the 50 test songs of the MUSDB18 sample (SDR in dB). Both fetch their
  data once into `kt_data` next to the work folder, never shipped, and
  keep what was measured.

A review before delivery made it sturdier: the program puts its rounds
out again every minute, so a round an older version's helper held and
gave back (as its own, older job) is not waited for for ever; a slow
worker only leaves a round to one that did that class itself (one that
never did may not be able to); holder and twin decide the one answer
with a single mark made before the answer is written, and a new claim
clears the marks of an earlier one; a twin stops when the holder
answers first; a helper judges who is still there on the share's clock,
not its own; a share that drops away while a round runs no longer takes
the lane down; "Make full karaoke" lets the hand work on the old texts
lapse the way choosing a text does, never overwrites an earlier text it
set aside, and plays the heard line most like the one the cursor is in
(so lines the owner adds do not shift the rest); and the start file
goes on as it is when its successor cannot be moved into place.

Not in it: 1.5.1 and 1.5.12 (the yardstick and its model runs) still
run on the laptop alone; they are short. Whether the helpers are worth
it for ordinary work (High performance, say) is the owner's call after
the tests.

Included in v1.0.18:

- **B612 - other computers help with the long tests.** 1.5.14 was five
  days on one laptop; the owner has a PC with an NVIDIA card, another
  laptop with an older one, and shared the laptop's `C:/Muziek` as
  `\\10.0.0.18\Tools`. `modules/work_queue.py` is a folder of jobs
  next to the program (`kt_werk`): the test puts every round still to do
  there as one JSON file with the song's original and everything of its
  project a round needs as plain data (`separation_trial.song_facts`:
  hand spans, crowd spans, language, lyrics hint, lyric keys, Whisper
  settings), and takes the answers back into its results as they come,
  listening copies included. Taking a job is a rename, so two computers
  never do the same one; a worker counts up every 30 s next to its job,
  and a job whose count has not moved for five minutes - on the
  laptop's own clock - goes back into the queue; a stopped helper puts
  its job back itself; a job carries the program version and a helper
  only takes its own version. The laptop works on the queue itself as
  before, unless a helper runs on the laptop too; a stopped test takes
  back what nobody took, and what helpers finish after that is taken
  over by the next run. The helper (`tools/hulp.py`) runs on a computer
  from a copy of the program that `hulp_start.bat` fetches from the
  share at every start - a newer version on the laptop makes the helper
  stop, fetch and start again - and stays open waiting when there is no
  work, also while the share is away. With a working NVIDIA card it
  works in two lanes, one on the card and one on the processor (the
  owner's wish for the older card); Whisper takes the fastest compute
  type the card does well, and a card too old for the installed
  PyTorch is found out by a real sum and leaves the processor lane.
  `hulp/install_hulp.bat`, run from the share, installs everything under
  `%LOCALAPPDATA%\KaraokeToolHulp` (PyTorch cu126 for a card, the CUDA
  libraries for Whisper, the Roformer environment with its trial
  separation), logs it all, and puts a shortcut on the desktop. The
  report of 1.5.14 says which computer did how many rounds. The batch
  files are CRLF now, as Windows prefers.
  A review before delivery made it sturdier: a claim carries a token,
  so a worker whose job was given away meanwhile leaves the new claim
  alone; after a long gap between two looks of the laptop (it slept)
  the counts start afresh instead of every job looking silent; jobs of
  an older version are replaced or taken out instead of waited for,
  and a helper only restarts for a NEWER version; a helper tries at the
  start of a lane which ways it can separate (Demucs, Roformer with its
  trial separation, ffmpeg) and takes only those rounds - when helpers
  wait while work waits, the laptop takes it after a minute; Whisper on
  the card is tried with a real second of silence first; the card is
  probed in a process of its own, the lanes keep one Whisper model each
  and free the card before a separation; closing the window or Ctrl+C
  puts the job back and stops what runs under it; a lane that falls
  over starts again (at most five times an hour) and a job that took
  its worker down three times is answered as failed; a late failure
  never overwrites a good answer; the originals a waiting job still
  needs are kept; and `hulp_start.bat` runs `pip install -r` after
  every fetch, so a newer program with a package more still works.

Included in v1.0.17:

- **B611 - what the first install log showed: Roformer refused its own
  settings.** audioread was there now and the library imported, but the
  model download stopped at once: `The normalization_threshold must be
  greater than 0 and less than or equal to 1`. v1.0.15 (B597) handed it
  1e6 to switch normalising off, and audio-separator 0.47 checks the
  range - so every Roformer separation would have stopped the same way,
  and a 1.5.14 night would have measured Demucs only, again. The
  threshold is 1.0 now (it only turns a stem down above full scale) and
  the library's one normalising function, which all its call sites
  reach through its module, is told to leave the level alone; its checks
  on the data stay. Because an import check had let this through,
  `roformer_separate.py --selftest` separates three seconds of tone at a
  peak of 1.2 and says whether it worked and whether the level stayed:
  install.bat runs it after the download, and 1.5.14 runs it once before
  the night - a failure skips the Roformer ways with the reason instead
  of failing song after song. The rest of the log was clean: every other
  step exit 0, and `pip check` found no broken requirements in either
  environment.

Included in v1.0.16:

- **B610 - install.bat keeps a log.** The owner saw messages go by
  while installing and could not hand them over: a batch window keeps
  nothing. `tools/tee_run.py` (standard library only, run by the Python
  install.bat found) runs one command, shows its output as it comes and
  appends it to `logs\install.log` with the command above it and its
  exit code below it, then exits with that code, so `||` and `if
  errorlevel` still work. Every pip, venv, winget, download and check
  step goes through it, every warning line through `:say` (screen and
  log), and at the end `pip check` and `pip list` of both environments
  go into the log only. The log of the run before is kept as
  `install_vorige.log`; with a read-only program folder the log goes
  under `%LOCALAPPDATA%\KaraokeTool\logs`, next to the venv. The
  writable check moved to the top, since the log needs its place first.

Included in v1.0.15:

Built while the second 1.5.13 night and 1.5.14 were still running, so
everything that depends on their outcome is left for later (see the
numbered rest at the end).

- **B596 - crowd words are red before they are sung.** A crowd line in
  the video is red from the moment it shows, so the crowd knows its turn
  is coming; while a word is sung it sweeps in the ordinary singing
  colour, and the moment the word is done it is red again - also after
  the line. `video._word_span` finds the word a piece belongs to.
- **B597 - the stems keep their volume.** Demucs rescaled a stem when it
  would clip, up to 1.5 dB, and the Roformer tool normalised; the music
  track in 1.4 then no longer matched the original it restores from. New
  separations run Demucs with `--clip-mode none --float32` and Roformer
  without normalisation (a float copy of the input goes in). For
  projects separated before, the difference with the original is
  measured once on the karaoke actually in use (a fit of the original on
  the vocal stem and that music apart, since a separation scales each
  stem on its own; mono, at the karaoke's rate), kept in the cache
  (`karaoke_level.json`), and 1.4's "back from the original" matches it
  - the stems themselves are never rewritten. Demucs gets
  `--clip-mode none` only from 4.1 on (older versions refuse it;
  install.bat now asks for 4.1 or later), and 1.4 writes its result as
  float, so a peak above full scale reaches the render instead of being
  clipped at 16 bits. A volume change for another purpose
  (a listening copy, Whisper) goes into a cache file of its own.
  Normalising happens once, at the render of the video, as it did.
- **B598 - 1.5.14 measures the newer Roformer models, and keeps what it
  measured.** Next to Demucs, careful Demucs, Roformer and Roformer
  karaoke: a becruily vocal model, two ensembles for a clean music track
  and a clean voice, a trio of karaoke models (lead apart from the
  choir; Whisper listens to the lead), a de-reverbed voice for Whisper,
  and a crowd model as an extra line in the report. Models the
  environment does not have yet are fetched at first use; `install.bat`
  now prints which model failed to download. Results are kept per song,
  input and way+model, across versions (v1.0.14 results are carried
  over), so a way already measured is not measured again.
- **B599 - how long a test will still take.** The top bar of the test
  panel shows the time left and the clock time it will be done, per kind
  of round (a careful separation is not a quick one), from this run and
  from what earlier runs measured; the log says it up front.
- **B600 - the build of a song, from its text, and linked blocks.**
  `song_structure` reads the blocks of the karaoke text and which of
  them have the same text (at least 85% of the same words and as many
  lines) or only the same shape (verses). On tab 1 a new window links and
  unlinks blocks: filled in by the program, changed by the owner, stored
  per project and checked against the text every time.
- **B601 - an edit in a linked block holds for its kin.** In the timing
  editor a word, a syllable, or a sentence moved or stretched inside a
  block moves the same way in the linked blocks, each against its own
  neighbours; moving a whole block stays per block. A linked block where
  the edit does not fit is left exactly as it was before the drag - not
  half-followed - and the editor says which block, so the owner can do
  it there himself. A tick box switches following off.
- **B602-B605 - blocks that come back, timed together** (`block_timing`,
  all four models in the register and OFF until 1.5.15 has measured
  them). B604 moves a block that stands on the wrong spot as a whole -
  crammed lines, far from its kin's layout, or on top of another block -
  to where the chords of its best-heard kin come back (chroma of the
  karaoke track), never onto another block; verses are moved, never laid
  out again. B603 hears linked blocks together: per word every time it
  was heard in one of them goes on one clock, times within 0.1 s form a
  group, certainties add up, and the winning group's certainty-weighted
  time goes to every linked block - the owner's rule, the combination of
  the highest certainty. B602 lays an unheard line of a linked block out
  like its heard kin. B605 is the second road: the words of the text
  laid on the voice by the forced aligner, line by line, in the room the
  coupling gave each line. They run at the end of the coupling, in that
  order; a failing one costs only itself.
- **B606 - one profile instead of model choices.** The settings tab has
  High performance (default; large-v3 and every path, whatever an older
  settings file still says), Normal
  (distil-large-v3, fewer paths) and Quick and dirty (Whisper small,
  only forced alignment). The Whisper model, separation and path
  switches are gone from the tab. A project follows the profile of the
  tab until its first step and keeps it from then on; one worked on
  before v1.0.15 keeps the settings it had.
  What a profile holds changes only after asking the owner (see
  Approach).
- **B607 - test 1.5.15, the block models against the hand timings.** On
  request, on the stored transcriptions, the yardstick's way on copies:
  the baseline, each block model alone, the fused hearing at 0.05, 0.1
  and 0.2 s, B602-B604 together and all four together. Per round the
  mean start error, lines within 0.3 s, blocks on the right spot (median
  error within 1 s), the error in linked blocks, verses and the rest,
  and a table per song. The yardstick's copy gets the karaoke track in
  its cache for B604 only, so no other number changes.
- **B609 - what the second 1.5.14 night found: Roformer never ran.**
  All 44 Roformer rounds stopped on the first import in the Roformer
  environment - `ModuleNotFoundError: No module named 'audioread'`.
  librosa 1.0 no longer brings audioread along and audio-separator 0.47
  still imports it; the models were never fetched for the same reason
  (install.bat's "fetched at first use" message was this). install.bat
  now names `audioread` and `librosa>=0.10,<1` next to audio-separator
  and imports the library once to say whether the environment works.
  The program checks the same thing once per run before it counts
  Roformer as available, so a broken environment is reported as broken
  - with the exception itself, the last line of the traceback, where the
  report showed its first line - instead of failing song after song.
  What the night did measure stays: Demucs careful heard more words in
  its music (23.5 against 15.1), hit fewer line starts (75.0% against
  77.5%) and took three times as long, for +0.7% certainty - no gain.
  1.5.14 is to be run again after install.bat; the kept Demucs rounds
  are not done again, and its time left now counts only the rounds
  still to do.
- **Review of v1.0.15.** In the timing editor a linked line that
  follows a drag also bounds the edited line where it stood when the
  drag began, so undoing it can never lay it on top of the edited line.
  The fused hearing pairs the words of linked blocks by their letters
  (a word more in one block no longer stops the fusion of that line, nor
  shifts the rest), and its width reaches the clock between the blocks
  too, so the 0.05 and 0.2 s rounds of 1.5.15 are what they say. A
  block moved whole takes its background lines along. Dead code went:
  the model warm-ups the settings tab no longer calls and fourteen
  texts of the removed model choices. The shared `karaoke_edit` file is
  turned down as a whole when the float result would peak above full
  scale (a copy for the export; the processed file keeps its level).
  The check of the Roformer environment never runs on the window, and
  a check that did not finish (a slow first import, Stop) is asked
  again next time instead of being kept for the session. Known and left: 1.5.14 measures
  the hand timing (karaoke timeline) against the original's audio, which
  is only exact when the offset is zero; it is the same for every way,
  so the comparison between ways holds, and changing it would make the
  kept rounds incomparable.
- **B608 - what the second 1.5.13 night decided.** The short rerun
  (27 September, 22 songs, 1111 lines): the hint per piece (B583) +0.014 s,
  8 songs better and 7 worse, and +0.029 s on the third of the songs it
  was not chosen on - so not chance; the stacked-lines idea (B595)
  +0.004 s, one song better and none worse; together +0.014 s with 44
  lines worse instead of 53. The owner chose both on. 1.5.13 did what it
  was for and is switched off, not deleted.

Included in v1.0.14:

- **B585 - a line under what belongs together.** In the word view the
  cells of one sentence stand on three rows, and nothing said where one
  sentence ended and the next began - the owner was confused because
  the first words of the karaoke and the original lane happened to be
  the same. A line now runs under each sentence in the word view and
  under each word in the syllable view, every other one a little lower
  and with ticks at the ends, in both lanes. For the original lane the
  syllable view now splits its words into syllables too (evenly; it is
  display only), otherwise a line per word would underline every cell.
- **B586 - a crowd word is red.** Inline crowd pieces were red in the
  video and green in the word and syllable view of the editor: a cell
  is crowd when its line is, or when all its pieces are. The sentence
  view is unchanged - a sentence with one crowd word stays green.
- **B587 - one word back from the original.** "Uit origineel
  terughalen" in the word view marked the whole sentence. It now marks
  the word (a syllable marks its whole word; in the original lane the
  karaoke word under the middle of the selected cell), stored as line
  number and word position - `restore_words` - so the piece follows the
  word when the timing moves, the way B496 does it for a sentence. A
  marked sentence wins: its words give no block of their own. In 1.4
  the word is a blue block with the word written on it, deletable and
  movable; a moved one is dotted in the timing editor and one more
  click puts it back (`restore_moved_words`, as B499). The drawn and
  the derived blocks are told apart by one function now, where there
  were two checks on the sentence prefix alone. Review found that a
  word of a sentence marked whole got a word mark nobody could see; the
  click now goes to the sentence (put back first when moved).
- **B588 - no block over another in "Demping bewerken".** A drag stops
  against the neighbour of any colour and at the end of the song, by
  the timing editor's own rules (`_inside`): a move slides up to the
  neighbour, a stretch stops there, with no room nothing happens. An
  overlap already on disk stays until that block is dragged. A new
  block goes into the first free gap from the playhead, shorter than a
  second when the gap is; with no gap left the window says so.
- **B589 - the explanation had run out of the window, and it named
  two colours of three.** It stands on a line of its own that wraps,
  with a legend under it in the colours themselves: red damping, green
  back from the original, blue back from the original marked in the
  timing editor.
- **B590 - hear the blocks before saving.** Playback in the damping
  editor played the edited karaoke, so an unsaved block did nothing
  and a saved one would be damped twice by any live effect. It now
  plays the bare karaoke and follows the blocks as they stand every
  50 ms: quieter over a red block (by the damping setting), and over a
  green or blue one the original takes over, on its own clock through
  the alignment, corrected when it drifts more than 0.12 s. When the
  karaoke ends the original stops too - review found it playing on
  over a restore block at the very end.
- **B591 - a choice of separation, for new projects only.** A setting
  with three ways: standard (Demucs as always), careful (the
  fine-tuned Demucs bag with two shifts, about eight times the work)
  and Roformer through python-audio-separator. That one pins its own
  torch and numpy, so it lives in an environment of its own next to
  the program's venv - `install.bat` makes it on request and fetches
  the two models into a folder inside the installation, not into Temp
  where the library would put them - and it runs as a subprocess
  through `tools/roformer_separate.py`, the way Demucs runs. Every way
  keeps its stems in a folder of its own; the standard way keeps the
  folder and marker it always had. A project remembers its way at the
  first separation, and a project that was already worked on stays on
  the standard way whatever the setting says - the owner's words: not
  touching existing projects now. A way that is not installed falls
  back to standard without being remembered; a project remembered on a
  way whose environment is gone says so in the log instead of quietly
  transcribing the full mix. audio-separator is in the
  version stamp, read from its own environment. The setting stays on
  standard until 1.5.14 shows a gain.
- **B592 - 1.5.14, which separation.** A night job on request. Every
  song with a hand timing is separated again from its original, in a
  scrap folder: Demucs, Demucs careful, and with the environment
  installed Roformer and Roformer karaoke (the backing choir stays in
  the music - the owner asked for it after all, "they sing the
  original text", so it is measured on the music only). The music:
  words Whisper still hears in it while the hand timing says someone
  sings, and seconds where it drops twelve dB under its own level while
  the original stays within ten of its own - a band break is quiet in
  both and does not count. The voice: Whisper's mean certainty with the
  gain against Demucs in percent, the share of words in the lyrics,
  unheard singing, and hand line starts with a word within 0.3 s.
  Per song an mp3 of the music and the voice of every way to listen
  to; results kept per song and way, so a night broken off goes on.
- **B593 - a split line is measured after all.** The owner splits the
  long lines of one song into the line and its last word in his hand
  timing: 55 lines against 41 in the text, and both the yardstick
  (1.5.1/1.5.2) and 1.5.13 measure only when the counts are equal. That
  song was never measured, by anything. Lines now pair on the word they
  begin on (`paired_lines`); with equal counts it is one to one, as it
  always was. The yardstick keeps which hand lines it measured, and
  1.5.6's split into unique and repeated uses that; it also reads a
  timing file that is a bare list, which the song in question has.
- **B594 - the night judges on songs, not on a mean.** The first night
  of 1.5.13 measured 22 songs x 14 ways and built a combination:
  "listen again above the threshold" plus "reject a squeezed line" won
  on the search songs (0.62 to 0.49 s) and lost on the check songs
  (0.89 to 1.56 s). One song decides both: its last eighteen lines run
  seven seconds early in some ways and not in others, 1.8 to 8.4 s mean
  per way. Counted again on the stored runs, with the error capped at
  2 s: v1.0.13 as shipped level with v1.0.12 (72.9% of the lines
  within 0.3 s against 72.7%, no song worse); the hint per piece (B583)
  the one real gain (73.9%, 87 lines more than 2 s off against 99, 8
  songs better and 6 worse, in the search and the check songs alike);
  "listen again" taken over automatically worse in every form (9-10
  songs worse against 3) - it stays the user's button; the other hints
  for listening again worse; the old cutting, B581 and no known text
  level; cutting everywhere worse; B578, B579 and B580 without effect
  on their own. So the night now reports the share within 0.3 s, the
  capped mean, the lines run away and the songs better and worse, and
  a change joins the combination only with a lower capped mean and no
  more songs worse than better. Its second, short night starts from
  v1.0.13 as shipped and measures only what is open: B583, B595 and the
  two together. After it, 1.5.13 is switched off.
- **B595 - stacked lines lose their anchor.** More than half of the
  night's error sits in runs like Lied R 12-15 (43.00, 43.35, 43.70,
  44.05 against 47.3 to 57.2): an anchor on the wrong spot leaves the
  lines before its neighbour no room, and the placement pushes them at
  their minimum length, 1.00 and 0.35 s apart. As a last resort, two
  neighbouring anchors that give the lines between them less than half
  of their minimum lengths cannot both be right: the one whose leaving
  clears the most clashes goes, then the one whose leaving gives the
  lines around it the most room (the right anchor beside a stacked run
  leaves them squeezed when it goes; the stacked one frees them), then
  the lighter; the vocal onset always stays, and so does the first
  anchor - without an onset, review found, dropping it put the lines
  before the next anchor back at 0:00. In the model register, off: the
  second night decides.

What else:

- The manual still described the "Lettergrepen bijstellen" button that
  B504 took out; that paragraph is gone.

What is NOT in it, and why:

- The measurements themselves: the short 1.5.13 night and 1.5.14 run
  on the owner's machine; B583, B595 and the separation setting stay as
  they are until their reports are in.
- Word timing inside sentences with pauses (B234 and after): the next
  subject, agreed for after these reports.

Included in v1.0.13:

- **B577 - a crowd line waited in white on the first line.** The very
  first line of a song is on the active slot during the whole lead-in,
  before it has begun; every later line only becomes active at its own
  start. A crowd line is red while it waits (B475), and on the active
  slot the part not yet sung is drawn white - so the first line, a
  crowd line in one of the owner's songs, stood white for five seconds
  and turned red the moment it was sung. The active slot before a
  line's start now draws the line as waiting. For an ordinary line that
  is the same white it was.
- **B578 - a squeezed line is not a candidate.** "Opnieuw horen" laid
  four long "jalala"s into the first second of seventeen seconds of
  singing, at an aligner score close to zero, and it was offered and
  taken over. The area as a whole met the pace check; nothing looked at
  the LINE. Every candidate - and the known text of step 1.1 - is now
  judged per lyric line: more syllables per second than the area was
  already held to (eight) and it is not offered, and the log says which
  line. In step 1.1 only the line that fails is left out; the rest of
  the stretch is still laid on. A line is only judged with at least two
  words or three syllables in it - the aligner often gives one word a
  tenth of a second, and one short word says nothing about how fast its
  line is sung. The referee also weighs how much of the measured
  singing of the place the words take up. The candidate's words are
  matched to their lines on sound.
- **B579 - a line as long as where it was heard.** Where the same lyric
  line was heard well elsewhere - every word coupled to a word Whisper
  heard in the normal run - a candidate may make it at most twice as
  long or half as short, the margin the timing's own templates allow.
  Only a whole line is held against it. Without a heard copy, the
  song's own pace per syllable is the last resort, and only as a floor
  (three times faster than the song sings is squeezed), never to place
  anything - an average says nothing about how one line is sung.
- **B580 - a third candidate, on the singing, and clearing one place.**
  For sounds the aligner cannot follow, the expected words are laid on
  the sung windows of the place, one line per window with the pauses as
  line boundaries (the smallest pauses closed first when there are more
  windows than lines; a window split by syllables when there are
  fewer). Within a line, in this order: the length and word starts of
  the same line where it was heard; the onsets of the vocal stem, each
  word on the onset nearest to where an even spread would put it; and
  only when there is nothing else, spread by syllables; a word never
  begins before the one ahead of it, and a blip of singing too short to
  carry a line (under 0.3 s) gets none. How it was made is its evidence
  in the referee (0.6, 0.45, 0.3); "on singing" and "covers the
  singing" count as neutral for it, since it lies on the singing by
  construction - otherwise it would outscore a real hearing for free,
  and an even spread would pass the threshold of 1.5.13 every time.
  What is taken over from it is marked as laid on (sand), not as heard
  again. The window now lists what was taken over earlier, each with
  its own tick, and clears only what is ticked - so a wrong place goes
  without the good ones, and comes up again as a place to listen to.
  For that the accepted areas are now a history that is never changed:
  a later area covers the words of earlier ones inside its stretch
  (`heard_again` hands them back with only what no later one covers),
  so clearing any of them simply shows again what it covered - there is
  nothing to hand back and nothing that can get lost on the way, which
  a first version that moved words between areas did (found in
  review).
- **B581 - laid-on text is no measure.** A lyric line whose measured
  time comes from words laid on or taken over is marked (`TimedLine
  .made`, not stored in the timing file). It is placed like any other,
  but it no longer counts for the usual length of that line (B329), the
  phrase period (B332) or the templates (B380): a squeezed one would
  pull its copies along.
- **B582 - words and syllables in the timing editor.** The word view
  was for reading only (B127), and stretching a sentence scales all its
  pieces by one factor, so the division inside a sentence was whatever
  the automatic timing made of it and a pause between two words could
  not be made by hand. Now a word can be dragged and stretched on its
  own, and a new syllable view does the same per syllable - the stored
  pieces are finer than syllables ("jalalajalala" is twelve), so the
  syllables are found in them by counting letters. Only the grabbed
  pieces scale; inside the line a word stops against its neighbours; a
  piece with no room is not moved at all (instead of over its
  neighbour); a word of no length can still be stretched; the sentence
  may not become shorter than in the sentence view; the first and last
  word are the edges of the sentence and are bound
  by exactly the rules of the sentence view - the two bound functions
  were split out so both views use the same code - and the original
  lane follows. The block view already used those rules; a test now
  holds it to them.
- **B583 - the hints, as variants.** A hint per cut piece - the lines
  the whole run placed there - exists as a model, shipped OFF: B424
  measured the whole text as the better hint on long pieces, and it
  makes the pieces wait for the whole run (switched on, the whole run
  is heard once and not again in the pieces' queue). "Opnieuw horen"
  can hint with
  the whole lines (as shipped), only the expected words, or the lines
  with the anchor words around them (`listen_again.HINT`). Both are
  there for 1.5.13 to measure.
- **B584 - 1.5.13, every song from the start.** A night job in the test
  panel, on request only. Every project with a hand timing is made again
  from step 1.1 on a copy in `_to_delete` next to the program - copies,
  not links, because the pipeline writes into its cache - one project
  at a time, gone once measured. First the zero measurement (v1.0.12),
  then every change on its own, v1.0.13 as shipped, and a combination
  built greedily on two thirds of the songs and checked on the other
  third. Measured the yardstick's way (`timing_regression.timing_for`,
  split out for this) against the hand timing, and against the zero
  measurement: lines it had wrong that are now right, lines it had
  right that are now worse; beside it unheard singing and the share of
  words in the lyrics. Whisper and the forced aligner are asked every
  question once per song; the answers and the results are kept in that
  folder - written whole and then put in place, and one lock for the
  Whisper lanes that ask at the same time - so a night broken off goes
  on where it stopped; a way that failed is tried again next time, and
  a song whose hand timing, lyrics or karaoke text changed is measured
  again. The hand
  timings are only read, and a test proves every file of the projects
  is the same afterwards. 1.5.12 was taken (the video rebuild), so it
  is 1.5.13; like 1.5.1 and 1.5.12 it does not count towards the
  ceiling of ten, as B531 already said of a job on request.

The four new ideas (B578-B581) and B583 are in the model register, so
each can be switched off and 1.5.13 can measure them one by one.

What is NOT in it, and why:

- The measurement itself. 1.5.13 runs on the owner's machine; which
  combination becomes the default is decided on its report.

Included in v1.0.12:

- **B574 - a piece cut through singing is short.** One of the owner's
  songs sang for 31.5 seconds without a pause, and Whisper heard
  nothing in 25 of them apart from "ZANG EN MUZIEK", the subtitle it
  writes when it has decided nothing is sung. The hallucination filter
  threw that out, correctly - it was a symptom, not the cause. The
  chunked second listen of B442 could not help: it cuts in silences,
  and where there is none it cut a whole thirty-second piece through
  the singing, which is exactly Whisper's own window. The same question
  twice gives the same answer. Where no silence can be found, pieces
  are now `FORCED_S` = 12 seconds with the usual 4 s overlap, all the
  way through that singing: once a piece is cut inside it, the next
  one may only end in a silence within those 12 seconds, or a long
  stretch would get one short piece and then a long one again. In the
  silence before a sung window (an intro) it cuts half a second before
  the singing starts, so that silence is not chopped into short
  pieces; pieces cut in a silence are as long as before. Only for a project
  transcribed for the first time from v1.0.12 on: the step records
  `"listening": 2`, and a project without it is cut the old way, also
  when it is transcribed again - see below.
- **B575 - step 1.1 lays the known lyrics on singing it did not hear.**
  After the merge and the normal forced alignment, every stretch of
  measured singing of five seconds or more that still holds no heard
  word - a filtered hallucination does not count as heard - gets the
  uncoupled lyric words between the two anchors around it, laid on it
  by the aligner in one separate call for all stretches. Separate, so
  what Whisper heard is aligned exactly as before: whisperx splits a
  text into sentences on its punctuation and hands back more segments
  than it got, which made matching them to their input by position
  unreliable - the known text goes in without punctuation, and its
  words come back to their stretch by where they landed. A stretch is
  only given words that fit it (between 0.6 and 8 syllables a second),
  backing vocals stay out because they sound WITH a line and not after
  it, and the added words go into the word list in time order: a
  Whisper segment that spans the hole is split around them, so they do
  not end up behind its last word. Whatever Whisper wrote inside a
  stretch that gets known text goes: the stretch held no heard word, so
  it is exactly what the filter threw out ("ZANG EN MUZIEK"), and split
  up between the known words its pieces would be judged one by one - a
  lone "EN" is no hallucination to the filter. The fingerprint of B549
  is taken before the known text goes in, because where that text goes
  also depends on the word lists the user adds to from the editor.
  Such words carry their origin
  (`Segment.origin`, "aligned"), which is only written to disk when it
  is set - a transcription without additions keeps its bytes.
  Needs the vocal stem, forced alignment on, whisperx and a known
  language. Existing projects are not transcribed again for this, and
  a project transcribed before v1.0.12 keeps the old way (short pieces
  and known text both off) even when step 1.1 runs again, for instance
  after "Nu legen": a different transcription would no longer match the
  fingerprint of B549 and the coupling built on it would lapse. For
  those projects the button below is the way.
- **B576 - "Opnieuw horen" (listen again) in the coupling editor.**
  After 1.2 the program knows far more than in 1.1: which lyric words
  are coupled well, and so exactly which words are missing between
  which two anchors. The button takes every problem place - lyric
  words without a coupling, or with one weaker than 0.5 - and never a
  good coupling, a pin, a word the user uncoupled on purpose, a
  backing vocal (neither a problem nor an anchor, because its time
  says nothing about the words around it; what it was heard as is not
  replaced either, since no candidate brings a backing vocal back) or
  a skipped filler. Per place, up to two candidates:
  Whisper on only that stretch of the vocal stem, with the lines that
  belong there as its hint and WITHOUT the "nothing is sung here"
  threshold, since the vocal stem proves something is; and the aligner
  laying the expected words on it (one call for all places, and only
  when forced alignment is on). A candidate word that lands on a found
  word an anchor claims is left out. The vocal stem is the referee,
  being the one witness that knows nothing of the lyrics: the share of
  words on measured singing, the number of syllables against the
  number of onsets, Whisper's match to the expected words weighed by
  its confidence (for the aligner, which cannot mismatch its own text,
  the aligner's own score), and a penalty for a Whisper answer that is
  the hint word for word at a low confidence - the prompt echo of
  B390 - measured against the expected words, not the whole lines of
  the hint. A window shows one row per place, best candidate chosen;
  what the user takes over is stored as the step `heard_again` in
  `project.json`, merged into the transcription on the one reading
  path (`load_segments`), in time order, replacing the weak or wrong
  found words between the anchors instead of standing beside them -
  named both as the list the user chose on showed them and as the
  first listen had them, so they stay out also when a hand-edited list
  goes again. With a hand-edited list (B153) the heard words are not
  saved into it when the user cuts or merges - they have their own
  step - the found words they replaced go into it instead, so clearing
  later brings those back while his cuts stay - and a heard word he cut
  is not added back beside his halves. Hovering over a candidate shows
  the parts of its score.
  It can be done again at any time: a new answer takes over the words
  of earlier ones inside its own stretch and leaves the rest, and
  everything can be cleared again. Taking something over or clearing
  it lapses the line coupling, the timing and the analysis figures of
  the original, and deliberately NOT the word couplings: the pins find
  their words back by what they point at (B506), which a test proves
  by pinning a word, taking over a place before it and checking that
  the pin still sits on the same word. Nor the clusters, which are the
  user's selection. Stop while it listens is not the general cancel of
  a step (that clears the step's half-made work, here the couplings
  and the timing): nothing is changed and the editor opens again, as
  it does after a failure or when another task is still busy. The
  found words that came in this way have their own colours in the
  editor, lilac for heard again and sand for aligned, as long as no
  problem status (no match, filtered, suspected) has to be shown.

Also in it: the working agreement at the top of this file said three
things that were no longer true - that the text files still needed
their migration (done at v1.0.6), that translations go through
`modules/taal.py` (it is `translations.py`), and that this
documentation stays Dutch (English since B543) - and it named the
block per version "Handled in", while every block says "Included in".

And outside the tree, in the folder above it: `push_to_github.bat`
now tags every version from this one on as `v<version>` and makes a
GitHub Release of it (with the GitHub CLI; without it, or not signed
in, the Release is skipped with a message and the rest still happens).
Commit, tag and Release all say only "KaraokeTool <version>", and the
commit and the tag go up in one atomic push. It refuses and changes
nothing when the version is lower than the newest tag, or when the
program changed while its version did not; when nothing changed but
the tag or the Release is missing it makes only those, so running it
again after a failed push finishes the job. `push_to_github.bat test`
shows what would happen and publishes nothing. Older versions get no
tag afterwards.

What is NOT in it, and why:

- A measurement over all projects of whether B574 and B575 help and
  harm nothing. The owner chose to have them now and a measurement
  later; the tests prove what they do, not what they are worth.
- One rare edge is left: an accepted area names the words it replaces
  by text and start. Cutting or merging lyric words can change how two
  equal words on a segment boundary are merged (B373), and a found word
  that only appears through that inside an accepted area stands beside
  the heard one. Listening again at that place, or clearing, puts it
  right.

Included in v1.0.11:

- **B572 - the reports and the log follow the language choice.** The
  translation table covered the window, the errors and the log lines of
  `modules/`. It did not cover what the program writes for the user to
  READ afterwards: the reports of the test panel, the model register
  (names, levels, reasons - in the startup log and in the matrix), the
  cluster overview and its HTML page, the lyrics coupling report, the
  measurement document the yardstick writes into `docs/metingen.md`,
  and the start script, which lives outside `modules/` and was
  therefore read by no guard at all: nine log lines and six console
  lines, all Dutch. About a hundred and fifty new keys, and in
  Dutch every one of them is byte for byte the text that was there -
  proven by running the panel's actions over a fixture of three
  projects in the old tree and the new one and comparing the output,
  about nine hundred lines, identical apart from a temporary path and
  one debug line that now prints model codes. The retired trials went
  along, as the owner chose: they are one word from measuring again.
  Two things came out of it that are more than words:

  * **A reader of a report has to read both languages.** The cluster
    trial takes its pairs from the model matrix on disk, by looking for
    the heading "## Twee tegelijk anders" and reading model labels. It
    now finds that heading in either language and identifies a model
    by its CODE, not by its name, because a matrix written in Dutch has
    to be readable with the interface in English and the other way
    round - checked in all four combinations. The report of uncoupled
    words stopped looking for the Dutch note "(niet gekoppeld)" and
    reads the similarity number instead.
  * **The first line of the log was always Dutch.** The language was
    set after the settings had loaded, and by then the log had started.
    It is now read raw from the settings file before logging starts
    (`config.read_interface_language`, which also serves the yardstick
    when it runs on its own and must not write the settings back), and
    a test starts the program for real with English settings that
    cannot be loaded and reads the log.

  The measurement documents in `docs/` follow the interface language
  too. A document that grows, like `docs/metingen.md`, keeps what it
  holds; only sections written after a switch are in the new language.
- **B573 - the Dutch a stem list cannot see.** The language guard works
  with a deny-list of stems, and it is exactly as good as what somebody
  put on it. Reading the tree with a real Dutch word list turned up
  some sixty Dutch identifiers it had never seen (`afwijkingen`,
  `controles`, `verschuiving`, `_TIENTALLEN_EN`, `lage_confidence`...),
  twenty-five Dutch assertion messages in the tests, some twenty Dutch
  comments - several of them stale, naming the view modes of the timing
  editor by Dutch ids they had not had for a long time - and Dutch
  texts the user does read: the project path check
  that pops up in a message box, "[uit]" in the timing editor,
  "onbekende fout" in a video error, and the model descriptions that
  stood a second time in `models.py` beside the translated ones. All renamed or translated, and
  `tests/test_dutch_leftovers.py` now reads the tree with WORDS: a hand
  written list of about three hundred Dutch words that are not also
  English (`door`, `want`, `met`, `map`, `model`, `stand`, `telling`
  and `van` are English, and a guard that fires on English gets
  switched off). It checks identifiers everywhere (exception names
  too), texts in the program outside `t()`, that every literal handed
  to `t()` is a key of the table (a missing key shows itself, so
  `t("een Nederlandse zin")` would have passed the first check),
  comments, what a test says when it fails or skips, the start
  script's log and console lines, and that every allowance is still
  needed. What may stay Dutch is listed per file and per word, each
  with its reason, so a new Dutch word in a file that already has some
  still fails. The first version of it had holes, found by the review
  of this release and each proven closed by planting the case: an
  exception named `fout`, a Dutch sentence passed to `t()`, a one-word
  Dutch comment, Dutch in a `pytest.skip`.

  Two renames touch generated files, and neither is read back by
  anything: the analysis statistics now write `low_confidence` instead
  of `lage_confidence` - the spelling B299's migration already gave the
  old files, so there is now one spelling instead of two - and the
  editor's drag kind `"cel"` is `"cell"`. The yardstick's cache folder
  in the temp directory keeps its Dutch name on purpose: it exists on
  the owner's machine, and a new name would mean converting every
  project again.

  One more thing the trial export found: the published copy leaves the
  publication tool out, and the smoke test of B565 ran that tool - so
  the published suite had one red test since v1.0.9. It skips there
  now, and the published copy runs green.

What is NOT in it, and why:

- The Dutch names in STORED things - the file names in `docs/`, the
  keys of the transcription history - and the header of
  `timing_diagnostics.txt`. The owner chose to leave those as they are.
- Dutch ids that are strings and not text: the level ids of the model
  register, the colour roles of the video ("voor", "zang", "na"), the
  drag modes of the damping editor, the damping kinds, the stage ids
  and flags of the diagnostics. They are identifiers in spirit, several of them are
  stored, and renaming them is a data change with a migration, not a
  translation. They are listed, with their reasons, in the new guard.

Included in v1.0.10:

- **B571 - a report that only looks, now really only looks.** Three of
  the five parts of 1.5.2 saved a `word_coupling` step into the
  `project.json` of every project they touched. That step IS the
  user's pin work, and the path that writes it relocates pins on the
  way and can drop one. B563 wrote the fact down and left the repair
  standing, because the cause is not in the reports: reading a
  coupling runs the pin conversions of B309 (transcript indices),
  B417 (lyrics indices) and B506 (the relocation by description), and
  each of those writes its result back so that it happens once instead
  of at every read. In the program that is right; in a report it is
  not. Split apart now: `pipeline.read_only` gives back the same
  project with a record that does not reach the disk, and
  `context_for_project` inherits that, so a report says it once at the
  top and every project it walks through is quiet with it - instead of
  a flag handed down through every helper and forgotten in exactly
  one. The conversions still run, on the way, so the report sees what
  the program sees; only the writing back is left out, and the first
  real use of the project does the conversion again and keeps it.
  Measured: action 1.5.2 over two projects now leaves the PROJECTS
  byte for byte as they were - the measurement history and the report
  in `docs/` are what the action is for and are written as before -
  and the panel's promise, only 1.5.1 and 1.5.12 write because that is
  their job, is exact for the first time.
  `tests/test_project_safety.py` says so both ways: the reports change
  nothing, AND the coupling they read is the same one a writing record
  gives, because a read-only mode that quietly answers something else
  would be worse than the writing was.

  Three things the review of this repair found, all of them in the
  first version of it and none of them in the one that shipped:

  * **"may not write" is not one flag.** It was inherited from
    `ProjectStore.writable`, and the program's own context starts
    WITHOUT a song (B111), so its record is not writable. Every
    sibling project of a panel action therefore became read-only -
    1.5.1 filling a cache whose checksum it could no longer record,
    1.5.12 rendering videos that `project.json` never heard about,
    both silently, because a record that does not write does not
    complain. Being a report is a flag of its own now (`quiet`), and
    only that one is inherited.
  * **Not writing is not the same as leaving alone.** A report asked
    for a project through `context_for_project`, which calls
    `ensure_directories` and made six folders per project it looked
    at. It does not do that for a report any more, and the safety test
    now snapshots folders as well as files - it could not see this.
  * **A report could start Demucs.** The syllable checks ask for the
    vocal stem, and when it is not cached that means separating:
    minutes per project, two mp3s in the output folder and a wav in
    the cache, from the action that promises to read what is lying
    there anyway in under a minute. A quiet context now uses the cache
    or does without. Filling that cache is 1.5.1, a button of its own,
    on purpose.

  And one sentence that had become a lie: `set_word_pins` logs
  "couplings saved", and the B309 conversion comes through it on the
  way, so a report said in the log window that the user's pin work had
  been saved while B571 was making sure it was not. It says nothing
  during a report now, and a record that is quiet says so with its own
  message instead of borrowing B445's "no song chosen".
- **The B299 word list is gone.** `tools/b299_dictionary.py` held the
  Dutch-to-English word list of the B299 rename, and the review of
  v1.0.9 found that 37 of its 285 entries had become `english -> the
  same english`: a later rename wave ran over the data itself, and the
  Dutch keys it was made of (`tekst`, `regel`, `woorden`, `bestand`,
  `taal`, ...) are not in the repository any more. Nothing imported
  the file, the migration it belonged to finished at v0.96.1, and
  `tools/migrate_b299.py` has its own maps, which are undamaged. The
  one test that read it already returned without asserting anything
  when the file was absent, so it went with it; what it guarded - a
  rename that hits a Python builtin - is still covered by the two
  tests around it.

What is NOT in it, and why:

- The Dutch report and log TEXTS, still. Those are translations, not
  renames, and the user has said they come later.

Included in v1.0.9:

- **B564 - a tool that answered `--help` by doing the work.** Six tools
  in `tools/` read `sys.argv` by hand and treated anything that was
  there as their argument. `github_export.py --help` therefore did not
  print help: it built a complete anonymised copy of the tree into a
  folder beside the project, and `write_dependency_doc.py --help`
  rewrote the document it is supposed to describe. Both were found the
  way you find such things - by typing `--help`. All six now go through
  `argparse`, so `--help` is help, and the test below proves it by
  snapshotting the tree around the call.
- **B565 - the command-line tools are run now, not read.** Twice this
  month a tool turned out to have been dead for a hundred builds
  (B550 called a name that was renamed at B379, B562 asked for a
  dictionary key that changed at B299). Both raise on the first line
  that does any work, and the suite stayed green through all of it,
  because about ninety tests around this machinery assert on SOURCE
  TEXT: `assert "x" in inspect.getsource(...)` passes just as happily
  on code that crashes. `tests/test_cli_tools.py` executes them
  instead - every tool's `--help`, and everything that needs neither
  Whisper nor Demucs nor the owner's own projects really run on data
  in a temporary folder, output read. Proven by putting the B550 and
  the B562 bug back one at a time: each turns the file red.
  `whisper_probe.py` stays at `--help` on purpose - it loads a Whisper
  model before it can report anything, and a test that only passes on
  the owner's machine is worse than a gap that is written down.
  `timing_regression.py` is really run, in the file below, over two
  projects built in a temporary folder.
- **B566 - the redirect list had a hole, and now there is a net under
  it.** `conftest` moves seven constants that point into `docs/` aside
  for every test. `docs/metingen.md` is written by
  `tools/timing_regression.py`, which is loaded by file path and
  therefore has neither a module on that list nor a constant to hang
  on it: it builds the path out of `__file__` on the spot. A test that
  called its `main(--record)` rewrote the owner's real measurement
  file. The function that writes it (`note`) is now moved aside
  instead of the constant, and a path outside `docs/` is passed
  through untouched so a test can still hand the tool a file of its
  own. Above that sits a session guard: the whole `docs/` folder is
  read before the suite, size and sha1, and held against itself
  afterwards, so the next hole reports itself with the name of the
  file that moved instead of costing an evening of measuring.
- **B567 - what a panel action may do to the projects, in a test.** The
  header of `test_panel.py` promised for years that the actions wrote
  nothing "with exactly two exceptions", and it was wrong until last
  week because nobody had to say so anywhere.
  `tests/test_project_safety.py` pins it: every visible action is
  either in a table with a written reason, or it has to leave the
  whole installation byte-identical. The three reports that do save a
  `word_coupling` into every `project.json` they read are measured, not
  assumed - and the day a report can ask for a coupling without saving
  one, the test says so and the exception goes.
- **B568 - the hand work keeps its last ten versions.** `timing.json`
  is every syllable the user has dragged into place and `project.json`
  holds his pins; both are overwritten in place, and until now that was
  the end of the previous version. A step that ran on the wrong
  project, a report that saves what it only meant to read, a crash
  halfway through a write: each of them costs an evening, and the only
  copy was the one being written over. Invalidation does not even
  write - it deletes the timing outright when the karaoke text changes
  structurally. The version that is about to disappear is now copied
  into `output/<song>/settings/history/` first, on all three routes
  (the timing write, the project record, the delete), named after the
  moment it was replaced, ten per file. `timing_auto.json` goes along:
  it can be made again in principle, but only by the same models on
  the same machine, and it is the reference the hand work is measured
  against. Two rules keep the folder useful: a copy is only made when
  the content really differs from the youngest copy of THAT file - the
  first version of this matched its copies with a glob, so
  `timing_auto` counted as a version of `timing` and pushed the hand
  work out of its own ring within a dozen runs - and `project.json`,
  which every pipeline step saves, is copied at most once every ten
  minutes. The first write of a run therefore keeps the state the user
  left, and an afternoon of pinning is kept at intervals instead of a
  hundred times or not at all. Deliberately without an interface: they
  are plain JSON files with their own date, and putting one back is
  copying it over the original.
- **B569 - the interface is walked in both languages.** The program
  starts in Dutch and so did every test that built a window, which made
  a whole class of mistake invisible: a dictionary filled under one
  name and read back under another lines up as long as both spell the
  same word. That is exactly what B557 was - the two extra rows of the
  input panel were registered under the Dutch literals "Songtekst" and
  "Karaoketekst" while the refresh had moved on to the internal ids, so
  in Dutch it matched by accident and in English the first refresh
  raised. `tests/test_interface_language.py` does every walk twice, and
  covers both halves: the reading side by driving the code that indexes
  such a register, the writing side by comparing the KEYS of every
  widget register between the two languages and refusing a key that is
  a word from the screen. Plus one check that the switch takes at all,
  because without that the English half of the file would be walking
  the Dutch interface.
- **B570 - the Dutch the stem list could not see.** It is a
  deny-list, and a deny-list is only as good as what has been put on
  it: `versie`, `schoon`, `gewicht`, `lengte`, `breedte`, `positie`,
  `deel`, `veld`, `stuk`, `optie`, `blok`, `kop`, `nieuw`, `eind`,
  `binnen`, `plek`, `vorige` were all still standing in `modules/` and
  `tools/`, including the `versie=` parameter of `save_timing` that
  every timing write in the program goes through. They are renamed,
  the stems are on the list so they cannot come back, and widening the
  list immediately found five more that no one had seen
  (`gewichtensom`, `_ONSET_GEWICHT`, `_blok_cel`, `_orig_blok`,
  `blok_barriere`), and the review of this release another eight
  (`vak`, `beschikbaar`, `cellen`, `kandidaten`, `eigen`,
  `verplaatst`, `reden`, `vormen`). `cel` and `cellen` were tried on
  the list and taken off again: the guard matches a stem at the start
  OR the end of a piece, so they fire on the English `cell`, `cells`
  and `cancel`. The Dutch comments that the prose guard diluted away
  in long blocks are translated too, the console text of the tools
  with them, and four Dutch messages that `relocate_output_base`
  RETURNED to the user instead of raising - which is why the B559
  sweep over `raise` did not see them - are keys now. What stays
  Dutch is content, on purpose: the `nl` table, the report headings
  the user reads, the diagnostics header, the song titles in the
  publication tool, and `docs/metingen.md` - his own measurement file,
  in the language he reads it in. This is not "the last Dutch in the
  code": it is what a widened deny-list and one adversarial read
  found, and the next widening will find more.

What is NOT in it, and why:

- The real repair behind the 1.5.2 exception: a report that wants a
  coupling still has to save one. That is a change to
  `pipeline.build_coupling` and `word_coupling_view`, in a release
  about tests, and it would have hidden itself among them.
- The Dutch report and log TEXTS. Those are translations, not renames,
  and the user has said they come later.
- A repair for `tools/b299_dictionary.py`. Its `NL_WORD` map is the
  Dutch-to-English word list of the B299 rename, and 37 of its 285
  entries now read `english -> the same english`: a rename wave has
  run over the data itself and the Dutch keys it was made of are gone
  (`tekst`, `regel`, `woorden`, `bestand`, `taal`, ...). Nothing
  imports the module, so nothing is broken by it today, but it cannot
  do its job either. Restoring it means reading the keys back out of
  the repository history, and that is a decision for the owner: repair
  from history, or drop the file.

Included in v1.0.8:

- **B563 - the panel kept ten buttons for work that was finished.**
  Under 1.5 stood ten numbered actions. Four of them ask something
  about the PROGRAM: what does leaving a check out cost (1.5.9), what
  is each model worth (1.5.10), how wrong are repeated lines against
  unique ones (1.5.6), and the heavy bin (1.5.11). Those questions
  have been answered and the answers are in production. 1.5.10 costs a
  hundred and forty-four seconds and 1.5.11 costs hours, and both
  confirm what is already decided.

  Honest about the evidence: it is not true that they never moved a
  switch. The register was last changed BY one of them - B536 flipped
  two states at v0.150.0 on the strength of 1.5.9 - and an earlier
  version of this entry claimed nothing had moved since v0.148.0,
  which the review took apart against the code's own comments. What is
  true is that nothing has moved since, and that the owner's judgement
  is the ground here rather than a number: we do not measure for the
  sake of measuring. They are switched off, not deleted, so the day
  there is a reason again it is one word away.

  The other five say something about the SONGS - what is measurable,
  the three cheap project reports, what was heard but is not in the
  lyrics, the yardstick against his own timing, and the word and
  syllable checks. Those are worth a look at every new song, they read
  only files that are lying there anyway, and together they take under
  a minute over twenty-two projects. They were five ticks that were
  always ticked together; they are one action now, 1.5.2, which takes
  the place of the old 1.5.2. Its duration rows in the history from
  before this version are therefore the old status scan, a tenth of a
  second where this one takes a minute - that feeds nothing but an
  estimate, and it corrects itself after one run.

  A part that stumbles costs only its own table. Before the merge each
  of the five was an action of its own and the runner caught per
  action, so a fall cost one report of five; merged into one button an
  uncaught error would have thrown away the four that DID work,
  including the expensive yardstick. And the progress goes over the
  ACTION bar through `Steps`, not to work slot 0 - reporting to slot 0
  is what 1.5.11 did before B409, and the first project name of a part
  overwrites it a moment later, so the top row never moves.

  The measurement history is untouched by the merge. Every part keeps
  recording under its OWN code - the yardstick stays 1.5.5 there, the
  syllable checks stay 1.5.7 - so the comparison with earlier versions
  runs on. Only the panel shows one line instead of five. And because
  the five explanations that stood beside those ticks now have nowhere
  to go, each part prints its own above its table: five tables without
  a word about what they mean is a report nobody reads twice.

  The nine are switched off, not deleted, the way a heavy trial is
  since B454 and for the same reason. The code stays, the number stays,
  and one word brings any of them back.

- **Filling the cache is a decision, so it is a button.** 1.5.1 looked
  like an ordinary light action and joined "tick all". It is the only
  one of them that starts Demucs AND Whisper: on twenty-two projects
  with a cleared cache that is hours of work, one click away from a run
  that takes a minute. 1.5.11 and 1.5.12 were kept out of that button
  long ago, for exactly this reason; 1.5.1 had been forgotten. It is
  `on_request` now. With one tickable action left the "tick all" button
  says what the tick beside it already says, so it steps aside until
  there is something to gather again.

- **And the panel's own promise did not hold.** The text at the top
  said the actions write nothing into the projects, "with exactly two
  exceptions". Measured: three of the five reports save a
  `word_coupling` step into the `project.json` of every project they
  touch - the project reports and the syllable checks through
  `pipeline.build_coupling`, and "heard but not in the lyrics" through
  `word_coupling_view`, which relocates the pins on its way. On one
  project that is 214 bytes before and 487 after. That step is the
  user's hand-made pin work, and the relocation path inside it can
  drop pins. It has always done that; only the promise was wrong. It
  now says what happens, and the real repair - letting a report ask for
  a coupling without saving one - is written down as the next thing
  rather than smuggled into a release about switching buttons off.

Included in v1.0.7:

- **B559 - the last fifty-two texts that did not follow the language
  choice.** Every `raise SomeError("...")` in `modules/` carried its
  message literally. Not an aesthetic matter: several of them are what
  the user reads in the log window when something goes wrong - no
  ffmpeg, a broken configuration file, a transcription that failed -
  and they stayed Dutch whatever language he chose, while every log
  line had been going through `t(...)` since B356.

  The guard of B356 covers `logger.x(...)` and nothing else, which is
  how a whole second class slipped past it. B550 found them, counted
  them, and could do no more than hold the number at fifty-two with a
  ratchet, because moving them is fifty-two texts in two languages and
  every one of them something he reads. That is done now, and the
  ratchet has become the rule: a `raise` with a literal text turns the
  suite red, exactly as a `logger` call does.

  Fifty of the fifty-two render byte for byte what they rendered
  before - whitespace, `!r` quoting, format specifications and all,
  checked one by one against the v1.0.6 files. Deliberately: he reads
  these sentences, three tests match on their wording, and a rewrite
  dressed up as a move is how a conversion quietly changes behaviour.
  The two that did move are the `KeyError` texts in
  `modules/dependencies.py`, which were English where everything
  around them was Dutch; those now follow the language like the rest.
  The English side is new throughout and is a translation, not a
  paraphrase.

  Two things fell out of it. `err_ffmpeg_missing` already existed with
  another text, and the new key went in under the same name - Python
  keeps the last one in a dict literal, so one of the two messages was
  gone and nothing said a word. That one was made and unmade within
  this release; `log_startup_size` had been standing twice in the
  shipped tree for a long time, for exactly the same reason.
  `test_no_translation_key_is_written_twice` refuses both from now on.
  It is the kind of mistake that only a machine notices: two identical
  keys are three hundred lines apart and both look right.

  The rule itself has one more hole than the first version of it saw.
  A concatenation - `raise ValueError("Breedte moet " + str(n) + "
  zijn")` - is a literal too, and walked straight through a check that
  only looked at plain strings and f-strings. It counts now. The scope
  is `modules/` on purpose: `tools/` prints to a terminal for whoever
  runs it by hand, and there is no language setting to follow there.

- **B560 - the Dutch identifiers no stem caught, and why there was
  always one.** The deny-list of the language guard can never be a
  dictionary; that is written down and it is true. But it also had a
  bug: `DUTCH_STEMS` cut the pattern on its LAST bracket, which is the
  one of the trailing `(_|$)`, so the final stem came out as `zoek)(_`
  plus a stray `$` - whichever word stood last in the list was dead.
  Two people had noticed the symptom and worked around it by keeping a
  known-dead word in last place, rather than looking at the cut. It
  reads the first bracket now, which is the group of stems.

  Then the renames themselves: `cel`, `uit` and `op_een_cel` in
  `modules/timing_editor.py`; eleven locals in `modules/gui.py`;
  eleven in `tools/rename_identifiers.py`, which was almost entirely
  Dutch inside. And one public name, `KlemtoonEditorDialog` in
  `modules/stress_editor.py` - the module had been renamed long ago
  and the class inside it had not. Ten stems were added to the
  deny-list and a dozen rejected because they also live inside an
  English word: `cel` in "cell", `uit` in "fruit", `pad` in "padded",
  `lang` in "language". Eleven were added in the end, and none of them
  matches a single identifier anywhere in the tree - checked, because
  a guard with false alarms is a guard that gets switched off.

- **B561 - the report words go through the translation layer too.**
  The per-project text report in `modules/test_panel.py` and the table
  of `modules/timing_eval.py` wrote their Dutch straight into the
  output. Same class as the fifty-two, same answer.

- **B562 - `format_report` raised a `KeyError` on every call.** It
  asked for `gem`, and `_stats` has written `avg` since the rename of
  B299. So the only thing that function could produce was a traceback
  - and its one caller, `tools/timing_eval.py`, was broken in the same
  round (B550 found that one: it called `vergelijk_paden`, renamed at
  B379). Two halves of one tool, both dead for a hundred versions,
  neither noticed, because nothing ever ran it. Both halves work now
  and there is a test that actually runs the thing, which is the whole
  lesson: a tool without a test is a tool that has stopped working and
  has not told anyone.

  The first version of that test did not run it either. It fed rows
  without syllables, and the measures are taken from the syllables -
  so `per_block` came back empty, the loop that reads `avg` never
  executed, and the test passed against the broken code. The review
  proved it by putting `gem` back and watching the suite stay green.
  It now asserts on the per-block rows themselves. And with the table
  finally printing, a second thing showed up that had been wrong all
  along: the header put its separators one column to the left of the
  rows. The test checks the columns line up.

Included in v1.0.6:

- **B555 - the last two Dutch names, and the only ones he also sees in
  Explorer.** `input/<song>/songtekst.txt` and `karaoketekst.txt` are
  `lyrics.txt` and `karaoke_text.txt` now. Everywhere else the program
  had called them that for a long time already - `input:lyrics`,
  `source_lyrics`, the `lyrics` and `karaoke_text` keys in
  `input_names` - so what was left was one file name that had to be
  translated in the head on every read.

  The first question was whether it would cost him anything, because
  twenty-two projects carry hand-made word coupling and hand-made
  timing and those are worth more than the rename. It does not.
  `sync_input_changes` compares the SHA1 of a source and nothing else;
  the `path` beside it is written in two places and read back in
  exactly one, and that one is the karaoke AUDIO, for its suffix. A
  rename with unchanged content is therefore invisible to the whole
  derivation chain, which the review proved on a project made on disk:
  pins, `timing.json` and `timing_auto.json` all still there
  afterwards. The stored path is rewritten all the same, because a path
  naming a file that no longer exists is a lie waiting for the next
  reader.

  But the same review proved the other half, and that one was a hole
  big enough to sink the release. Renaming NOTHING is what costs him.
  From `sync_input_changes` a project that still holds `songtekst.txt`
  looks like one whose lyrics have been DELETED, and its answer to a
  deleted source is to throw away everything derived from it. Measured
  on disk: pins gone, `timing.json` gone, `timing_auto.json` gone, and
  the rescue of B407/B429 cannot step in because it needs the karaoke
  text and that is missing under its new name too. One click on any
  step button, and no backup exists unless the migration has already
  run. So `unmigrated_texts` sits at the head of `sync_input_changes`,
  which every step passes through: an unmigrated project refuses,
  names the file it found and says what to run. The hard cut is only
  defensible with that gate in front of it.

  No fallback on the old name. That was a deliberate choice against the
  softer one: a program that reads both names has two truths for one
  file, and that is exactly how a rename stays half done for years -
  see the `input_names` keys, which were still being repaired at B324,
  four versions after the rename that caused them. So the app opens the
  new name only, and a project has to be migrated before it opens.

  `tools/migrate_texts.py` does that, in the shape of `migrate_b299.py`:
  a dry run by default that only says what it would do, a
  `.pre_b555.bak` beside every file before anything is written and
  nothing ever deleted, idempotent so running it twice is harmless, and
  afterwards a check per project that the new file holds byte for byte
  what the old one held and that no recorded path still names the old
  one. Where BOTH names are present it does nothing at all and says so:
  that is the only case in which he can lose something, and guessing
  which of the two he meant is not this script's job. Fourteen tests
  cover each of those cases on a real folder.

  Three of those tests exist because the review broke the first
  version. It rewrote any path ENDING in the old name, so somebody's
  `my_songtekst.txt` became `my_lyrics.txt` silently; it raised on a
  `project.json` whose `steps` are not a mapping - which `ProjectStore`
  tolerates - and it raised AFTER the renaming, so the verification
  never ran; and its verification searched the whole `project.json` for
  the old words, which also hits `input_names`, where the name of the
  file the USER picked is kept. A text he called "Kedeng songtekst.txt"
  would have been reported as a leftover on a migration that was
  perfectly fine, and a check that cries wolf gets ignored on the one
  occasion it is right.

  A fourth came out of running the dry run over his real installation
  rather than over a test folder, which is why that was worth doing.
  It reported 44 files to rename and 0 paths to correct, where the
  answer is 44 and 44: the paths in `project.json` are WINDOWS paths,
  `PurePath` follows the platform it runs on, and on anything else
  `PurePath("C:\\x\\songtekst.txt").name` is the whole string. It
  would have worked on his machine and silently done half the job
  anywhere else - including in this sandbox, where every test of it
  runs.

  And one safety measure was removed rather than fixed: it claimed to
  refuse while the app was running, on a `.write_test` that nothing in
  the program ever leaves behind. A promise in a docstring with nothing
  underneath it is worse than no promise. The real protection is the
  gate above, which is in the app itself.

  The reason this was a job of thirty-three files instead of two lines
  is that the name was typed out everywhere: the GUI, and
  `tools/timing_regression.py`, and the descriptions behind
  `dependencies.md`, and every test that makes an input folder.
  Eighteen files read the two constants now, seventy-three times over.
  The next rename is two lines.

- **B556 - the language guard did not read import aliases.** `from .
  import song_text as songtekst_module` stood three times in
  `modules/pipeline.py` - in the module this whole rename is about -
  and the guard called that file clean, because the walk looked at
  function, class, argument and variable names and never at
  `ast.alias`. The three are gone (`song_text` was already imported at
  the top of the file, so they were shadows of a name that was there),
  and the walk reads aliases now.

- **B557 - the two labels of the input panel were code, not
  translation.** "Songtekst" and "Karaoketekst" stood in `gui.py` as
  literal dictionary keys, and were therefore Dutch whatever language
  was chosen. They come from `t(...)` now, like everything else in that
  panel.

- **B558 - `woorden.json` and `segmenten.json`.** The same kind as
  B555 and much cheaper, because nothing reads them: not the app, not a
  tool, not a test. They are `words.json` and `segments.json` now.
  `words.csv` beside them had been English for a long time already,
  which is how this pair stayed invisible - the folder read as half
  converted and nobody looked twice.

  Two things to know rather than to fix. The old pair is not cleaned
  up: `write_outputs` makes the folder if it is not there and never
  clears it, so a stale `woorden.json` sits beside the new one until
  the folder goes, and quietly drifts. And `tools/timing_regression.py`
  and `projects_without_cache` look for
  `output/<song>/original/segments.json`, which no project has until it
  has been detected again - so until then the yardstick silently skips
  all twenty-two. That is a measurement, not data, and he re-detects
  when he measures anyway.

What is NOT in it:

- The fifty-two literal `raise` texts of B550 are still literal. This
  release did not touch them; the ratchet still holds the number at
  fifty-two.
- The Dutch report words in `modules/test_panel.py` and
  `modules/timing_eval.py` (`songtekst`, `blok`, the keys `gem` and
  `med`) stay. Those end up in reports the user reads, so they are
  interface language rather than code - but they are written as literal
  strings instead of through `t(...)`, so they belong with those
  fifty-two rather than here.

Included in v1.0.5:

- **B549 - emptying the cache quietly cost the hand-made coupling.**
  "Nu legen" removes the transcription from the cache. The cache hit in
  `detect_track` needs exactly that file, so after emptying there is
  never a hit, and every detection after it ran
  `invalidate_after_fresh_transcript`: the word coupling of step 2,
  `timing.json` and `timing_auto.json` went. Even when the
  transcription that came back was word for word the one they were
  made on, which after an emptied cache it usually is - the audio, the
  model, the language and the prompt are all unchanged, only the file
  is gone. Hours of hand work for a button that promises to free up
  disk space.

  Missing the cache is not the same as a different answer. A
  fingerprint of the transcript - a sha1 over the serialised segments,
  so the words AND their times count - now stands in the step beside
  the cache key. The step lives in `project.json` and survives an
  emptied cache, so after a new transcription the two can be compared:
  the same text means the coupling still fits and stays. B265 is
  untouched for the case it was written for - another text still
  clears it, because the pins point at positions in the transcript and
  on another text they point at nothing.

  Found during the review of B545 and demonstrated there; it is a
  different defect from the one that release was about, which is why
  it waited for its own number.

- **B550 - the rule said English, the guard said nothing, and the
  README said it was done.** v1.0.1 claimed the whole tree was English
  and all three TODO lists were empty. Both true, and the conclusion
  wrong: the lists were empty because the guard could not see what was
  left.

  Four holes, all four of them in the guard itself. The prose check
  gives no verdict below twenty-five countable words, and fifteen test
  files sat under that floor with Dutch function words and NO English
  ones at all - `tests/test_v077.py` had twenty-two against nought.
  The floor was meant to stop a one-line comment turning the suite
  red; it was forgiving whole files. Below the floor a second question
  is asked now: at least three Dutch words and at least twice as many
  as English. That is not a one-line comment any more, that is a file.

  Then the verdict was per FILE, which is a majority vote, and a
  majority hides a minority. `modules/test_history.py` has forty Dutch
  function words against two hundred and thirty-six English ones and
  passed - while three of its docstrings are Dutch from the first word
  to the last. Twenty-one such pieces stood in ten files. Every
  comment run and every docstring is now weighed on its own, and there
  is nothing left for them to hide behind.

  The identifier check anchored its Dutch stems at the START of a
  name. Every test name starts with `test_`, so the check was nearly
  powerless over the file type with the most Dutch in it -
  `test_woorduitlijning_fallback` walked straight past. Every piece
  between the underscores is weighed now, and a stem counts when the
  piece begins OR ends with it. Both ends, because Dutch glues its
  compounds together and puts the head LAST: `woorduitlijning` is
  `woord` plus `uitlijning`, and `kernwoorden` ends on the very stem
  that gives it away. Looking only at the beginning, as the first
  version of this did, misses that whole half.

  And the guard read only `.py` and `.md`. `requirements.txt` - the
  first file anyone who installs this project reads - was Dutch from
  top to bottom, and so were the comments in `install.bat` and
  `KaraokeToolGUI.bat` and the two notes in `assets/fonts/`. Those are
  read now, with the same division a module gets: in a `.bat` the
  `rem` lines are this project talking to whoever reads the script and
  are English, while the `echo` lines are the program talking to the
  user and stay Dutch, for the same reason the manual keeps the Dutch
  button names.

  Then the work the holes exposed. Twenty-one files by the widened
  file rule - fifteen test files, `tools/timing_eval.py`,
  `requirements.txt`, both `.bat` files and the two notes in
  `assets/fonts/` - then twenty-one single pieces in ten more files by
  the per-block rule, in six passes that ran side by side. Comments
  and docstrings carried over with their reasoning and their build
  numbers intact, and twenty-six Dutch identifiers that the guard can
  see renamed with their references, plus a row of locals beside them
  that it cannot. Content stayed content: the lyrics the tests are
  built on, the markup the user types, the `nl` translations, the
  Dutch the interface shows him.

  Two files were converted that the guard still cannot see:
  `tests/test_audio.py` and `tests/test_ffmpeg.py` each had exactly
  two Dutch function words and no English ones - one under the new
  threshold. Leaving them would have meant a threshold tuned to keep
  the last two files green, which is how a guard becomes decoration.
  Lowering it to two is not the answer either: a single two-word Dutch
  comment would then turn the suite red. They were done by hand and
  this paragraph is the record that the hole is real.

  One real bug fell out of it. `tools/timing_eval.py` called
  `timing_eval.compare_paths` under its old Dutch name
  `vergelijk_paden`, which was renamed at B379 - the command-line tool
  had been dead since then and nobody had run it.

  What is NOT done, named rather than glossed over. The deny-list is
  still a deny-list and not a dictionary, and it always will be: a
  word list of Dutch would also flag "over", "index" and "single", and
  a guard with false alarms is a guard that gets switched off. Seventy
  stems now, and Dutch locals remain that none of them catch -
  `modules/timing_editor.py` (`uit`, `cel`, `raak`, `ingang`),
  `modules/gui.py`, `tools/rename_identifiers.py` (`bron`, `punten`),
  `modules/timing_eval.py` (`per_blok_on`, `maten`, and the report
  keys `gem` and `med`).

  And the larger one: fifty-two `raise SomeError("...")` texts in
  `modules/` carry their message literally, nearly all of them Dutch,
  and several reach the user through the log window without following
  his language choice. The guard against literal texts (B356) covers
  `logger.x(...)` and stops there. Moving all fifty-two into the
  translation layer is a job of its own - fifty-two texts, two
  languages, each one something he reads - so it gets its own number.
  What is here is a ratchet:
  `test_the_literal_exception_texts_do_not_grow` counts them and
  refuses both a higher number and a stale lower one, so the hole
  cannot quietly widen while it waits.

- **B554 - three error messages named settings that do not exist.**
  Found while reading `modules/config.py` for the language work.
  Reject a configuration file and it would say `'marge_ms'` may not be
  negative, or `'analyse.min_confidence'`, or that one of
  `'tracks.origineel'` has to be on. Those keys were renamed long ago:
  the fields are `margin_ms`, `analysis.min_confidence` and
  `tracks.original`. So the user was sent to a setting that
  `_dataclass_from_mapping` would have reported as unknown if he had
  gone and made it. The names in the messages match the fields again.

- **B551 - two tests that asserted nothing on the machine they had to
  work on.** `test_separation_unavailable_raises` had its whole body
  under `if not separation.is_available():`, with "In this environment
  Demucs is not installed" beside it; `test_woorduitlijning_fallback`
  hid the second of its two assertions the same way. On a machine with
  Demucs and WhisperX - which is the machine this is built for, and
  which `install.bat` makes certain of - both passed while asking
  nothing. The absence is arranged with a monkeypatch now, so the
  question is about the code instead of about the machine. The second
  one also had a Dutch name and is `test_word_alignment_falls_back`.

- **B552 - the suite ran on a machine that did not meet
  requirements.txt.** This is the test that would have prevented the
  whole of B545. Three tests were green here and red there, and the
  reason underneath was not those three tests: `faster-whisper` and
  `langdetect` are declared as required and were not installed in the
  reference environment. A suite that runs with half the requirements
  missing is not testing the program, it is testing a program that
  happens to be there. `tests/test_requirements.py` imports every line
  of the file, and the two that were missing have been installed - the
  suite reports 1763 passed and, for the first time, nothing skipped.

  Installing them found something immediately.
  `test_language_for_uses_the_lyrics_file` had been skipping for years
  and now ran - and it ran red in the PUBLIC copy while passing here.
  Its karaoke sentence opened with the name of the user's own
  association, which langdetect read as Dutch at 0.72 against
  Afrikaans at 0.28, and the publication tool replaces that name by a
  neutral one, which tipped it to Afrikaans. Fragile twice over: a
  test whose material is the owner's private data only works on one
  machine, and a 0.72 margin is decided by langdetect's own random
  sampling as much as by the text. The sentence is longer and carries
  no names now, at 0.99999.

  The optional models are deliberately outside it. `requirements.txt`
  puts Demucs and WhisperX under a heading of their own with a `pip
  install` line beside them, and the code asks `is_available` before
  it uses them. A third test keeps that difference visible, because
  the day one of them moves into the list proper, a machine without it
  is broken rather than merely limited. Worth knowing: `install.bat`
  installs both of them always (B195), so on the machine this is built
  for they are there - which is exactly why the two tests of B551
  asserted nothing.

  "Nothing skipped" is about this tree. The published copy still
  reports sixteen skips, and rightly: fifteen of them are
  `tests/test_export_tool.py`, which tests a tool that deliberately
  does not travel, and one is the font test on a checkout where
  `install.bat` has not run yet.

- **B553 - the Demucs simulation is a fixture instead of a throwaway.**
  It was built twice now to prove something (B545, and again to check
  the fix), and thrown away twice. It stubs the only two places
  `modules/separation.py` touches the outside world - whether the
  package is there and the subprocess that would run it - and lets
  everything else run for real. As `demucs_installed` in
  `tests/conftest.py`, asked for by name and never automatic, it gives
  `separate_cached` its first test across two calls: the marker, the
  staleness check of B311, the copying into the fixed place, and B548
  end to end with two different models.

Included in v1.0.4:

- **B547 - the download message stayed away in exactly the two cases
  it exists for.** `model_cached` is there so that "the model is being
  downloaded" appears when that is really about to happen, and not
  otherwise. It walked the hub folder and accepted any directory whose
  name CONTAINED the model name.

  So with only `models--Systran--faster-whisper-large-v3-turbo` in the
  cache, the question about `large-v3` answered yes: that name
  contains this one. Three gigabytes came down with nothing on screen.

  The rule now is that the pieces of the model appear in the folder in
  that order and the folder ENDS on the last of them. Ending on the
  last piece is what keeps `-turbo` and `tiny.en` out. Order without
  adjacency is what the second of the three models in the drop-down
  needs: `distil-large-v3` lives in
  `models--Systran--faster-distil-whisper-large-v3`, with `whisper`
  standing in the middle of the name, so a rule that wants the model
  in one piece never finds it and the message would show on every
  single run. That one was wrong before this release too, and the
  review caught it while checking the fix for the other two.

  It stays an estimate and says so. The folder for a model cannot be
  derived from the name faster-whisper accepts, only guessed at:
  `large`, which faster-whisper reads as an alias for `large-v3`, is
  not found this way. The app does not offer it, and the cost of a
  miss is a message too many, never a wrong transcription.

  And a download that was broken off is not a model. huggingface_hub
  puts the pieces down as `blobs/<sha>.incomplete`, and a folder with
  one of those in it counted as a finished model. Close the app during
  the first download of `large-v3`, start it again, press "1 Detecteer
  woorden": no message, and a window that sits there for ten minutes.
  That is precisely the symptom this function is meant to prevent. A
  folder holding an unfinished piece is skipped now, with a line in
  the log saying which one.

  Both were found in the review of B545 and put aside then, because
  they are a different defect from the one that release was about.

- **B548 - the Demucs stems were kept on the checksum of the audio and
  nothing else.** `separate_cached` takes a `model` argument, passes
  it to `separate`, and never wrote it down: the marker `source.sha1`
  held the checksum of the source. Two things follow from that.

  `separate_cached(..., model="htdemucs_ft")` gets the stems of
  `htdemucs` back and says nothing, because as far as the marker is
  concerned they belong to this audio and the question is answered.
  Latent as long as every call site uses the default, which is true
  today - and the argument exists precisely so that it will not stay
  true.

  Worse, and not latent: `install.bat` invites `pip install -U
  demucs`. After an upgrade the stems of the old model still match
  their marker, so they are reused for ever and Whisper keeps
  transcribing them. That is the B311 failure through another door -
  "a stale stem silently gives a stale transcription of a song that is
  no longer there" - only this time the audio is right and the
  separator is not.

  The marker holds three lines now: the checksum, the model, and the
  installed Demucs version.

  A marker from before this is one line, and the first version of this
  change let it pass on its checksum - those stems were probably made
  by the Demucs that is installed now, and throwing away a separation
  that is probably right costs minutes per song. The review took that
  apart, and rightly. A marker from before the check is PRECISELY the
  one that may predate an upgrade: separate on 4.0.0, `pip install -U
  demucs`, update to this version, and the first run would reuse the
  4.0.0 stems - the exact failure this build number is about - and
  then stamp them as belonging to 4.1.0, after which the mistake can
  never be found again. It would not have fixed the case, it would
  have cemented it.

  So a marker of one line is not accepted, and the stems are made
  once more. That costs one separation per project, once, the first
  time it is touched after this update. A write torn after the first
  line lands in the same branch, which is the second reason for it:
  half a marker says nothing, and this way it says nothing loudly.
  Stems with NO marker at all are still accepted - that is the rule
  from B311 about separations from before any of this, and it is left
  where it was.

  The test that goes with the version had to be rewritten as well. It
  passed with the version left out of the stamp altogether, because
  Demucs is not installed on the machine the suite runs on and it was
  asking whether "" equals "". It monkeypatches the version now.

Included in v1.0.3:

- **B546 - the publication check stopped the first push of v1.0.2 on a
  name that is nowhere.** `push_to_github.bat` ran, the export wrote
  its 167 files, and then: `left standing:
  .git\objects\pack\pack-f3f05e11....pack:18252: TVX`, one leftover,
  nothing pushed.

  There is no TVX there. `leftovers` walks the whole target folder, and
  after `_clear` the only thing still standing in a clone is `.git`. A
  packfile has no extension the binary list knows, so it was read as
  text with `errors="replace"` and searched case-insensitively. Three
  megabytes of zlib output contain three given letters somewhere by
  sheer chance, and they did: `TVX`, at character 2337971, in the
  middle of a compressed stream. The literal `TVX` does not occur in
  that pack at all - `data.find(b"TVX")` is -1 - and `git grep -i` over
  all twelve revisions finds the name in no file. The repository is
  clean; the check was reading noise.

  `.git` is git's own storage and this tool never writes a byte of it,
  so the walk skips it. That is not a weakening: the folder is not part
  of what gets committed, and the thing it was accidentally rummaging
  through is unreadable this way by construction. It would also have
  got worse on its own - every push adds objects, so the chance of the
  next false alarm grows with the history.

- **But the question underneath it is real, so it is asked properly.**
  The working copy is what the next commit will hold; the history is
  what the world can already read. A name that got out in an earlier
  push stays in the history after the working copy has been cleaned,
  and no export takes it back out - that needs a rewritten history and
  a force push, which is exactly the kind of thing you want to be told
  about rather than to discover. `history_leftovers` runs `git grep`
  with every hunted name through every revision and reports what it
  finds. It reports and passes, rather than blocking, when git is
  missing or the target is no repository: it sits on top of
  `leftovers`, it is not a second gate in front of it. On the real
  repository it says clean.

  The first version of it searched plain substrings, case blind, and
  promptly reported five files of the project itself: "Lied R" inside
  "springen", and the copyright line of `LICENSE`, which the walk
  exempts on purpose. A check that cries wolf gets switched off by
  whoever has to read it, so it runs the same patterns the walk runs -
  through `git grep -P`, in two passes, because seven of the
  eighty-four names are case sensitive and git applies `-i` to the
  whole call.

  Three places are read, because a name can be public in three ways.
  The CONTENT of the files in every revision. The PATHS of every
  object, since `git grep` matches content and a file that was deleted
  still stands in the history under the name it had. And the COMMIT
  MESSAGES, which no grep over the trees ever sees and which are as
  public as any file. What is not covered is a name wrapped over two
  lines inside old content: git grep works line by line. The walk over
  the working copy does read across line breaks, so a fresh leak is
  caught there; only one that was pushed wrapped in an earlier version
  slips through, and that is written here rather than glossed over.

  Three things the review found, and that are fixed: a hit from the
  first pass was thrown away when a later call failed ("not checked"
  returned zero, and the export then called the whole thing clean - a
  confirmed leak turned into a clean bill of health); the closing
  "clean" line was printed even when the history had never been looked
  at, so it now says separately what was read and what was not; and
  every name goes on the command line as its own `-e`, which is six
  kilobytes before the first revision, so past roughly six hundred and
  fifty revisions Windows refuses the command and the check would have
  passed quietly - the revisions go in batches of two hundred now.

  Eleven tests in `tests/test_export_tool.py`: a packfile carrying the
  name in `.git` is ignored, the same name in a file beside it is
  still found, a name in `.gitignore` is still found (only `.git` is
  skipped, not everything that starts with a dot), a real repository
  whose history holds the name is caught while its working copy is
  clean, a deleted file is caught by its name, a commit message is
  caught, `LICENSE` stays exempt in the history too, a clean
  repository stays clean, a folder without `.git` has no history, a
  repository without commits has none either, and a history full of
  "Springen" is not a hit.

  The first version called `subprocess.run` for git and
  `test_no_bare_subprocess_calls` turned red on it, which is the guard
  doing its job: on Windows that flashes a cmd window and the process
  does not listen to Stop (B356). It goes through `proc.run` like
  everything else. The assertion message of that guard was still
  Dutch and is now English.

Included in v1.0.2:

- **B545 - three tests were green here and red on the machine they had
  to be green on.** After the delivery of v1.0.1 the full suite on the
  user's own PC gave 3 failed, 1730 passed, while the same tree here
  ran 1732 passed, 1 skipped. Three tests that pass or fail depending
  on what happens to be installed are worth less than no tests at all:
  they say nothing about the code and everything about the machine.

  First the question of whether the translation round had broken them,
  because that is the cheapest explanation and the one that has to be
  ruled out before any other. It had not. `modules/whisper.py` and
  `tests/test_whisper.py` were byte for byte what they were in v1.0.0,
  `modules/pipeline.py` differed by exactly one line - a docstring that
  points at `docs/video_standard.md` under its new name - and the two
  failing test functions were, once their docstrings were stripped,
  identical trees to their v1.0.0 versions. All three were already
  broken; nobody had run them on a machine with everything installed.

- **Two of them ask about the transcription cache and leave Demucs
  on.** `test_detect_words_uses_cache` and
  `test_detect_track_cache_hit_keeps_the_pins` write the step
  `whisper_<track>` with the checksum of the wav file they have just
  put in `input`, and then expect a cache hit. But `detect_track`
  separates first when the option is on and Demucs is available, and
  from that moment transcribes the vocal stem: the key holds the
  checksum of the stem, the test wrote the one of the mix, and there is
  no hit. Here Demucs is not installed, so `_demucs_enabled` is false,
  the whole branch is skipped, `wav_path` stays the mix and the key
  matches - the tests were passing for a reason that has nothing to do
  with what they are about.

  Reproduced without installing anything: a pytest plugin that stubs
  the two places the outside world is actually touched - whether the
  package is there (`models.is_available("demucs")`) and the
  subprocess that would run it (`proc.run`) - and lets everything in
  `modules/separation.py` run for real: the command building, the work
  folder, finding the stems, copying them into the fixed place, the
  marker and its staleness check. On the v1.0.1 tree, with `HOME`
  pointing at a cache that holds `large-v3`, that plugin gives exactly
  3 failed, 1729 passed, 1 skipped - the user's own three, with the
  same `TypeError: 'NoneType' object is not iterable` out of
  `whisper.segments_to_dicts`, where the monkeypatched `transcribe`
  returns None because it should never have been called. So it is
  these three and no others.

  Stubbing higher up is what a first attempt did - replacing
  `separate_cached` itself - and that also breaks
  `test_demucs_separate_cached_reuses`, which is about that very
  function. A simulation has to stub at the boundary, or it starts
  answering about itself.

  Both now switch Demucs off, with the reason written above them, and
  because that leaves the separation branch with no test at all,
  `test_detect_words_uses_cache_along_the_demucs_path` asks the same
  question with the separation stubbed on: a stem that is deliberately
  not its source, `detect_track` twice, and then the checks that the
  second run came from the cache, that Whisper saw the STEM and not the
  mix, and that the key holds the checksum of the stem. A third run
  after the stem has been overwritten with other audio checks the other
  half of a key - that a changed checksum really forces a new
  transcription. Without that run the whole `wav_sha1` condition could
  be struck out of `detect_track` and the entire suite stayed green,
  which the review demonstrated. And because both reworked tests now
  lean on `demucs=False`, `test_demucs_off_really_skips_the_separation`
  pins that the switch is what turns the branch off and not the absence
  of Demucs: with separation available and the option off, the mix has
  to be the thing transcribed. That is the branch the user's machine
  walks every day, and nothing here could reach any of it before.

  The app itself is right. The stem is stable for the same source and
  model, `separate_cached` reuses it through its marker, so the key is
  the same on the next run, and switching the option off changes the
  key and therefore correctly forces a new transcription. Nothing
  changed in `modules/pipeline.py`.

- **The third one found something real.** `model_cached` exists to show
  "the model is being downloaded" only when that is actually going to
  happen. It built the hub folder out of `HF_HOME`, and if that folder
  did not exist it fell back to `~/.cache/huggingface/hub` - which is
  exactly the situation the function is there for: a fresh `HF_HOME`
  has no `hub` yet precisely because nothing has been downloaded into
  it. So it looked in the default cache instead, found the model there,
  and reported the download as already done. On the user's machine that
  is what turned `test_model_cached` red; in normal use it means that
  whoever points `HF_HOME` somewhere else gets no message before a
  multi-gigabyte download.

  Which folder it is now comes from `hub_cache_dir`, which resolves the
  five steps `huggingface_hub.constants` resolves - `HF_HUB_CACHE`, the
  legacy `HUGGINGFACE_HUB_CACHE`, `HF_HOME/hub`,
  `XDG_CACHE_HOME/huggingface/hub`, `~/.cache/huggingface/hub` - with a
  `~` and a variable expanded on the way, as it expands them, and a
  variable that is set but EMPTY counted as set, as `os.getenv` counts
  it. Both of those were wrong in the first version of this function
  and both were found by the review: the legacy name was the one branch
  that did not expand, and `set HF_HUB_CACHE=%MODELDIR%` with an
  undefined `MODELDIR` - an ordinary Windows accident - would have sent
  the answer to the home cache while the download went to the working
  directory. That is the original bug again, one door along.

  Read out rather than imported, so the answer is there on a machine
  without the library; the price of that copy is that it can drift, and
  `test_hub_cache_dir_agrees_with_huggingface_hub` runs fourteen
  environments through both - a tilde and a variable in each of the
  four names, the empty value in each of them, and the combinations
  where one shadows another - and skips only where the library is
  absent. Twenty-four environments were compared by hand as well; all
  twenty-four agree.

  The test that goes with the fix had to be rewritten, because the
  first version of it passed against the old code as well: it set
  `HF_HOME` to an empty folder and asserted False, and the old code
  answered False there too as long as the real cache of the machine
  happened to hold nothing. It now builds the situation that actually
  separates them - a filled default cache and an `HF_HOME` pointing
  elsewhere that is still empty - and fails against the old function on
  any machine.

- **Checked in both directions.** With the fixes the suite is green in
  four environments: plain, under the Demucs plugin that reproduced the
  three failures (1738 passed, 1 skipped), with `HOME` pointing at a
  cache that holds `large-v3`, and with all four Hugging Face cache
  variables set at once. The same four are what made the two machines
  disagree. The regression test for `model_cached` was
  run against the old function on a machine where the old function is
  wrong, and it is red there. The new Demucs test is green against the
  unchanged `modules/pipeline.py`, as it should be: it is coverage of a
  branch that was right all along and had nothing watching it, not a
  test for a fix.

What is NOT in it, and why:

- **`model_cached` still says True on an interrupted download and on a
  neighbouring model.** It walks the hub folder and accepts any
  directory whose name contains the model name, so a folder holding
  nothing but `blobs/*.incomplete` counts as present, and with only
  `...faster-whisper-large-v3-turbo` in the cache the question about
  `large-v3` also answers True. Both give the silent freeze that this
  function exists to prevent. Found during the review of this change;
  it is a different defect from the one B545 is about and gets its own
  number rather than being folded into this narrative.
- **The tests here run on a machine that does not meet
  `requirements.txt`.** `faster-whisper` and `langdetect` are declared
  as required and are not installed in the sandbox, and that - not the
  three tests - is the reason the two machines disagreed at all. A test
  that imports every requirement would catch the whole class at once
  and would be red here today. Whether that test belongs in this suite
  is the user's call, because it also decides what a fresh clone from
  GitHub is allowed to fail on.
- **Two more tests hide assertions behind what is installed.**
  `test_separation_unavailable_raises` in `tests/test_pipeline.py` has
  its whole body under `if not separation.is_available():` and
  therefore asserts nothing at all on a machine with Demucs;
  `test_woorduitlijning_fallback` in `tests/test_models.py` keeps one
  assertion outside the `if` and hides only the second. Same disease as
  B545, other patient - and the second one still carries a Dutch name
  and a Dutch docstring that the guard's deny-list walks past, because
  it anchors `woord` on a word boundary and the name runs on into
  `woorduitlijning`.
- **Emptying the cache throws away hand-made word pins.** The cache hit
  needs `cache_file.exists()`, and the transcript cache lives in the
  cache folder, so "Nu legen" guarantees a miss on the next detection,
  `invalidate_after_fresh_transcript` fires, and the coupling, the
  timing and the automatic timing go - even when the new transcription
  is identical to the one thrown away. Demonstrated during the review.
  Comparing the fresh transcript with the cached one before invalidating
  would fix it. Its own number.
- **The Demucs plugin is not committed.** It was built to verify this
  change and thrown away again. Committed as an opt-in fixture it would
  give the real `separate_cached` - the marker, the staleness check,
  the copying into the fixed place - its first coverage across two
  calls; the new tests stub at the level above it and therefore supply
  the stem stability themselves rather than proving it. Worth doing,
  but it is a piece of test infrastructure and not part of fixing three
  red tests.

- **`separate_cached` records only the source checksum in its marker,
  not the model or the Demucs version.** Upgrading Demucs therefore
  leaves stems that still match their marker and get reused forever -
  the B311 failure mode through another door. Latent while every call
  site uses the default model. Its own number.

Included in v1.0.1:

- **B543 - English is the language of the whole tree now, and something
  checks it.** The rule had been written down since B299/B300, but its
  scope was two folders: `modules/` and `tools/`. Everything outside
  them drifted. Of the 1647 test names roughly half were Dutch, 67 of
  the 96 test files carried Dutch comments and docstrings, ten file
  names were Dutch, and every document was. That is not a rule, that is
  a habit with a guard around a quarter of it.

  Widened in one pass. Twelve file names renamed with their references
  pulled along: `docs/afhankelijkheden.md` to `dependencies.md`,
  `doorontwikkeling.md` to `development_log.md`, `handleiding.md` to
  `manual.md`, `karaokevideo_werkwijze.md` to `video_standard.md`,
  `assets/fonts/LICENTIE.txt` to `LICENSE.txt`, `PLAATS_FONTS_HIER.txt`
  to `PUT_FONTS_HERE.txt`, `tools/b299_woordenboek.py` to
  `b299_dictionary.py`, and five test files. Then the test names, the
  docstrings under them, the comments, the Dutch helper and local names,
  the text the tools print and their `--help` lines, and finally the
  documents: the manual, the video standard, the `what=` descriptions
  that generate `dependencies.md`, the README with its roadmap of a
  hundred and sixty versions, and this log itself - four hundred
  kilobytes of reasoning, carried over by hand rather than by a
  dictionary.

- **The guard is three checks now, and each one carries a list that may
  only shrink.** Identifiers, prose and file names. A file on a list has
  to still be Dutch: the moment it reads as clean the suite turns red
  until it is struck, so a list can never quietly become a permanent
  exemption. That mechanism is older than this release and it is the
  reason the work could be done in waves without losing track - the
  lists were the work list.

  All three are empty as of this version. The prose check is the weakest
  of the three and says so in its own docstring: it weighs Dutch
  function words against English ones, which is a heuristic and not a
  fact, and it refuses to judge a file with fewer than twenty-five
  countable words rather than fire on a two-line comment.

- **What stays Dutch, because it is content and not code.** The `nl`
  half of `translations.py` together with `languages/nl.json` - that is
  the Dutch interface itself - and the markup the user types in his own
  lyrics, `[pauze]` beside `[pause]`. The guard reads comments and
  docstrings but never string literals, precisely so those can stay.

  And one group is waiting rather than exempt: `songtekst.txt`,
  `karaoketekst.txt` and the keys of the same name in `project.json`.
  Renaming those rewrites every project on disk, so they need a
  migration, not a translation. They are named in the working agreement
  so the debt stays visible.

- **B544 - the safety catch on the export folder refused the only way
  to publish.** `_clear` empties the target before the export is written
  into it, and after the review of B542 it only accepted a folder that
  was empty or carried this tool's own marker. The first real push
  showed what that rules out: the way to publish an update is to clone
  the repository and export over the clone, because only then does git
  see the renamed and deleted files and put them in the commit. A fresh
  clone has neither the marker nor emptiness, so the export stopped and
  nothing was pushed.

  A git working copy is now accepted as a third case, and for the same
  reason the other two are: emptying it costs nothing. Everything in it
  is in the repository as well, and `git status` afterwards shows
  exactly what the export changed. `tests/test_export_tool.py` covers
  all five cases - empty, marked, clone, a stranger's folder, and the
  project itself - and skips itself in a published copy, where the tool
  is not present.

- **Two things moved with the translation and had to follow.** The
  headings of this log are English now, so the publication tool cuts the
  private section on `## Approach (important)` and `## Data model`
  instead of on the Dutch headings - it would silently have cut nothing
  and published the working agreement. And `docs/manual.md` describes a
  Dutch interface: the button names in it are what the user reads on his
  own screen, so "Zangstem-analyse", "Terug uit origineel" and
  "legenda" stayed, with an English gloss beside them. A test checks
  exactly that, and it caught the three that had been translated away.

Included in v1.0.0:

- **B542 - version 1.0 and publication on GitHub.** The build list is
  empty, the whole road from recording to finished video works and the
  yardstick stands at 2.46 s over all projects; that makes this no
  longer a 0.x. The source is public on GitHub under the MIT licence.

  The front page was no longer right, and that is the first impression
  someone gets. The introduction said **"Current version: 0.9"** while
  the roadmap table below it ran to 0.152.0, and described only the
  original goal - muting words in a bought karaoke version - while the
  program by now splits, transcribes, times and renders a video. Three
  more things in it no longer exist: a whole paragraph "Console menu"
  with a menu of eight options, while `KaraokeTool.py` only starts the
  GUI; references to `KaraokeTool.bat`, which is called
  `KaraokeToolGUI.bat`; and references to `modules/taal.py`, which has
  been called `modules/translations.py` since B299. The header line of
  `modules/pipeline.py` named that same `menu.py` as its second caller.
  All set straight; the historical roadmap rows stay as they were,
  because they describe what there was back then.

- **The public copy is a different tree from this installation, and
  `tools/github_export.py` builds it.** Asked and answered: his own
  project names do not go in, but they do stay here. That cannot be
  done with a switch in the code, so there is a tool that builds the
  publishable copy. It leaves out what belongs to the user (`config/`,
  `input/`, `output/`, `cache/`, `logs/`, `venv/`, and the measurement
  work: `testhistorie.json`, `modelmatrix.md`, `modelcombinaties.md`,
  `metingen.md`, `testverslag.md`, `knipwoorden.txt`,
  `docs/verslagen/`), it renames the twenty-two song projects to
  `Lied A` through `Lied U` and the association to "Rood Witte
  Zangers", and it cuts the working agreements between the user and the
  assistant out of the log - those are private, not documentation of
  the program.

  Rename and not throw away, because almost every rule in `timing.py`
  carries the measurement that justifies it ("measured on X: from 7.58
  to 3.90 s"). Take the name away and the rule is a bare claim. Two
  properties of the placeholders carry weight: they keep the
  alphabetical order of the originals, because several tests check the
  order of the project list, and the placeholder for the association is
  chosen so that it breaks into exactly the same syllables as the name
  it replaces, because that name is precisely the test material of the
  syllable splitter.

- **What the critical re-read of this turned up, and that was not
  little.** The first version of the tool reported "clean" while the
  name of the association was still in it twelve times in full. Three
  causes, and all three sat in the check itself: it looked only for the
  literal project names (the association was not in the list), it was
  case-sensitive (the same name in capitals or all in lowercase slipped
  past) and it did not look across line breaks, while half the hits sit
  in wrapped prose. The check is now wider than the work itself -
  case-insensitive, blind to line breaks, and it reads the filenames
  too - because a check with the same blind spots as the work it checks
  is decoration.

  Further: `\b` counts an underscore as a word character, so "Lied A
  " in `Lied A_2.mp4` slipped past the boundary; the
  boundary is now spelled out in full. A name can sit in a Python
  string with `\n` as two characters instead of a line break, and
  exactly such a case in `test_texts_identical` was half replaced: one
  half of the comparison yes, the other not, after which the test
  rightly went red. The replacement also joined two lines together,
  which not only gave ugly long lines but in a test file ate a line
  break where the number of lines is precisely the subject; the
  replacement now keeps the layout of what it replaces. And
  `shutil.rmtree` on a path from the command line did no check at all:
  a typo wiped an arbitrary folder, and a second export threw away the
  `.git` of the previous one. Now `.git` stays, the tool refuses a
  folder that is not its own, and the target can never lie in the project folder.

- **The fonts do not travel along, and that settles a licence
  question.** The `LICENSE` first claimed that the bundled Google Fonts
  are under the SIL Open Font License, but `install.bat` itself
  searches in `@('ofl','apache')` - so part of them is under Apache
  2.0. On top of that OFL 1.1 requires the licence text to travel
  along, and `LICENSE.txt` gives only references. Because `install.bat`
  fetches all twenty families itself anyway, the solution is not to
  ship them: only `DejaVuSans-Bold.ttf` stays as a fallback, freely
  redistributable, and the repo is five megabytes lighter.
  `test_bundel_bevat_fonts` went red on a fresh copy because of that;
  it now skips itself as long as the extra fonts are not there - which
  was wrong before this change too, by the way, because a fresh
  unpacking of the zip had the same problem.

- **The decision under "Decide before release" has moved, not been
  carried out.** It had said there since 25 August that the 1.5.x test
  panel, the measurement history and the reports all go out at
  release. Asked and answered at this release: the panel stays in. The
  reason to take it out (a tool for the build, not for the user) still
  stands, but sixty-six of the ninety-six test files import
  `test_panel`, so taking it out means wrecking the test suite - and
  the user uses the panel weekly. What has been carried out is the
  other half of that decision: the measurement work itself stays
  outside the repo.

  Something came to light along with that: the delivery zip of v0.152.0
  did contain those measurement files. The agreement "never travels
  along in a delivery" had in practice only been applied to the
  *installation* - they are not overwritten there - but the zip was a
  snapshot of the folder and so took them along.

Included in v0.152.0:

- **B541 - the same frame is not drawn twice.** Point 10 of the build
  list. The render loop built every frame up again, even when nothing
  about it had changed: the intro is one still image that was built
  250 times, the outro likewise, and between two lines nothing moves.
  Measured on the user's own render: 249 of the 250 intro frames were
  byte for byte equal to their predecessor, 199 of 250 in the outro and
  99 of 250 in the text.

  What it comes down to is the question "is this frame the same as the
  previous one", and that has to be answered exactly - a frame that
  stays stuck in a finished video you only notice when someone watches
  it all the way through. Deriving such an answer by rebuilding the
  drawing rules in a second function is exactly how those two drift
  apart: the next person to change something about the drawing forgets
  the copy. So the answer is not derived but RECORDED. The frame is
  first built dry with a ledger in place of the canvas: every command
  goes into a list and nothing is rasterised. Two frames with the same
  list would have been built from the same commands in the same order,
  and are therefore by construction the same frame. What that costs is
  the layout (the font measurements), not the drawing - and the drawing
  is the expensive half.

  Two things came out of the measuring and both are in it:

  - **The layout of a line is computed only once per render.** How a
    line breaks over rows and how high it is depends on the line, the
    font and the width - not on the moment. Yet it was redone fifty
    times a second, for three lines, with a font measurement per
    syllable. That alone makes the drawing itself a quarter faster,
    apart from the reuse.
  - **Recording costs about a tenth of drawing**, and that is a gain in
    a still stretch and a loss in a song that sings through from start
    to finish. So the recording backs off after a run of misses: it
    then still looks at a FEW frames per ten - a few, because seeing
    that nothing moves costs two frames side by side. A still stretch
    is picked up within a fifth of a second that way, and a song
    without any stillness pays a few percent.

  Measured on a 45-second test song with intro, a line over two rows, a
  sing-along line, an instrumental gap with countdown and an outro: 70%
  of the frames reused and 2.4 times as fast as v0.151.0. On a song
  that sings through unbroken (the worst case): 1.2 times as fast,
  because there the gain comes only from the layout cache. In both
  cases byte for byte the same comes out, and there is a test on that
  which puts every frame of such a test song with and without reuse
  side by side.

  What has NOT been built is the second direction of point 10:
  spreading the drawing over more cores. That is the real work on a
  machine with twelve threads, but it can only be judged once the
  bottleneck is measured to lie at the drawing again - so after this
  step, on a real video on the user's machine.

Included in v0.151.0:

- **B538 - a song with two languages in it gets read in the second
  language too.** 1.5.11g ran on 31 August on "Lied_R2", the only
  project with a second script, and the result was clear: the whole
  song in English with Korean that may only fill silences comes to
  0.08 s from the manually set line starts against 0.09 s for bare
  English, and 2.0 s of singing is added in three bits - exactly the
  three Korean shouts. Nothing is lost: zero seconds that English did
  have and the merge did not.

  That path is in production now. If the text sees a real passage in
  another script (B495), the whole song goes along as one extra job in
  the same queue that already runs the pieces: the same seconds,
  another language. At the front of the queue, because it is as heavy
  as the first whole run and the queue starts with the heaviest work.
  What that second reading yields goes through exactly the same door as
  a piece (B442): it may fill a silence and it can never overrule a
  word the first run heard. The second language is in the cache key -
  add a Korean verse and the stored transcription is the answer to a
  different question - and the log says how many words it really filled
  in, so you can see whether it was worth its run.

  Two things from the re-read are in it. Without measured singing the
  second run does NOT start: a word only counts as a filler if it sits
  on singing, so that would be a whole Whisper run for certainly
  nothing - and the progress bar would stall on it as well. And kanji
  count towards their block as Chinese, so a Japanese song got a whole
  Chinese run every time for a script the first run already knows; that
  does not happen any more.

  Note when putting this to use: the second language is in the cache
  key, but an existing step without that key stays valid (as with
  B442). A project that already has a transcription therefore does not
  rerun by itself - the gain only comes when something else changes
  (other lyrics, other model, newly separated wav), or when you run
  step 2 again by hand.

  What went OUT at the same time is the route 1.5.11g was originally
  built for: the second language over only the weak spots of the
  first. That gave six words and 0% on a real line - a spot of a few
  seconds is too little run-up for Whisper, even with three seconds of
  slack on either side. `weak_by_ratio`, `useful_spans`,
  `combine_in_spots` and their constants are gone, just as with 1.5.8
  and 1.5.11c: the answer stays in the log, the road towards it does
  not stay in the code. The experiment itself remains - one song is no
  rule, and it should be checked on a new song whether that merge still
  wins.

- **B539 - a crammed tail gets laid out over the singing.** The worst
  project in the collection, "Lied N" at 7.58 s, turned out to
  have one clear picture. The song ends with the chorus four times in a
  row, the coupling matched all four on the same early spot, and the
  last fifteen lines ended up back to back at the minimum duration of
  one second between 189 and 204 s - while the vocal track shows that
  there is singing up to 220 s and the user has put those lines at 189
  to 222. Sixteen seconds of measured singing without a letter of text
  on it, and a metre of lines standing shoulder to shoulder in front
  of it.

  Two things have to be true together and neither of them is enough.
  There is singing AFTER the last line - so the text ran out before the
  song did - and the tail lies on the floor of the minimum duration,
  which is what the placement itself says when it has nowhere to go.
  Then those lines are laid out over the singing windows from where the
  tail starts, each window in proportion to its length. The run also
  has to START on a floor line, otherwise it creeps backwards over
  healthy lines for as long as the share stays high.

  B336 already does this for the tail after the last anchor, but it
  needs a phrase period AND a precise fit. This case has neither: the
  lines ARE anchors (wrong ones), and the song has no measurable
  period - and that is exactly why nothing ever caught on it. Measured
  over all twenty projects: "Lied N" from 7.58 s to 3.90 s, with
  the damage on lines the user has not even moved down as well (0.66
  to 0.61), and not a single other project shifting by a thousandth.
  The yardstick over the whole collection goes from 2.81 s to 2.46 s
  with it.

  The critical re-read has planed this step down a good deal, and that
  is worth writing down, because the first version was 0.5 second
  "better" for the wrong reason. It spread the lines PER WINDOW with
  rounding, and with fewer lines than windows that skipped the first
  windows and shoved the whole tail to the end of the song; on "Lied
  N" that happened to come out well. Now it walks over the sung
  SECONDS: the first line lands exactly on the start of the tail and
  the spacing is equal in the time when someone is really singing. The
  step also keeps the agreements `sanitize_timing` itself keeps - no
  overlap, within the song, never under the minimum duration, and
  nothing happens if that cannot be done - it lets lines that are off
  (B180) keep their place instead of eating a piece of singing nobody
  sees, and it demands that the line before the tail is NOT a floor
  line. Without that last one a song of twenty short shouts was one
  tail from line zero, and moving a line over the END of a song shifted
  the whole song.

- **B540 - tried and measured that it does not work.** The
  second-worst project, Lied_T at 7.28 s, has a
  comparable picture but in the middle: ten lines without a time of
  their own between two anchors, laid out at 5.46 s each straight
  through two silences of 12.8 and 10.8 s. B392 refuses to step in
  there as soon as the windows do not explain the run one-to-one, and
  the idea was to soften that refusal: spread them proportionally over
  the windows as soon as a quarter of the gap is silence. Built,
  measured, and it made exactly that project WORSE (7.28 to 7.35 s,
  damage 0.69 to 0.74) while nothing else moved. The reason is worth
  keeping: the two anchors around the gap are themselves wrong, and no
  distribution between two wrong ends can come out right. The idea has
  been rolled back; the note is in the code, where the next person to
  see this will run into it.

  What "Lied T" does need is therefore something else:
  those anchors themselves. Zero unique lines, forty times the same
  "La-la-la" - nothing to tell apart with text there. Not tackled yet.

What the yardstick says about all of it, over 310 lines moved by the
user across twenty projects:

| version | weighted error |
| --- | ---: |
| 0.148.0 | 3.48 s |
| 0.150.0 | 2.81 s |
| 0.151.0 | 2.46 s |

Included in v0.150.0:

- **B534 - every run keeps its own report.** The test report went to
  one fixed file, `docs/testverslag.md`, and was overwritten by the
  next run. On 31 August that wiped out the run of 1.5.1 through
  1.5.10 over all projects the moment 1.5.11g started - hours of
  measurement work, recoverable from the log and nowhere else. The
  reports now go to `docs/verslagen/`, with date, time, version, which
  actions and which scope in the name:
  `testverslag_2026-08-31_0929_v0.150.0_1.5.5_alle-projecten.md`. A
  long tick list becomes "first to last" (`1.5.1-tm-1.5.10`), because
  twelve codes in a filename helps nobody. `modelmatrix.md` and
  `modelcombinaties.md` stay in their fixed place - that is "the
  newest" - but drop a dated copy in the same folder. That copy is made
  BEFORE a new run starts writing and not when it is finished: a run
  that is broken off halfway is precisely the run that would take the
  previous one with it. The user empties that folder himself; nothing
  from it ever travels along in a delivery.

  Out of the critical re-read came four more holes in the same
  agreement, all closed: the name counted in minutes, so two runs close
  together still overwrote each other (now seconds, and if the name
  exists anyway a `_2` is appended); an action that came in without a
  started run appended to the newest report lying there - a report that
  names a different date and version at the top - and now starts its
  own; the same collision applied to the dated copies; and if the copy
  failed, the run after it simply wrote over the previous result with
  only a log line as a trace - the copy now falls back to a spot beside
  the source. The log now also says which file the running run writes
  to; there are a lot of them now.

- **B535 - an anchor at the END of a crowded run kept its start.** B340
  drops only the inside of a run of anchors that sit much closer
  together than the phrase of the song: the outer two hold the stretch
  in place. B522 gives an anchor that is only too long its measured
  start back. Those two together did exactly what neither of them
  intended: the last member of such a run kept its start, while that
  start is measured just as badly as those of the members beside it.
  Measured on "Lied K": line 43 runs in the coupling
  from 202.57 to 225.09 (22.5 s against a phrase of 3.44) and starts
  10.3 s before where the user has put it; the whole outro was dragged
  forward by it. The yardstick went from 4.85 s to 6.90 s between
  v0.147.0 and v0.148.0 and is back at 4.85 s now. The question "which
  anchor has to go" and "may this start be believed" now each get their
  own answer over the same run: the inside (`run[1:-1]`) against the
  run without its first member (`run[1:]`).

  The FIRST member keeps its start, and that is deliberate. A crowded
  row is the picture of one line laid down several times, and of those
  copies the first is where the singing plausibly began - the rest
  drift away from it. It is moreover exactly the shape B522 was built
  for: a good start with an end that runs into the instrumental
  section. The critical re-read noted that nothing was measured for the
  first member; on the five projects where this could be recalculated
  it makes no difference, so it stays as it was.

- **B536 - two model switches flipped, both measured twice.** The
  leave-out trial (1.5.9) ran on 26 and 31 August across every project
  with manual timing and said the same thing both times:

  - **B213 (filler words separately) is back ON**: -0.18 s. It was off
    since v0.115.0 with the note "-0.13 s on the reference set". That
    set has grown since and the steps around it have changed; a model
    that is switched off keeps running every pass for that reason,
    otherwise such a judgement stands for thirty versions.
  - **B258/B285 (hallucination filter) is OFF**: -0.14 s. On "Lied T
    " it is not a nuance but the main defect: 17.29 s of
    error with the filter on against 7.28 s with it off, and the damage
    on lines the user never even moved drops from 7.47 s to 0.69 s. Off
    and not gone: it keeps running along every pass.

  And there was a catch in that, found during the critical re-read. The
  switch replaced `_filter_hallucinations` with a pass-through, and two
  other ideas live in that one function that have nothing to do with it
  and were measured separately: the fixed list of Whisper artefacts
  (B141, "MUZIEK", "Ondertiteling") and the stuck repetition (B514, two
  hits over twenty projects and zero false ones). Those went off
  silently along with it. That also explained the only place where
  switching the filter off did damage: "Lied I" went from
  1.81 s to 4.34 s, and that was B514's 29-second La-da-da loop coming
  back. The function now has a `song_wide` switch that turns off
  exactly the two ideas the model is named after; B141 and B514 keep
  running. Re-measured over the five projects where that was possible
  here: "Lied I" is back at 1.81 s and the weighted error
  over those five goes from 5.25 s to 3.58 s.

  Two things followed from that:

  - The orderings in 1.5.10 rearrange the pipeline as it REALLY runs,
    so they build on whatever function sits on the module at that
    moment - reaching past a model switch would measure a pipeline
    nobody has. But then an ordering can become empty: if a step it
    moves is switched off, there is nothing to rearrange and a tidy
    "+0.00" turned up in the table for something that was never
    attempted - exactly the measurement error that B529 cleared up one
    layer down. Every ordering now names the models it moves, and if
    one of those is off, the table says "skipped" with the code beside
    it.
  - There is a test that pins down the SHIPPED state (which models are
    off, and that the fixed list and the stuck loop still filter while
    an invented sentence stays). The test suite itself runs with
    everything on - otherwise fourteen tests guard code the app no
    longer executes - so without that one test the real state is never
    checked anywhere.

  The second re-read added one more thing: with the switch off, a word
  from the B258 list counted as "not a hallucination", and that
  acquitted the rest of the segment along with it. "ZANG EN MUZIEK"
  then stayed while a bare "MUZIEK" did go - the example the
  explanation of B258 itself opens with. Such a word now does not count
  instead of acquitting, the same as a function word: then B141 keeps
  its grip and a song that really is about singing keeps its line.

  Converting it brought a fault in the tests themselves to light: a
  model that is off is switched off by REPLACING a function on its
  module, and that replacement then stayed in place for the rest of the
  run. As long as only B213 and B380 were off nobody noticed, because
  no test measures those functions; with the hallucination filter off,
  fourteen tests of exactly that filter fell over, and only when the
  whole suite ran. The registry is now restored after EVERY test.

- **B537 - the alarm block in the test report.** The alarms are a table
  with a sentence above it, and they were written out line by line as
  bullets. That gave an empty bullet (the blank line the block opens
  with), a table that could no longer render, and with no alarm at all
  a reassurance under the heading "Alarmen" - which reads like an alarm
  nobody wrote down. There is now `alarm_rows()`, which is empty when
  nothing is wrong, and the block goes into the report as a block.

Two things on the user's machine, no program work:

- `output/settings/project.json` (29 July) held nothing but old video
  titles from "Lied G" and belonged to no project
  at all; the app warned about it at every start (B445). The program
  deliberately does not delete that file itself; it now sits in
  `_to_delete`.
- The logo of "Lied G" sat in a grey-and-white
  checker pattern. That was in the SOURCE: `logo.png` is RGB without an
  alpha channel and the background is a chessboard of 30 px squares in
  244 and 254 grey - flattened transparency, not a fault in our
  placement. The near-white squares have been made pure white (the old
  one is in `_to_delete`); the video has to be re-rendered for that to
  show.

Included in v0.149.0:

- **B530 - the picture shifted for the intro and the sound did not.** If
  a song's first line starts before the tenth second, the renderer puts a
  run-up in front of the picture (B203), and as much silence should come
  in front of the sound. On three projects that second part did not
  happen, and then the text lags the singing all song long. Measured over
  all 21 projects: ten need such a run-up, and on Lied_S (8.30 s
  needed, 0.15 s present), Lied_A (6.21 against 0.00) and
  Lied_I (2.96 against 0.05) it was missing.

  A regression, not an old fault: the version sits in the metadata of
  every video (B273), and Lied_S was right under v0.101.0 with 8.60 s
  of silence, Lied_I right under both v0.132.0 and
  v0.135.0 with 3.00 s, and both wrong from v0.141.0 on.

  Two things have changed, both in the filter chain:

  - the delay now sits at the FRONT instead of behind the level
    control. loudnorm rebuilds its filter graph halfway through a song
    - after its look-ahead window it chooses between a straight gain
    and dynamic compression - and everything hanging behind it is set
    up again at that moment. Silence that is already in by then can no
    longer disappear;
  - the channel layout is stated. The user's karaoke.wav files carry
    `channel_layout=unknown` (measured across his whole collection),
    and `adelay=...:all=1` has to bind itself to the channels of a
    known layout. Without that layout ffmpeg either refuses the link
    outright ("Cannot select channel layout for the link between
    filters", reproduced on ffmpeg 4.4) or - worse - it delays nothing
    and says nothing about it.

  Exactly why ffmpeg 9.0.1 on Windows dropped the delay cannot be
  proven from the outside; both constructions above are fragile in any
  case and are now gone. That is why a third thing comes with it, one
  that is independent of the cause: **the render checks itself**. Just
  before the file is put in its place, it measures the silence at the
  front and holds it against the shift of the picture. If more than a
  tenth of a second is MISSING, the video is not written out and the
  user is told why. Better a render that refuses than a video that
  lies.

  That check is one-sided on purpose, and that is the repair of a fault
  that was in it at first. What gets measured is the silence at the
  start of the finished file, and that is the run-up PLUS the silence
  the song itself opens with - the two border on each other and the
  meter sees one. On his own collection that difference ran from 0.2 to
  0.4 s, and all those renders were fine. Checking both sides would
  have refused exactly the healthy renders.

  The ffmpeg command now goes to the log: the fact that it was not in
  there is why this could only be worked out afterwards from the files
  themselves.
- **B531 - 1.5.12: re-render every video.** Not a measurement but a
  chore, and the second time it has been needed: the first after the
  improved text outline (v0.146.0), now after B530. At B479 exactly
  such an action was removed as temporary; so it came back, and that is
  why it now stands as an ordinary button and not as a stopgap.

  It sits at the end of the list, never joins in with the "select all"
  checkbox - re-rendering every video overwrites finished work and you
  do that deliberately - and does not count towards the ceiling of ten;
  that ceiling is about the numbered measurements. A field of its own,
  `on_request`, has been added for it beside `heavy`, because those two
  do not mean the same thing: a heavy trial drops out of the list when
  there is nothing underneath it, and this one must never drop out.

  Per project in this order: put the default background in place
  (`config/backgrounds/background_001.png` as `input/<project>/
  background.png` - eight projects already had it, thirteen did not;
  copy it and do not fall back on the global setting, because that is
  exactly what B480 forbids), then render alongside the existing files,
  and only once that render has passed its own B530 check move the old
  videos (all sequence numbers) to
  `<programmamap>/../_to_delete/oude_videos/<project>/`. If the render
  fails, everything stays where it is and the table says so.
- **B532 - collect and copy, on tab 2.** On as soon as any project has
  a video. Two questions and then it runs: only the videos, or the
  whole set - video, original recording, lyrics and karaoke text - and
  where it should go. The full set gets a folder per project, because
  four files with the same names from twenty songs in one folder is not
  a collection but a heap; the videos on their own stay flat, since
  their file names are the titles already. From a project with several
  renders the newest goes along, and that is the highest sequence
  number and not the newest name - `_10` comes after `_3`.

From the critical re-read before release (B530/B531/B532):

- **The self-check refused good renders.** See above: the check is now
  one-sided. A check that fires wrongly more often than rightly is
  worse than no check, because then you switch it off.
- **The collect button could not copy anything.** The progress signal
  carries two numbers and was called with one; that `TypeError` hit on
  the first call, before the first file. The button was a hundred
  percent broken and not one test touched it, because they all called
  `collect_videos` directly.
- **The silence measurement looked away at exactly the defect it has to
  catch.** With a pause later in the song it returned "not measured"
  instead of "no silence at the front", and then the check is skipped.
  Only the first reported silence now counts, and if that starts later
  than 0.05 s the answer is zero.
- **An unreadable file measured zero.** The exit code was not read, so
  "cannot measure" and "no silence" were the same answer - and on that
  answer the render refuses.
- **The collection picked the wrong variant and overwrote silently.**
  `existing_videos` without `like` returns the newest file in the whole
  folder, and that can be the vocals-only variant; the docstring of
  that function warns about it itself. And two projects can have the
  same video title, because it comes from the settings and not from the
  folder name - the second now gets the project name added instead of
  overwriting the first.
- **The cleanup loop could still destroy the old video.** If the move
  failed it renamed anyway, and `replace` overwrites. The new one is
  now only renamed once the old one is really gone.
- **`projects_with_video` created folders.** Via `context_for_project`
  `ensure_directories` ran over every subfolder of `output`, including
  ones that are not projects. Listing must not change anything.
- Smaller: the channel delay is now given per channel
  (`adelay=6215|6215`) instead of `all=1`, so the filter never has to
  work out what "all" means; the destination of the collection may not
  lie inside the project folders themselves; the Stop button works
  while copying; and a test has been added that does the measurement on
  a real file instead of a mocked one - the three faults above stayed
  invisible precisely because every test stubbed the measurement out.

Included in v0.148.0:

- **B519 - after one manual adjustment the whole link editor went
  red.** The links themselves stayed (measured: 362 of the 363), but
  everything you SEE of them was wiped: `_word_entry` set `sim` to 0.0,
  `found` to None and left `status` out entirely. The row colour comes
  from `sim` and 0.0 is red, so one merge turned 346 green rows into
  362 red ones. Nothing was broken; you just could not see any more
  what was right. Those three fields are now recomputed from the links
  as they stand at that moment - the same phonetic comparison the
  display itself uses. Measured after the repair: 345 green, 9 yellow,
  8 red instead of 362 red.
- **B520 - the found track was updated per word and the run rule was
  not.** A run of four or more unlinked words in a row looks like a
  hallucination, but link one of them and the run is broken - then no
  word in it should still stand as suspect. `found_word_status` is now
  the ONE place that decides that, and after every adjustment the
  editor revises the whole track instead of one word.
- **B521 - a repeat from the lyrics was flagged as an invention.** "at
  a bar called O'Malley." at 268.8 s in the user's own project is
  literally line 34 of his lyrics; the song sings that line twice while
  the text writes it only once, so the linking has already used those
  words up by the time the repeat comes round. A run in which two
  thirds or more of the words occur phonetically in the lyrics is now
  called "repeat, not in the text" and no longer "looks like a
  hallucination".
- **B518 - there is one read path for the transcription, and it is now
  pinned down.** The file on disk is not the list the program works
  with: `pipeline.load_segments` runs three repairs over it that take
  words out (at "Lied R" two of them, 291 on disk against 289 in the
  program). Anyone who numbers against the raw file is one place off
  after position 27 and two off after position 144 - which looks
  exactly like shifted links and is not. That cost the user a set of
  eighty-two good links. A test in `tests/test_v0148.py` now records
  which functions are allowed to read the raw file (two, and both with
  a reason), and the trap is written down in the docstring of
  `load_segments` itself.
- **B522 - an over-long sentence lost its measured start.** A sentence
  that runs too long was "suspect" and was dropped as an anchor, after
  which its START was interpolated between its neighbours. But the
  start is usually measured; only the end is wrong. Such a sentence now
  stays an anchor candidate and gets its end clipped to the phrase of
  the song. Measured on "Lied H": line 31 goes
  from +7.282 s to +0.370 s against the manual timing (134.973 against
  134.603) and the end is brought back from 152.108 to 141.169.
- **B523 - a line was smeared across the block boundary, into the
  instrumental section.** Between two blocks there is music, and that
  music belongs to no block - but there is energy on it (a ghost voice,
  a held synth), and the placement drifted towards it. Two places
  repair that, both with the same idea as the block barrier for anchors
  (B251), but now for the placement:
  - the last line of a block may not run on with its held note as far
    as the first line of the NEXT block. Its ceiling is now where the
    singing of this block stops. Measured on "Lied H
    " that is the cause of the shifted line 15: the sentence grew
    from 66.39-67.60 to 66.39-83.31, became too long by that, lost its
    anchor in v0.147.0 and ended up with its start in the middle of the
    instrumental section;
  - a run of lines without a time of their own is cut in two at the
    block boundary: what belongs to the block before stays before, what
    belongs to the block after comes after. The boundary is the longest
    silence in the gap. Measured on "Lied P": lyrics line 20
    ("Oh let's go", the last of its block) ran from 87.911 to 99.227 -
    eleven seconds, right up to the next line. Now 87.911-88.816, and
    the user's manual timing says 87.617-88.688. On the other projects
    with a singing voice nothing changes.
- **B524 - the outcome of a test can now leave the machine.** Every
  action also writes its lines to `docs/testverslag.md`, with the time,
  the processor time and the alarms alongside. The log window already
  kept them, but the user cannot pass that text on; a file he can.
  Rewritten per run, so that what is in it always describes exactly one
  run. A measurement file: never goes along in a release, and sits in
  `tests/conftest.py` among the redirected paths.
- **B525 - the sharpest measure of 1.5.7 measured nothing.** "Syllables
  across a MEASURED word boundary" held the words of the PARODY against
  the measured word boundaries of the ORIGINAL - different words, "app
  me terug" against "Write to me". Over twenty projects it gave between
  44% and 76%, and a number that always stands high is not a
  measurement but noise hiding the counters that do say something.
  Gone; the shape, silence, gap and duration counters remain, and the
  history now compares on "words in a measured silence".
- **B526 - 1.5.8 is gone, and its answer with it.** The action always
  said the same thing: this project has a gap or it has not. Knowing
  that never changed anything, because only 1.5.11 can say what to do
  about it - and that measures the gap itself. The measurement
  (`_gaps_in`) therefore stays as a helper. The number 1.5.8 stays
  empty: renumbering would give every number in the log, in the test
  history and in conversation a different meaning, and that is exactly
  what a number must never do. The next investigation takes 1.5.8 again.
- **B527 - 1.5.11g has become a search instead of a single
  comparison.** One comparison cannot find a common denominator. Four
  ways of reading are now produced (the whole song in the largest
  language, the whole song in the second language, the largest language
  cut at the silences, and the second language over the weak spots -
  cut generously, three seconds either side so that Whisper has a
  run-up) and those are combined in four ways, from cautious (the
  second language may only fill silence) to wide (both languages over
  the weak spots). All eight go into one table, sorted on the number
  that matters: the median distance from the user's own line starts to
  the nearest word start. That is exactly what the timing of a
  transcription needs - every line start it anchors on comes from a
  word start.
  The weak spots are no longer found with "there is nothing at all
  here" but with a ratio: less than a third of the singing time in the
  neighbourhood covered by words that occur in the lyrics. There is
  almost always some linking, after all, because some words exist in
  both languages. Measured over the projects with a singing voice, the
  ratio test yields fewer but more meaningful spots than the zero test
  (Lied_A: 3 spots totalling 24.0 s instead of 12 spots
  totalling 68.1 s).

From the critical re-read before release (B528/B529):

- **B528 - `_filtered` and `_in_lyrics` were left behind on a split.**
  Those are transcript indexes too, and `_remap` moved only the links.
  After a split everything behind the split point pointed one place too
  far left: the wrong word was struck through and the run rule of
  B520/B521 judged the wrong words - exactly the fault B519 repairs on
  the other track. A manual mark ("this is a filler word") also lived
  only in the display and was gone after a split; it is now remembered
  and moves along.
- **B528 - an empty run won the search table of 1.5.11g.** "Distance to
  line start" gave 0.00 s both for "hits every line start exactly" and
  for "there are no words at all", and that is the number it sorts on.
  A failed run therefore stood at the top and was declared the best. No
  words is now infinitely far.
- **B528 - `merge_runs` returns a tuple.** The most cautious
  combination in the new search took `(woorden, aantal)` as a word
  list; that would have toppled the whole 1.5.11 action on the user's
  machine, after the Whisper time of four runs.
- **B528 - the block boundary has two sides.** The part after the
  boundary started where the singing of the previous block stopped
  instead of where the singing of the next block begins, so the first
  line of that block could still end up in the instrumental section.
- **B529 - the model switch "anchor check" sat on a wrapper nobody
  called any more.** Since B522 `sanitize_timing` calls
  `implausible_and_overlong` directly, so switching that model off
  changed nothing and the matrix (1.5.10) reported 0.00 s for it - a
  measurement error, not a measurement. The switch now sits on the
  function that really runs; measured on "Lied H
  " one line changes when the model goes off, and zero before it.
- **B529 - a skewed anchor counted as "only too long".** B522 lets a
  suspect anchor keep its measured start if it is only too long. An
  anchor that is suspect because the linking has laid down the same
  line several times must not come through that door: its start is
  precisely what is wrong.

Trap to remember (B518): anyone counting or numbering words does it
through `pipeline.load_segments` and never through
`whisper.load_segments`. The raw file has more words than the program
uses, and the difference looks like drift.

Second trap (B528): anyone renumbering a list renumbers everything that
points at those numbers. In the link editor those are `_targets`,
`_filtered`, `_in_lyrics` and `_marked`; forget one and it looks like
drift that is not there.

Included in v0.147.0:

- **B513 - lyrics words lay on top of each other in the link editor.**
  This is the cause that three rounds of "the links have shifted again"
  trace back to. `_relayout` gives every word a column, and a column IS
  the position: `_bot_rect` computes the x from it and `_hit_row` finds
  the clicked word back with it. Two lyrics words on the same column
  are therefore drawn on exactly the same pixels, and the click always
  returns the first. You click the box you see and the editor links its
  left-hand neighbour. Measured at "Lied R": 25 unreachable words
  (column 93 carried `me` and `I'll`, column 97 `high` and `That`,
  column 272 carried three of them), and of the 82 filled pins in that
  project not one matched what the automatic linking said - 65 pointed
  one or two found words too far left. The guard is one rule: a lyrics
  word lands strictly to the right of its predecessor. And `paar_col`
  has changed from "the column that is free at this moment" to the
  column of the first found word of its group, which is what finally
  makes B220 true; if it cannot stand there it shifts one place and the
  line runs at an angle - a straight line to a word that cannot be seen
  and cannot be clicked is no line.
  The re-read added a second wrecker: a merged box can cover a column
  that belongs to nobody, and the link line hangs from the optical
  centre of that box. A click there fell through to `_hit_link` and
  removed the link of the WHOLE group, while the user was clicking in
  the middle of a word box. A click inside a drawn box now does
  nothing.
- **B514 - a word of twenty-seven seconds is not a word.** At
  "Lied_R2" (Korean) Whisper produced one word of 223 characters
  running from 116.8 to 143.8 s, straight across the second chorus. It
  slipped through every check: the broad check demands at least two
  content words and this segment has exactly one, so the safety valve
  "too little material to judge" let through precisely the worst case.
  The rule emphatically does NOT say that nothing was sung there - the
  user recognised his four repeated shouts in it, so the loop starts on
  real singing. What it says is that such a word carries no usable word
  times: where in those 27 seconds those shouts lie cannot be derived
  from it. Filtering it out makes an honest gap of it, and a gap is
  something the next attempt can search for (B515).
  Two things from the re-read are in it. Long in TIME only counts
  together with long in CHARACTERS, because a held note is exactly a
  word that lasts long and is short in letters ("aaaaah" of nine
  seconds is singing). And the whole segment only goes when the loop
  largely fills it, so that one long note among nine good words does
  not drag those nine along. Recalculated over all twenty projects in
  the cache: two hits, both real loops ("Lied_R2" and the
  "La-da-da-da" of 29 s at Lied_I), zero false ones.
- **B515 - trial 1.5.11g, the second language over the weak spots.**
  The user's idea, and sharper than "the whole song in the other
  language" - that was measured at B495 and it loses. First the whole
  song in the largest language, then find the weak spots of THAT run,
  and offer only those to the second language. Weak is twofold: singing
  time without a word (the familiar gap) and singing time with words
  that occur nowhere in the lyrics - the latter is what a passage in
  another language looks like after a run in the wrong one; at "Lied R"
  the Korean shouts came out as "Dear" and "Doom".
  Two things the recalculation on real data produced that would have
  stayed invisible on invented test data. The first version weighed on
  Whisper's confidence, and with a median of 0.55 and 127 of 291 words
  below half it called 137 seconds weak in a song with 97 seconds of
  singing - so the trial would have redone the whole song. Now only
  "does this word occur in the lyrics" counts, with a bridge over the
  breath between two words within a line. Result at Lied R: exactly one
  weak spot of 5.5 s, where the English says "I'm confused, but who's
  who" and the Korean 착각하지만 누가 누군지 - the real line. The second:
  `merge_runs` only fills silence, and in production that is the right
  rule, but a weak spot is usually not silence. On that one spot it
  therefore added exactly zero words. Within the marked spots, and only
  there, the second run may replace the first; what comes out of it is
  a THIRD variant beside the two, and the table decides, not the code.
- **B516 - a yardstick that lays two runs side by side.** 1.5.8 counts
  only gaps of five seconds or longer and gave exactly 5.3 s three
  times for Lied R and Lied_R2, while one run covered 21.5 s that the
  other did not have. Now: covered singing time of A, of B, only-in-A,
  only-in-B, with the text of both for each piece. Usable for any A/B
  question, not only for languages.
  Two corrections from the re-read. The floor of half a second was
  applied per word piece instead of per contiguous stretch, and
  Whisper words are a third of a second - so a whole missed line was
  reported as zero, exactly the failing this yardstick holds against
  1.5.8. And the difference rows stood under a paragraph without a
  header row, so they came out on screen as raw pipes instead of as a
  table.
  With it the user's idea: two projects can use the same recording
  ("Lied R" and "Lied_R2" are the same m4a with different lyrics), and
  then the manual timing of the one is a reference for the other. The
  column "on a real sentence" counts how many heard words fall inside a
  manually timed sentence. That fills a real gap: "in text" compares
  phonetically with the lyrics, and for a passage in another script
  that comparison cannot work - at "Lied R" the Korean is written in
  Latin letters, so a correct Korean word scores zero there however
  good it is. The reference knows nothing about spelling. The spans are
  projected back onto the timeline of the original, because a timing
  sits on the karaoke clock.

Included in v0.146.0:

- **B506 - a pin was two bare numbers, and that did not hold.** The
  manual word links pointed with a position in the lyrics word list and
  a position in the transcription. Both lists change shape: B412 left
  the digits in, B418 splits on a hyphen, B484/B485 changed what `[bg]`
  does with the tokens. Each time there was a one-off migration, with a
  marker saying it has been done - and that marker is exactly the
  mistake, because it promises the list will never change again.
  Measured at "Lied R": a hundred and twenty pins, sixty-six of which
  pointed two to thirteen places wrong in contiguous rows (keys 104-112
  pointed at transcript 77-85, while those words belong to lyrics word
  91-99), and not one error message - a shifted pin keeps working, it
  just means another word. Beside its numbers a pin now carries a
  description: which lyrics word (text, line number, which occurrence
  on that line) and which found words (text and start time), plus a
  fingerprint of both lists. If the fingerprint still matches, the
  numbers are used untouched; if it does not, every pin is looked up
  again by its description and whatever can no longer be found goes
  WITH a log line. The first time nothing is moved: what is there is
  then the reference point, because there is no description of what it
  once meant and guessing would set a guess in stone. Saving from the
  editor wipes the description, so that the pins afterwards mean
  whatever they point at at that moment.
- **B506 follow-up - an empty pin was invisible.** Fifty-four of the
  hundred and twenty pins at "Lied R" were empty ("I have unlinked this
  word"), and a pin - an empty one too - always beats the automatic
  linking. On top of that they got status "coupled", so there was
  nothing on the screen that explained why a word stayed loose while
  the identical word stood right above it. They now have a colour code
  of their own with a line in the legend, and a third state has come
  alongside linking and unlinking: "Vrijgeven" (release) takes the
  manual decision away, so that the automation gets the word back.
  Without that state a word you had once unlinked could never come
  back.
- **B507 - the karaoke box was longer than the original box.** The
  linked original box is built from the sung span of its karaoke line,
  but the karaoke cell itself came from `_dict_span`, and that simply
  counted the inline `[bg]` part along. Everything else that reasons
  about the length of a sentence (`TimedLine._sung`,
  `timing_editor._line_span`) has skipped that part since B485; this
  one place did not. Measured at "Lied R": line 19 was 0.79 s longer
  than its original, lines 24 and 25 about 0.35 s each. The bg part now
  gets its own dotted box on its own time - in the sentence, block AND
  word views, because backing vocals belong in every editor and only
  not in the render. It is drawn, not dragged: it moves along with the
  sentence it belongs to.
- **B508 - the original track was a back door.** `_move_original` moved
  or stretched an original sentence, took the linked karaoke lines
  along, and then ran no check at all on the karaoke track:
  `_keep_in_order` and `_without_overlap` were not called there. With a
  line that has a bg part it always went wrong, because that part
  scales along past the end. On top of that it clamped on the duration
  of the ORIGINAL while that track has run on the karaoke clock since
  B489. Both are straightened out. And instead of two mirroring routes
  that each had their holes - `_mirror_to_original` only worked on a
  1-to-1 link, and in the block view it did not run at all - the linked
  box is derived again from its rows after every drag, with the same
  min/max rule the editor is built with. The line checks of B500 now
  run in the editor too: after every drag, and a sentence with overlap,
  zero length or wrong order gets an orange border. That is where such
  an overlap is made; naming it three steps later in a report is too
  late.
- **B509 - a whole `[bg]` line stood orphaned in the track.** Such
  lines are deliberately kept out of `couple_timing` (B264): they would
  take a place of their own in the block and line count, and a line
  that sounds OVER another does not have that place. But that also left
  them without a link, so the two `[bg]LIED_R[/bg]` lines at the end of
  "Lied R" stood opposite the two lyrics lines `Twee-uh` that belong
  with them without either knowing of the other - switching one off let
  the other light up, and the original box could not be switched off at
  all (`if not rows: return False`). After `attach_bg_lines` a second
  round links the leftover bg lines to the leftover lyrics sentences,
  by POSITION: between the sentences of the linked neighbouring lines
  before and after. Deliberately not by block number - the two texts
  each count their own blank lines, and leaning on the assumption that
  those numbers run together is exactly what broke at B488. A bg line
  with a counterpart takes its time from it; only without a counterpart
  does it fall back on the neighbouring line, and then it really sounds
  along.
- **B510 - `disabled` meant two things at once.** A whole `[bg]` line
  stayed out of the render only because `attach_bg_lines` let it be
  born disabled; `video.py` filters on `disabled` and `TimedLine` had
  no bg flag at all. Switch such a line on in the editor - the only way
  to see where it lies - and it stood in the video. At "Lied R" lines
  53 and 54 were on. `bg` is now a field of its own on the line, the
  render filters on that, and `disabled` means again what the user
  means by it. The flag comes from the karaoke text
  (`apply_inline_crowd`), not from the timing file, and
  `_to_dict`/`_from_dict` carry it along - the same trap the syllable
  bg already fell into once at B485. `line_checks` exempts a bg line
  from the overlap check: backing vocals CAN sound at the same time as
  another sentence, and need not.
- **B511 - the outline colour was wrong for two of the four.**
  `contra_colour` decided on perceived brightness with the threshold at
  128. White (255) and grey (158) rightly got black by that, but red
  `#E53935` comes out at 108 and got white, and green `#3CB043` at
  128.9 and got black - both the reverse of what the user wants, and
  that green tipped on 0.9 of a point. His wish cannot be written as a
  brightness rule either: the threshold would have to lie below 108 and
  above 129 at the same time. Nor is it about brightness - green is the
  active colour and has to light up, red is the crowd colour and has to
  gain weight against a dark background. Hence a fixed table for the
  four standard colours, with the brightness rule as a fallback for a
  colour the user picks himself. The four `outline_*` settings are
  cleared once (marker `outline_reset`), because a filled-in value
  beats the table and would keep the old picture alive.
- **B512 - what has been answered goes away with its subject.** 1.5.11f
  has run over eighteen projects: 1 ms before, 1 ms after, gain +0 ms.
  Thirteen of those eighteen were already at 0 or 1 ms beforehand -
  there was nothing to repair there, because inside the sentences the
  manual timing is simply the automatic distribution. On the five songs
  where things really were moved by hand inside the sentences the
  button won zero four times and lost 14 ms once. The refit button of
  B497 is out with that, along with `pipeline.refit_syllables`,
  `_refit_syllables` in the editor, `refit_trial`/`_syllable_error` in
  the test panel and the matching translation keys. Where c, d and e
  are switched off and kept, this one went with its subject: a trial
  that no longer has its own object of measurement can only repeat its
  answer. That answer stands here. 1.5.11c (the window trial) has been
  removed for the same reason, along with
  `_project_with_the_biggest_gap`, which only it used.

What the critical re-read found this round (two readers, both on a
running reproduction instead of reading only) - and it is worth the
trouble because the heaviest find was NOT in the new code:

- **The likely cause of the drift at "Lied R" itself.**
  `set_word_pins` wrote only the marker `layout`, not `lyrics_layout`.
  That second one is the only thing holding `migrate_lyric_pins` back,
  so after EVERY save in the link editor the B417 conversion ran again
  over keys that had already been converted. Measured on a text with a
  hyphen in it: a pin on "hey" walked to "het" and then to "nu", two
  words per save, stacking up. That bug is older than B506, and B506
  would have frozen it into the description.
- The line number in a pin description was the RAW file line number, so
  inserting one blank line renumbered the whole rest of the song while
  no word moved - and threw away every pin after it. It now counts the
  lines that have words.
- Three occurrences of "na" that had all shifted a little collapsed
  onto one found word when looked up again; slots are now reserved.
- A pin that could not be described stayed in the numbers and
  disappeared uncounted at the next round.
- `sanitize_timing`, `repair_line_edges` and `enforce_monotonic` pushed
  a bg line's own time straight back out again - precisely the overlap
  that B510 explicitly allows. All three now exempt bg.
- In the editor a bg line had become a wall: `_without_overlap`,
  `_keep_in_order` and `_reenable_fit` skipped `disabled` but not `bg`,
  so the editor refused what the check calls correct.
- `_reworded`, `carry_over` and `sync_timing_with_text_change` dropped
  the bg flag on a text change.
- Re-enabling a line also shortens the NEIGHBOURS, and those boxes were
  left behind - exactly the drift B508 takes away.
- The clamping order in `_move_original` let a mirrored crowd or
  disabled neighbour count, so that a drag to the right jumped left and
  then stuck.
- A click on a bg box fell through to the cell three positions further
  along (same row), after which "line on/off" hit the wrong line.
- The outline wiper did run more than once: the marker only reaches the
  file through `save_config`, and there are runs that never save. It
  now writes back immediately.

Included in v0.145.0:

- **B499 - the marker "restore from original" sat on the wrong text.**
  I coloured the KARAOKE sentence blue and put `[origineel]` in front
  of it; that hid exactly the text the user is working on. The marker
  belongs to the ORIGINAL that is being restored, so it now sits on the
  box in the original track, with the text plainly readable. Second
  half: a fragment that is moved or stretched in 1.4 did not survive -
  `set_restore_fragments` filtered derived boxes out and at the next
  pass it was derived from the timing again. Such a move is now stored
  per line number (`restore_moved`), and that is at once what the user
  asked for: if the fragment no longer lies on the sentence, that
  sentence gets a blue dotted border, and another click on "Terug uit
  origineel" puts it back on the sentence. Only the click after that
  turns the marker off - that is the right order, because undoing a
  move is the smaller step. Mind the trap that was in here: recognising
  a move compares against the BARE derivation (`apply_moves=False`);
  against the derivation WITH the move it would say after one save that
  nothing had been moved.
  On the user's question whether this touches the timing: no.
  `apply_manual_damping` only writes the damping and restore data, the
  edited wav file is sample-exactly the same length (damping multiplies
  by an envelope, restoring copies and clamps to the length), and the
  anchoring is computed on the UNEDITED karaoke. So nothing is ever
  anchored again.
- **B500 - the logic did not run at the end, and never looked between
  the lines.** The user's proposal ("the logic step once more at the
  end") touched a bigger hole than he thought. First: there is a
  cleanup halfway through generating (`sanitize_timing`), but after
  that the energy word timing, the phonetic distribution and the
  holding still shift everything - and what comes out of that went into
  the editor and the render unchecked. There is now a closing check on
  it, which says how many lines it straightened out. Second, and worse:
  `timing_checks` looked exclusively WITHIN one sentence - order, too
  short, zero length, stacked and overlapping syllables. There was no
  check at all between the lines: no overlap between line k and k+1, no
  line of zero length, no order of lines. Exactly what you see in the
  editor and in the picture was measured by nothing. Those checks are
  there now (`line_checks`), with the exceptions that belong: a crowd
  line may lie over its neighbours (a shout sounds at the same time as
  the singing, B346) and a disabled line does not count.
- **B501 - cross-fading at the intro and the outro.** The intro fades
  over to the text picture in its last half second and the outro fades
  in from the text in its first second, in whatever colours stand at
  that moment. For that `_compose_frame` has been pulled apart into
  `_title_frame` and `_text_frame`; at the two boundary moments both
  are built and laid over each other with `Image.blend`. That costs
  about 75 extra frames per video, so the render time notices nothing.
  The credit line now follows `outro_start` instead of `first_text`,
  otherwise it dropped out during the fade.
- **B502/B503 - a run without a link looks like a hallucination.** The
  user pointed at a stretch of transcription where not one word was
  linked and said: this needs a filter on it. The existing filter could
  not see that: it works per segment and all-or-nothing, it skips
  segments of one word (it demands at least two content words), and it
  weighs with `max()` - one word that happens to score above 0.65 saves
  the whole segment. His signal is better than mine, and it can only be
  measured AFTER the linking: a run of four or more found words in a
  row without a single link. By definition that cannot touch a linked
  word. Deliberately a mark and not a removal: in a song with a passage
  in another language (Lied R) such a run is real singing, and then you
  have to be able to link it by hand. Besides that, the track with
  found words carried no colour codes at all - only "filtered" - while
  the lyrics track had five. That table now applies to both.
- **B504 - what the button of B497 is worth.** The user's idea of
  making a measurement for it, worked out: take the projects that have
  both manual and automatic timing, give every automatic line the
  SENTENCE BOUNDARIES of the manual timing - that is the situation the
  button was made for, replayed - and measure the error on the syllable
  boundaries against that manual timing, before and after the refit.
  The difference is exactly what the button yields, and the manual
  timing is the yardstick there instead of the subject. Only runs where
  the manual timing belongs to the current text (equal line count);
  otherwise every number is noise.
- **B505 - the line shift reckoned with one stack while there are
  two.** Since B473 the lines stack at their real height, and the
  smooth shift let every line move "to the place of the slot below it"
  - but both places came from the NEW stack, while the movement should
  start from the OLD one. During those 0.35 s the distance between two
  drawn lines was therefore a mixture of two stacks, and with a wrapped
  sentence above a single sentence that mixture was smaller than the
  height of the top one - and then the second picture row ran through
  the sentence below it. Two stacks are now computed and interpolated
  between.

What the critical re-read turned up:

- `line_checks` also remembered a crowd or disabled line as "the
  previous one", so the last ordinary sentence was forgotten and an
  overlap with such a line in between was never seen. Such lines are
  now skipped entirely - for the order and zero checks too, because a
  disabled leftover line on an old time put the line after it falsely
  in the list.
- The closing check used `enforce_monotonic`, and that pushes a line
  forward as soon as its predecessor runs on. A line START is often
  measured - set on the vocal onset (B333/B357) - and pushing it
  forward puts the sentence beside the singing AND squeezes it
  together. Measured: a line at 13.0-15.0 became 14.0-15.0. The closing
  check is now a `repair_line_edges` of its own that repairs only real
  defects, never moves a start, and takes an overlap off the END of the
  previous line - the least reliable side of a sentence, exactly what
  B224 already trims.
- The diagnostics file was written before that closing check, so it
  described something other than what ended up in `timing.json`. And
  `mark_held` no longer stood last, while that judgement is about the
  final spans. Both put right.
- The marker was invisible for a whole `[bg]` line: it is not in the
  linking, so it has no box in the original track, and the karaoke
  track had just been "left alone". The karaoke sentence keeps its text
  and colour but does get a blue border - then you can see THAT it is
  marked without the text underneath disappearing.
- A restored crowd sentence could not be told apart from "the fragment
  no longer lies on it": both dotted. Crowd is dashed now, moved is
  dotted.
- 1.5.11f also measured projects without manual timing.
  `generate_timing` writes the same content to `timing.json` AND
  `timing_auto.json`, so "both present" says nothing; with such a
  project the error beforehand is zero everywhere and the refit can
  only lose. Those are skipped, and if the whole trial yields no number
  at all, that is a skip and not a trial that ran.
- A filtered word counted towards the suspect run and lost its own
  mark, which effectively put the threshold at one word. And a word you
  take out of the filter or link by hand went on looking filtered; that
  status is now updated.
- If the timing could not be read, 1.4 showed no sentence boxes and
  saving silently wiped ALL markers. That now happens only when the
  derivation really succeeded.

Still open:

- **B495 on Korean.** Try Whisper with the language set to Korean on
  both "Lied R" (phonetic in Latin letters) and "Lied_R2" (real
  characters), and see whether that fills the gaps Whisper-English
  leaves open. That is a measurement on the user's machine. The
  recognition itself is finished (v0.144.0) and tested on real Hangul;
  what is missing is the outcome of the trial.
- **Pauses within a sentence.** Lied_Q and "Lied K
  ": B492/B493 have dealt with the cause, but whether that is good
  enough in practice still has to show.
- **A non-contiguous manual link scrambles the found row.** If you link
  a lyrics word by hand to found words 1, 2 and 4, `_relayout` skips
  found word 3 and that only gets a column in the safety net, far to
  the right. Measured: `top_col` became `[0, 1, 2, 7, 3]`. With the
  links the automation makes it does not happen (0 of 4000 random
  layouts), only by hand. Older than B513 and not caused by it.
- **An original without a karaoke line cannot be switched off.** Since
  B509 almost every original sentence has a counterpart and switching
  off works on the pair. If a sentence is left that is linked to
  nothing, there is no second one to switch off with it and it has no
  off state of its own; that was deliberately not built because it
  would cost a whole step with its own dependency for a case that no
  longer occurs on the reference collection.
