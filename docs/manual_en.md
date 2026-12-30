# KaraokeTool Manual

A short guide to the workflow, the text notation, the editors and the
choices on offer. For the technical state of affairs see
`docs/development_log.md`; for what falls away when you replace
something near the start of the chain see `docs/dependencies.md`.

The buttons carry a double number: the first digit is the tab, the
second its position on that tab. "2.2. Refine timing" is therefore the
second button on tab 2 (Karaoke video).

This manual follows the interface language (Settings > Interface
language): with English chosen it is all English, with Dutch all Dutch.
The button and tab names quoted below are the ones you see on screen in
English. Private parts that are installed on this computer add their
own chapter at the end.

## The workflow in brief

The buttons below appear in the same order as in the app. Steps marked
*(optional)* can be skipped; the rest feed each other.

**From a song at 100 percent.** Beside "New project" is **From a song at 100 percent...**: search a CD or KaraFun video that was read completely (folders `karaokecd_read` and `karafun_read`), choose it, name the project and paste your parody if you have it. The project gets the music as its karaoke track, the read word timing as `timing_original.json` and your parody line by line on the song's times (`timing_auto.json`, never hand timing); what was there stays.


1. **Load music & analyse** (tab 1)
   - Pick the **Original** (mp3/wav) and the **Karaoke**. If you have no
     karaoke track, make one with **"Make karaoke from original
     (Demucs)"** (Demucs strips out the vocals; the result also lands in
     the output folder as `karaoke_demucs.mp3`).
   - **Make full karaoke**, on the original's row: for a song that has
     no karaoke version and no lyrics. Pick only the original and click
     it. The program makes the music from the original, listens to the
     words and makes a text of them - one line per sung line, an empty
     line between blocks - as both the original lyrics and the karaoke
     text. Then a window opens to check that text: correct and complete
     it, mark a selection or the line the cursor is in as **[bg]**
     (background vocals) or **[crowd]** (the audience sings), start a new
     block, and play the line the cursor is in to listen. **Save and go
     on** listens once more with your text as a hint, so words you added
     get a time too, and makes the timing and the video. **Close** keeps
     the text; the next click on the button opens it again. A project
     that already had texts asks first; its texts are kept next to the
     new ones as `lyrics.txt.before_full_karaoke` and
     `karaoke_text.txt.before_full_karaoke`. Choosing a text by hand
     afterwards makes it an ordinary project again.
   - Put the **Original lyrics** (`lyrics.txt`), the **Karaoke text**
     (`karaoke_text.txt`) and optionally a **logo** in place on this tab.
   - **Link blocks...**, next to the karaoke text: a window with every
     block of the karaoke text (the lines between two empty lines) and
     the group it is linked in. Blocks with the same text - at most a
     word or so different, and as many lines - are linked by the program
     already. Select blocks and press **Link chosen blocks** or **Unlink
     chosen blocks** to change it, **As the program links** to go back
     to what the program suggests. Linked blocks share their timing
     inside the block in the timing editor (see 2.3). The links are kept
     per project; change the text of a block and it falls back to what
     the program links.
     The original lyrics drive the language detection and the linking;
     the karaoke text and the logo are what go into the video (without a
     logo the video still gets an intro with title, artist and, for a
     duet, the singers, and title and artist at the end). Behind
     each file you see the name it had on your machine, not the internal
     name.
   - **1.1. Detect words** → transcribes with Whisper. If Demucs is
     available this runs on the isolated vocal track, which makes the
     words and their timings far more reliable. This step also
     determines the offset between original and karaoke.
   - **1.2. Couple words** → links the transcribed words of the
     **original** to the **original lyrics** (correctable by hand). Both
     rows therefore show text from the original, not the karaoke; the
     karaoke only appears at "2.2. Refine timing" and in the waveform
     editor.
   - **1.3. Analyse** → sound clusters (for damping leftover vocals). It
     also produces an HTML report ("Open HTML report") in which you can
     see the findings per cluster side by side.
   - **1.4. Adjust karaoke** *(optional)* → damps the ticked clusters and
     exports `karaoke_edit`. Only needed when leftover vocals from the
     original bleed into the karaoke and you want to soften them.
     Afterwards a list of damped fragments replaces the cluster list:
     clearing a tick immediately reapplies the damping.
   - **1.5. Test** → the test panel: measurements of the program on your
     own songs and on data sets, and long jobs that run through the
     helpers. See "The test panel" below.

2. **Karaoke video** (tab 2)
   - **2.1. Edit stress** *(optional)* → every word automatically gets
     its stress on the first syllable; here you correct that where
     needed. Mind the order: this button needs a `timing.json`, so run
     "2.2. Refine timing" first.
   - **2.2. Refine timing** → produces the timing at syllable level, tied
     to the original lyrics.
   - **2.3. Edit timing (waveform)** → fine-tuning: shift and stretch
     lines, with original and karaoke shown one above the other.
   - **2.4. Make video** → renders the karaoke video. In the window that
     opens you choose both the **text** (timed karaoke text or timed
     original lyrics) and the **music**.
   - **2.5. Open video** → opens a video of the project that is open; when
     there are several versions it asks which one (the newest is
     preselected).
   - **2.6. Collect and copy** → copies the videos of all projects to a folder
     of your choice: the videos only, or per project a folder with the
     video, the original recording, the original lyrics and the karaoke
     text.
   - **2.7. Karaoke CDs to videos...** → videos of the karaoke CDs, per person
     with his own settings. See "Karaoke CDs to videos" below.

Order matters: a later step uses the output of an earlier one. If that
output is missing, the button tells you which step has to be run (again)
first. Replace an input file and the derived results are discarded and
the steps have to be redone - see "What affects what".

While a step is running its button turns yellow. **Stop** aborts the
running step; that button never turns yellow itself, because it starts
nothing. While the program works on something long (a test, the last
pass of reading the karaoke CDs), the bar at the top says what it is
doing, how far it is and when it expects to be done.

## The test panel (1.5. Test)

The panel lists numbered tests. Tick what you want and press **Start**
at the bottom; the ticks are always cleared when the window opens, so
you can never kick off a long measurement by accident. The radio
buttons choose whether the measurements cover **All projects**, **This
project only** or the **Test set** (a few of your songs in three groups:
songs that already go well, songs in the middle and the problem cases).
**Choose test set…** shows every song with its error in the last
measurement and lets you put it in a group; **Proposal from the last
measurement** fills in a proposal. The set is kept in
`config\test_set.json`.

What has already been measured is tracked per test, project and
version, so a project that has not changed since the previous run is
skipped. **Measure again** at the top measures anyway. Each test drops
its result into the log window as soon as it finishes; the reports also
go to `docs\verslagen`.

The tests that are there:

| Code | Test | What it does |
| --- | --- | --- |
| 1.5.1 | Fill cache | Transcribes what is missing and rebuilds a missing `timing_auto.json`. Starts Demucs and Whisper, so it can run for hours; always a deliberate click. |
| 1.5.2 | Check all projects | Five reports about your songs in one go: what is measurable, the cheap project reports, what was heard but is not in the lyrics, the yardstick against your own timing, the word and syllable checks. Under a minute. |
| 1.5.12 | Make every video again | A job: renders every video again through the helpers, beside the existing files; the old ones go aside once the new one has passed its own check. |
| 1.5.14 | Which separation gives the best music (night job) | Every song with a hand timing separated again in every way (Demucs, Roformer, karaoke models, blends), measured on the music and the transcription. An mp3 per way to listen to in `_to_delete`. |
| 1.5.16 | Other people's songs front to back (JamendoLyrics) | The 79 songs of JamendoLyrics made as "Make full karaoke" makes them, every line start against the hand timing: the share within 0.3 s, the mean error, the lines more than 2 s off. |
| 1.5.17 | Separations against the real stems (MUSDB18) | 50 songs of which voice and music exist on their own; every way of separating held against them (signal-to-distortion in dB). |
| 1.5.18 | Check the helpers (through the work folder) | Every helper checks its card, PyTorch, a trial separation and its logs, and on an NVIDIA card makes a profile of the card. |
| 1.5.21 | Reading karaoke videos against the real text | The video reader against karaoke videos of which the text is known. |
| 1.5.22 | Own songs front to back (with causes) | Your songs made from the original only, against your hand timing, with the causes of the errors. When you also timed the original's words in the timing editor, a table against that timing comes with it. |
| 1.5.23 | Computers compared (why they give other results) | The same rounds on every computer, to find why one gives other results. |
| 1.5.24 | Words laid anew in your own lines (with a new video) | The words laid again on your own lines, with a new video to look at. |
| 1.5.25 | Other people's songs, quick set (20 songs) | 20 songs of JamendoLyrics: the quick version of 1.5.16, for every version. |
| 1.5.26 | Other people's songs with every variant | 1.5.25 with every variant of the steps after the linking, on the same linking. |
| 1.5.27 | Own songs against their counterpart (CD, KaraFun) | (v1.0.104: a counterpart at 100 % gives a project without your hand timing its word timing, lead taken off, as `timing_original.json`; the old file stays in the history; the report names the projects.) For every project whose song is in the collection as a karaoke CD or KaraFun video: the disc finished first, then the line starts of your hand timing and of the program against the disc's. Those discs also go first in C.3's last pass. A counterpart the names do not show goes in `config\counterparts.json` (project: file names). |
| E.1 | Video reader against the hand timing (JamendoLyrics) | The video reader on karaoke videos of the JamendoLyrics songs. |
| E.2 | Let the video reader learn | The video reader learns from the videos with a truth. |
| E.3 | Text readers compared (videos) | The newest text reader against the current one. |
| E.6 | Karaoke video on the original through its text (own songs) | A karaoke video laid on the original through its text. |
| E.7 | Only the original: does a good karaoke come out? | A karaoke from the original alone, held against the video. |
| E.8 | Voice as original minus karaoke (own songs) | For songs with both original and karaoke version: the voice as the difference of the two, against the Demucs voice; measured is how many words of the lyrics Whisper heard on each. |
| E.9 | Other singing aligners (MainPC and Pav only) | Tries the freely licensed singing aligners (LyricsAlignment-MTL as Baseline, MTL and MTL with boundaries; lyrics-aligner by Schulze-Forster; LyricsAlignment-Multilingual on the Demucs voice) on your songs with a hand timing. Only MainPC and Pav take the rounds; each aligner is installed there once, next to the program. Reported per aligner: words and line starts within 0.3 s, median error, seconds, memory, graphics memory and installation size. SOFA (no English/Dutch model) and AutoLyrixAlign (Linux and Kaldi only) are listed with the reason they were not run. |
| E.10 | murmel-flash against Whisper on singing (MainPC and Pav only) | murmel-flash (open Dutch speech recognition) and Whisper large-v3 both hear the Demucs vocals, without the lyrics as a hint, of your songs with a timing of the original words and of 20 karaoke CDs with vocals. Per recogniser and set: word errors, share of words heard, starts within 0.3 s, median error, seconds and memory. Needed once: ask for access on the model's Hugging Face page (theaifactorybv/murmel-flash-m-v5) and log in on MainPC and Pav with `hf auth login` in the program's environment; without access the round says "no access". murmel-flash goes beside the program in `%LOCALAPPDATA%\KaraokeToolMurmel`, without replacing the program's PyTorch. |
| C.1 | Karaoke CDs as the truth (CD+G) | The karaoke CDs as the truth for the timing. |
| C.3 | Read karaoke CDs: all | Every karaoke CD read, letter by letter, and held against the lyrics; see "Karaoke CDs and KaraFun videos". |
| C.5 | Karaoke CDs: one per font | One disc per font, to bring every font to 100%. |
| C.6 | Karaoke CDs: five per font | Five discs per font. |
| K.1 | KaraFun videos to 100% | The KaraFun videos read and held against the lyrics. |
| C.7 | Song tags made the same (artist, title, version) | Only artist, title and version left in the music of the karaoke CDs, as the file name gives them. |
| C.8 | Listening against the karaoke CDs with vocals | A fixed set of 60 discs with vocals: the karaoke of the disc's own music made and every line and word start held against the disc's timing, plus how many words Whisper heard. |
| C.9 | The finished karaoke CDs checked again | Every disc in karaokecd_read finished again with today's rules (letters that touch, words shorter than in the lyrics); nothing moved, a row per disc in nacontrole_c9.csv. |
| C.10 | Discs at 100% again with PARSeq | Every word of every disc at 100% read again with PARSeq and rapid (on the helpers). Per disc: both read the word, one of them, or neither (doubt; strong doubt when they read the same other word), and how many words a twin disc got answered otherwise. List in karaokecd_read/parseq_c10.csv. Nothing changes. |
| K.5 | The finished KaraFun videos checked again | The text of every video in karafun_read held against its lyrics again; nothing moved, a row per video in nacontrole_k5.csv and the faults per thousand words. |
| K.6 | Videos at 100% again with PARSeq | Of every video in karafun_read with its picture: per line one picture (after it appears, before it is sung), read by rapid and by PARSeq on rapid's lines (on the helpers). Per word: both right, one, neither (doubt; strong when they read the same other word), or line not found. List in karafun_read/parseq_k6.csv. Nothing changes. |
| C.11 | CD collection on the storage | Doubles (same size and content) to _dubbel, a portion of new discs read, foreign languages from 10 songs in a folder of their own. Nothing is removed. |
| C.12 | Read the CDs at 100% again | Reads the CDs in karaokecd_read that were read with an older reader again, as C.3 does, and says which are no longer complete (nakijken_c12.csv). Nothing is moved. |
| C.13 | Fixed yardstick of CDs | Chooses once 200 CDs that fit their downloaded lyrics fully and whose every word has its time from the disc itself, and fixes them (config\vaste_set_cd.txt). After that it measures every time what the program has now for those songs against those fixed lines and times (measures_c13.csv, a row per version). Nothing is changed. |
| C.14 | Capitals of the songs at 100% | Looks in every song at 100% (CDs and KaraFun) for words with a capital inside a sentence: list in nakijken\case\case_list.csv. With config\case_keep.txt (names, places) it first sets everything right: a capital only at the start of a sentence, for I and for the words of that list; God and the words for him as they stand, the same over the whole song. Originals to _to_delete. Work done by Pav. |
| K.11 | Subtitles of film songs (trial) | English and Dutch subtitles of the Disney films we have songs of, from OpenSubtitles (config\opensubtitles.json), against the text of our CD. Files in data\ondertitels_k11. |
| K.12 | Dutch karaoke from YouTube | Looks in playlists (config\nl_afspeellijsten.txt) and with search terms (config\nl_zoektermen.txt, beside the program's own terms), in channels (config\nl_kanalen.txt, grows by itself) and on Dutch artists we have for Dutch karaoke videos we do not have yet and downloads them; KaraFun to karafun, the rest to the videos folder. |
| K.14 | Carnival from YouTube (mp3) | Searches YouTube once a week for songs and playlists with the terms of config\carnaval_zoektermen.txt ("carnaval {year}", the coming season) and fetches the sound as mp3 of the highest quality into kt_media\carnaval_<year>; not for karaoke listening (report logs\carnaval_youtube_k14.csv). |
| K.10 | Colour reader KaraFun | Finds the lines of KaraFun videos with lyrics by their colours (when a line comes, is sung and goes) and reads each line in its own strip; measures K.1, the colour reader and the two together against the lyrics. K.1 then takes the times and the missed lines over. |
| K.8 | Golden set as yardstick | Holds the CDs and videos of the golden set against the lines you checked: lines and words right, every measurement in gouden_set\measures_k8.csv. Nothing changes. |
| K.13 | Fixed yardstick of KaraFun videos | Chooses once 200 KaraFun videos at 100 percent whose every word is confirmed and has its own time from the video, and fixes them (config\vaste_set_karafun.txt). After that it measures every time what K.1 has now for those videos against those fixed lines and times (measures_k13.csv, a row per version). Nothing is changed. |
| K.9 | KaraFun subtitles (sample) | Asks which subtitles YouTube has for 20 downloaded KaraFun videos. Nothing is downloaded. |
| K.7 | Fetch the songs of a list | Of every song with lyrics in config\originelen_gezocht.txt a karaoke video on YouTube first, else the original (mp3, to the originelen folder); goes on every night at 02:00. What came of it stands in config\originelen_links.csv. |
| E.13 | Text readers together | Of 40 discs the words two reviewers chose alike, read again with every text reader (rapid1, rapid3, rapid3_latin, tesseract, and since 1.0.150 PARSeq) beside the program's own glyph reading. Per reader and per way of deciding together (majority, two alike, all alike, disc's letters plus one): how often it says something and how often that is wrong. Of use for 100 % only when 'sure and wrong' is nearly nothing. |
| E.14 | The same song at 100% as the check | What a KaraFun video or another disc of the same song at 100% says at the spot of a word two reviewers chose alike (the words beside it must be alike); right or wrong, per kind (video or other disc) and whether it confirms the own reading. Plus how many open words it would fill. Measuring only. |
| E.15 | CD letters learned from the answers | Half the discs with answers teach the glyph table; the words of the other half are read with the table as it is and with the answers: right, wrong, not known. Measuring only. |
| C.15 | Lyrics for the rest | Has the helpers look up the lyrics of every song in the register that has none yet (the collection too), those with a read disc or video first; in portions of 500. |
| E.19 | Help for problem words | Measures on 150 made-up reading errors how often the right word is chosen: the nearest lyric word, a word list, Microsoft Word, a fill-the-gap model and a combination. On this computer; outcome in nakijken\llm. |
| E.20 | What else the language model can do | The 7B language model on Pav (kept for it): do lyrics belong to the song, language, misspelt artists, turned names, lines not sung, chorus, titles, words that sound alike. Outcome in nakijken\llm\e20.json. |
| C.16 | Language model rounds | The 7B language model on Pav: titles cleaned, language of songs in doubt, misspelt artists, a vote on open words (never deciding alone). |
| E.21 | Problem words by the text around them | Aligning on the lyrics (letters readers confuse cheaper), repeats voting, counterparts at 100 %; also without lyrics. On this computer; outcome in nakijken\llm\e21.json. |
| E.22 | Learning the timing from its own measurements | Learns on half the songs with a hand timing (Jamendo, own projects) where lines begin too early or too late and holds it against the other half. On this computer; outcome in nakijken\timing\e22.json. |
| C.17 | Lyrics of every site | Asks the sites not asked yet (light rounds, all helpers), keeps every version and chooses the text again with each site's weight. |
| V.1 | Other karaoke videos | Reads the karaoke videos that are not KaraFun's as K.1 does and puts the results per maker in makers_V.1.csv; nothing moved yet. |
| C.18 | Carnival songs | Cleans up carnaval_mp3 (names, small things, doubles, without artist, what we have already to _to_delete) and looks for the lyrics on the helpers. |
| C.19 | Carnival songs listened to | Per song the voice apart with Roformer, heard by Whisper and murmel; every lyric word both hear is sure (nakijken\carnaval\c19.csv). |
| E.18 | Small language model on Pav | Keeps Pav free (no other rounds), waits until Pav is done and measures a small language model (Qwen2.5 3B) on the graphics card: does it recognise the same song and the language, and how fast. Fetches the model itself and clears it away afterwards; outcome in nakijken\llm. |
| E.17 | Script on a helper | Sends a script (config\script_task.json: host, script, card) to one helper and runs it there with the program; the outcome goes to nakijken\scripts. So a measurement needs no new version. |

