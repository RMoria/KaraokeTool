# How the window is built (modules/gui.py)

Kept up to date with every change of the layout (the owner, 4 December:
"Hou ergens bij hoe de GUI in elkaar steekt. De vorige keer ging aanpassen
ook moeizaam"). Read this before changing the window; check a change with
an offscreen picture (`QT_QPA_PLATFORM=offscreen`, `window.grab()`) at the
owner's size (1912 x 1008, maximised laptop) with ~45 helper lanes.

## The tree

```
MainWindow (central: QVBoxLayout "layout")
├─ _build_song_group            song title + project buttons (fixed)
├─ tabs (QTabWidget, stretch 1)
│  ├─ tab "Muziek laden en analyse" (audio_layout, QVBoxLayout)
│  │  ├─ top_row: _build_titles_group | _build_input_group (stretch 1)
│  │  ├─ _build_steps_group      the steps 1.1-1.5 (fixed)
│  │  ├─ _build_progress_group   the bar (Preferred x Fixed height):
│  │  │    progress rows (2) · _slot_row · _board_row (tests, chips)
│  │  │    · _helper_row (only WITH a project / fallback) · button grid:
│  │  │    "Programma:" Stop | Stop na huidige | Stop voor | Update na |
│  │  │    Update plannen ; "Programma + helpers:" Stop | ... | Stop voor
│  │  ├─ _build_waveform_group   only with a project
│  │  ├─ _cluster_fragment_stack (stretch 1) clusters OR damped fragments
│  │  │    (B283/B284: one slot, never both); hidden WITHOUT a project
│  │  └─ _helper_area (stretch 1, v1.0.221/222) WITHOUT a project: the
│  │       _helper_row moved here (_place_helpers), on top, as many
│  │       lines as fit (helper_lines_room)
│  ├─ tab Karaokevideo (_build_video_tab)
│  ├─ tab Instellingen (scroll area, _build_settings_tab)
│  └─ tab Handleiding (_build_help_tab)
└─ _build_log_group              Meldingen | Activiteit (bottom)
```

## Rows of blocks (modules/chip_row.py)

* `make_row()` -> (row widget, `ShareLayout`); `add_chip(layout)`.
* `ShareLayout` divides its own width: every block its width while there
  is room, the widest cut first, "+N" when even the least does not fit;
  it never asks the window for width.
* `ShareLayout.lines` (v1.0.221): blocks over more lines in their order;
  1 = the row exactly as before. The height of a row of more lines is set
  by the program (`row.setFixedHeight(layout.sizeHint().height())` in
  `_set_helper_lines`), never asked of Qt.

## Rules learned the hard way

* The bar (`_build_progress_group`) has a FIXED height policy: what grows
  in it (more lines) is not given room by the window when the window is
  full - Qt then lays its children over each other (4 December: helper
  lines over the stop buttons). Anything that may grow goes in a place
  with stretch (`_helper_area`), sized to what that place got.
* Buttons get `setMinimumWidth(sizeHint + 12)` and Fixed policy (v1.0.102:
  half visible buttons); the grid keeps the two button rows aligned, with
  1 px between the rows (v1.0.225: room for a second line of helpers,
  never forced - the owner: "alleen tweede (of meer) rij als er ruimte
  is").
* "Stop na huidige rondes" (program, and program + helpers) is red while
  it holds (`_show_finish_buttons`, `_BUTTON_ON`); a second click takes
  it back. The helper window does the same from the flag
  `stop_after_current.flag` (set there or by the program's button).
* Text that changes often goes in `Chip`s (they paint their own cut text;
  setting a QLabel's text made the row divide again and again, v1.0.113).
* A widget moved between layouts: `removeWidget` from one, `insertWidget`
  in the other at its remembered index (`_helper_home`).
* Fallback for the layout of 1.0.221+: `config\gui_layout.json`
  `{"helpers_wide": false}` = the window as before (clusters always, the
  helpers one line in the bar); `"most_lines"` = most lines (default 12).
* When: `_apply_project_layout()` at the start (QTimer 0) and on every
  project change (`_reset_project_view`); the lines every
  `HELPER_LOOK_MS` in `_show_helpers`.

## Donkere modus (v1.0.269)

Standaard aan (Fusion met een donker palet, `modules/dark_mode.py`); uit met `light_mode.flag` in de map met instellingen. Hoofdprogramma: vinkje bovenaan de tab Instellingen. Helper: vinkje naast "Wakker houden". De gekleurde blokjes (geel bezig, groen klaar, grijs wacht, soortkleuren in het helpervenster, #f6d58e exclusieve taak) houden hun lichte kleur met donkere tekst (#111111); de editors houden hun lichte tekenvlak.