The tests E.4, E.30, K.3, K.4, K.15 and K.16 belong to private parts and are only
there when those are installed.

Below the bar there is a block per test or process (making videos too):
**yellow** while it runs, with its count (32/100), its share and the time
left; **green** when it is done; **grey** while it waits in line. The last
block says when everything will be done; where the duration is not known
yet it is a generous estimate marked "±". "Ready at ..." is only shown
when one thing runs - otherwise "takes another ...", because the time of
one test is its time as if it ran alone. Behind every helper stands how
hard the computer works (processor, memory and graphics card); every
10 minutes that also goes into the log, and per kind of round the mean
and the peak into `load_by_class.json`. The finishing steps in the
program itself (such as finishing K.1) get a block with count, share and
time left too. K.1 finishes in rounds of 10 videos on the helpers (and
the program), and keeps the outcome per video: a video with the same
reading is not finished again next time.

**C.3 learning.** The learning of C.3's last pass runs in a process of its own; the window stays usable and C.3's block shows how far it is.

**Own rounds.** Every round the program does itself runs in a process of its own that ends after it; the program runs at a higher priority. Heavy rounds are left to the helpers while two or more are there. If the window still hangs, the log says what it was busy with.

**A helper on which a round crashed or failed (v1.0.105).** When a round crashes or fails on a computer (not when it is merely slow), it does no more rounds of that kind in the same test (the log says so; after the test it is free again). When no computer is left for a kind of round, the test stops and says why; what was done stays. A computer with under 12 GB of memory makes the models of an ensemble one after another.

**1.5.2 and K.1 apart.** The look at all projects (1.5.2) and the fetching of lyrics for K.1's finishing also run in a process of their own; the window keeps its turn. K.1 keeps its judgement per video (the file, the way it is judged and what the text reader learned): a video that did not change and is finished already is not copied or read again after a restart. "Measure again" redoes everything.

**Unknown pieces.** When an unknown sign (C.3) is solved through the lyrics or a word list, the program keeps which letter it became and on which disc (never the text itself) in `cdg_text\unknown_pieces`. The same letter on three discs or more counts as general and is used for everything in the next run; a piece that belongs to one disc stays an example. A piece that cannot be solved gets a picture in `unknown_pieces\pictures`, so the disc does not have to be read again. The log counts general, once, mixed and open. K.1 reports the same for its corrections.

**Blocks.** Green = done, yellow = busy, grey = waiting; a row that does not fit goes on on the next line. Extra lanes show only while they work, and an extra lane that stops is not announced. The status line names the tests that run now.

**Extra lanes.** A helper whose processor stays under 60% for a few
minutes, with at least 2.5 GB of memory free, starts an extra lane by
itself ("extra1", "extra2", … up to four) while light rounds wait - rounds
that leave the processor waiting, such as finishing C.3, and kinds
measured light on that computer. An extra lane runs at a lower priority,
so the computer stays usable, and stops after its round as soon as the
processor goes over 92% or memory runs short. The log says when one
starts or stops; together with the measurement every 10 minutes it shows
whether the extra lanes help.

**Stop after current** in the "Program" row is for the program alone:
it finishes its own round and takes no new one. The rounds stay ready
for the helpers, which go on working, and the tests go on at the next
start (for example after a restart of the computer). The same button in
the "Program + helpers" row also stops the helpers after their round;
then too the tests go on later. When you ask for a test that is already
running (for example through the command file), it begins once more
when the run going on is done, also after a restart. A test with many
rounds never takes every computer: when sixty percent of them are on
its rounds while rounds of another test wait, those go first.

**Stop before...** stops the work at a moment you choose: only rounds
that will be done in time are started, then the program closes (for a
laptop that goes away). The hours and minutes go round: after 23 comes
0, after 59 minutes 0 (and back). The moment stays after an update or a
restart, in the program and on the helpers, until it has passed or you
take it back. **Update after current...** installs a newer
version once the round this computer is working on is done; the tests
that ran go on after the start, and C.3's last pass and C.7 go on where
they were. A helper also finishes its round before it updates, so no
work is lost. A test that is done does not begin
again after a restart. Since 1.0.105 a test that goes on after a stop,
a restart or an update takes over the answers it already had: only the
rounds being worked on at that moment are done again. An update no
longer has to wait until a test is done. (Rounds that hand files besides
their answer, such as separations, are done again: those files are gone
once used.)

### Helpers

**New in 1.0.367.** **C.26** keeps the voice and the karaoke version of every song that came with its singer and makes one with soft singing (the voice at 20%). **Kate 1.4.0** gives three choices for such a song: karaoke, with soft singer or with singer, on the page for guests too. Kate plays every song as loud (-16 LUFS, as the projects). **C.25** also looks for fixed outros and cuts them. **C.24** looks for the real names at LRCLIB and asks MusicBrainz only when it has room.

**New in 1.0.366.** **C.25** recognises the fixed intro of a producer and cuts it off. **K.14** fetches fixed playlists (`config\carnaval_lijsten.txt`, without medleys and Christmas songs), leaves out the channels and artists in `config\carnaval_geen.txt`, and with a search term that names a song fetches that song only, not all of its singer. **C.23** has Qwen hear the pieces of a song together, **C.24** asks again politely when MusicBrainz is busy.

**New in 1.0.365.** **C.24** gives a song that stands under several spellings its real name. The light computers look it up, and then the files are renamed with all that belongs to them: sound, times, text, what was read and heard of them, lyrics and lists. Pictures go out of the names and "title - Minidisco" is turned round. Every old name is kept, so it can go back.

**New in 1.0.364.** **C.23**: Qwen3-ASR listens to the loose songs as a fourth, on the card of Pav (E.25: two listeners agree on 75% of the words, was 61%). C.16 can be kept off the card (`"C.16.card"` in `config\held_tests.json`) while C.16C goes on on the processors, on more computers at once as well (`{"hosts": [...]}` in `config\llm_cpu.json`). E.36 fits on computers of 12 GB again. A disc that was finished while C.12 read it no longer holds the others up, and an installation does not wait for a task that has not begun.

**New in 1.0.363.** A new trial: **E.36** compares the aligner of Qwen3 with MMS and WhisperX, per language, on songs of which the times are certain. **E.17** says why a script failed on a helper.

**New in 1.0.362.** With a new listener **E.25** has only that one listen, to the same songs as before; the answers of the others stay. The window no longer stands still for some seconds every quarter of an hour, and the time a new kind of work will take is reckoned quickly.

**New in 1.0.361.** Lessons of subtitle programs for the loose songs. **E.33** now also looks at when the voice alone sounds: a line begins where the voice sets in and the last word ends where it falls silent. It learns the rule for that from songs somebody else timed exactly, and only uses it when songs it did not learn from get better as well (`nakijken/timing/e33.md`). The **division in lines** follows the lyrics, also when they have no times; without lyrics it breaks as subtitles do: not after "the" or "my", rather before "because" or "but", and on a rhyme. **E.25** tries a new listener, Qwen3-ASR.

**New in 1.0.360.** Kate (1.3.0) and the page on the phones have buttons for kinds of songs: film and series (Disney and Glee too), musicals, Top 2000, NL Top 1000, carnival and party, Christmas, children, duet and feat., medleys, live, acoustic, traditional and gospel. With nothing typed you see the best known of that kind.

**New in 1.0.359.** Songs under a general name (Christmas, Standards, Irish Karaoke, TV Theme): C.15 holds their lyrics against what was read. Those of another song by that title go; when the song is in the collection under its real artist it gets those lyrics, else it is looked for by the words read.

**New in 1.0.358.** All YouTube downloads (KaraFun, K.7, K.12, K.14 and K.15) also go through the web helpers at another internet address from 14:00 on: one computer per address, and when that one goes away another at that address takes over. The helper fetches yt-dlp itself, into a folder of its own. How far each location is in its day (450) is kept per part in `config\youtube_per_locatie.csv` and shown at M.4 on the board. Tasks for one web helper go before ordinary rounds. K.7 asks for the best sound; when YouTube has less than 100 kbps it tries at most two other uploads and keeps the best (`kbps` in `config\originelen_links.csv`).

**New in 1.0.357.** **K.7** only fetches songs that have lyrics: an instrumental is nothing for karaoke. C.15 looks the lyrics of that list up before all others; a song nobody looked up yet waits, and one without lyrics is not fetched (`no_lyrics` in `config\originelen_links.csv`). YouTube downloads are now counted exactly per location, also with three tasks downloading at once; when YouTube refuses an internet address, all downloads of that location rest for a while. Each part may now fill the day up to 450: what is kept for KaraFun (100), USDB (60) and carnival (60) is given to the others once that part is done, fetches nothing for an hour or has not begun by 04:00.

**New in 1.0.356.** Now only one computer per location really looks for lyrics: when two reached for the seat at the same moment, both thought they had it. The same mistake sometimes let computers skip their wait at a site.

**New in 1.0.355.** **K.7** fetches the songs of a list (`config\originelen_gezocht.txt`) from YouTube: a karaoke video first, else the original as mp3. It goes on by itself every night at 02:00 while songs are left, within what the other downloads of the day leave. **C.15** asks the lyrics sites at once instead of one after the other (still one that looks per location) and no longer takes the place of a test that keeps every computer at work. Before the large language model begins, that computer does its small tasks first.

**New in 1.0.354.** **C.22** hands out the next portion of rounds while the last one still goes on, so the slower computers keep having work too. **C.12** first reads the CDs that need it and leaves CDs at 100 per cent with a good reading alone. **C.15** holds the lyrics of every **medley** against the lines read: the text of another song goes, and for pieces that are not here it looks up which song they are.

**New in 1.0.353.** On more than a thousand CDs the reader took a white stripe beside the text for the outline of the letters, so the letters became black blobs and the CD was called "unreadable". That is mended, as are four lines on black tiles that were taken for one. Only those CDs are read again (**C.12**). **C.15** remembers which songs were looked up and goes on where it was after a restart. While **C.16** is held, **E.23** does not begin by itself either. Per location only one computer at a time looks for lyrics, so the sites no longer time out. The text of a **medley** is put together from the songs of that artist, by the lines read. For "Kinderliedjes" and "Minidisco" C.15 looks for who really sings the song; the words read must be in its lyrics. Pictures, notes and hashtags no longer count in an artist or title. A word the CD blanked with stars becomes the real word when a site has it, and arrows, dashes and the figures of a man or a woman before a line are no text.

**New in 1.0.352.** Rounds with much network traffic (reading videos) go to the computer of the storage first, then to those with a network cable, those on wifi and the web helpers last; the order is in `config\network_order.json`. A round waits ten minutes for each step at most. A helper reads the line in one go, so a computer on wifi no longer stands still for minutes between two rounds. Every message in the helper's window has the time before it, and C.15, C.19 and C.22 say in plain sentences what they do; the button says "own reader" and not a path. A proven word keeps no question mark inside ("Agai?n").

**New in 1.0.351.** What is fetched (language models, the models of the listeners, llama.cpp, word lists) is compared with the checksum of its source; a damaged file is taken away and fetched again. **C.16** no longer loads a model for a few words: those go along with 35B, and with next to nothing to ask C.16 rests for six hours while the computer does other work. The language of a song (**M.8**) is told over the whole song, without the maker's advertising. In **C.22** the lyrics are the truth when the screen writes the same word another way; only at a clear typing error in the lyrics the word read wins.

**New in 1.0.350.** **C.22** has every word still open read by the own reader and OpenOCR 2. When they agree the word is proven (99.96% right in the trial); if not, the reviewers get one more to choose from. What is at 100% is not read again. A test stopped by a network failure begins again after five minutes.

**New in 1.0.349.** E.34 and E.35 get harder words: a word of a video is cut out while it is sung and after that as well, in the very same place. A picture counts when PARSeq or RapidOCR reads it right, so the comparison is fair.

**New in 1.0.348.** PaddleOCR-VL reads along in E.34 again, on the computers that run the language model.

**New in 1.0.347.** A word the second reader read in pieces ("lig ht") counts as the whole word now. A letter the reading of the discs always takes for another (the i as "lsl" or "lll") is mended; when both readers then have the same real word it is proven, without a reviewer or the language model. Every open disc is gone over once more for it, 3000 a day. Put right as well: words called proven by a lyrics site that did not have the word ("whllte"), and learned rules that put pieces into the text ("I n"). E.34 and E.35 work with new pictures: the text beside them is as the picture has it, and the videos really take part.

**New in 1.0.346.** The helpers know the rounds of E.34 and E.35, and a reader that does not work no longer stops the others.

**New in 1.0.345.** E.34 and E.35 go before the long tests.

**New in 1.0.344.** Two trials to read pictures better: **E.34** has new text readers read the same words as the readers of now, and **E.35** teaches PARSeq on words of our own discs and videos; the program does not read otherwise by it yet. An open word of a disc or video counts as proven now when two listeners heard it in the same song. A helper where WhisperX does not start says so, instead of doing half the work. C.19 goes on counting after a restart. Kate 1.2.0: where the sound comes out and how much later, loud songs softer, and a look for a new version.

**New in 1.0.343.** Kate's database knows the karaoke versions C.19 made too.

**New in 1.0.342.** For a song that is there with and without its singer you choose in Kate (and a guest on his phone) which one; with a request you say what you want. Kate's site renews itself from now on: run the server script once more for that. C.15 looks up lyrics for the songs in `carnaval_2027` too, and gives lyrics that hung on a name of before to their song. One slow answer of the web site no longer counts as unreachable.

**New in 1.0.341.** Kate, the karaoke player, has become a program of her own for Windows: an installer without administrator rights, removed in one go. Her database is in the MariaDB of the server, with a copy on the storage every night. A network folder or another disk with ready videos can be used, and with a tick also for the stock. The explanation is with the parts.

**New in 1.0.340.** The large language model sometimes gave no words but nonsense for a while. That is seen now: the model is started again and those words are asked again. The index of the store is made in a process of its own and reads a result only once; because of it the window stood still for a moment every half hour. Songs without lyrics (C.19) get on every place the word most listeners heard. Work on the storage no longer waits until Pav has renewed its helper, and a task stops sooner when asked to.

**New in 1.0.339.** Kate, the karaoke player, with a database on the web server that keeps level with the program's; the explanation is with the parts. K.1 puts its finishing rounds ready in portions and keeps the lyrics and what was read outside the round: because of them the window sometimes stood still for five seconds and the memory grew. Taking in ten videos cost a minute because the folder with thousands of pictures on the storage was asked for again and again; that no longer happens.

**New in 1.0.338.** An answer of a helper that was just being written could stay unread, and the task then waited for it for ever. That no longer happens. When the lyrics are laid on the voice, long lines and medleys go in pieces, and the two aligners are no longer in the memory together. K.11 makes a Dutch version only when enough lines of the song are in the film, leaves out bands with the name of a film, and brings wrong copies to `_to_delete` in the root of the storage.

**New in 1.0.337.** The times of the songs heard are made anew, per line, word and syllable (E.33). Every listener turns out to have a lag of its own: Whisper puts a word almost a quarter of a second early, and the first word of a line more than half a second; murmel is a tenth late. That is learned now and taken off. The times others made take part too (USDB per syllable, LRCLIB per word or per line): what the listeners heard says whether it is the same recording, how far it is shifted and where a part is missing. The helpers also lay the lyrics on the voice alone. The times stand with the song and in `.timing.json`. Syllables within a word are divided as they are sung, in projects too.

Also: two artists under one name (the band The Cats and the musical) are split by title with `config\artiest_splitsen.txt`; an artist is Dutch only when most of his songs are; videos of other makers that were read completely count as 100%, their times beside them; videos that waited for lyrics are checked again once there are any; K.11 makes a Dutch version of KaraFun videos too, with times, and chooses the subtitle with the words that are sung.

**New in 1.0.336.** The memory watch on the helpers now counts what Windows puts on the disk too. When all programs together ask for more than twice the memory of the computer, the newest heavy round goes back in the line and nothing new begins. The reason: the Probook fell over three times on 24 and 25 December, with 58 GB asked on 16 GB.

**New in 1.0.335.** Whisper and Parakeet now say per word how sure they were, and that stays with the song. E.32 tries everything side by side on a fixed set of songs (two or more sites give the same lyrics, not everything heard well): single listeners, votes with and without those figures, only doubtful words replaced, unlikely words left out, the rule of the title, and the language model with and without the figures. With statistics: how reliable the figures themselves are, whether listeners make the same mistakes, and a margin with every difference. Words that sound like the title become the title (K.16, and C.19 for songs without lyrics). The text of K.16 is divided into lines better: learned from 177 songs and measured on 177 others, from 0.38 to 0.79 (1 = exactly as in the lyrics). C.21 no longer takes gigabytes of memory: texts of more than 2,500 words (Genius has whole books) do not count as lyrics. What is put aside is in one place from now on: `_to_delete` in the root of the storage (M.20 moves what was there already); helpers no longer have that folder. A song of `voorrang` whose text you put right goes with your text to `carnaval_mp3` after three hours; C.19 takes that text before every site and it is never replaced.

**New in 1.0.334.** Where a song stands is kept with the song in the database: when the program moves a file it keeps the new place, also when it goes to `_to_delete`. A file moved by hand is found again by M.5, by its name and size. In C.19 Parakeet listens only on computers with 10 GB of memory or more.

**New in 1.0.333.** When C: on the computer with the card has no room for the large language model (35B), the listeners' models move to the disk of the storage; the rounds read them there.

**New in 1.0.332.** A helper no longer runs full. It takes only a round there is memory for now, over all its lanes together; when the memory nearly runs out while it works, the newest heavy round goes back in the line and another computer does it. A new model that does not fit on the disk is refused. In both cases the reason is in the helper's window and in the log of the program. Beside the language model a computer opens no extra lanes any more, but for work on the storage. The round of C.16 is named after the model it uses (7B, 9B or 35B). E.25 asks no more of BuzzASR and mixed-nl: they filled computers of 16 GB completely; what they heard stays in the report.

**New in 1.0.331.** C.19 counts a word of the lyrics as sure when Whisper, Parakeet or murmel heard it on its place; when together they heard less than 30%, the lyrics are another song's. Without lyrics two of them must hear a word. Songs heard before get one more round with Parakeet alone, after the new songs. The computer with the card stays with C.16 while that runs; heavy rounds of other tests do not begin beside it. The large language model (35B) stands on the fastest disk with room, and stops after half an hour when it is too slow.

**New in 1.0.330.** In C.19 Parakeet listens beside Whisper and murmel, and what each heard is kept. The voice alone stays as an mp3 beside the song (folder `stem`), so a listener that joins later need not separate again. The counting is still the same.
A small measurement (E., at most 100 rounds waiting) goes before the long tests.

**New in 1.0.329.** C.15 leaves the loose carnival songs to C.18. C.21 first looks in the lyrics we have already. A lyrics round that waits for a site is no longer taken for one that hangs.
The loop that begins the tests is watched: an error is in the log and the line goes on, and when it stands still for more than 5 minutes the log says where.
Language model: a model of 12 GB or more stands on the fast disk of the storage's computer (D:, when 30 GB stay free there). When the large model answers no word at all it is too slow and the smaller one goes on. A song with priority goes to the model in pieces of 10 numbered lines.
A disc without a line that can be read is not read again at every pass (47 for C.3, 1487 in the collection). Complete discs of the collection are counted apart. Large listeners run one at a time on a computer with less than 28 GB. E.25 shows the combinations without the own songs too.

**New in 1.0.328.** The pace of the lyrics sites, per location: all computers behind one internet address share a pace per site. When a site refuses (or answers with an error three times in a row) it gets rest: the time it names, else the time that was enough before and a quarter more, the first time 15 minutes. Then one question to try; refused again is twice as long. The program also learns how many questions an hour go well and stays under it. Nobody waits for a site at rest; it gets its turn later. The times stand with the sites in the settings and per location in `nakijken\songteksten\sites_pace.csv`.
QQ Music answers again: the old search address gave errors only.
Discs at 100 % get the lyrics two sites agree on too (and their timing file); videos at 100 % stay as their screen shows them.
The loose mp3s (carnival, USDB, priority) are in the database, with what C.19 heard in them. C.19 no longer looks through the folders. A song we have as an mp3 only is no karaoke.

**New in 1.0.327.** Lyrics: a hit of any site counts only when its title and artist belong to the song asked (YouTube Music and QQ Music took their first hit, whatever it was called; songteksten.net did not look at the artist). YouTube Music gives lyrics without times now too. C.18 asks again for the lyrics that came from one such site alone and puts them away when no site has the song.
When two or more sites give the same text, it leads. Where they differ on a few words, the site that is right most often against what was read or heard leads. Everything not at 100 % yet (discs, videos) gets the word of that text there; what was read is kept. At every look at the answers (each half hour) up to 1000 discs and 1000 videos are done.
C.15 completes songs with lyrics of one site only with the other sites. A site that gave an error counted as asked and was never tried again; now it is, after a week. Songtexte.com is gone: it lets no programs in.
C.19 never hears a song twice; new lyrics are laid on what was heard. Songs with lyrics two sites agree on go first. C.21 first looks for the same title by another artist and keeps the lyrics only when they fit what was heard. The songs of USDB have their own text.
E.25 keeps what every listener heard and measures every combination of two or three listeners too, against the song's own lyrics and those of another song. Canary always gave 0 words through a fault.

**New in 1.0.326.** From a day of logs: the language model gets up to 25 minutes to start as long as it is loading (was 5; too short from a busy disk) and says why when it does not; when the model falls away the round ends and the words not answered are asked again later. A disc that cannot be read no longer counts as new after every start (C.3 then did 47 discs again). No more warnings on closing about a window that does not answer. The time on the board leaves out a pause for a priority song.
Learned from the reviewers: a reading error solved alike 10 times (was 20) is solved by the program itself; less sure patterns and letters taken for others count as a second vote beside an answer. What the language model often answers alike counts only where the reviewers never said otherwise. The rules are on this computer too (`config\learned_rules.json`). Once a day at most 500 open discs are gone over with the rules, by the computer of the storage.

**New in 1.0.325.** K.16 took a listener's round of the song for its own question to the language model and waited for it; no longer.

**New in 1.0.324.** K.16: the language model takes only its own answer (a late answer of a listener was taken for it and the text stayed as heard). Slow listeners still bring their text, after the corrected one and without holding other work up.

**New in 1.0.323.** The time of a test stays right when answers of before a restart are taken over in between, and an earlier run of a second no longer counts as an estimate. K.16 no longer waits for slow listeners: once four heard something the others get 10 minutes more. Asked again, only the listeners without a text yet listen.

**New in 1.0.322.** A song with priority (K.16) begins at once, also with three tests running. The time of a test no longer counts the answers that lay ready at the start as pace (C.19 said "1 min").

**New in 1.0.321.** Priority (K.16): when a run of C.16 is on the card it ends after the file it is at (what was asked is kept) and goes on later. The other helpers wait only while the song is listened to; after that only the computer with the card stays free. The language model gets what every listener heard, and the title as a hint: it is mostly sung in the song. murmel gets the words of the title too. A song asked again is listened to again when a listener is still missing. When you mended `<name>.txt` yourself, your version is kept as `<name> - vorige <date>.txt`. A test that says no time itself (such as C.19) gets one on the board from the pace measured over the last hours; the last pace is kept for after a restart. C.19 keeps the voice for the round of murmel, so that Demucs does not run twice. K.14 leaves out videos too long and live broadcasts before fetching, and keeps yt-dlp's error. When you mend `<name>.txt` of a priority song, `_meting.csv` says within ten minutes how many words each listener and the language model had right. When the storage is gone for a moment while answers are taken, the program tries again every five minutes, four times; after that it goes on in the next pass. M.19 removes once a day, on the computer of the storage, the FLAC separations (for good) of carnival songs at 100 percent of which the mp3, the karaoke version and the timing are there; when needed they are made again. E.23 starts after an update only when its own way of asking changed.

**New in 1.0.320.** Repairs of what went wrong on 24 December. Priority (K.16): the song's own question to the language model was left lying, so everything stood still; it goes along now, a helper's own small tasks too, and a listener no helper can run is left out after 10 minutes. When the program falls over the helpers go on by themselves after 20 minutes at most. The reviewers' answers: counted from one listing per folder and on the computer of the storage, no longer file by file over the network every 10 minutes. A test put in line is kept at a restart or an update. A helper has one key pair, in its own folder; a second one is put by. murmel uses a model by name: v5 (as C.19 always did), and E.25 and K.16 also listen with the newer v7 ("murmel7"). murmel's rounds go to every helper with access.

**New in 1.0.319.** Which answers of the reviewers are still to be taken, the computer of the storage (Pav) now looks up itself, on its own disk, without traffic on the network (task "settle_scan", M.18 on the board). Each file's name comes from the file's own name, no longer from its contents. Taking them therefore begins within minutes of a start instead of after three quarters of an hour.

**New in 1.0.318.** After murmel and the other parts moved into the helper's folder (1.0.317) they still looked for their packages in the old place ("No module named 'murmel_flash'"); now where they are. The daily test of the parts (M.17) works on the helpers now (it refused its task).

**New in 1.0.317.** The reviewers' answers for the CD collection are really taken now: the program looked for the disc only in karaokevideo\karaokecd, while 90,050 discs lie in kt_media\cd_collectie, and skipped them without a word. Now it looks there too (and in the register of files); a disc not found is counted and tried again later, and every 1000 files the progress is in the log. The ledger begins anew (nakijken_taak\_verwerkt_v2.json). A song of priority (K.16) makes every other round wait until it is done: every helper then takes only the urgent rounds, spread over who is there. The 35B model on Pav waits up to 15 minutes for the rounds beside it to end and enough memory to be free, instead of giving up at once. murmel: when Hugging Face says "no access", that helper no longer says it has murmel and takes no murmel rounds; it tries again after 6 hours or with a new key, and the log shows the real reason (without a token). A murmel round that gives nothing comes at most twice per song. Rounds of helpers by the web site no longer go back in line wrongly ("busy with something else"). C.19 goes on when an mp3 is gone meanwhile. BuzzASR and mixed-nl no longer load torchcodec. M.17: every helper tests its parts daily (04:30, and 10 minutes after the start); the overview per computer is in beheer\helper_onderdelen.md, with what the rounds of the last 3 days did. Parts like murmel lie on a helper in its own folder from now on (KaraokeToolHelper\parts). In the helper's window every block of a lane shows what the round uses (Demucs, Whisper, murmel, for example) and since when, and every message begins with its time. The helper is updated to 1.0.317.

**New in 1.0.316.** All the reviewers' work is taken at once. Every half hour the program takes the answers: of CDs and now of videos too (not first at K.1's next pass). What was taken is in nakijken_taak\_verwerkt.json, so a stop (C.9) no longer means all of it again; new answers are found with one listing per folder instead of a look-up per file over the network. A CD whose open words are no text (20 or more, half or more in glyphs the table does not know and half or more no word) no longer goes to review but into nakijken_taak\_onleesbaar.json. Cause: a font the table never learned, mostly because no lyrics fitted to learn it from (THM Karaoke most often).

**New in 1.0.315.** K.16: every listener of E.25 hears the song (Whisper, murmel, BuzzASR, mixed-nl, Parakeet and Canary, each a round before all others). Beside the song in kt_media\voorrang each listener has a text of its own: '<name> - whisper.txt', '<name> - parakeet.txt' and so on. A song done before can go in voorrang.txt again: then the texts per listener are added.

**New in 1.0.314.** K.16: when the 35B model does not fit beside what runs on the computer with the card, the 9B model corrects the text. A song already in kt_media\voorrang can be put in voorrang.txt again (by the name of its mp3): then it is neither downloaded nor heard again, only its text corrected again.

**New in 1.0.313.** K.16 - songs with priority: put a YouTube link or 'Artist - Title' in config\voorrang.txt (a line a song). The program looks every minute, fetches the song as mp3, has it heard (Whisper and murmel, before every other round) and has the 35B model correct the text heard; C.16 waits meanwhile. kt_media\voorrang gets the mp3, '<name> - gehoord.txt' and '<name>.txt' (for Notepad). What is done is in config\voorrang_gedaan.txt. K.14 no longer fetches songs that are ours already (karaoke in the library, carnaval_mp3 or usdb) and puts such songs from kt_media\carnaval_<year> aside to _to_delete\carnaval_<date>\al_aanwezig; K.14 also looks for this season's new songs of known artists (15 a time, also 'Topic' channels without 'carnaval' in the title). Helper 1.0.313.

**New in 1.0.312.** On the computer of the storage (Pav) the language models are kept on the storage's own disk (G:\kt_models\llm_cache) instead of on C:; what was on C: moves along the first time. Every day at 04:00 that computer backs up the originals to F:\kt_backup itself (cd_collectie, karaokevideo, karaokecd_read, karafun_read, carnaval_2027, video_clips); nothing is ever removed on F:, the log is in F:\kt_backup. The message "The computer stood still (asleep?)" only comes when the computer really slept, not when the helper was busy for a while. After the Haiku review, a word without a clear choice takes the lyrics. Helper 1.0.312.

**New in 1.0.311.** Downloads run at night at 02:00: the KaraFun download, K.11, K.14 and K.15 (what is not done: the next night). Downloads through helpers with another internet address at 14:00. yt-dlp is updated at every start of the program and of a helper, and at once after a download error (then that download is tried once more). Looking for newer versions of the models, ffmpeg, Python and the packages is no longer done by the program: that is a monthly task of Claude (new projects too). Gone from tools: migrate_b299, migrate_texts, rename_module, rename_identifiers, media_to_storage and check_updates (one-off, done). Helper 1.0.311.

**New in 1.0.310.** E.31: the newer Qwen models, Qwen3.6 35B-A3B (4-bit) and Qwen4 35B-A3B (3-bit, 31 GB in two parts), on E.29's set, on the computer with the card with nothing beside it; per group beside Qwen2.5 7B, Qwen3.5 9B and 35B. For Qwen4 the program first fetches a newer llama.cpp. The daily model check now also says when Qwen has a newer line than the program knows (log and config\model_updates.json); nothing is switched by itself.

**New in 1.0.309.** YouTube: at most 450 downloads a day per location (internet address), all kinds together: the KaraFun download, K.15 (USDB), K.14 (carnival), K.12, the originals (K.7) and the subtitles (K.9), and the helpers' downloads by their own address. In that order: KaraFun may go up to 450, USDB to 350, carnival to 290, the rest to 230 of the day. What does not fit comes the next day; an address that is full lets helpers elsewhere go on. The count is in config\youtube_day.json.

**New in 1.0.308.** C.16 on the card: a run goes for a number of words, about 2 hours of work at that model's pace (a few more to finish the last file); 2 hours is the goal, not a hard edge (only after 3 hours it stops anyway). The helper's window shows the model, the kind of words, the real number and how many files are still open, e.g. "35B (no lyrics) - words 371 of 2000 - 40.900 files still open"; C.16C too (model and words of the batch).

**New in 1.0.307.** K.15 (private, with the KaraFun download): the Dutch songs of USDB you do not have yet or not at 100%, downloaded from the YouTube video their timing belongs to (at most 60 a day, the rest the next day by itself). They go to kt_media\usdb with the UltraStar .txt and the timing in seconds (.usdb.json) beside them; C.19 listens to them too and uses USDB's text when there are no lyrics. Overview in logs\usdb_download_k15.csv. E.30 now reads USDB's YouTube link from the .txt right.

**New in 1.0.306.** C.16 on Pav: when a 9B run runs out of words before three quarters of its time, the program lets those words collect for 6 hours and the card runs 35B (no lyrics) meanwhile. Then 9B gets its turn again.

**New in 1.0.305.** C.16C on the processors: a computer gets no batch while rounds wait that it can take itself (such as C.19), and a batch gives way to other work only after 15 minutes at work (it used to load the model and give way at once, with 0 words). Web helpers get batches of about half an hour (at most 45 minutes) and keep what they answered after every file, so little is lost when they are switched off.

**New in 1.0.304.** The work folders of rounds in Temp (kt_alone_, kt_c19_, kt_jamendo_ etc.) are cleared: at every start of the helper and the program, empty kt_ folders older than 10 minutes and kt_ folders unchanged for 24 hours go; a folder in use stays. When clearing at a round's end fails (a file still held), it is tried again after 5 s. The log says how much went. Helper 1.0.304.

**New in 1.0.303.** E.30 (private, with Timed lyrics): UltraStar (USDB). You put your USDB name and password in the settings yourself (protected by Windows, never to the helpers). E.30 fetches USDB's list, looks up which of your songs (CDs, KaraFun, carnival) are there, fetches only their .txt and YouTube links (at most 500 a time, the fixed sets first) and measures USDB's word times against the fixed sets of C.13 and K.13. Overview in kt_data\usdb\usdb_overlap.csv.

**New in 1.0.302.** C.16 uses the Qwen models together, each where E.29 found it best: no lyrics Qwen3.5 35B-A3B, read word = lyrics word Qwen3.5 9B, else Qwen2.5 7B. On Pav's card runs of 2 hours, four times 9B then once 35B; with 35B Pav does nothing else and only with 8 GB free (else 9B). On the processors (C.16C): computers with 12 GB or more two batches of 9B then one of 7B, smaller ones 7B only. Every answer is kept per file at once; a file is done only when all its words were asked. C.16C batches give way only to work those computers can do themselves. After every C.19 run the program learns from all songs heard well: hallucination words (left out from then on), misheard word pairs and dialect words (config\heard_learned_nl.json). K.14: songs not in Dutch in carnaval_2027 go to nakijken when there are two or more of one artist; with one song only when the artist is not from the Netherlands or Belgium (MusicBrainz) and not in your carnival folders.

**New in 1.0.301.** A stop or "stop after the current" for every helper stays in the middle: a helper started later (a web helper too) takes no work; taken back, with Go on, or at a new start of the program it goes. Whole-song separations (C.19, C.20, E.25, E.27, E.28) go only to computers with 10 GB or more. A crash on a helper shows no Windows window any more (a failed round at once). A helper that gets the murmel key says murmel without a restart. In a pause the minutes count down and a new number can be typed (after 30 s quiet it goes to the helpers). C.16 waits in a pause instead of ending; C.16C goes to every helper without work. Helper 1.0.301.

**New in 1.0.300.** The computer with the card (Pav) is kept for C.16 only while C.16 runs; otherwise it does other work. A test asked again while its run just ends really begins again. The log says what became of every test asked.

**New in 1.0.299.** Pause: beside the stop buttons (row "program + helpers") the Pause button with the number of minutes (60 by default). Everything pauses: the program and every helper finish their round and take no new one; the result of that round stays on the computer and goes only when the pause is over, and nothing is kept in the store; no lane comes or goes, and the helpers stay open. After the time chosen everything goes on by itself, also when 'Go on' does not arrive; 'Go on' ends it sooner. From afar: commands\pause.json ({"minutes": 60}) and commands\resume.json; status.json says until when. Helper 1.0.299.

**New in 1.0.298.** E.27 uses the Transformers version Mini-Roformer needs; E.25, E.27 and E.28 no longer stop when one way fails; when the install beside the program fails, the result says what pip said. The murmel key is tried again at the next look for a helper where it went wrong.

**New in 1.0.297.** Tasks for one computer now also reach computers with a dash in their name (EDE-1PY1TM4, EDE-JS6X0J4, Ninkear-Freek, Ninkear-Nel); that is why EDE-1 never got the murmel key. Tasks to several computers no longer stop when the first two fail. Helper 1.0.297. New: E.29, the Qwen models together on a new set (E.23's set is kept).

**New in 1.0.296.** A helper no longer stops when the laptop cannot be reached for a moment; it waits and goes on. A helper update stops the helper only when the laptop can be reached; otherwise it goes on with the version it has. Every helper makes a key pair of its own, so the Hugging Face key (murmel) and the login reach web helpers too; helpers without murmel get the key again by themselves (at most once a day), and the log says per helper whether it worked. Extra lanes of web helpers the web site no longer knows no longer stand at 'busy'. A test put in line by start.json while the last test ends now begins as well. The helper writes down when the computer stood still (slept), with whether keep awake was on.

**New in 1.0.295.** Tests for the new models and versions of the update check: E.25 (Dutch listeners BuzzASR, whisper-large-v3-high-mixed-nl, Parakeet and Canary beside Whisper and murmel), E.26 (Qwen3.5 9B and 35B-A3B beside Qwen2.5 on E.23's set), E.27 (voice out on the processor with Demucs ONNX and Mini-Roformer) and E.28 (PyTorch 2.13 beside the program). E.3 also measures rapid3_medium (PP-OCRv6 medium). New models go in a folder of their own beside the program and run in a process of their own.

**New in 1.0.294.** Passing work to the web site for helpers starts anew when it hangs for over 10 minutes. A restart from afar can now come while tests run (restart.json with "now": true); the tests pause and go on afterwards.

**New in 1.0.293.** C.16 keeps going and keeps the card. K.12 gives a video up after 2 failed tries. The better karaoke version has no time limit but stops when nothing happens for half an hour. An update sets old program files aside. Lyrics of another performance count where they fit (the language model hears it). C.21 looks up the carnival songs' lyrics by what was heard, after C.19.

**New in 1.0.292.** K.12 no longer falls. The window stalls less. Listening (C.19/C.20) with Demucs; the karaoke version (music without the voice) lies beside every heard song in a folder karaoke. When nothing else waits (C.16 first), helpers with Roformer make a better karaoke version; the cleanest stays.

**New in 1.0.291.** C.19 hands out work at once (lays again only what changed); the carnival and video tests run in their own process; C.20 finds the discs without picture; C.16 on the processor stops when other work waits; a helper update tries a failed copy again.

**New in 1.0.290.** C.16 no longer stops when the storage drops out briefly. C.3's final pass no longer loses the files of a round a helper works on. E.17 can keep a computer for its script alone ("alone"). K.14 is in the settings, with its search terms. Dialect songs: their dialect words count as confirmed.

**New in 1.0.289.** K.14 fetches only carnival of here (no Brazilian, Spanish-language and the like); what was fetched already and is plainly from elsewhere goes to kt_media\\carnaval_<year>\\nakijken, listed in logs\\carnaval_youtube_nakijken.csv. In doubt a song stays.

**New in 1.0.288.** K.12 and K.14 (downloads from YouTube) begin at once beside the other tests instead of waiting in line.

**New in 1.0.287.** K.14 (private) searches YouTube once a week for songs and playlists with "carnaval <year>" and fetches the sound as mp3 of the highest quality into kt_media\\carnaval_<year>. That folder does not go to karaoke listening.

**New in 1.0.286.** Messages and Activity of the program and the helpers' messages go back to the newest lines after 5 minutes without scrolling. A new helper installation first clears what is left of an old one and installs Python 3.13 without asking (from python.org when winget fails). Helpers through the web site send their logs at every start and once a day (to logs\\helpers\\<computer>).

**New in 1.0.285.** C.16 starts asking at once: files answered before are passed without reading them again. The helper window also counts while passing them.

**New in 1.0.284.** C.20 listens to the videos V.1 read no text from and to the discs without picture (No Graphics), as C.19 does. Sung, it becomes a karaoke from the singing (discs come back from _to_delete to kt_media\\luisteren); not sung, it does not.

**New in 1.0.283.** Fewer messages that the window does not answer: M.15 finds discs without picture in the register instead of on the storage, and the order of the rounds is written anew only when it changed. A task for the graphics card never goes to an extra lane.

**New in 1.0.282.** E.24, the OCR proof: what splitting touching letters, the lyrics and the word list each add to reading discs from their letters.

**New in 1.0.281.** Settings now has "murmel (Hugging Face)": fill in your user name and an access token (kind read, from huggingface.co > Settings > Access Tokens); the program puts it here and sends it sealed to every helper.

**New in 1.0.280.** C.19 runs murmel again on a computer with access to it when it failed first, and counts every song again. Without (fitting) lyrics what Whisper hears is the text, sure where murmel hears it too. V.1 takes turns with C.18 and C.19.

**New in 1.0.279.** The numbers on the site are updated every hour again, also while the library still waits. An update no longer waits for the listing of the storage.

**New in 1.0.278.** C.19 lays heard words on the lyrics by their letters (dialect, a letter otherwise); lyrics that do not belong to the song are recognised. C.16 no longer waits for the extra lanes of Pav.

**New in 1.0.277.** The language model now also runs on Probook's processor (config\\llm_cpu.json), beside the other tests: 500 words first, then as many as fit in about 2 hours.

**New in 1.0.276.** C.16 finds its running task again after a restart. C.19 uses Roformer only on a computer with a card; on the processor the standard separation (Roformer took over two hours a song there). Songs without singing (instrumental) go to _to_delete: no text, no karaoke.

**New in 1.0.275.** The program itself only does rounds of its own test's kind (C.18 stopped because C.19 took its lyrics rounds).

**New in 1.0.274.** E.23 runs after an update only when the way of asking (or the test itself) changed.

**New in 1.0.273.** C.18 and C.19 take turns: the helpers listen to songs while the lyrics are fetched.

**New in 1.0.272.** C.19 runs beside C.18: first the songs with lyrics; a song whose lyrics were not looked for yet waits. An mp3 counts in the overviews only when C.19 heard 90 percent or more of its words sure (then to carnaval_read).

**New in 1.0.271.** The KaraFun tests (K.1, K.5, K.10, K.13) are in the private part; reading videos stays public. Per computer and lyrics site nakijken\songteksten\sites.csv says how the site answers.

**New in 1.0.270.** C.19 listens to the carnival songs: the voice apart with Roformer, heard by Whisper and murmel; every word of the lyrics both hear is sure. The songs with lyrics first.

**New in 1.0.269.** Dark mode, on by default (top of Settings; at the bottom of the helper). Every answer of C.16 carries its subversion (C.16.4). After every update E.23 runs first. New: V.1 reads the karaoke videos that are not KaraFun's, with the results per maker.

**New in 1.0.268.** C.16 asks only words not asked yet. Computers with 10 GB or more without a suitable card run the language model on the processor, in batches of about an hour, when there is nothing else to do. On computers with a card an extra lane comes while processor and card together stay under 133 percent. Artist names as most files write them (Tim McGraw). Discs without picture (No Graphics) go to _to_delete. New: C.18 for the carnival songs in carnaval_mp3.

**New in 1.0.267.** A lyrics site gets 60 seconds per song; when it hangs, it is skipped on that computer for half an hour. A song is searched for 5 minutes at most. C.3 and C.11 take turns. Each helper can open one extra lane for lyrics, even when the processor is busy.

**New in 1.0.266.** C.16 asks open words neutrally: the language model gets the word read and the lyrics word, without being told where they come from. A word is only settled without reviewers when the second reader read the same. All earlier answers are asked again.

**New in 1.0.265.** E.23 also measures the second reader as the gate and the neutral question together with that reader. E.18 only measures whether it is the same song and the language.

**New in 1.0.264.** A choice of the language model counts as one vote. A word is settled without reviewers when the second reader read the lyrics word too and what was read is no word, or when the language model chose what the second reader read. Words the language model alone had settled are open again (M.14). E.23 now also measures the neutral question and the word-list gate.

**New in 1.0.263.** E.23 measures both ways of asking the language model (rules per word and the lyrics corrector per line) on a fixed set of 185 real reading faults of discs at 100 %, per kind of fault and per sureness.

| C.21 | Carnival: lyrics by what was heard | After C.19: for songs with another song's lyrics (or none) looks up lyrics by stretches of what Whisper and murmel heard; lyrics that fit (also of another artist) count and C.19 lays the song again (nakijken\\carnaval\\lyrics_heard.json). |
| C.23 | Loose songs: Qwen listens along | After C.19: Qwen3-ASR hears the songs that are not sure yet, 25 at a time on the card of the computer of the storage, from the voice that was kept. What it hears counts as a fourth listener; then the words are laid and timed anew. When all is heard C.16 may use the card again (`"C.16.card"` in `config\held_tests.json`). |
| C.24 | The real name of a song | Finds songs that stand under names nearly alike (what was read of them decides), asks MusicBrainz for the real artist and title and lays that beside KaraFun, the toplists, LRCLIB and our own files: two sources have to agree. List: `nakijken\namen\echte_namen.csv`. Renames as many songs as `config\echte_namen.json` allows (`{"rename": 50}`), with all that goes by the name; back with `{"undo": "all"}` (the old names in `nakijken\namen\hernoemd.csv`). |
| C.26 | Versions to sing along with | For every song that came with its singer (loose songs, USDB, discs "with vocals"): keeps the voice (`stem`) and the karaoke version (`karaoke`) and makes one with soft singing (`soft`, the voice at 20%). The computer of the storage does it, what Kate can sing first; what is there is skipped. Starts by itself after C.19 and C.23. |
| C.25 | Fixed intros and outros of producers | Looks on the computer of the storage for the very same piece of sound at the beginning or the end of at least three different loose songs. List: `nakijken\carnaval\intros.csv`. Cuts as many songs as `config\intro.json` allows (`{"cut": 20}` or `"all"`; `"not"`: groups that stay), without encoding anew; the voice and the karaoke version too, and the times move along. The old file goes to `_to_delete\intros_<date>` in the root of the storage. |
| C.22 | Open words by two readers | Cuts out every open word of discs and videos and has it read by the own reader (E.35) and OpenOCR 2; alike = proven, if at least 99% of the known words read along are right. Fewest open words first. Report: `nakijken\ocr\c22.md`. |
| C.20 | Songs without text on the screen | Listens to videos with no text read and discs without picture (voice apart, Whisper and murmel); sung to the listening route, not sung stays aside (nakijken\\luisteren\\c20.csv). |
| E.24 | OCR proof | Reads 150 discs at 100 percent again from their letters, each time with one part left out (splitting touching letters, lyrics, word list), and counts the words and problem words right per way (nakijken\\ocr\\e24.json). |
| E.23 | Language model: two ways of asking measured | nakijken\llm\e23.json, e23.csv |
| E.25 | New Dutch listeners | BuzzASR/dutch, whisper-large-v3-high-mixed-nl, Parakeet TDT 0.6B v3 and Canary 1B v2 beside Whisper large-v3 and murmel, on own songs, originals and carnival songs (e25.json) |
| E.26 | Qwen3.5 beside Qwen2.5 | E.23's set asked of Qwen3.5 9B and 35B-A3B (nakijken\llm\e26_<model>.json) |
| E.27 | Voice out on the processor | Demucs, Demucs ONNX and Mini-BS-RoFormer-V2 on carnival songs: seconds, words in the music, lyrics in the voice (e27.json) |
| E.29 | Qwen models together | A new set (other discs than E.23, twice the words) asked of Qwen2.5 7B, Qwen3.5 9B and 35B-A3B: each alone, choice per group, vote, best possible (nakijken\llm\e29_<model>.json) |
| E.31 | Newer Qwen models | E.29's set asked of Qwen3.6 35B-A3B (4-bit) and Qwen4 35B-A3B (3-bit), on the computer with the card with nothing beside it, per group beside E.29's three models (nakijken\llm\e31_<model>.json) |
| E.32 | Listeners: how sure per word | A fixed set of songs with reliable lyrics; every way to use the certainty per word side by side, with and without the language model, with statistics. How many songs: `config\e32.json`. Report: `nakijken\luisteraars\e32.md`. |
| E.33 | Times of the songs heard | Learns how early or late every listener is, takes in the times of USDB and LRCLIB and has the helpers lay the lyrics on the voice. Learned: `config\timing_lags.json`. Report: `nakijken\timing\e33.md` and `e33.csv`. |
| E.34 | New readers on words of discs and videos | Cuts out words of which the text is certain and has them read by PARSeq, RapidOCR, OpenOCR 2, PaddleOCR-VL, GLM-OCR and the program's own reader. Changes nothing. Report: `nakijken\ocr\e34.md`. |
| E.35 | The own reader taught | A helper teaches PARSeq on the same pictures, without the fonts and videos E.34 tests with: 50 minutes a turn, at most 10 turns. Used nowhere yet. Report: `nakijken\ocr\e35.md`. |
| E.36 | Qwen3's aligner | Lays the words of songs somebody timed per word on the voice with MMS, WhisperX and Qwen3-ForcedAligner, per language (English, German, French, Spanish, Italian, Portuguese, and Dutch, which it does not know). Changes nothing. Report: `nakijken\timing\e36.md`. |
| E.28 | PyTorch 2.13 beside the program | Demucs and torchaudio with the PyTorch of now and with 2.13 (e28.json) |

**New in 1.0.262.** A test you stop on its own does not begin again after a restart, not even when it was asked again meanwhile.

**New in 1.0.261.** The language model gets the rules for an open word: it was read by OCR and may be wrong, the line decides, the word of the downloaded lyrics is probably right, another way to write it (ol' for all) keeps what was read, and never a misspelling. The lyrics' word and another spelling go straight to 100 %; a correction of its own counts as one vote. All earlier answers are asked again.

**New in 1.0.260.** After every round of C.16 the program takes the answers at once (or at the next start), also while C.3 runs; the discs in a round stay with C.3. C.16 no longer holds an update and does not count among the three tests at once. The helper window shows when the language model's task is ready. A test that counted through but goes on shows how many rounds still wait and are being worked on.

**New in 1.0.259.** Lyrics are looked up without the maker's mark ("[SC Karaoke]"); it used to be part of the query, so the sites did not find thousands of songs. M.13 moves what was kept to the right name once; the songs that were not found are asked again. Fetching tries more ways to ask (without "feat.", without what follows " - ", the title cut short) and remembers the name a song was found by.

**New in 1.0.258.** Songs no site has lyrics for are not sent to the helpers again for a week (C.3 and C.15). A test whose rounds are already in the queue goes on at once beside the other tests.

**New in 1.0.257.** A helper update does the trial separation with Roformer only when something of the separation changed; that saves 20 to 80 seconds per helper. C.16 shows the time left of its round and when all open words are done.

**New in 1.0.256.** With the tick "Keep awake" a helper stays awake through an update too: a process apart holds the computer awake until the new helper takes over. When the helpers have room beside their lyrics round (one per helper), the next test begins to fill it.

**New in 1.0.255.** The helpers through the web site, the command files and the YouTube links are public parts (folder `parts`). The colour reader, the measuring of the colour front and the learning of letters are generic for karaoke videos. C.16 waits up to half an hour for a helper with a graphics card. A command file `start.next.json` (or `start.json`) with `"from_version"` waits until the program runs that version, so tests start by themselves after an install. The export to GitHub never takes database files, logs or half-written files.

**New in 1.0.254.** C.17 has all helpers fetch the lyrics of sites not asked yet and keeps every version. The program measures each site monthly (M.12) and uses that when choosing the text. A word in doubt that another site has on its place counts as read.

**New in 1.0.253.** The language model runs on every helper with a fitting card (3.5 GB or more); the helper with the biggest card takes the task, and the model follows the card (7B, 14B or 32B).

**New in 1.0.252.** The language model stays on Pav between rounds (fetched again only when missing; cleared after 30 days unused). Each kind of task has its own colour in the helper window.

**New in 1.0.251.** C.16 works in rounds of 4,000 words (under the three hours a script may take); the helper window shows what the language model does.

**New in 1.0.250.** The program's computer takes light rounds itself beside the helpers (lyrics, reading and finishing discs), at low priority so the window stays quick.

**New in 1.0.249.** A helper kept for one task closes its extra lanes and starts them again only when it is free. The helper window shows what the language model does, and such a task has a colour of its own. Test E.22 measures whether the program can correct its timing from its own measurements.

**New in 1.0.248.** Test E.21 measures problem words by the text around them: aligning on the lyrics, repeats in the song and the same song elsewhere at 100 %.

**New in 1.0.247.** A disc read that cannot be kept on the storage waits and is kept later. A register with far fewer songs is not copied over the backup.

**New in 1.0.246.** When the storage does not answer well, the library (M.5) no longer takes files away. The register of before the night of 8 December is put back once (M.11). Titles the language model cut too much are undone.

**New in 1.0.245.** When the language model chooses the lyrics' word for an open word, that counts as two votes: the word is sure.

**New in 1.0.244.** The program starts C.16 itself every night around 02:00 (when it runs then).

**New in 1.0.243.** C.16 has the language model on Pav clean titles, give the language of songs in doubt, judge misspelt artists and vote on open words. Site lines such as "17 jaar geleden toegevoegd" go out of the lyrics.

**New in 1.0.242.** Test E.20 measures what else the language model on Pav can do: whether lyrics belong to the song, the language, misspelt artists, turned names, lines not sung, the chorus, cleaning titles and words that sound alike. Outcome in nakijken\llm\e20.json.

**New in 1.0.241.** Misspelt artist names are put together by the list looked over (config\artiest_tikfouten_nagekeken.txt: "ja" or "nee" per pair); artists put together wrongly are apart again; new names are checked as they come in. Doubtful ones go to nakijken\namen\typos_new.txt.

**New in 1.0.240.** E.19 now asks Word word by word in the song's language; E.18 and E.19 also measure without lyrics and count how often two ways agree and are right then. Pav is no longer kept reserved after E.18.

**New in 1.0.239.** The names looked over as turned round (config\omgedraaid.txt) are carried out; orchestra versions are under the real artist with "(orkestband)" after the title.

**New in 1.0.238.** An update waits for E.18, and after a restart E.18 sends no second task to Pav.

**New in 1.0.237.** E.19 measures help for problem words (Microsoft Word, a word list, a gap model). Songs with title and artist turned round are merged into the right song; doubtful ones are in nakijken\namen. Lyrics are also looked up with "The" added or left out and with the name turned round.

**New in 1.0.236.** Every line under Activity begins with its time. E.18 now measures a larger language model (7B) on Pav.

**New in 1.0.235.** Artists are under one name: names turned round ("Gaynor, Gloria"), with and without "The", and misspellings are merged (M.10; misspellings found are in config\artiest_aliassen.txt to look over). The web site shows no generic names such as Children or Christmas among the artists; index.php always shows the numbers, the management is at index.php?a=beheer. C.11's block also shows how many discs are left in all.

**New in 1.0.234.** A helper stays awake while it updates, also when "Slaapstand uit" is not ticked.

**New in 1.0.233.** E.18 also measures the language model on problem words and on wrongly split lines, with the speed per word and per line.

**New in 1.0.232.** Lyrics are written out whole ("chorus x2" becomes the chorus twice), also those already in the register (M.9). C.15 looks up lyrics for songs that have none. New CD results get the capitals rules at once. Helpers clear away what they no longer need.

**New in 1.0.231.** E.18 now finds the chosen lyrics; without this fix it measured nothing.

**New in 1.0.230.** E.18 measures a small language model on Pav's graphics card. During that test Pav does nothing else; afterwards it clears the model away.

**New in 1.0.229.** At the start, songs without a language get one from their read text or lyrics (M.8), only when it is clear.

**New in 1.0.228.** The program for the web helpers is small again: the register and the update zips no longer go along.

**New in 1.0.227.** When the new version cannot be put on the storage, it goes through the web site and the web helpers' rounds go on. A web helper looks for the laptop in the network only once an hour. Old copies of K.6 go to _to_delete after 7 days.

**New in 1.0.226.** The web server can now take the new password of the storage. Make the server files, run kt_server_setup.sh once more and click 'Save and connect again'.

**New in 1.0.225.** 'Stop after current rounds' is red while the stop holds, in the program and on the helpers (also when given with the button for everyone); another click takes it back. At a new start of the program an open stop for the helpers is taken back, so a helper not reached then does not get it later. After a stop the helpers start no extra lane.

**New in 1.0.224.** Settings has 'Logging in to the shares': fill in user and password (your Microsoft account) and choose 'Save and connect again'. The password is kept encrypted, goes into Windows' credential store, to the web server and sealed to every helper of the share. For this, make the server files once more and run kt_server_setup.sh again on the server.

**New in 1.0.223.** Without a code the web site shows the songs in numbers: totals, quality, languages, growth to 100%, the artists with the most songs and what runs now. No makers and no names of files or computers. The program sends the numbers every hour. For this, make the server files once more and put index.php on the server.

**New in 1.0.222.** Without a project the helpers now stand below the stop buttons, in the place of the sound clusters, only as many rows as fit there. They no longer run over the buttons.

**New in 1.0.221.** Without a chosen project the sound clusters block goes. The stop buttons get room and the helpers stand on more rows (at most 6), with wider blocks that show more. Back to the old window: put {"helpers_wide": false} in config\gui_layout.json. A helper shows its own version now (1.0.221). Rounds of a computer that has said nothing for 10 minutes (asleep or off) go back to the others.

**New in 1.0.220.** The last loose files per song are in the database now too: what K.6, K.1 and K.10 read per video, what C.8 read of a disc and the language of the CDs. M.6 brings them in once and puts the files aside. The daily copy of the database no longer goes through memory whole.

**New in 1.0.219.** What is kept of a song (CD readings, KaraFun finishes, lyrics) is in the database only now. The program, the helpers, Pav and the tests look there. At the first start M.6 brings the old files in one last time and then puts them aside in _to_delete. The .txt texts, the timing at 100% and the pictures stay files.

**New in 1.0.218.** The library is one database now (kt_songs.db): artists, songs, files, what was read of a file, lyrics, links and what happened to a file. At the first start M.6 brings the loose files in once (CD readings, KaraFun finishes, lyrics, counterparts, moves to 100 percent). The list library.csv went.

**New in 1.0.217.** A test no longer searches everything again at a (re)start. K.6 fixes its plan once and after a restart goes on at once with what is not done yet. The lists of KaraFun videos and CDs come from the library. The register keeps per CD and KaraFun video the program version that read it last.

**New in 1.0.216.** On a helper with a graphics card RapidOCR and PARSeq (K.6, C.11) read on the card: on Pav 2.25 times as fast. That lane takes the rounds for the card first. While the card works the processor stays under 70 percent: no extra lanes come, above 70 percent the newest stops after its round (temperature). E.16 went; measurements go with E.17. New helper version 1.0.216.

**New in 1.0.215.** The library (M.5): every song once in the register, with all its files as versions (100 percent, cdg, KaraFun, other video; mp3 later), whether it takes a background of our own, and its language (a Dutch artist counts as Dutch). The program updates it at once at every move to 100 percent and every download, and compares the folders on the storage at every start (by Pav). E.17 runs a script on a helper without a new version. M.2 checks whether the graphics card of a new helper is better suited.

**New in 1.0.214.** E.16 sees Pav's card also from an extra lane.

**New in 1.0.213.** E.16 tries Pav's card (GTX 1650) with onnxruntime-gpu 1.22.

**New in 1.0.212.** E.16 says which card Pav has and why the readers do not run on it (yet).

**New in 1.0.211.** E.16 measures whether K.6's text readers would be faster on Pav's graphics card. Nothing changes.

**New in 1.0.210.** C.14 never makes a small word a capital any more (the first time la, y and e in Spanish songs became LA, Y and E); the originals were put back and set right again.

**New in 1.0.209.** When YouTube refuses the laptop's internet address for the day (a day limit), the KaraFun download goes on through the helpers with another internet address - one helper per address at a time (M.4 on the board). Every day M.2 also looks whether the models of Hugging Face (Whisper etc.) have a newer version; that goes in the log, the program does not replace them by itself. An extra lane of a helper starts at once, without looking at the versions (new helper version 1.0.209).

**New in 1.0.208.** C.14: names of more words (New York) keep their capitals; songs in German stay as they are (nouns with a capital); I'ma and I’m count as I. At an update the helpers no longer copy the folders nakijken, updates, beheer and archief (new helper version).

**New in 1.0.207.** Two tasks for Pav at once no longer block each other. The first lane of Pav that is free takes the task (an extra lane too); the other lanes finish what they do and take nothing new. For this the helpers get a new version (1.0.207).

**New in 1.0.206.** C.14 checks the capitals of every song at 100 percent: a capital only at the start of a sentence, for I and for names in config\case_keep.txt; God and the words for him as they stand, but the same over the whole song. New songs at 100 percent get the same rules.

**New in 1.0.205.** Beside a test that went first the rest of the line goes on. A task for Pav: Pav takes nothing else until it began the task. Pav gets longer for it (30 minutes when away, 3 hours when busy).

**New in 1.0.204.** A test already waiting that is asked to go first moves to the front and keeps that after a restart.

**New in 1.0.203.** The KaraFun letters: the size of a font now goes by its small letters, and the measure lines the words up (a missed space made every word after it wrong). So the learning begins anew (glyphs3.json). K.6 first does the videos not at 100 percent; of videos at 100 percent it reads 8 lines instead of all. A test that went first keeps that after a restart.

**New in 1.0.202.** K.6 no longer copies the videos to the laptop first: the helpers read them on the storage. So 200 rounds stand ready instead of 20. Rounds of the K tests go before every other.

**New in 1.0.201.** The program clears up after itself (M.3, at the start and then every day). A command in `commands` disappears once carried out. Old updates (all but the 2 newest versions), logs older than 30 days and left-overs go to `_to_delete\clear_up_<date>`. K.6 takes its videos from the register and no longer searches the storage itself; Pav makes the listing of the videos.

**New in 1.0.200.** KaraFun letters: K.6 learns the letters per font (capitals and small letters apart, with their height and place on the line) and reads every line with them as well to measure how often that is right. Only when right on 99 percent of at least 500 words does it count as a third reader for K.1. K.13 no longer fixes an empty set.

**New in 1.0.199.** KaraFun: a word K.1 and a second reader (PARSeq or RapidOCR) read alike counts as confirmed. Pav gathers the CD lines for the comparison, only of the songs of the videos. The register says per video what holds it from 100 percent. K.13 is the fixed yardstick of 200 KaraFun videos. The folders of C:/Muziek now live in C:/Muziek/KaraokeTool (beheer, archief, nakijken, updates, web).

**New in 1.0.198.** The program keeps a register of the discs (data\kt_songs.db): where they are, double or not, read or why not, complete, language. C.11 looks only at what is new or changed and ticks off what happens; the daily recount is gone. At every close (also for an update) and every hour a copy goes to kt_media\_backup on the storage. An update waits for work that may not be broken off. commands\status.json says what runs now.

**New in 1.0.197.** A test that goes on after a restart no longer holds all its answers in memory (C.11 ran up to 23 GB on 2 December). A test that stopped because it heard nothing of the program for a while begins again. The program decides the order of the rounds for the helpers; new rules of handing out no longer need a new helper version. Actions (M.1, M.2) leave the board 10 minutes after they are done. C.13 fills the fixed set up once to 200.

**New in 1.0.196.** C.13 is the fixed yardstick: 200 CDs that fit their downloaded lyrics fully and whose every word has its time from the disc itself. The list is in config\vaste_set_cd.txt (taking a line out or adding one is fine). Every time C.13 runs, it measures the program against those fixed lines and times and writes a row per version in measures_c13.csv.

**New in 1.0.195.** A disc read is saved at once, also when the learning runs behind. The interim pass C.11T and the reading each get half of the helper lanes.

**New in 1.0.194.** The interim pass C.11T lets Pav look which discs were read and are complete. The list of the second reviewers is made apart (at most once an hour). The log says why discs are (again) to be read, and per portion how many readings failed.

**New in 1.0.193.** The interim pass C.11T hands out all its rounds right after a restart (no trial of 2 rounds).

**New in 1.0.192.** A silent test goes in the log only after a minute. When a helper cannot reach the store, the log names the path that helper looked at.

**New in 1.0.191.** The interim pass C.11T and the reading of C.11 get a helper in turn.

**New in 1.0.190.** Every 5 portions C.11 goes over the discs read with what was learned so far (C.11T, beside the reading, the helpers keep their work); the first time everything read already. At the end every disc not at 100 percent goes through the last pass once more, with all that was learned. The overview is in c11t.csv.

**New in 1.0.189.** Learning the glyphs of discs read happens beside the handing out; the helpers no longer wait for it.

**New in 1.0.188.** C.11 puts 200 rounds ready for the helpers instead of 60.

**New in 1.0.187.** C.11 remembers what is still to be read and goes on right away after a restart or update; after 24 hours the collection is counted anew. What Pav does for the program shows with its progress in the window. The helpers fetch the lyrics, also when only lyrics are missing, and the handing out goes on while their answers are kept. The web site no longer takes rounds that helpers at home are waiting for.

**New in 1.0.186.** The public copy for GitHub calls the laptop MainPC; the export no longer stops on it.

**New in 1.0.185.** The computer the storage hangs on (config\storage_host.json, Pav for instance) does the start of C.11 on its own disk; when it does not take it within ten minutes, the program does it itself. The helpers fetch the lyrics for reading the CDs.

**New in 1.0.184.** C.11 keeps the fingerprints of the discs, so its start no longer takes hours, and the board shows each step of the start.

**New in 1.0.183.** A test asked again during its run runs once more only when something new came after it began. A KaraFun video at 100% is finished by one test. C.11 begins in minutes instead of hours. The server mounts the storage again when it was away at the start (run the server's setup script once more).

**New in 1.0.182.** C.11 takes the next portion of 500 while the last rounds of the one before go out, so the line never runs dry. C.12 reads the CDs at 100% that were read with an older reader again. The copy to the storage (M.1) and the tools (M.2) show their progress on the board.

**New in 1.0.181.** K.1 takes lines of the colour reader only when it read the video about as well as K.1 (from K.10: 758 of the 790 gains stay, 111 of the 150 losses go); the times it always takes. The K.1 report says what the colour did.

**New in 1.0.180.** The copy to the storage (and with it the move) runs again; since 1.0.177 it fell over at once. A web site that refused the program for the helpers is tried again every hour.

**New in 1.0.179.** When the web site refuses the program for the helpers, it is not sent again and again.

**New in 1.0.178.** The program for the helpers goes on the web site once a version (through the site itself when it does not see it on the storage).

**New in 1.0.177.** K.12 stops looking for the day when YouTube says too much was asked; refused artists come first the next day. An artist of the discs counts as Dutch only from two Dutch discs. Videos YouTube never gives are not tried again by K.12 (config\nl_karaoke_geweigerd.txt). At its start K.10 removes every copy of a video no round needs now. The videos (KaraFun, CDs, what was read) and the small copies move to the storage: once all is there the same, the program works there and it goes here (config\storage_move.json; storage not reachable: again at the next start). The storage's user and password are in Settings, Storage (NAS).

**New in 1.0.176.** When a test says nothing for 20 seconds, its bar shows where in the code it is busy and for how long. K.10 says what it does and takes the measurements of before instead of measuring everything again.

**New in 1.0.175.** K.12 skips a search YouTube refuses (the reason in the log) and looks further; only when the key is refused does the looking stop for the day.

**New in 1.0.174.** A stop file can name tests (`{"tests": ["K.1"]}`): only those stop. Tests in `config\held_tests.json` are not started by the program itself (by hand they are). Helpers working through the web site update there, never give up and go back to the laptop once it is there. K.10 skips what it read already. K.12 also searches channels, Dutch artists and more terms, and says why videos were left.

**New in 1.0.173.** yt-dlp and ffmpeg are updated through winget once a day (program and helpers), their versions are in the log; a helper with older tools starts anew after its round. Before downloading from YouTube the program starts the PO-token server of bgutil when it is there.

**New in 1.0.172.** Big tests go in portions of 500 (C.3.1, C.3.2 ...) and put themselves in line again. New code can be made ready next to the program: tests that start afterwards run on it without starting the program anew; the installation proper follows when nothing runs.

**New in 1.0.171.** K.11: subtitles of the Disney films we have songs of (33 films, 133 songs) from OpenSubtitles, the Dutch spoken version first; the program starts it itself a day and a minute after the last time and learns how many downloads a day are allowed. New: K.12, Dutch karaoke from YouTube, against the text of our CDs. When the translation works, a copy goes to karaokevideo\vertaald under the Dutch title (or with (Nederlands) behind it). Settings > Translating: the OpenSubtitles key and the list of Dutch titles.

**New in 1.0.170.** C.3 fetches the lyrics of new discs four at a time and says in the log how far it is. C.11 counts only the discs of the collection towards a language folder.

**New in 1.0.169.** The CD collection on the storage (kt_media\cd_collectie) takes part: C.11 moves discs we have already (same size and content) to _dubbel, reads the new ones in portions (200 first) and puts languages other than English and Dutch from 10 songs in a folder of their own. Nothing is removed.

**New in 1.0.168.** KaraFun lines are now also found by their colours: per video the singing colour(s), when each line comes, is sung and goes. K.10 measures that against the lyrics and gives K.1 the right times of the lines and the lines the reading missed.

**New in 1.0.167.** A helper with 'no sleep' now also stays awake while it updates: the installation itself keeps the computer awake while it runs (four hours at most). KaraFun videos are read better: K.6 looks at a line first while it is still white and once more when it has been sung, reads the line's strip at twice the size too, measures how the colour runs through the line (word times for lines without a colour front), looks for missed lines where none stands and learns the letters. K.8 holds everything against the golden set; K.9 looks at the subtitles on YouTube. nakijken_per_video.csv lists the open words per video, the shortest first.

**New in 1.0.166.** A karaoke CD of the same song confirms the words of a KaraFun video it has at the same place in the line (read on the CD); such a word no longer counts as other than the lyrics. 3144 CDs of KaraFun songs were added.

**New in 1.0.165.** K.6 now also reads the videos not at 100% yet (only the lines with a word other than the lyrics); what PARSeq or rapid read on the screen decides that word when K.1 finishes. New action K.7 Fetch originals: looks up the original of the songs in config\originelen_gezocht.txt on YouTube (direct links in originelen_links.csv) and downloads the sound to the originelen folder, with an archive of its own.

**New in 1.0.164.** KaraFun videos: a line without a colour change gets the timing of the line (words shared over the time the line is shown, marked as line timing); lines of the lyrics the video does not show do not count when the video has no room for them. K.1 finishes everything again. Discs: a word PARSeq or rapid read in C.10 as the disc has it counts as read.

**New in 1.0.163.** A disc word one or two letters short of the lyrics' word at its place ("te" for "the", letters that touch) takes the lyrics' word, also when it was read exactly. C.9 puts the new reading of discs that stay complete in karaokecd_read (the old ones go to _to_delete); a text you changed yourself stays.

**New in 1.0.162.** Every helper on the network gets its own key on the web site (named after the computer), so like a web helper it can be seen and revoked on its own; the main program makes it. A last line shown again without colour no longer counts as the end screen.

**New in 1.0.161.** K.1 finishes every video again with the rules of 1.0.160.

**New in 1.0.160.** Videos: a chorus line shown again later is no longer left out as an 'echo' (only within 6 s of the same sung line); words split at a letter with an accent are joined; KaraFun lines at the top count beside those in the middle. Web helpers get the rounds in the same order as the helpers at home (the test begun first first), and more per web helper.

**New in 1.0.159.** Helpers update again (also through the web site): the installation looks for the helper version of the program, not the program version. A change that touches only the program is no update for the helpers.

**New in 1.0.158.** C.3, C.9, K.1 and K.5 run in a process of their own too. The small video copies of K.1 and E.3 go to the storage as well (`video_clips`), and helpers on the network read them there. Disc texts get capitals by the rules of a sentence (also discs in capitals), i/l/I mix-ups are put right (aii → all), count-downs and directions ("- - - -", "4 bar", "break") are no longer in the text. For videos the lyrics win a small difference (British/American too), the screen's apostrophe stays (evenin'). C.9 sends discs that are no longer complete back to be checked (karaokecd_read/sent_back_c9.csv).

**New in 1.0.157.** Tests of the queue (C.10, K.6, E.3, E.13, E.14, E.15) run in a process of their own (`python -m modules.test_child ... --test=C.10`), so the window always answers; their log lines are in the daily log with the test code in front. The karaoke videos, discs and KaraFun videos are copied to `kt_media` on the extra storage (new or changed only, nothing is ever removed there); helpers on the network read the discs and videos of C.3, C.10 and K.6 from there.

**New in 1.0.156.** Tests are finished in the order they began (within a test by weight). The program does no rounds itself while two or more helpers are there: the window first, then handing out. A silent helper leaves the view after half an hour. Web helpers get more rounds ready. A helper only goes to the web site after 15 minutes without the shared folder, and back only when the folder answered for 15 minutes. E.3 measures a fixed sample (40/30/40 videos).

**New in 1.0.155.** A helper silent for more than 3 hours is no longer reported and has no block any more; a helper away that long (off, asleep) lets its round go. Helpers only update when the helper itself changes (a helper version of its own); new tests need no update. K.6 looks at a line just after it appears and, when needed, at three later moments.

**New in 1.0.154.** E.3 now measures every video with a truth, and "together" too: rapid1, rapid3 and PARSeq read every picture and what two of them read alike counts. A helper's update window opens minimized. The helper window keeps its place and size (in window.json beside the helper) and comes back there after an update or restart, minimized when it was.

**New in 1.0.153.** PARSeq for videos too: rapid finds the lines, the program cuts a line into words at the gaps between the letters and PARSeq reads each word; rapid stays the second meter. E.3 measures this against the rapid readers; only then does it become the standard. New test K.6 reads the videos at 100% again with PARSeq and rapid; nothing changes.

**New in 1.0.152.** The discs are read with PARSeq, with rapid as the second meter: when they read a word otherwise, that word counts as unsure. The Windows text reader is gone. New test C.10 reads the discs at 100% again with PARSeq and rapid and counts per disc the doubtful words and the words where a twin disc got another answer; nothing changes. C.3 now also learns the letters from the reviewers' answers.

**New in 1.0.151.** The rounds go by weight: how long such a round takes on average, then how much memory it asks. The big computers (the faster half) take from the top, the heaviest they can; the small ones and the extra lanes from the bottom, the lightest first. A kind of round never done counts as the heaviest. No priority for CD or K.1 rounds and no share per test any more; only a check of a computer itself goes first on that computer. The window shows the helpers big to small.

**New in 1.0.150.** E.13 also measures PARSeq and the Windows text reader; new measurements E.14 (the same song at 100% as the check) and E.15 (CD letters learned from the answers). The order for the second review now goes by the words with only one answer.

**New in 1.0.149.** The program takes the reviewers' answers every half hour (not while C.3 or C.9 runs), without reading the disc again; a disc that is complete then goes to karaokecd_read. A helper stops a round whose test has ended.

**New in 1.0.148.** Test E.13 reads the words two reviewers chose alike again with every text reader, and shows whether readers together catch their own mistakes.

**New in 1.0.147.** Once one lane of a helper sees a new version, no lane takes work until it is installed. Helpers through the web site now start extra lanes too when there is room. On the web site's main page you make a users' link with a short code: whoever opens it can only install a helper (name, Windows or Linux, download). A new users' link ends the old one.

**New in 1.0.146.** Helpers through the web site fell over since 1.0.140; that is fixed. Start a stopped web helper once again.

**New in 1.0.145.** The tasks never get a whole text any more, only single words in doubt; a disc without lyrics is done when every word is proven (by the reviewers, or because the text reader read the same). Videos are read with the newest text reader (faster, better spaces). E.5 is gone. A helper that is removed says so itself, and the program clears it at once; a helper on Linux stopped by the system says so too.

**New in 1.0.144.** A helper not heard of for a week is lost: its data goes and it is no longer reported. When it comes back, it is simply there again. A helper through the web site only after three weeks; then the site revokes its key too. Installing it again from the site only sets a new key; the rest stays.

**New in 1.0.143.** A disc's word also counts as right when one reviewer chose what both the disc's letters and the text reader read: two separate readings of the disc itself plus a reviewer. W.1 is gone.

**New in 1.0.142.** The program lists the files reviewed once (`_tweede_volgorde.txt`), fewest open words first. The second reviewers work through that list from the top, so a disc or video reaches 100% as soon as possible.

**New in 1.0.141.** A word counts as right only when two reviewers chose the same, or one reviewer and a learned rule. Tasks 4 to 7 review a second time (folder answers_haiku2). E.7 does not measure with a video more than 10 seconds off (another version).

**New in 1.0.140.** A helper without anything it has the memory for takes a round anyway; when it fails, a bigger computer does it. Bigger helpers without work do such rounds twice at the end, spread out (every round once first). The memory a round asks follows the last rounds instead of the heaviest ever. C.3 leaves out discs without pictures ("No Graphics").

**New in 1.0.139.** A test that is done no longer clears folders another test still needs (E.7 stopped on "path not found" when C.8 was done).

**New in 1.0.138.** The answers of the second scheduled task (folder answers_haiku) count too. The window no longer stands still for seconds while the test board estimates a time or the status file is written. QQ Music is asked more calmly, and once more when it refuses.

**New in 1.0.137.** Beside the scheduled task, Codex (and later Copilot) can judge open words, each in a folder of its own in nakijken_taak (answers_codex, answers_copilot). The program takes their answers like the task's; a word they answer differently stays open.

**New in 1.0.136.** Two new lyrics sites: QQ Music and YouTube Music (switched on and off like any site in the settings). E.4 no longer asks all KaraFun videos, at most 300, and shows its progress; Kugou went (it found almost nothing). A helper takes work only with at least 7 GB of memory. The Linux installer is for a normal Linux computer (not a live CD): it checks memory and disk room first.

**New in 1.0.135.** On the web site, New helper now also offers Linux: you get a .sh file, started on the Linux computer with bash file.sh (it asks once for the sudo password for ffmpeg). Such a helper computes on the processor only, without Roformer, card or extra lanes, and starts by itself after a start of the computer. Removing it: bash ~/.local/share/KaraokeToolHelper/app/helper/install_helper.sh /remove. A helper installed from the web site revokes its key there when it is removed (on Windows too).

**New in 1.0.134.** The video reader only reads pictures that changed (E.11: the same lines, 17 percent fewer looks); test E.11 went. E.7 no longer makes a karaoke with the internet text and the video text together (it was worse than each alone). E.4 no longer asks Megalobiz, but asks Kugou, QQ Music and YouTube Music (no account). A round on a helper that ran out of memory or broke on the network is done again. C.8 only takes discs C.3 has read. What the scheduled task solves the same way often enough (at least 20 times, 99 percent the same choice), the program now does itself; it keeps count in nakijken_taak\learned.json.

**New in 1.0.133.** The way 'Roformer karaoke, three models together' went from 1.5.14: it crashed too often. Its rounds still waiting leave the line when 1.5.14 carries on. The computer check 1.5.18 runs the three models together on 15 seconds of sound only, so that trial stays short.

**New in 1.0.132.** The time of every round that comes in counts at once, also of a test that is not running now; after a helper's first round its second has an expected end. A helper that never did a kind of round gets the time the others took, and a kind nobody did yet the time of related rounds. Extra lanes on a helper no longer take heavy rounds (separations, whole songs), also not when the processor stays low because the graphics card does the work.

**New in 1.0.131.** A test that has made all its copies no longer waits for rounds that never come (K.1 stood still for hours that way). The chip of the main program now says per test how many rounds wait for a computer, how many are with which helper and how many the program does itself, or that the test still has to put new rounds out.

**New in 1.0.130.** The window stalls less often (the estimate and the tidying cost next to nothing now) and K.1 no longer reads whole videos on the main program. A line read in several pictures votes per word. The reader no longer learns corrections of words. On CDs a word that is not in the lyrics counts only when the text reader read the same at its place. New test K.5 holds the finished KaraFun videos against their lyrics again (faults per thousand words). The tests C.2 and E.12 went. Letters that stick together on a disc are taken apart with the loose letters of the same disc. Words still open after that go to the folder nakijken_taak (beside the program's folder): open holds per disc or video what there is to choose from, answers gets the choice of the scheduled task (or the chat); the program takes an answer only when it is one of the words offered or - on a disc - when the glyphs really spell it.

**New in 1.0.129.** A helper is shut out of a kind of round only after three faults in the same test (was one), for an hour (was three), and a helper that starts anew - after a change of its settings, say - is shut out of nothing. A file close.json in kt_work\commands makes the program finish its own round and close (before a Windows reboot); the tests go on at the next start.

**New in 1.0.128.** The program's own round that takes ten times its expected time (at least half an hour) goes back to the helpers; the log says where it stood. K.1 does not carry on a finishing run from before 1.0.126 (other rules) but begins a new one.

**New in 1.0.127.** The website for helpers gets only rounds a web helper there can do and weighs at most 40 new rounds a minute, so it no longer hangs when a test puts many rounds out at once. The log names the test that goes first when new work is found.

**New in 1.0.126.** 100 % is stricter: only against lyrics (a word list alone is no proof), and a word where the lyrics have another word is not confirmed (CDs and KaraFun videos). A KaraFun video at 100 % stays beside its text, timing and sound in karafun_read.

**New in 1.0.125.** On karaoke CDs two letters that touch ("tt", "th", "ft") form one glyph that was learned as one letter; discs stood at 100 % with "litle", "te" and "dow". Such a glyph, far wider than its letter, now counts as unknown and the word comes from the lyrics. A word a letter or two shorter than the lyrics' word at its place no longer counts as confirmed by a word list or other discs (KaraFun videos too). New test C.9 finishes every disc at 100 % again and registers it in karaokecd_read\nacontrole_c9.csv; nothing is moved.

**New in 1.0.124.** In the settings, group KaraFun download, the next and the last time are followed by what the last round brought: new placed, replaced by a better one, skipped (of which as a CD already and in another language) and failed. Doubles go only once a version is at 100 %: a second video or disc of a song stays beside the first as "(2)"; once one is at 100 % the worse ones go and a better one stays until it is at 100 % itself - only then does it replace. In videos a line without a colour front outside the part of the picture where the sung lines stand (credits, marks, words of a moving background), or that is only a singer's name, is no longer reported. Corrections the reader learned that are a real word in another language ("the" became "che") are no longer used.

**New in 1.0.123.** A test that goes on after an update keeps what it measured, but its rounds run the newest code from then on.

**New in 1.0.122.** E.10 measures murmel against Whisper on Dutch songs only; only the murmel rounds are bound to the computers with access, Whisper runs on every helper. A test a pause left goes on after the tests started next. A round that crashed on a small computer goes to a computer with more memory. When no computer is left for a kind of round for a while, the test waits until the shut-outs lapse.

**New in 1.0.121.** K.1 takes the text of the site that fits the video, also one that was dropped before, and looks a song without fitting lyrics up by its title and its own lines (covers, film songs, standards). The video reader finds the colour front back behind a moving background, only where the colour really goes through the line; a video without colour fronts gets the timing of its lines. C.3 counts the disc's marks and I/l words the lyrics confirm as read. A helper of the web site installs from the laptop, or else from the web site.

**New in 1.0.120.** C.3 learns its glyphs only from lyrics that fit the disc and counts a word once per disc; a song found by the disc's own lines counts only when the disc fits it. New statuses: `version` (fits 60-70%: another version) and `no_text` (discs "(No Graphics)"). The KaraFun song list is gone; the settings now have the group **KaraFun download** with a tick for every week and the button **Download now**. A round of a test that has ended no longer waits in the line.

**New in 1.0.119.** A KaraFun video with every word read, confirmed and timed counts as 100% also when the site's lyrics have more lines (verses KaraFun does not sing) - unless the video has room between its lines where those lines could have been (a screen not read).

**New in 1.0.118.** K.1 finishes again: the step that fetches the lyrics for the finishing fell over (twice on 5 November, after reading every video).

**New in 1.0.117.** Every round has the code of its test in its name (for example "#105 K.1 …"). A helper lane that falls silent while it had a round shows as a block in the window with the round and "silent since"; so you see what runs where. A round put back goes to the end of its test's list; when its answer comes after all, it leaves the list again. A round just taken is no longer put back as "silent". Only one helper runs on a computer: when a new one starts (after an update), the old one stops. With "No sleep" on, the computer also stays awake during an update of the helper (until two minutes after the installation, at most an hour).

**New in 1.0.116.** K.1 puts out only 200 reading rounds at a time instead of every video (7600). A helper lane that starts begins a round within a minute again; with thousands of waiting rounds every lane read them all over the network first (8 to 30 minutes). A test carried on after a restart hands its waiting rounds out again in portions.

**New in 1.0.115.** C.3 and K.1 survive an update or a close: the reading and the last pass go on with the code they began with, rounds already with the helpers simply go on, and the last pass of C.3 does not learn again after a restart. When a run is given up after all (measure again), all its waiting rounds leave the queue and the helpers stop its rounds at once; a round of a run that is over never comes back in the queue. After "Stop now" a helper starts no extra lanes any more.

**New in 1.0.114.** A round already answered no longer goes back in the queue; a second answer does not count. Every round put back is in the log with the reason. While no web helper is there, the web site rests: the program looks there only every 5 minutes. The helper window has a block per lane; an extra lane only while it works. The test blocks and messages name the run number (for example "K.1 #105"), and every test says what it does when it starts. The weekly KaraFun download takes the YouTube cookies from Firefox (or from `config\karafun_cookies.txt`) and looks at the start and every 2 hours whether it is due. E.10 also tests murmel on the Dutch songs in `karaokevideo\originelen`. The helper window has "No sleep": while the helper runs the computer does not go to sleep (the screen may still go off). The button "Connect again now" shows only while the helper waits because it cannot reach the main program or the web site.

**New in 1.0.113.** The window no longer stalls on the row of blocks. A stop through the command file stops every test, also those still waiting, and nothing goes on by itself at the next start. A helper starts extra lanes only when there are rounds it may do, and stops them when there is nothing left; 1.5.23 no longer makes rounds for extra lanes. A computer shut out of a kind of round may try again after 3 hours. K.1 hands out the videos it never read first. E.10 also tests murmel on own songs with a Dutch original (measured by the lyrics) and EDE takes part. When a karaoke CD finds no lyrics, the program also looks with artist and title the other way round and by the lines the CD itself shows. A word of a sung KaraFun line without a time of its own gets one between the words around it.

**New in 1.0.112.** With the High performance and Normal profiles the program separates every song in three ways (Roformer clean music, Demucs with clean music, Demucs). When a project has a karaoke version of its own, it also makes the voice by difference (original less karaoke). For the transcription it takes the voice in which Whisper hears most of the lyrics; for the karaoke from the original the music with the least voice and the fewest gaps. The log says what was chosen. This takes more time per song. A new test first runs 2 songs; when those give faults, it skips the rest. The helper blocks no longer run out of the window: when they do not fit, a block "+N" holds the rest in its tooltip. Rounds left lying silent go back to the queue sooner, also when a computer let a round meant only for itself hang once. A test stopped because the program closes goes on at the next start. K.2 is gone. 1.5.21 measures every step of putting right on its own, E.6 lets the program choose between the video and its own timing, and E.7 uses only the sung lines of a video.

**New in 1.0.111.** A new private part fetches new KaraFun videos from YouTube once a week and puts them straight into `karaokevideo\karafun` with the right name (see the private parts); then K.3 reads only those new videos. It is off until you switch it on. A KaraFun video at 100% keeps its sound as it was in the video (.m4a or .opus) instead of an mp3; "From 100%" and the CD videos read those too. LRCLIB is asked only once per song; when the site is busy, the program waits 30 seconds and asks again, and a song for which LRCLIB gave an error is asked again the next time. E.4 reports errors in one line per round.

**New in 1.0.110.** The blocks of the helpers and of the tests stay on one row and share its width; when the text does not fit it ends in "…" and the whole text is in the tooltip (hover). The status line under the buttons is gone and the stop buttons keep their height. A round only one computer may do that hung there twice counts as failed, so the test can go on.

**New in 1.0.108.** The blocks of the helpers (and of the tests) are all in sight again; they lay on top of each other when they appeared while their row was still hidden. A test that goes on after a restart takes back waiting rounds it no longer asks for (such as 1.5.21's KaraFun videos, now K.1's).

**New in 1.0.107.** K.1 (and C.3) now put words read right in steps against the lyrics: a word put right before in the same song gets the same correction at once (choruses); words read run together are split into the words that are most common (the lyrics, else the word list); one letter off, or it sounds like one word of the lyrics; and a stretch between words that do agree becomes the lyrics when it has as many words, the same letters without spaces or as many syllables. A split word shares the time it had. The lyrics of the sites vote per word: two sites against one win, and a word two sites have counts as confirmed too. K.1's report says per step how many words were put right so. 1.5.21 no longer takes the KaraFun videos (they are for K.1) and says how many lines are found after such putting right. A video that was moved or renamed is not read again: what was measured of it goes along (by the size and time of the file). When the program closes (also for an update), it stops at once instead of waiting for work that was still running; the tests go on at the next start. When it does not close anyway, the update ends it after three minutes. New: E.11 and E.12 (see the list of experiments).

**New in 1.0.106.** A helper lane that starts no longer removes the working folder of a round another lane of the same computer is still doing (on BarWin10 rounds fell over at the end because of it). A helper's log that is open on the laptop no longer holds up the update of the web site; it comes the next minute. The window reads the helpers beside itself and the test history only when it changed, so it no longer stands still for a moment.

**New in 1.0.105.** The program looks for new CDs and KaraFun videos two minutes after the start and when `config\new_files.flag` appears, beside the window (there is no hourly look any more); when the storage is slow or unreachable the window stays usable. **Plan update...** (beside "Update after current...") lets you choose when the version that lies ready is installed: after chosen tests (those that run or wait now), not before a moment, or only when no test runs at all; everything you tick must hold. Until then the program goes on as usual; afterwards it finishes its own round, installs and starts again, and the tests go on with the same run. A planned update can be cancelled in the same window. Whoever writes `install.json` by hand adds `"when": {"after_tests": ["1.5.21"], "from": "2026-11-04 06:00", "when_idle": true}`. The block per lane in the helper window shows the progress of the running round and the estimated time left ("45% · 3 min left"; past the estimate "99% · running over (+12 min)"); the lane name is the tooltip. An update needs only 1 GB of free disk space and is skipped (the helper starts again as it was) when there is less. A lock left by a cut-off installation no longer holds the helper once nothing happened for 20 minutes. A computer that stopped for an update and did not come back shows as a chip in the window ("waits for restart after update") and in the log after half an hour.

**New in 1.0.104.** The helper window has a **Try again now** button: the wait before the next try (address or web site) is cut short. A helper signs in at the end of its installation (name, computer, version, through the shared folder or the web site); the program logs which helpers signed in but said nothing and which went quiet for a while. A helper that is updating stays in the window. When a helper cannot reach the shared folder's installer it fetches it from the web site (`helper.py --web-update`), so a helper that works only through the web site can update when the local address is out of reach.

**Other computers can help** with every test. Share the folder that
holds KaraokeTool (for the owner `C:/Muziek` as `\\10.0.0.18\Tools`, with
permission to change), and on the other computer double-click
`install_helper.bat` in the `helper` folder of KaraokeTool on the share,
once. It installs everything on that computer - with an NVIDIA card the
versions that work on the card - puts **KaraokeTool helper** on the
desktop and starts it. Leave the window open: it waits until there is
work, and while a test runs it takes rounds, works them out and gives
them back. A computer with a working card does two rounds at once, one
on the card and one on the processor. Closing a helper is always fine:
its round goes back into the queue, and one that falls silent goes back
after five minutes. The helper keeps itself up to date: after every
round it looks whether the share has a newer version, stops, runs the
installer in a window of its own and starts again. When the laptop gets
another address, the helper finds it again by the laptop's name, its
last known addresses and at last by looking over its own network.

**The queue shares out by speed.** From the answers it knows how long
each computer takes for each kind of round. A slow computer leaves the
last rounds to a faster one when that one would be done sooner, and a
fast computer that is idle also does a round a slow one is still on,
when it would be done well before; the first good answer counts.

**This computer and the helpers.** The program hands out the rounds and
keeps the answers; it does a round itself only when no helper waits that
could do it. The last pass of reading the karaoke CDs (C.3) goes to the
helpers in rounds of twenty discs; this computer does none of those
while a helper is there, also when the helpers are busy with other
tests. Meanwhile this computer does take rounds of the other tests (K.1
for instance) when no helper waits for them. Without an own round this
computer says what it does instead, for instance "K.1: making copy 412
of 650" or "C.3: 2583 of 11120 rounds done, 402 handed out"; its chip
says it too. K.1 hands out its rounds while the copies of the videos are
still being made. A helper that stops neatly (stop, after the round, stop
before, update) says so in the log, with the time and the reason, and
goes from the window. A helper says how it stands every 45 seconds, also
while it looks for a round or is long on one, so it stays in sight. The
helper's window has **Remove after stopping**: ticked, the helper takes
itself off the computer once it stopped neatly (Stop now, Stop after this
round or Stop before); the tick stays after an update. Every helper looks
for the laptop first (also one installed from the web site: the laptop
says through the web site under which share it is found) and only goes
through the web site when the laptop is not there; when the laptop comes
back it goes over after its round. When you change the address of the main program in the helper, it goes to the new address after its round (at once when it is waiting), without a restart. Always give the laptop's shared folder as the address (for example `\\10.0.0.18\Tools\karaoketool`), not a folder on the helper itself. When nothing happens at the address (no rounds, no other computer in 10 minutes), the helper tries the web site too; after every round it looks at the address first again, and without a round at both every 5 minutes (the address first, then the web site). **Helpers through the web site** get the rounds with the least to send
per minute of work, and only as many as they can take soon; rounds with
much data (videos, large copies) stay for the helpers at home. When a
web helper is gone (stopped, or silent for a few minutes), its rounds go
straight back to the helpers at home.
**Ordinary work** uses the helpers too, where that is sooner
done: separating the voice from the music and rendering a video go to a
helper that waits and would be done well before this computer.

**The helper's window** shows per lane what it is doing (waiting, the
round it is on and how long it still takes, cooling down) and the lines
it writes. **Stop after the current round** lets every lane finish its
round and then ends the helper (click again to take it back); **Stop
now** gives the rounds back to the queue at once. Closing the window
asks which of the two. **Remove helper** stops the helper and takes it
off the computer (its folder, the shortcut, the downloaded models, and
ffmpeg and Python when the helper installed them itself).

**The helper's settings** (the small ⚙ button at the bottom left of its
window):

- **The main program's address...** - the KaraokeTool folder on the
  share the helper looks at, for instance `\\10.0.0.18\Tools\KaraokeTool`.
  Within one network the helper finds the laptop by itself; when the
  main program and the helper are in another network for a while, type
  or choose the address here. The helper remembers every address it was
  given, so switching back is a choice in the list. It counts from the
  helper's next look (within a minute).
- **Web site...** - only when the private part for the web site is
  installed: the site (choose one it knows, or a new one), its address
  and this helper's key, and **Sign in**, which asks the site whether it
  knows the key and keeps both. The helper keeps every site it used.
  Installing a helper from a site where one is there already takes the
  new site and keeps the old settings as a backup
  (`relay.json.backup_<moment>`); the old site stays in the list.

A card with less than 6 GB of memory gets one lane ("card or
processor") that separates on the card and does all other rounds on the
processor. `lanes.txt` in `%LOCALAPPDATA%\KaraokeToolHelper` can say
`gpu,cpu` or `cpu` to choose. On an NVIDIA card a lane takes no new round
above 80 °C, until it is below 70 °C. What a helper did is on the laptop
in `KaraokeTool\logs\helpers\<computer>`; logs older than 30 days go.

While a test runs, the top bar shows how long it will still take and at
what time it will be done, worked out over all computers taking part.

## Karaoke CDs and KaraFun videos

The karaoke CDs (CD+G: a `.cdg` with its `.mp3`) are in
`karaokevideo\karaokecd`, named `Artist - Title.cdg`. **C.3** reads every
disc letter by letter, fills in what it cannot read from the lyrics
found on the internet and from the dictionaries (also sung forms such as
"thinkin'"), and holds it against those lyrics. A disc read completely -
every word read or confirmed - gets a `.txt` and a `.timing.json` and
moves with its music to `C:/Muziek\karaokecd_read`. What is not certain
is listed in `cdg_text\controle\nakijken.csv`, with why. New discs are
found by themselves: the program looks two minutes after it starts,
and then only when `config\new_files.flag` appears (the file put there
after new discs or videos were placed; the program removes it), whether
`karaokecd` holds discs that were never read, and puts C.3 first in
line. The look happens beside the window. After a restart or an update the last pass of C.3 goes on with the
discs it had not finished; the rounds of the pass before leave the line.
The picture of a disc (and of a KaraFun video) is read only once; looking
again is only recognising the letters, and a disc read completely before
stays as it is. A word counts as read when the lyrics, a word list or
other discs confirm it; that includes held words written with dots
("ye...ah"), a word with punctuation or a quote stuck to it, censored
words with asterisks, two words written as one ("offkey" for "off key"),
British and American spelling, words written without their spaces that
stand apart in the lyrics, and a typo on the disc itself (one letter,
only when every letter of the word is certain). When a letter of the disc
keeps standing for something else than the lyrics need (a joined "th"
read as "tbh"), the program learns that disc by disc and reads it right
everywhere from then on. When it finds no lyrics it also asks without
what stands between brackets ("(Live)", "(Radio Version)"), with the
first artist only and with "The" in front or behind. To do everything again (a final state), tick "Measure
again". For K.1 "Measure again" means: the newest text reader looks again
at the stretches of every video where the letters were unsure - not at
the whole video.

**K.1** does the same for the KaraFun videos in `karaokevideo\karafun`:
it reads the text off the picture, with the times of the words, and
holds it against the lyrics. Of a video read completely only the sound
is kept, as an `.mp3` (copied when it is mp3 already, otherwise at the
highest rate), with a `.txt` and a `.timing.json`, in
`C:/Muziek\karafun_read`. The video itself goes to
`_to_delete\karafun_read_videos`; `karafun_read\read.json` remembers it
(hash, size, picture and sound), so the same file is not read again.
Since 1.0.151 no test's rounds go first: every round has its weight (see
Helpers).

**C.7** makes the tags of the music the same everywhere: only artist,
title and version, as the file name gives them (`Artist (with vocals) -
Title (Version).mp3` gives artist "Artist", title "Title" and version
"with vocals, Version"). Album, genre, comments, pictures and the rest
go; the sound itself is copied as it is. The readings of the discs get
the same artist, title and version.

The names follow a few rules: `Artist - Title`; "Surname, First name"
becomes "First name Surname", but "Beatles, The" stays for an artist
(for a title, "The" goes in front: "The House Of The Rising Sun");
versions stand between brackets after the artist - "(with vocals)",
"(with backing vocals)", "(duet)" - or after the title. Two names of one
song with the same content are one disc too many; with other content
the larger disc stays.

## Karaoke CDs to videos

**2.7. Karaoke CDs to videos...** (the last button in the row on tab 2) makes videos of
the karaoke CDs for a person, each with his own settings. The window:

- **For:** the person (a profile). **New...** makes one (with the
  settings of the one shown as a start), **Rename...** and **Remove**
  speak for themselves; removing a person leaves his videos where they
  are.
- **This person's settings:** the background (one of the stored
  backgrounds, or none), the font (or as the video settings), the
  letter colours - before, sung, after and the background colour; empty
  is as the video settings, **Defaults** empties them - the letters
  (smooth, or xBR: crisper), the quality and the output folder.
- **Quality:** fast (960x540, 25 frames/s), normal (1280x720, 50
  frames/s) or best (1920x1080, 50 frames/s, slower). Below it the
  window says how many videos it will make and about how long that takes
  with the computers there are, measured from earlier videos of that
  quality.
- **What to make:**
  - **Update** - new songs are added, and a video of a song for which a
    better source came since is made again: a disc read completely
    replaces a video made straight from the disc.
  - **Rework** - everything made with other settings (another
    background, letters or colours) is made again, besides the update.
    That may take long.
  - **Chosen songs** - only the songs ticked in the list (search above
    it).

Per song the best source counts: our way from a disc read completely
(our letters, our sweep, the singers' colours, from its timing), our way
from a KaraFun video read completely, or else straight from the picture
of the disc in our colours.

**Per customer on the storage.** Without a chosen output folder a
customer's videos go to `KaraokeTool_klanten\<name>` on the storage
(beside `KT_overflow`), so this computer does not fill up; when the
storage is not there, to `karaokecd\cdg_videos\<name>`. Per customer the program keeps in `made.json`
in his folder which video was made from which source, with which
settings and when; the window shows the count ("For ...: 120 videos
made (90 from the disc, 30 our way) ... New: 5, to improve: 12").
The same folder holds the **catalogue** (`catalogus.json` and
`catalogus.csv`, opened in Excel with `;`): per video that is there the
artist, title, version, language, duet, duration, source, quality, file
name and when made. It is for lists for the customer and later a
player; it is updated after every video made.

A video straight from the disc gets our own intro (title, artist, the
singers' colours) over the disc's title screen and the maker's logo.
Where that intro ends is kept per disc in
`karaokecd\cdg_text\intro.json` (`intro_end`, in seconds, beside the
first and last sung line). When it is wrong for a disc, change
`intro_end` there and add `"fixed": true`: then that value is used.

The helpers make the videos; the run waits beside the tests that run
(it goes first in line) or starts at once when nothing runs.

## Text notation (karaoke_text.txt)

- **One logical sentence per line.** Never break lines arbitrarily.
- **Blank line** = section break (block).
- `# comment` (e.g. `# Intro`, `# Verse 2`): not sung, not shown.
- **Crowd** (the audience sings along): colours white → red → grey.
  - As a block:

        [crowd]
        La-la-la...
        Hey...
        [/crowd]

  - Inline (mid-sentence): `G Z R, G Z R [crowd]Waertje![/crowd]`
    remains one sentence; only that fragment ("Waertje!") turns red in
    the video, the rest stays green. A `[pause]` in front of it keeps
    the ordinary colour.
  - A line that is entirely `[crowd]...[/crowd]` counts as a normal line
    in the sentence linking as soon as the number of karaoke lines in
    the block (crowd included) exactly matches the number of lines of
    the original lyrics - it then links one-to-one to its counterpart
    (say, a parody chorus in the place of the original chorus). If the
    counts do not match, it falls back to a short "shout" slot after the
    previous sentence and, for orientation, is mirrored into the
    original-lyrics track in the waveform editor (2.3. Edit timing
    (waveform)) with a dotted red border and the label "[crowd]", so it
    stays clear that this is not real original text.
- **Simultaneous backing vocals** (`[bg]...[/bg]`): for a second voice
  that sounds *at the same time* as the previous line - a backing vocal
  singing "Tonight, tonight" while the lead vocal carries on, often
  written in brackets in the lyrics, e.g. "Sunday, Bloody Sunday
  (Tonight, tonight)". Works in `lyrics.txt` (original) as well as in
  `karaoke_text.txt` (karaoke), independently of each other.
  - As a block:

        [bg]
        Tonight, tonight
        [/bg]

  - Or attached to a single line: `[bg]Tonight, tonight[/bg]`.
  - A `[bg]` line gets no slot of its own in the sentence linking (it
    does not count towards the number of lines per block) but takes the
    same time slot as the preceding line, and by default it is neither
    shown in "2.2. Refine timing" nor rendered (just like a disabled
    line) - the text does help Whisper's recognition and the
    hallucination check. If you do want it shown or rendered, switch
    that on per line in the timing editor.
- **`[pause]`** (or `[pauze]`): marks a sung pause inside a single
  logical sentence. The sentence stays one whole in the render, but for
  placement and timing it counts as two parts with a slot of its own for
  the pause. At that point in the video, dots appear that light up one
  by one during the pause (on the average beat). Works inside a
  `[crowd]` block too.
- **Stress** *(optional; button "2.1. Edit stress" on the video tab)*:
  every word automatically gets its stress on the first syllable. If
  that is wrong, click the right syllable; click the marked one again to
  remove the stress. The stressed syllable gets a subtle accent in the
  video. Skip this step and the automatic stress applies throughout.

## The editors

Four windows do the handwork. They look alike, but they **treat closing
differently** - that is the first thing to remember:

| Window | "Close" (and Esc) |
| --- | --- |
| 1.2. Couple words | saves |
| 2.1. Edit stress | saves |
| 2.3. Edit timing (waveform) | discards unsaved work |
| Edit damping | discards unsaved work |

### 1.2. Couple words

The words Whisper heard are on top, the original lyrics underneath.
Click a word above and one below to link them; click a line to remove
it. Click the same word again to drop the selection. If a word sits
inside a merged block, your click lands on the word you are actually
pointing at (the dotted lines within the block show the word
boundaries) and a click on the link releases the whole group.

The colours are given as a **legend** above the rows, with the rest of
the explanation. The line between two words is green for a high
similarity, orange for a middling one, red for a low one, and **blue
when you drew it yourself**. Only those manual links are kept; the
automatic ones are recomputed every time. A border around a word means:

- **dotted orange** - skipped filler word;
- **dotted pink/red** - no match found;
- **dotted purple** - filtered out as a hallucination;
- **dotted grey-blue** - Whisper heard nothing here (a gap in the
  transcription);
- **dotted blue-green** - not linked, but timed on the vocal track: the
  tool measured its position from the vocal energy.

A **struck-through** word in the top row is a detected word that has
been filtered out. You are free to link it by hand anyway if it turns
out to be right.

Two boxes in the legend are buttons: **"filtered out as a
hallucination"** and **"skipped filler word"**. Select a word and click
one of them to mark it as such yourself - hallucination on the top row
(what Whisper found), filler word on the bottom one (the lyrics). The
word joins the list for the language of this song, so every later song
in that language benefits; clicking again takes it off. The other three
markings are measurements and are there for explanation only.

**Cut** splits the selected word in two, **Merge** glues it to its
right-hand neighbour. Both work on the top row as well as the bottom
one. Saving invalidates the sentence linking, the timing and the video;
cutting or merging in the lyrics also invalidates the saved stresses and
the manual line timings, because the words get renumbered.

**"Listen again..."** takes every place where the link is missing or
weak and tries again, aimed at that place only. What is linked well and
everything you linked by hand stays exactly as it is - those words are
the anchors that decide where a place begins and ends and which lyrics
belong in it. Per place the tool makes up to three candidates: Whisper
on only that stretch of the vocal track, with the lines that belong
there as a hint; the known lyrics laid straight onto the singing by the
aligner; and one that lays the lyrics on the sung stretches itself, with
the pauses as line boundaries - for sounds like "jalala" that the
aligner cannot follow. The vocal track then judges them: do the words
lie on real singing, how much of the singing of the place do they take
up, does their number of syllables match the onsets it can hear, and did
Whisper really hear the words or only read back its hint. A candidate
that squeezes a line - more syllables per second than anyone sings - or
that makes a line far shorter or longer than the same line elsewhere is
not offered at all; the log says which one and why. A window follows
with one row per place, the best candidate chosen and ticked; untick
what you do not want or choose another candidate, and press **"Take"**.
What you do not take stays as it is and comes up again the next time
you press the button. After taking something over, the sentence linking
and the timing have to be made again; your hand-made links stay on
their word. Words that came in this way have their own colour in the
top row: **lilac** for heard again, **sand** for laid on the singing.
Below the new places the window lists what you took over before, each
with its own tick; **"Clear the ticked earlier stretches"** takes out
only what you ticked, and Whisper's own words come back there. Hover
over a candidate to see how its score came about. **Stop** while it
listens changes nothing.

What it needs: the vocal track (Demucs, step 1.1 with vocal separation
on) - without it the button says so and does nothing. The aligner
candidate also needs forced alignment switched on in the settings, the
aligner (whisperx) installed, and a known song language (not "auto");
without those, only Whisper's answer is offered.

Step 1.1 already does part of this by itself for a song transcribed for
the first time: where the singing runs on for more than thirty seconds
without a pause, the cut-up listening uses short pieces of about twelve
seconds, and a stretch of five seconds or more of measured singing that
is still unheard gets the lyrics that belong there laid onto it by the
aligner, marked as aligned rather than heard. A project that was
transcribed before keeps the old way; for such a project "Listen
again..." is the way.

### 2.1. Edit stress

Click the syllable that carries the stress; click the marked one again
to remove it. One stress per word. The original lines sit beside the
karaoke lines, so the stress of the parody can be placed on that of the
original. Saving redistributes the best-effort line duration on the
basis of the stresses.

### 2.3. Edit timing (waveform)

Five tracks stacked up: the waveform of the **original**, the
**original lyrics**, the waveform of the **karaoke**, the **karaoke
lines** and the **vocal track**. The original and the vocal track are
projected onto the karaoke timeline, so the peaks line up vertically
even when the tempo differs.

- **Clicking in a waveform, on the time bar or in the vocal track** puts
  the playhead there and leaves a permanent grey tick behind to align
  against. Playback keeps running.
- **Dragging in the middle of a block** shifts the line; its start
  **snaps to the playhead** when that is close by.
- **Dragging an edge** (the cursor turns into ↔) stretches or shrinks.
  A line never gets shorter than 0.2 s and never collides with another
  line; crowd lines may overlap, and overlapping a disabled line is
  allowed too.
- Drag an **original sentence** and the karaoke lines linked to it move
  along. It works the other way round as well: a karaoke line that is
  linked one-to-one is mirrored in the original track.
- **View: Blocks / Sentences / Words / Syllables.** In *Blocks* you drag
  a whole block at once (the lines inside scale with it), in
  *Sentences* a single line. In *Words* you drag or stretch one word and
  in *Syllables* one syllable: only its own letters scale along, the
  rest of the line stays where it is, so a pause between two words is
  simply dragged open. The first and the last word are the edges of the
  sentence and follow the same rules as in *Sentences*.
- In *Words* a line under the words shows which words make one
  sentence, and in *Syllables* a line under the syllables shows which
  make one word. A crowd word inside a sentence is red in both views.
- **Linked blocks follow**, a tick box, on by default: move or stretch a
  sentence, a word or a syllable inside a block, and the same one in the
  linked blocks moves the same way. Moving a whole block (the *Blocks*
  view) stays per block. Where the change does not fit, that linked
  block is left as it was, and a message under the editor says which
  block.
- **Line off/on** disables the selected line (or block, or word): it
  turns grey, gets a mark in front of it and stays out of the render.
  Switching it back on makes room among its neighbours by itself.
- **The original's own word timing** (in *Words*): drag a word in the
  original lane to move it, or its edge to stretch it, between its
  neighbours - on the original's own clock, the karaoke lines stay
  where they are. **Save original word timing** keeps these words apart
  in `timing_original.json`, beside the karaoke text's `timing.json`:
  for tests, and for a karaoke video of the original (2.4. Make video
  with the original lyrics uses it when it is there). A sentence you
  did not touch keeps its words spread evenly.
- **Fetch back from original** marks the selected sentence - or, in
  *Words* and *Syllables*, the selected word - see below at "Fetch back
  from original (2.3)". A marked sentence wins over its single words.
- **Reset original timing** throws away the manual corrections on the
  original track and rebuilds the linking. Careful: it resets the
  karaoke lines too.
- **Save (timing.json)** saves the lines plus only those original
  sentences that changed. **Close does not save.**

### Edit damping

Reachable from tab 1 as soon as "1.1. Detect words" has run. Red blocks
damp a stretch of karaoke; the green blocks (**"Restore from
original"**) do the opposite - there the matching stretch of the
original is laid over the karaoke. That is meant for material Demucs
removed while it should have stayed. Blue blocks are the same, but
marked in the timing editor. Click in the waveform to place the
playhead, drag a block or its edge, and **Remove** removes the selected
block. No block lies over another. While playing you hear straight away
what the blocks do, also before saving. **Save and apply** applies
everything and exports again; **Close does not save.**

## Which songs work well?

The tool leans on what Whisper makes of the vocal track. A single voice
singing intelligibly gives the best linking. Songs get difficult when a
backing choir sings something *else* at the same time, when there are
many short shouts in a row, or when an outro repeats nearly the same
line six or seven times. Whisper often writes nothing down there, or it
gets stuck and repeats one word dozens of times.

You can spot it in the linking editor: many words with the blue-green
border (timed but not linked) or the pink border (no match), usually
towards the end of the song. The tool places those lines on the vocal
energy, but the placement is then an estimate, and the waveform editor
is your tool. The start and the middle of the song are usually accurate
to a fraction of a second.

When a second voice really does overlap, help it along with `[bg]` (see
Text notation). For a tightly sung song with a single voice you usually
need to do nothing.

## Choices and settings

Settings apply to the whole app (not per project), apart from the titles
and the artist - those belong to the song and live on tab 1.

- **Way of working (for new projects):** one choice instead of a row of
  model settings. **High performance (default)** uses the best models
  and every listening path that measured as a gain and takes the most
  time. **Normal** uses somewhat faster models and fewer paths. **Quick
  and dirty** uses the fastest models and only the best-tested path. The
  choice only applies to new projects: a project follows it until its
  first step and keeps it from then on. Below the choice it says
  whether the Roformer environment is installed.
- **Parallel detection:** original and karaoke at the same time (faster,
  more memory; falls back to one at a time).
- **Vocal-track analysis** (part of High performance and Normal): it uses
  the separated vocal track to lengthen sustained notes, to place
  "na-na" lines that were not transcribed on their energy pulses, to
  give lyrics words that exact matching skipped a timing after all, and
  to put an estimated line start on the vocal onset where it belongs.
- **The song's rhythm:** where a song is sung tightly, the tool measures
  for itself how long a line takes and how long a repeated sentence
  ought to be, so a chorus that comes round four times stays the same
  length everywhere. There is nothing for you to set.
- **Diagnostics (local only):** writes the transcription history and
  `timing_diagnostiek.txt` to `output/<title>/diagnostiek/`. Nothing is
  sent anywhere.
- **Kept versions of your own work:** `timing.json`,
  `timing_auto.json` and `project.json` are copied before they are
  overwritten, into `output/<title>/settings/history/`, named after the
  moment they were replaced; the last ten of each are kept. If a run has
  made a mess of a timing, close the program, copy the file you want out
  of `history/` over the original and start again.
- **Cache:** "Clear cache on start and exit" is off by default, and that
  is deliberate - without a transcription in the cache the timing falls
  back to even distribution. **Clear now** clears it once, for **all**
  projects.
- **Output folder:** where the project folders end up; a network
  location (UNC) is allowed too. When you change it, existing projects
  move along.
- **Interface language:** Dutch/English (separate from the audio
  language, which is detected from the lyrics). Takes effect after a
  restart. Everything the program writes for you to read follows it:
  the window, the log, the reports, this manual.
- **Video text colours and font:** the colour before, during and after
  singing, the crowd colour and the video background, plus the font
  (`.ttf` from `assets/fonts`). Beside each text colour is the colour of
  the **outline** around the letters of the line currently up; leave it
  empty and the tool picks the contrasting colour itself. **Reset to
  defaults** resets colours, outlines and font alike.
- **Background image:** belongs to the song. A chosen image is kept in a
  central collection (`background_001`, `background_002`, ...) and as a
  copy in the project. Click a thumbnail and press **Use this one** (or
  double-click it), or **Delete stored background** to remove it from
  the collection - projects using it keep their own copy. **Remove
  image** takes the background out of *this* project; when there is
  none you see "None".
- **Interface colours:** background, buttons, and the colour of a
  button that is busy.
- **Fetch back from original (2.3):** in the timing editor, point out a
  sentence - or in the word or syllable view a single word - with
  **Fetch back from original**. It turns blue in both tracks, and at
  **1.4. Adjust karaoke** it is waiting as a blue block: the sound of the
  original is put in place of the karaoke one-to-one, with a short fade
  in and out. Handy for shouts that have disappeared from the karaoke
  version.
- **Music when rendering:** **Karaoke music** (the audio the timing was
  made against), **Original music** or **Vocals only**; beside that you
  choose which text appears: the karaoke text or the original lyrics.
- **Volume:** the separated tracks keep the volume the separation gave
  them, so a stretch fetched back from the original fits in without a
  jump. The volume of the video is set once, at the render.
- **Crowd lines in the video** are red from the moment they appear, so
  the crowd knows its turn is coming. While a word is sung it sweeps in
  the ordinary singing colour, and as soon as the word is done it is red
  again.
- **Language (phonetic timing):** the audio language is detected from
  the lyrics. Dutch, English and French are built in; other languages
  are created automatically.

## What affects what

Everything comes out of four source files through a chain of
intermediate steps: the original, the karaoke version, the original
lyrics and the karaoke text. Change something at the start of such a
chain and almost everything after it falls away, and the app tells you
which steps have to be redone. The full list is in
`docs/dependencies.md`.

Two of the connections are not obvious, and they explain most of the
surprises:

- through the filler-word priority, the **karaoke text** also steers the
  word linking of the original lyrics, and hence the line timings;
- the **original lyrics** travel to Whisper as the initial prompt and
  are therefore part of the cache key: replacing the file can force a
  full re-transcription. A correction in the linking editor deliberately
  does *not*.

What does *not* fall away matters just as much: changing the parody
lyrics leaves the transcription and your manual word links untouched, a
different logo only makes the video stale, and the rendered video is
never discarded automatically.

## Using the diagnostics

When the timing goes wrong somewhere, look in
`output/<title>/diagnostiek/timing_diagnostiek.txt`: one line per
sentence with start/end/duration/syllable-count/quality plus automatic
markers (too short, overlap). The top line shows the app version and the
offset used. `transcriptie_<track>.json` keeps a timestamped run per
detection, so it is visible whether and when a step was redone. If a
language was created on the fly, it sits as `<code>.json` in the same
diagnostics folder, so you can send the whole folder in one go. The
day's log is `logs\<date>.log`; libraries that write a great deal (such
as numba) only put their warnings in it.
