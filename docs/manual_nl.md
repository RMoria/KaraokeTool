# Handleiding KaraokeTool

Een korte gids door de werkwijze, de tekstnotatie, de editors en de
keuzes die er zijn. Voor de technische stand van zaken zie
`docs/development_log.md`; voor wat er wegvalt als je iets vooraan in de
keten vervangt zie `docs/dependencies.md`.

De knoppen dragen een dubbel nummer: het eerste cijfer is het tabblad,
het tweede de plek op dat tabblad. "2.2. Timing verfijnen" is dus de
tweede knop op tabblad 2 (Karaokevideo).

Deze handleiding volgt de taal van het programma (Instellingen >
Taal): met Nederlands gekozen is ze helemaal Nederlands, met Engels
helemaal Engels. De namen van knoppen en tabbladen hieronder zijn de
namen die je in het Nederlands op het scherm ziet. Privé-onderdelen die
op deze computer geïnstalleerd zijn, voegen achteraan een eigen
hoofdstuk toe.

## De werkwijze in het kort

De knoppen hieronder staan in dezelfde volgorde als in het programma.
Stappen met *(optioneel)* kun je overslaan; de rest voedt elkaar.

**Van een liedje op 100 procent.** Naast "Nieuw project" staat **Van een liedje op 100 procent...**: zoek een CD of KaraFun-video die helemaal gelezen is (mappen `karaokecd_read` en `karafun_read`), kies hem, geef het project een naam en plak eventueel je parodie. Het project krijgt de muziek als karaoketrack, de gelezen woordtiming als `timing_original.json` en je parodie regel voor regel op de tijden van het liedje (`timing_auto.json`, nooit handtiming); wat er al stond blijft.


1. **Muziek laden en analyse** (tabblad 1)
   - Kies het **Origineel** (mp3/wav) en de **Karaoke**. Heb je geen
     karaokespoor, maak er dan een met **"Karaoke uit origineel
     (Demucs)"** (Demucs haalt de zang eruit; het resultaat komt ook in
     de uitvoermap als `karaoke_demucs.mp3`).
   - **Volledige karaoke maken**, op de regel van het origineel: voor een
     liedje zonder karaokeversie en zonder tekst. Kies alleen het
     origineel en klik erop. Het programma maakt de muziek uit het
     origineel, luistert naar de woorden en maakt daar een tekst van -
     een regel per gezongen regel, een lege regel tussen de blokken - als
     songtekst én als karaoketekst. Daarna gaat een venster open om die
     tekst na te kijken: verbeteren en aanvullen, een selectie of de
     regel waar de cursor in staat markeren als **[bg]**
     (achtergrondzang) of **[crowd]** (het publiek zingt), een nieuw blok
     beginnen, en de regel waar de cursor in staat afspelen om te
     luisteren. **Opslaan en verder** luistert nog een keer met jouw
     tekst als hint, zodat ook toegevoegde woorden een tijd krijgen, en
     maakt de timing en de video. **Sluiten** bewaart de tekst; de
     volgende klik op de knop opent hem weer. Een project dat al teksten
     had, vraagt eerst; de oude teksten blijven naast de nieuwe staan als
     `lyrics.txt.before_full_karaoke` en
     `karaoke_text.txt.before_full_karaoke`. Kies je daarna met de hand
     een tekst, dan is het weer een gewoon project.
   - Zet op dit tabblad de **Songtekst** (`lyrics.txt`), de
     **Karaoketekst** (`karaoke_text.txt`) en eventueel een **logo** klaar.
   - **Blokken koppelen...**, naast de karaoketekst: een venster met elk
     blok van de karaoketekst (de regels tussen twee lege regels) en de
     groep waarin het gekoppeld is. Blokken met dezelfde tekst - hooguit
     een woord of zo anders, en evenveel regels - koppelt het programma
     zelf al. Kies blokken en druk op **Koppel gekozen blokken** of
     **Ontkoppel gekozen blokken** om dat te veranderen, op **Zoals het
     programma koppelt** om terug te gaan naar het voorstel van het
     programma. Gekoppelde blokken delen hun timing binnen het blok in de
     timing-editor (zie 2.3). De koppelingen worden per project bewaard;
     verander je de tekst van een blok, dan valt het terug op wat het
     programma koppelt.
     De songtekst stuurt de taalherkenning en de koppeling; de
     karaoketekst en het logo gaan de video in (zonder logo krijgt de
     video toch een intro met titel, artiest en bij een duet de
     zangers, en aan het eind titel en artiest). Achter elk bestand zie je
     de naam die het op jouw computer had, niet de naam binnen het
     programma.
   - **1.1. Detecteer woorden** → schrijft uit met Whisper. Als Demucs er
     is, gebeurt dat op het losse zangspoor, wat de woorden en hun tijden
     veel betrouwbaarder maakt. Deze stap bepaalt ook de verschuiving
     tussen origineel en karaoke.
   - **1.2. Woorden koppelen** → koppelt de uitgeschreven woorden van het
     **origineel** aan de **songtekst** (met de hand te verbeteren).
     Beide rijen tonen dus tekst van het origineel, niet van de karaoke;
     de karaoke komt pas bij "2.2. Timing verfijnen" en in de
     golfvorm-editor.
   - **1.3. Analyse** → geluidsclusters (om overgebleven zang te dempen).
     Er komt ook een HTML-rapport bij ("HTML-rapport openen") waarin je de
     bevindingen per cluster naast elkaar ziet.
   - **1.4. Karaoke aanpassen** *(optioneel)* → dempt de aangevinkte
     clusters en exporteert `karaoke_edit`. Alleen nodig als er zang van
     het origineel in de karaoke doorklinkt en je die zachter wilt.
     Daarna komt er een lijst met gedempte stukken in plaats van de
     clusterlijst: een vinkje weghalen past de demping meteen opnieuw toe.
   - **1.5. Test** → het testpaneel: metingen van het programma op je
     eigen liedjes en op datasets, en lange klussen die via de helpers
     lopen. Zie "Het testpaneel" hieronder.

2. **Karaokevideo** (tabblad 2)
   - **2.1. Klemtoon bewerken** *(optioneel)* → elk woord krijgt vanzelf
     de klemtoon op de eerste lettergreep; hier verbeter je dat waar
     nodig. Let op de volgorde: deze knop heeft een `timing.json` nodig,
     dus eerst "2.2. Timing verfijnen".
   - **2.2. Timing verfijnen** → maakt de timing op lettergreepniveau,
     vastgemaakt aan de songtekst.
   - **2.3. Timing bewerken (golfvorm)** → fijnafstelling: regels
     verschuiven en uitrekken, met origineel en karaoke boven elkaar.
   - **2.4. Video maken** → maakt de karaokevideo. In het venster dat
     opengaat kies je zowel de **tekst** (getimede karaoketekst of
     getimede songtekst) als de **muziek**.
   - **2.5. Open video** → opent een video van het project dat openstaat; zijn
     er meer versies, dan vraagt het welke (de nieuwste staat al
     gekozen).
   - **2.6. Verzamelen en kopiëren** → kopieert de video's van alle projecten
     naar een map naar keuze: alleen de video's, of per project een map
     met de video, de originele opname, de songtekst en de karaoketekst.
   - **2.7. Karaoke-CD's naar video's...** → video's van de karaoke-CD's, per
     persoon met zijn eigen instellingen. Zie "Karaoke-CD's naar video's"
     hieronder.

De volgorde telt: een latere stap gebruikt wat een eerdere maakte.
Ontbreekt dat, dan zegt de knop welke stap eerst (opnieuw) moet. Vervang
je een invoerbestand, dan vallen de afgeleide resultaten weg en moeten de
stappen opnieuw - zie "Wat beïnvloedt wat".

Terwijl een stap loopt, wordt zijn knop geel. **Stop** breekt de lopende
stap af; die knop wordt zelf nooit geel, want hij start niets. Werkt het
programma aan iets langs (een test, de laatste ronde van het lezen van
de karaoke-CD's), dan zegt de balk bovenaan waar het mee bezig is, hoe
ver het is en wanneer het verwacht klaar te zijn.

## Het testpaneel (1.5. Test)

Het paneel toont genummerde tests. Vink aan wat je wilt en druk onderaan
op **Start**; de vinkjes zijn altijd leeg als het venster opengaat, zodat
je nooit per ongeluk een lange meting start. Met de keuzerondjes kies je
of de metingen over **Alle projecten** gaan, over **Alleen dit project**
of over de **Testset** (een paar van je liedjes in drie groepen: liedjes
die al goed gaan, liedjes in het midden en de probleemgevallen).
**Testset kiezen…** toont elk liedje met zijn fout in de laatste meting
en laat je het in een groep zetten; **Voorstel uit de laatste meting**
vult een voorstel in. De set staat in `config\test_set.json`.

Wat al gemeten is, wordt bijgehouden per test, project en versie; een
project dat sinds de vorige keer niet veranderd is, wordt overgeslagen.
**Opnieuw meten** bovenaan meet toch. Elke test zet zijn uitslag in het
logvenster zodra hij klaar is; de verslagen komen ook in
`docs\verslagen`.

De tests die er zijn:

| Code | Test | Wat hij doet |
| --- | --- | --- |
| 1.5.1 | Cache vullen | Schrijft uit wat ontbreekt en maakt een ontbrekende `timing_auto.json` opnieuw. Start Demucs en Whisper en kan dus uren duren; altijd een bewuste klik. |
| 1.5.2 | Alle projecten nakijken | Vijf verslagen over je liedjes in één keer: wat meetbaar is, de goedkope projectverslagen, wat gehoord is maar niet in de tekst staat, de meetlat tegen je eigen timing, de woord- en lettergreepcontroles. Minder dan een minuut. |
| 1.5.12 | Alle video's opnieuw maken | Een klus: maakt elke video opnieuw via de helpers, naast de bestaande bestanden; de oude gaan opzij zodra de nieuwe zijn eigen controle doorstaan heeft. |
| 1.5.14 | Welke scheiding geeft de beste muziek (nachtklus) | Elk liedje met handtiming opnieuw gescheiden op elke manier (Demucs, Roformer, karaokemodellen, mengsels), gemeten aan de muziek en de transcriptie. Per manier een mp3 om te beluisteren in `_to_delete`. |
| 1.5.16 | Andermans liedjes van voor tot achter (JamendoLyrics) | De 79 liedjes van JamendoLyrics gemaakt zoals "Volledige karaoke maken" ze maakt, elk regelbegin tegen de handtiming: het aandeel binnen 0,3 s, de gemiddelde fout, de regels die meer dan 2 s ernaast zitten. |
| 1.5.17 | Scheidingen tegen de echte losse sporen (MUSDB18) | 50 liedjes waarvan zang en muziek los bestaan; elke manier van scheiden daartegen gehouden (signaal tegen vervorming in dB). |
| 1.5.18 | Helpers nakijken (via de werkmap) | Elke helper kijkt zijn kaart, PyTorch, een proefscheiding en zijn logs na, en maakt op een NVIDIA-kaart een profiel van de kaart. |
| 1.5.21 | Karaokevideo's lezen tegen de echte tekst | De videolezer tegen karaokevideo's waarvan de tekst bekend is. |
| 1.5.22 | Eigen liedjes van begin tot eind (met oorzaken) | Je liedjes gemaakt uit alleen het origineel, tegen je handtiming, met de oorzaken van de fouten. Heb je in de timing-editor ook de woorden van het origineel getimed, dan staat er een tabel bij tegen die timing. |
| 1.5.23 | Computers vergeleken (waarom ze andere uitslagen geven) | Dezelfde rondes op elke computer, om te vinden waarom er een andere uitslagen geeft. |
| 1.5.24 | Woorden opnieuw in je eigen regels (met nieuwe video) | De woorden opnieuw op je eigen regels gelegd, met een nieuwe video om te bekijken. |
| 1.5.25 | Andermans liedjes, snelle set (20 liedjes) | 20 liedjes van JamendoLyrics: de snelle versie van 1.5.16, voor elke versie. |
| 1.5.26 | Andermans liedjes met alle varianten | 1.5.25 met elke variant van de stappen na de koppeling, op dezelfde koppeling. |
| 1.5.27 | Eigen liedjes tegen hun tegenhanger (CD, KaraFun) | (v1.0.104: een tegenhanger op 100% zonder jouw handtiming geeft het project zijn woordtiming, voorsprong eraf, als `timing_original.json`; de oude blijft in de geschiedenis; het verslag noemt welke projecten.) Voor elk project waarvan het liedje als karaoke-CD of KaraFun-video in de verzameling zit: de CD eerst afgemaakt, dan de regelstarts van je handtiming en van het programma tegen die van de CD. Die CD's gaan ook voor in de laatste ronde van C.3. Een tegenhanger die de namen niet laten zien, zet je in `config\counterparts.json` (project: bestandsnamen). |
| E.1 | Videolezer tegen de handtiming (JamendoLyrics) | De videolezer op karaokevideo's van de JamendoLyrics-liedjes. |
| E.2 | Videolezer laten leren | De videolezer leert van de video's waarvan de waarheid bekend is. |
| E.3 | Tekstlezers vergeleken (video's) | De nieuwste tekstlezer tegen de huidige. |
| E.6 | Karaokevideo via de tekst op het origineel (eigen liedjes) | Een karaokevideo via zijn tekst op het origineel gelegd. |
| E.7 | Alleen het origineel: komt er een goede karaoke uit? | Een karaoke uit alleen het origineel, tegen de video gehouden. |
| E.8 | Zang als origineel min karaoke (eigen liedjes) | Voor liedjes met origineel én karaokeversie: de zang als het verschil van de twee, tegen de zang van Demucs; gemeten wordt hoeveel woorden van de songtekst Whisper op elk hoorde. |
| E.9 | Andere zang-aligners (alleen MainPC en Pav) | Probeert de zang-aligners met een vrije licentie (LyricsAlignment-MTL als Baseline, MTL en MTL met grenzen; lyrics-aligner van Schulze-Forster; LyricsAlignment-Multilingual op de zang van Demucs) op je liedjes met handtiming. Alleen MainPC en Pav nemen de rondes; elke aligner wordt daar één keer naast het programma geïnstalleerd. Per aligner: woorden en regelstarts binnen 0,3 s, mediaan fout, seconden, geheugen, grafisch geheugen en grootte van de installatie. SOFA (geen Engels/Nederlands model) en AutoLyrixAlign (alleen Linux met Kaldi) staan erbij met de reden dat ze niet draaiden. |
| E.10 | murmel-flash tegen Whisper op zang (alleen MainPC en Pav) | murmel-flash (open Nederlandse spraakherkenning) en Whisper large-v3 horen allebei de zangstem van Demucs, zonder songtekst als hint, van je liedjes met een timing van de originele tekst en van 20 karaoke-CD's met zang. Per herkenner en set: woordfouten, aandeel gehoorde woorden, starts binnen 0,3 s, mediaan fout, seconden en geheugen. Eenmalig nodig: toegang vragen op de Hugging Face-pagina van het model (theaifactorybv/murmel-flash-m-v5) en op MainPC en Pav inloggen met `hf auth login` in de omgeving van het programma; zonder toegang zegt de ronde „geen toegang”. murmel-flash komt naast het programma in `%LOCALAPPDATA%\KaraokeToolMurmel`, zonder de PyTorch van het programma te vervangen. |
| C.1 | Karaoke-CD's als waarheid (CD+G) | De karaoke-CD's als waarheid voor de timing. |
| C.3 | Karaoke-CD's lezen: alles | Elke karaoke-CD gelezen, letter voor letter, en tegen de songteksten gehouden; zie "Karaoke-CD's en KaraFun-video's". |
| C.5 | Karaoke-CD's: één per lettertype | Eén CD per lettertype, om elk lettertype op 100% te krijgen. |
| C.6 | Karaoke-CD's: vijf per lettertype | Vijf CD's per lettertype. |
| K.1 | KaraFun-video's naar 100% | De KaraFun-video's gelezen en tegen de songteksten gehouden. |
| C.7 | Liedtags gelijktrekken (artiest, titel, versie) | In de muziek van de karaoke-CD's alleen nog artiest, titel en versie, zoals de bestandsnaam ze geeft. |
| C.8 | Luisteren tegen de karaoke-CD's met zang | Een vaste set van 60 CD's met zang: de karaoke van de muziek van de CD zelf gemaakt en elke regel- en woordstart vergeleken met de timing van de CD, plus hoeveel woorden Whisper hoorde. |
| C.9 | Nacontrole van de CD's die af zijn | Elke CD in karaokecd_read opnieuw afgerond met de regels van nu (letters die elkaar raken, woorden korter dan in de songtekst); niets verplaatst, per CD een regel in nacontrole_c9.csv. |
| C.10 | CD's op 100% opnieuw met PARSeq | Elk woord van elke CD op 100% opnieuw gelezen met PARSeq en rapid (op de helpers). Per CD: beide lezen het woord, één van beide, of geen van beide (twijfel; sterke twijfel als ze samen hetzelfde andere woord lezen), en hoeveel woorden een tweeling-CD anders beantwoord kreeg. Lijst in karaokecd_read/parseq_c10.csv. Er verandert niets. |
| K.5 | Nacontrole van de KaraFun-video's die af zijn | De tekst van elke video in karafun_read opnieuw tegen de songtekst gehouden; niets verplaatst, per video een regel in nacontrole_k5.csv en de fouten per duizend woorden. |
| K.6 | Video's op 100% opnieuw met PARSeq | Van elke video in karafun_read met zijn beeld: per regel één beeld (na het verschijnen, voor het zingen), gelezen door rapid en door PARSeq op rapid's regels (op de helpers). Per woord: beide goed, één, geen van beide (twijfel; sterk als ze hetzelfde andere woord lezen), of regel niet gevonden. Lijst in karafun_read/parseq_k6.csv. Er verandert niets. |
| C.11 | Cd-collectie op de opslag | Dubbelen (zelfde grootte en inhoud) naar _dubbel, een portie nieuwe cd's lezen, vreemde talen vanaf 10 liedjes in een eigen map. Niets wordt verwijderd. |
| C.12 | Cd's op 100% opnieuw lezen | Leest de cd's in karaokecd_read die nog met een oudere lezer gelezen zijn opnieuw, zoals C.3, en zegt welke niet meer compleet zijn (nakijken_c12.csv). Er wordt niets verplaatst. |
| C.13 | Vaste meetset van cd's | Kiest een keer 200 cd's die volledig aan hun gedownloade songtekst voldoen en waarvan elk woord zijn tijd van de cd zelf heeft, en zet die vast (config\vaste_set_cd.txt). Daarna meet hij elke keer wat het programma nu voor die liedjes heeft tegen die vaste regels en tijden (measures_c13.csv, een regel per versie). Er wordt niets veranderd. |
| C.14 | Hoofdletters van de liedjes op 100% | Zoekt in alle liedjes op 100% (cd's en KaraFun) de woorden met een hoofdletter midden in een zin: lijst in nakijken\case\case_list.csv. Met config\case_keep.txt (namen, plaatsen) zet hij eerst alles goed: hoofdletter alleen aan het begin van een zin, bij I en bij de woorden van die lijst; God en de woorden voor hem zoals ze staan, overal in het lied hetzelfde. Originelen naar _to_delete. Werk door Pav. |
| K.11 | Ondertitels van filmliedjes (proef) | Engelse en Nederlandse ondertitels van de Disney-films waar we liedjes van hebben, van OpenSubtitles (config\opensubtitles.json), tegen de tekst van onze cd. Bestanden in data\ondertitels_k11. |
| K.12 | Nederlandse karaoke van YouTube | Zoekt in afspeellijsten (config\nl_afspeellijsten.txt) en met zoektermen (config\nl_zoektermen.txt, naast de eigen termen van het programma), in kanalen (config\nl_kanalen.txt, groeit vanzelf) en op Nederlandse artiesten die we hebben naar Nederlandse karaokevideo's die we nog niet hebben en downloadt ze; KaraFun naar karafun, de rest naar de videomap. |
| K.14 | Carnaval van YouTube (mp3) | Zoekt eens per week op YouTube naar liedjes en afspeellijsten met de termen van config\carnaval_zoektermen.txt ("carnaval {year}", het komende seizoen) en haalt het geluid als mp3 in de hoogste kwaliteit naar kt_media\carnaval_<jaar>; niet voor karaoke-luisteren (verslag logs\carnaval_youtube_k14.csv). |
| K.10 | Kleurlezer KaraFun | Zoekt in KaraFun-video's met songtekst de regels aan de hand van hun kleuren (wanneer een regel komt, gezongen wordt en gaat) en leest elke regel in zijn eigen strook; meet K.1, de kleurlezer en die twee samen tegen de songtekst. K.1 neemt daarna de tijden en de gemiste regels over. |
| K.8 | Gouden set als meetlat | Houdt de cd's en video's van de gouden set tegen de regels die je hebt nagekeken: regels en woorden goed, elke meting in gouden_set\measures_k8.csv. Er verandert niets. |
| K.13 | Vaste meetset van KaraFun-video's | Kiest een keer 200 KaraFun-video's op 100 procent waarvan elk woord bevestigd is en zijn eigen tijd van de video heeft, en zet die vast (config\vaste_set_karafun.txt). Daarna meet hij elke keer wat K.1 nu voor die video's heeft tegen die vaste regels en tijden (measures_k13.csv, een regel per versie). Er wordt niets veranderd. |
| K.9 | Ondertitels KaraFun (steekproef) | Vraagt van 20 gedownloade KaraFun-video's welke ondertitels YouTube heeft. Er wordt niets gedownload. |
| K.7 | Liedjes van een lijst ophalen | Van elk liedje in config\originelen_gezocht.txt waar een songtekst van is, eerst een karaokevideo op YouTube gezocht en anders het origineel (mp3, naar de map originelen); elke nacht om 02:00 verder. Wat ervan kwam staat in config\originelen_links.csv. |
| E.13 | Tekstlezers samen | Van 40 CD's de woorden die twee beoordelaars gelijk kozen, opnieuw gelezen met elke tekstlezer (rapid1, rapid3, rapid3_latin, tesseract, en sinds 1.0.150 PARSeq) naast de eigen letterherkenning. Per lezer en per manier van samen beslissen (meerderheid, twee gelijk, allemaal gelijk, CD-lezing plus één): hoe vaak hij iets zegt en hoe vaak dat fout is. Alleen bruikbaar voor 100% als 'zeker en fout' bijna nul is. |
| E.14 | Zelfde lied op 100% als controle | Wat een KaraFun-video of andere CD van hetzelfde lied die al op 100% staat zegt op de plek van een woord dat twee beoordelaars gelijk kozen (de woorden ernaast moeten gelijk zijn); goed of fout, per soort (video of andere CD) en of het de eigen lezing bevestigt. Plus hoeveel open woorden het zou invullen. Alleen meten. |
| E.15 | CD-letters leren uit de antwoorden | De helft van de CD's met antwoorden leert de tekentabel bij; de woorden van de andere helft worden gelezen met de tabel zoals hij is en met de antwoorden erbij: goed, fout, onbekend. Alleen meten. |
| C.15 | Songteksten erbij | Zoekt via de helpers de songteksten van alle liedjes in de database die er nog geen hebben (ook de collectie), eerst die met een uitgelezen cd of video; in porties van 500. |
| E.19 | Hulp bij probleemwoorden | Meet op 150 nagemaakte leesfouten hoe vaak het juiste woord gekozen wordt: dichtstbijzijnde songtekstwoord, woordenlijst, Microsoft Word, een vul-het-gat-model en een combinatie. Op deze computer; uitkomst in nakijken\llm. |
| E.20 | Wat het taalmodel nog meer kan | Het 7B-taalmodel op Pav (Pav alleen ervoor): hoort een songtekst bij het lied, taal, tikfouten in artiesten, omgedraaide namen, niet-gezongen regels, refrein, titels, woorden die op elkaar lijken. Uitkomst in nakijken\llm\e20.json. |
| C.16 | Taalmodel-rondes | Het 7B-taalmodel op Pav: titels opschonen, taal van twijfelgevallen, tikfouten in artiesten, een stem op open woorden (nooit alleen beslissend). |
| E.21 | Probleemwoorden via de tekst eromheen | Uitlijnen op de songtekst (letters die lezers verwarren goedkoper), herhalingen laten stemmen, tegenhangers op 100%; ook zonder songtekst. Op deze computer; uitkomst in nakijken\llm\e21.json. |
| E.22 | Timing leren van de eigen metingen | Leert op de helft van de liedjes met een handtiming (Jamendo, eigen projecten) waar regels structureel te vroeg of te laat beginnen en toetst dat op de andere helft. Op deze computer; uitkomst in nakijken\timing\e22.json. |
| C.17 | Songteksten van alle sites | Vraagt de sites die nog niet gevraagd zijn (lichte rondes, alle helpers), bewaart elke versie en kiest de tekst opnieuw met het gewicht per site. |
| V.1 | Losse karaokevideo's | Leest de karaokevideo's die niet van KaraFun zijn zoals K.1 en zet de uitslag per maker in makers_V.1.csv; nog niets verplaatst. |
| C.18 | Carnavalsnummers | Schoont carnaval_mp3 op (namen, kleine dingen, dubbelen, zonder artiest, wat we al hebben naar _to_delete) en zoekt de songteksten op de helpers. |
| C.19 | Carnavalsnummers beluisteren | Per nummer de stem apart met Roformer, gehoord door Whisper en murmel; elk songtekstwoord dat beide horen is zeker (nakijken\carnaval\c19.csv). |
| E.18 | Klein taalmodel op Pav | Houdt Pav vrij (geen andere rondes), wacht tot Pav klaar is en meet een klein taalmodel (Qwen2.5 3B) op de videokaart: herkent het hetzelfde lied en de taal, en hoe snel. Haalt het model zelf en ruimt het daarna op; uitkomst in nakijken\llm. |
| E.17 | Script op een helper | Stuurt een script (config\script_task.json: host, script, card) naar één helper en draait het daar met het programma; de uitkomst komt in nakijken\scripts. Zo kan een meting zonder nieuwe versie. |

De tests E.4, E.30, K.3, K.4, K.15 en K.16 horen bij privé-onderdelen en zijn er
alleen als die geïnstalleerd zijn.

Onder de balk staat per test of proces (ook video's maken) een blokje:
**geel** zolang het loopt, met de stand (32/100), het percentage en de
resterende tijd; **groen** als het klaar is; **grijs** zolang het in de
rij wacht. Het laatste blokje zegt wanneer alles klaar is; waar de duur
nog niet bekend is staat een ruime schatting met "±". "Klaar rond ..."
staat er alleen als er maar één ding loopt - anders "duurt nog ...",
omdat de tijd van één test de tijd is als hij alleen zou lopen. Achter
elke helper staat hoe hard de computer werkt (processor, geheugen en
grafische kaart); elke 10 minuten komt dat ook in het log, en per soort
ronde het gemiddelde en de piek in `load_by_class.json`. Ook de
afrondstappen in het programma zelf (zoals het afronden van K.1) krijgen
een blokje met stand, percentage en resterende tijd. K.1 rondt af als
rondes van 10 video's op de helpers (en het programma), en bewaart per
video de uitkomst: een video met dezelfde lezing wordt een volgende keer
niet opnieuw afgerond.

**C.3 leren.** Het leren van de laatste ronde van C.3 draait in een eigen proces; het venster blijft bruikbaar en het blokje van C.3 toont hoe ver het is.

**Eigen rondes.** Elke ronde die het programma zelf doet, draait in een eigen proces dat daarna stopt; het programma zelf draait met hogere prioriteit. Zware rondes laat het aan de helpers zolang er minstens twee zijn. Hangt het venster toch, dan staat in het log waar het mee bezig was.

**Een helper waarop een ronde crashte of mislukte (v1.0.105).** Crasht een ronde op een computer of mislukt hij (niet: duurt hij lang), dan doet die computer in dezelfde test geen rondes van die soort meer (het log zegt het; na de test is hij weer vrij). Is er voor een soort ronde geen computer meer over, dan stopt de test en zegt waarom; wat al klaar was blijft bewaard. Een computer met minder dan 12 GB geheugen maakt de modellen van een ensemble na elkaar.

**1.5.2 en K.1 apart.** De blik op alle projecten (1.5.2) en het ophalen van de songteksten voor het afronden van K.1 draaien ook in een eigen proces; het venster houdt zijn beurt. K.1 bewaart per video wat hij ervan vond (bestand, manier van beoordelen en wat de tekstlezer geleerd heeft): een video die niet veranderde en al afgerond is, wordt na een herstart niet opnieuw gekopieerd of gelezen. Met "Opnieuw meten" gaat alles weer helemaal.

**Onbekende stukken.** Wordt een onbekend teken (C.3) via de songtekst of een woordenlijst opgelost, dan bewaart het programma welke letter het werd en bij welke CD (nooit de tekst zelf) in `cdg_text\unknown_pieces`. Dezelfde letter op drie CD's of meer geldt als algemeen en telt in de volgende run voor alles mee; een stuk dat bij één CD hoort blijft een voorbeeld. Een stuk dat niet op te lossen is, krijgt een plaatje in `unknown_pieces\pictures`, zodat de CD niet opnieuw gelezen hoeft. Het log telt algemeen, eenmalig, wisselend en open. K.1 meldt hetzelfde voor zijn verbeteringen.

**Blokjes.** Groen = klaar, geel = bezig, grijs = wacht; past een rij niet, dan gaan de blokjes verder op de volgende regel. Extra banen staan er alleen bij zolang ze werken, en een extra baan die stopt wordt niet gemeld. De statusregel noemt de tests die nu lopen.

**Extra banen.** Een helper waarvan de processor een paar minuten onder
60% blijft, met minstens 2,5 GB vrij geheugen, start zelf een extra baan
(„extra1”, „extra2”, … tot vier) zolang er lichte rondes wachten - rondes
die de processor laten wachten, zoals het afronden van C.3, en soorten
die op die computer licht gemeten zijn. Een extra baan draait met lagere
prioriteit, zodat de computer bruikbaar blijft, en stopt na zijn ronde
zodra de processor boven 92% komt of het geheugen krap wordt. In het log
staat wanneer er een bijkomt of afgaat; samen met de meting elke 10
minuten is te zien of het bijschakelen wat doet.

**Stop na huidige** in de rij "Programma" geldt alleen voor het
programma zelf: het maakt zijn eigen ronde af en neemt geen nieuwe. De
rondes blijven klaarstaan voor de helpers, die gewoon doorwerken, en de
tests gaan verder bij de volgende start (bijvoorbeeld na een herstart
van de computer). Dezelfde knop in de rij "Programma + helpers" stopt
ook de helpers na hun ronde; ook dan gaan de tests later verder. Vraag
je een test aan die al draait (bijvoorbeeld via het opdrachtbestand),
dan begint hij nog een keer zodra de lopende run klaar is, ook na een
herstart. Een test die veel rondes heeft, neemt nooit alle computers:
heeft hij er zestig procent van bezig terwijl er rondes van een andere
test wachten, dan gaan die eerst.

**Stop vóór...** stopt het werk op een tijdstip dat je kiest: alleen
rondes die op tijd klaar zijn worden nog gestart, daarna sluit het
programma af (voor een laptop die weggaat). De uren en minuten gaan
rond: na 23 komt 0, na 59 minuten 0 (en terug). Het tijdstip blijft
staan na een update of herstart, bij het programma en bij de helpers,
tot het voorbij is of je het weghaalt. **Update na huidige...**
installeert een nieuwere versie zodra de ronde waar deze computer mee
bezig is klaar is; de tests die liepen gaan na de start verder, en de
laatste ronde van C.3 en C.7 gaan verder waar ze waren. Een helper maakt
ook eerst zijn ronde af voordat hij zich bijwerkt, zodat er geen werk
verloren gaat. Een test die klaar is, begint na een
herstart niet opnieuw. Sinds 1.0.105 neemt een test die na een stop,
herstart of update verdergaat de antwoorden over die hij al had: alleen
de rondes die op dat moment bezig waren worden opnieuw gedaan. Een
update hoeft dus niet meer te wachten tot een test klaar is. (Rondes
die naast hun antwoord bestanden geven, zoals scheidingen, worden wel
opnieuw gedaan: die bestanden zijn na gebruik weg.)

### Helpers

**Nieuw in 1.0.367.** **C.26** bewaart van elk liedje dat met zang binnenkwam de stem en de karaokeversie en maakt er een met zachte zang bij (de stem op 20%). **Kate 1.4.0** geeft bij zo'n liedje drie keuzes: karaoke, met zachte zang of met zang, ook op de pagina voor gasten. Kate laat elk liedje even hard klinken (-16 LUFS, zoals de projecten). **C.25** zoekt en knipt ook vaste outro's. **C.24** zoekt de echte namen bij LRCLIB en vraagt MusicBrainz alleen als dat ruimte heeft.

**Nieuw in 1.0.366.** **C.25** herkent een vaste intro van een producent en knipt die eraf. **K.14** haalt vaste afspeellijsten op (`config\carnaval_lijsten.txt`, zonder medleys en kerstliedjes), slaat kanalen en artiesten over die in `config\carnaval_geen.txt` staan, en haalt bij een zoekterm met de naam van een liedje alleen dat liedje op, niet alles van de zanger. **C.23** laat Qwen de stukken van een liedje samen horen, **C.24** vraagt het netjes opnieuw als MusicBrainz het druk heeft.

**Nieuw in 1.0.365.** **C.24** geeft een liedje dat onder verschillende schrijfwijzen staat zijn echte naam. De lichte computers zoeken die op, en daarna worden de bestanden hernoemd met alles wat erbij hoort: geluid, tijden, tekst, wat er van gelezen en gehoord is, songteksten en lijsten. Plaatjes gaan uit de namen en "titel - Minidisco" wordt omgedraaid. Elke oude naam blijft bewaard, zodat het terug kan.

**Nieuw in 1.0.364.** **C.23**: Qwen3-ASR luistert als vierde mee naar de losse liedjes, op de kaart van Pav (E.25: twee luisteraars eens over 75% van de woorden, was 61%). C.16 kan van de kaart af (`"C.16.card"` in `config\held_tests.json`) terwijl C.16C op de processors doorgaat, ook op meer computers tegelijk (`{"hosts": [...]}` in `config\llm_cpu.json`). E.36 past weer op computers met 12 GB. Een cd die klaar kwam terwijl C.12 hem las houdt de andere niet meer op, en een installatie wacht niet op een taak die nog niet begonnen is.

**Nieuw in 1.0.363.** Een nieuwe proef: **E.36** vergelijkt de uitlijner van Qwen3 met MMS en WhisperX, per taal, op liedjes waarvan de tijden vaststaan. **E.17** zegt waarom een script op een helper mislukte.

**Nieuw in 1.0.362.** **E.25** laat bij een nieuwe luisteraar alleen die luisteren, op dezelfde liedjes als eerder; de antwoorden van de andere blijven staan. Het venster staat niet meer elk kwartier een paar seconden stil, en de verwachte tijd van een nieuw soort werk is snel uitgerekend.

**Nieuw in 1.0.361.** Lessen van ondertitelprogramma's voor de losse liedjes. **E.33** kijkt nu ook wanneer de losse stem klinkt: een zin begint waar de stem inzet en het laatste woord stopt waar het stil wordt. De regel daarvoor leert hij van liedjes die een ander al precies timede, en hij gebruikt hem alleen als het op de liedjes waar niet van geleerd is ook echt beter wordt (`nakijken/timing/e33.md`). De **verdeling in zinnen** volgt de regels van de songtekst, ook als daar geen tijden bij staan; zonder songtekst breekt hij af zoals ondertitelaars doen: niet na "de" of "mijn", liever voor "want" of "maar", en op rijm. **E.25** probeert een nieuwe luisteraar, Qwen3-ASR.

**Nieuw in 1.0.360.** Kate (1.3.0) en de telefoonpagina hebben knoppen voor soorten liedjes: film en series (ook Disney en Glee), musicals, Top 2000, NL Top 1000, carnaval en feest, kerst en Sinterklaas, kinderen, duet en feat., medleys, live, akoestisch, traditioneel en gospel. Zonder iets te typen zie je de bekendste van die soort.

**Nieuw in 1.0.359.** Liedjes onder een algemene naam (Christmas, Standards, Irish Karaoke, TV Theme): C.15 legt hun songtekst naast wat er gelezen is. Hoort die bij een ander liedje met dezelfde titel, dan gaat hij weg; staat het liedje bij de echte artiest in de verzameling, dan krijgt het die tekst, en anders wordt op de gelezen woorden gezocht.

**Nieuw in 1.0.358.** Alle downloads van YouTube (KaraFun, K.7, K.12, K.14 en K.15) gaan vanaf 14:00 ook via de webhelpers op een ander internetadres: één computer per adres, en valt die weg dan neemt een andere van dat adres het over. De helper haalt yt-dlp zelf op, in een eigen map. Hoe ver elke locatie in de dag zit (450) staat per onderdeel in `config\youtube_per_locatie.csv` en bij M.4 op het bord. Taken voor één bepaalde webhelper gaan voor de gewone rondes. K.7 vraagt de beste geluidskwaliteit; geeft YouTube minder dan 100 kbps, dan probeert hij hoogstens twee andere uploads en houdt de beste (`kbps` in `config\originelen_links.csv`).

**Nieuw in 1.0.357.** **K.7** haalt alleen nog liedjes waar een songtekst van bestaat: een instrumentaal nummer is niets voor karaoke. C.15 zoekt de teksten van die lijst vóór alle andere op; zolang er nog niet gekeken is wacht het liedje, en is er geen tekst, dan wordt het niet gehaald (`no_lyrics` in `config\originelen_links.csv`). De YouTube-downloads worden per locatie nu precies geteld, ook als drie taken tegelijk downloaden; weigert YouTube een internetadres, dan laten alle downloads van die locatie het even rusten. Elk onderdeel mag de dag nu aanvullen tot 450: het deel dat voor KaraFun (100), USDB (60) en carnaval (60) vrij blijft, komt vrij zodra dat onderdeel klaar is, een uur niets haalt of om 04:00 nog niet begonnen is.

**Nieuw in 1.0.356.** Er zoekt nu ook echt maar een computer per locatie songteksten: grepen er twee op hetzelfde moment naar de plek, dan dachten ze allebei dat ze hem hadden. Dezelfde fout liet computers soms hun wachttijd bij een site overslaan.

**Nieuw in 1.0.355.** **K.7** haalt de liedjes van een lijst (`config\originelen_gezocht.txt`) van YouTube: eerst een karaokevideo, anders het origineel als mp3. Hij gaat elke nacht om 02:00 vanzelf verder zolang er liedjes over zijn, binnen wat de andere downloads van de dag overlaten. **C.15** vraagt de songtekstsites tegelijk in plaats van na elkaar (nog steeds een zoeker per locatie) en houdt geen plaats meer bezet van een test die alle computers aan het werk houdt. Voordat het grote taalmodel begint, doet die computer eerst zijn kleine taken.

**Nieuw in 1.0.354.** **C.22** geeft het volgende pakket rondes al uit terwijl het vorige nog loopt, zodat ook de tragere computers werk houden. **C.12** leest eerst de cd's die het nodig hebben en slaat cd's op 100 procent met een goede lezing over. **C.15** toetst de songtekst van elke **medley** aan de gelezen regels: een tekst van een ander liedje gaat weg, en van stukjes die we niet in huis hebben wordt opgezocht welk liedje het is.

**Nieuw in 1.0.353.** Bij ruim duizend cd's hield de lezer een wit streepje naast de tekst voor de rand van de letters, waardoor de letters zwarte vlekken werden en de cd "onleesbaar" heette. Dat is hersteld, net als vier regels op zwarte vlakken die voor een regel werden aangezien. Alleen die cd's worden opnieuw gelezen (**C.12**). **C.15** onthoudt welke liedjes al gezocht zijn en gaat na een herstart verder waar het was. Staat **C.16** stil, dan begint ook **E.23** niet vanzelf. Per locatie zoekt voortaan maar een computer tegelijk songteksten, zodat de sites geen time-out meer geven. De tekst van een **medley** wordt samengesteld uit de liedjes van die artiest, aan de hand van de gelezen regels. Bij "Kinderliedjes" en "Minidisco" zoekt C.15 wie het liedje echt zingt; de gelezen woorden moeten in de tekst staan. Plaatjes, muzieknoten en hashtags tellen niet meer mee in artiest en titel. Een woord dat de cd met sterretjes onleesbaar maakte wordt het echte woord als een site het heeft, en pijlen, streepjes en de figuurtjes van man en vrouw voor een regel zijn geen tekst.

**Nieuw in 1.0.352.** Rondes met veel netwerkverkeer (video's lezen) gaan eerst naar de computer van de opslag, dan naar de computers met een netwerkkabel, dan naar die op wifi en als laatste naar de webhelpers; de volgorde staat in `config\network_order.json`. Een ronde wacht per stap hoogstens tien minuten. Een helper leest de wachtrij in één keer, zodat een computer op wifi niet meer minutenlang stilstaat tussen twee rondes. In het venster van de helper staat voor elke melding de tijd, en C.15, C.19 en C.22 zeggen in gewone zinnen wat ze doen; op de knop staat "eigen lezer" in plaats van een padnaam. Een bewezen woord houdt geen vraagteken meer middenin ("Agai?n").

**Nieuw in 1.0.351.** Wat wordt opgehaald (taalmodellen, modellen van de luisteraars, llama.cpp, woordenlijsten) wordt vergeleken met de controlecode van de bron; een beschadigd bestand wordt weggehaald en opnieuw opgehaald. **C.16** laadt geen model meer voor een paar woorden: die gaan mee met de 35B, en is er bijna niets te vragen dan rust C.16 zes uur en doet de computer ander werk. De taal van een liedje (**M.8**) wordt bepaald over het hele liedje, zonder de reclame van de maker. Bij **C.22** is de songtekst de waarheid als het scherm hetzelfde woord anders schrijft; alleen bij een duidelijke typfout in de songtekst wint het gelezen woord.

**Nieuw in 1.0.350.** **C.22** laat elk woord dat nog open staat lezen door de eigen lezer en OpenOCR 2. Zijn ze het eens, dan is het woord bewezen (in de proef 99,96% goed); zo niet, dan krijgen de nakijkers een extra keuze. Wat op 100% staat wordt niet opnieuw gelezen. Een test die door een netwerkstoring stopt, begint na vijf minuten opnieuw.

**Nieuw in 1.0.349.** E.34 en E.35 krijgen moeilijker woorden: een woord uit een video wordt ook uitgeknipt terwijl het gezongen wordt en daarna, op precies dezelfde plek. Een plaatje telt als PARSeq of RapidOCR het goed leest, zodat de vergelijking eerlijk is.

**Nieuw in 1.0.348.** PaddleOCR-VL leest weer mee in E.34, op de computers die ook het taalmodel draaien.

**Nieuw in 1.0.347.** Een woord dat de tweede lezer in stukjes las ("lig ht") telt nu als het hele woord. Een letter die het lezen van de cd vast verwisselt (de i als "lsl" of "lll") wordt hersteld; geven beide lezers dan hetzelfde bestaande woord, dan is het bewezen, zonder nakijker of taalmodel. Alle open cd's worden daarvoor nog een keer nagelopen, 3000 per dag. Ook hersteld: woorden die bewezen heetten door een songtekst-site die dat woord niet had ("whllte"), en geleerde regels die losse stukjes in de tekst zetten ("I n"). E.34 en E.35 werken met nieuwe plaatjes: de tekst staat er nu bij zoals het plaatje hem heeft, en de video's doen echt mee.

**Nieuw in 1.0.346.** De helpers kennen de rondes van E.34 en E.35, en een lezer die niet werkt houdt de andere niet meer tegen.

**Nieuw in 1.0.345.** E.34 en E.35 gaan voor op de lange tests.

**Nieuw in 1.0.344.** Twee proeven voor beter lezen van beeld: **E.34** laat nieuwe tekstlezers dezelfde woorden lezen als de lezers van nu, en **E.35** leert PARSeq bij op woorden uit onze eigen cd's en video's; het programma leest er nog niet anders door. Een open woord van een cd of video telt nu als bewezen als twee luisteraars het in hetzelfde liedje hoorden. Een helper waar WhisperX niet start zegt dat, in plaats van half werk te leveren. C.19 telt door na een herstart. Kate 1.2.0: geluidsuitgang met verschuiving, harde liedjes zachter, en kijken naar een nieuwe versie.

**Nieuw in 1.0.343.** De database van Kate herkent ook de karaokeversies die C.19 zelf maakte.

**Nieuw in 1.0.342.** Bij een liedje dat er met en zonder zang is, kies je in Kate (en de gast op zijn telefoon) welke van de twee; bij een aanvraag geef je op wat je wilt. De site van Kate werkt zichzelf voortaan bij: voer daarvoor nog een keer het serverscript uit. C.15 zoekt nu ook songteksten voor de liedjes in `carnaval_2027`, en geeft teksten die nog aan een oude naam hingen aan hun liedje. Een enkel traag antwoord van de website telt niet meer als onbereikbaar.

**Nieuw in 1.0.341.** Kate, de karaoke-afspeler, is een eigen programma voor Windows geworden: een installatiebestand zonder beheerdersrechten, in een keer weer weg te halen. Haar database staat in de MariaDB van de server, met elke nacht een kopie op de opslag. Een netwerkmap of andere schijf met klare video's kan worden gebruikt, met een vinkje ook als plek voor de voorraad. De uitleg staat bij de onderdelen.

**Nieuw in 1.0.340.** Het grote taalmodel gaf soms een tijd lang geen woorden maar onzin. Dat wordt nu herkend: het model wordt opnieuw gestart en die woorden worden opnieuw gevraagd. De inhoudslijst van de opslag wordt in een apart proces gemaakt en leest een resultaat maar een keer; daardoor stond het venster elk half uur even stil. Liedjes zonder songtekst (C.19) krijgen op elke plek het woord dat de meeste luisteraars hoorden. Werk op de opslag wacht niet meer tot Pav zijn helper heeft bijgewerkt, en een taak stopt sneller als je dat vraagt.

**Nieuw in 1.0.339.** Kate, de karaoke-afspeler, met een database op de webserver die met die van het programma gelijk loopt; de uitleg staat bij de onderdelen. K.1 zet zijn afrondrondes in porties klaar en houdt de songteksten en leesresultaten buiten de ronde: het venster stond daardoor soms vijf seconden stil en het geheugen liep op. Het binnenhalen van tien video's kostte een minuut omdat de map met duizenden plaatjes op de opslag steeds opnieuw werd opgevraagd; dat gebeurt niet meer.

**Nieuw in 1.0.338.** Een antwoord van een helper dat net werd weggeschreven kon ongelezen blijven liggen; de taak wachtte er dan voor altijd op. Dat gebeurt niet meer. Bij het leggen van de songtekst op de stem gaan lange zinnen en medleys in stukken, en de twee uitlijners staan niet meer samen in het geheugen. K.11 maakt alleen nog een Nederlandse versie als genoeg regels van het liedje in de film voorkomen, slaat bands met een filmnaam over en ruimt verkeerde kopieën op naar `_to_delete` in de root van de opslag.

**Nieuw in 1.0.337.** De tijden van beluisterde liedjes zijn opnieuw opgezet, per zin, woord en lettergreep (E.33). Elke luisteraar blijkt een vaste afwijking te hebben: Whisper zet een woord bijna een kwart seconde te vroeg, en het eerste woord van een zin ruim een halve; murmel is een tiende te laat. Dat wordt nu geleerd en eraf gehaald. Daarnaast doen de tijden mee die anderen al maakten (USDB per lettergreep, LRCLIB per woord of per zin): wat de luisteraars hoorden bepaalt of het dezelfde opname is, hoeveel die verschoven is en waar een stuk ontbreekt. De helpers leggen de songtekst ook op de losse stem. Tijden staan bij het liedje en in `.timing.json`. Lettergrepen binnen een woord worden verdeeld zoals ze gezongen worden, ook bij projecten.

Verder: twee artiesten onder een naam (de band The Cats en de musical) worden op titel gesplitst met `config\artiest_splitsen.txt`; een artiest is pas Nederlands als de meeste van zijn liedjes dat zijn; video's van andere makers die helemaal gelezen zijn tellen als 100%, met hun tijden ernaast; video's die op een songtekst wachtten worden opnieuw nagekeken zodra die er is; K.11 maakt ook van KaraFun-video's een Nederlandse versie, met tijden, en kiest de ondertitel met de gezongen tekst.

**Nieuw in 1.0.336.** De bewaking van het geheugen op de helpers telt nu ook mee wat Windows op de schijf wegzet. Vragen alle programma's samen meer dan twee keer het geheugen van de computer, dan gaat de nieuwste zware ronde terug in de rij en begint er niets nieuws. Aanleiding: de Probook viel op 24 en 25 december drie keer om met 58 GB gevraagd op 16 GB.

**Nieuw in 1.0.335.** Whisper en Parakeet zeggen nu per woord hoe zeker ze waren, en dat blijft bij het liedje staan. E.32 probeert op een vaste set liedjes (twee of meer sites geven dezelfde tekst, niet alles goed gehoord) alles naast elkaar: losse luisteraars, stemmen met en zonder die cijfers, alleen onzekere woorden vervangen, onwaarschijnlijke woorden weglaten, de regel van de titel, en het taalmodel met en zonder de cijfers. Met statistiek: hoe betrouwbaar de cijfers zelf zijn, of luisteraars dezelfde fouten maken, en een marge bij elk verschil. Woorden die klinken als de titel worden de titel (K.16, en C.19 bij liedjes zonder songtekst). De tekst van K.16 is beter in regels verdeeld: geleerd van 177 liedjes en gemeten op 177 andere, van 0,38 naar 0,79 (1 = precies zoals de songtekst). C.21 gebruikt geen gigabytes geheugen meer: teksten van meer dan 2.500 woorden (Genius heeft hele boeken) tellen niet als songtekst. Wat opzij wordt gezet staat voortaan op één plek: `_to_delete` in de hoofdmap van de opslag (M.20 verplaatst wat er al was); op helpers bestaat die map niet meer. Een liedje uit `voorrang` waarvan jij de tekst hebt verbeterd, gaat na drie uur met jouw tekst naar `carnaval_mp3`; die tekst gaat bij C.19 voor alle sites en wordt nooit vervangen.

**Nieuw in 1.0.334.** Waar een liedje staat, staat bij het liedje in de database: verplaatst het programma een bestand, dan houdt het de nieuwe plek bij, ook als het naar `_to_delete` gaat. Een bestand dat met de hand is verplaatst vindt M.5 terug op naam en grootte. Parakeet luistert in C.19 alleen op computers met 10 GB geheugen of meer.

**Nieuw in 1.0.333.** Heeft C: op de computer met de kaart geen ruimte voor het grote taalmodel (35B), dan verhuizen de modellen van de luisteraars naar de schijf van de opslag; de rondes lezen ze daar.

**Nieuw in 1.0.332.** Een helper loopt niet meer vol. Hij pakt alleen een ronde waar nu geheugen voor is, over al zijn banen samen; raakt het geheugen tijdens het werk toch bijna op, dan gaat de nieuwste zware ronde terug in de rij en doet een andere computer hem. Past een nieuw model niet op de schijf, dan weigert hij het. In beide gevallen staat de reden in het venster van de helper en in het log van het programma. Naast het taalmodel opent een computer geen extra banen meer, behalve voor werk op de opslag. De ronde van C.16 heet naar het model dat hij gebruikt (7B, 9B of 35B). E.25 vraagt BuzzASR en mixed-nl niet verder: zij vulden computers van 16 GB helemaal; wat zij al hoorden blijft in het verslag.

**Nieuw in 1.0.331.** C.19 telt een woord van de songtekst als zeker wanneer Whisper, Parakeet of murmel het op zijn plaats hoorde; hoorden zij samen minder dan 30%, dan is het de tekst van een ander liedje. Zonder songtekst moeten twee van hen een woord horen. Liedjes die al gehoord waren krijgen nog een ronde met alleen Parakeet, na de nieuwe liedjes. De computer met de kaart blijft voor C.16 zolang die loopt; zware rondes van andere tests beginnen er dan niet naast. Het grote taalmodel (35B) staat op de snelste schijf waar plaats is, en stopt na een half uur als het te traag is.

**Nieuw in 1.0.330.** C.19 laat naast Whisper en murmel ook Parakeet luisteren en bewaart wat elk van hen hoorde. De losse stem blijft als mp3 naast het liedje staan (map `stem`), zodat een luisteraar die later meedoet niet opnieuw hoeft te scheiden. De telling is nog dezelfde.
Een kleine meting (E., hooguit 100 wachtende rondes) gaat voor de lange tests.

**Nieuw in 1.0.329.** C.15 laat de losse carnavalsliedjes aan C.18 over. C.21 zoekt eerst in de songteksten die we al hebben. Een zoekronde die op een site wacht wordt niet meer voor vastgelopen aangezien.
De lus die de tests begint wordt bewaakt: een fout staat in de log en de rij gaat door, en staat hij langer dan 5 minuten stil, dan staat er waar.
Taalmodel: een model van 12 GB of meer staat op de snelle schijf van de opslagcomputer (D:, als daar 30 GB vrij blijft). Doet het grote model geen enkel woord, dan is het te traag en gaat het kleinere verder. Een liedje met voorrang gaat in stukken van 10 genummerde regels naar het model.
Een cd waarop geen regel te lezen is wordt niet bij elke ronde opnieuw gelezen (47 bij C.3, 1487 in de collectie). Complete cd's uit de collectie worden apart geteld. Grote luisteraars draaien een voor een op een computer met minder dan 28 GB. E.25 toont de combinaties ook zonder de eigen liedjes.

**Nieuw in 1.0.328.** Tempo van de songtekstsites, per locatie: alle computers achter hetzelfde internetadres delen een tempo per site. Weigert een site (of antwoordt hij drie keer achter elkaar met een fout), dan krijgt hij rust: de tijd die hij zelf noemt, anders de tijd die eerder genoeg was plus een kwart, de eerste keer 15 minuten. Daarna een vraag om te proberen; weer geweigerd is twee keer zo lang. Ook leert het programma hoeveel vragen per uur goed gaan en blijft daar onder. Niemand wacht op een site in rust; die komt later aan de beurt. De tijden staan bij de sites in de instellingen en per locatie in `nakijken\songteksten\sites_pace.csv`.
QQ Music antwoordt weer: het oude zoekadres gaf alleen nog fouten.
Cd's op 100% krijgen ook de tekst waar twee sites het over eens zijn (ook hun timingbestand); video's op 100% blijven zoals het scherm ze toont.
De losse mp3's (carnaval, USDB, voorrang) staan in de database, met wat C.19 erin hoorde. C.19 zoekt niet meer in de mappen. Een liedje dat we alleen als mp3 hebben, telt niet als karaoke.

**Nieuw in 1.0.327.** Songteksten: van elke site telt een treffer alleen nog als titel en artiest bij het gevraagde liedje horen (YouTube Music en QQ Music namen hun eerste treffer, hoe die ook heette; songteksten.net lette niet op de artiest). YouTube Music geeft nu ook teksten zonder tijden. C.18 vraagt de teksten die van zo'n enkele site kwamen opnieuw en haalt ze weg als geen site het liedje heeft.
Geven twee of meer sites dezelfde tekst, dan is die leidend. Verschillen ze op een paar woorden, dan leidt de site die het vaakst gelijk heeft tegen wat gelezen of gehoord is. Alles wat nog niet op 100% staat (cd's, video's) krijgt op die plaatsen het woord van die tekst; wat gelezen was blijft bewaard. Bij elke blik op de antwoorden (elk half uur) komen er tot 1000 cd's en 1000 video's langs.
C.15 vult liedjes met een tekst van maar een site aan met de andere sites. Een site die een fout gaf telde als gevraagd en werd nooit meer geprobeerd; nu na een week opnieuw. Songtexte.com is weg: die site laat geen programma's toe.
C.19 beluistert een liedje nooit meer twee keer; een nieuwe songtekst wordt gelegd op wat al gehoord is. Liedjes met een tekst waar twee sites het over eens zijn gaan eerst. C.21 zoekt nu eerst op dezelfde titel van een andere artiest en houdt de tekst alleen als die past bij wat gehoord is. Voor de liedjes van USDB geldt hun eigen tekst.
E.25 bewaart wat elke luisteraar hoorde en meet ook elke combinatie van twee of drie luisteraars, tegen de eigen songtekst en tegen die van een ander liedje. Canary gaf door een fout altijd 0 woorden.

**Nieuw in 1.0.326.** Uit een dag logbestanden: het taalmodel krijgt tot 25 minuten om te starten zolang het bezig is met laden (was 5; van een drukke schijf is dat te kort) en meldt anders waarom niet; valt het model weg, dan stopt de ronde en worden de onbeantwoorde woorden later opnieuw gevraagd. Een cd die niet te lezen is, telt niet meer na elke start als nieuw (C.3 deed dan 47 cd's opnieuw). Bij sluiten geen meldingen meer over een venster dat niet reageert. De tijd op het bord telt een pauze voor een voorrangsliedje niet mee.
Geleerd van de nakijkers: een leesfout die 10 keer hetzelfde is opgelost (was 20) lost het programma zelf op; minder zekere patronen en vaste letterverwisselingen tellen als tweede stem naast een antwoord. Wat het taalmodel vaak gelijk antwoordt telt alleen als de nakijkers nooit iets anders zeiden. De regels staan ook op deze computer (`config\learned_rules.json`). Een keer per dag worden hoogstens 500 open cd's met de regels nagelopen, door de computer van de opslag.

**Nieuw in 1.0.325.** K.16 zag een luisterronde van het liedje aan voor zijn eigen vraag aan het taalmodel en wachtte daarop; nu niet meer.

**Nieuw in 1.0.324.** K.16: het taalmodel neemt alleen nog zijn eigen antwoord aan (een laat antwoord van een luisteraar werd voor het zijne aangezien, de tekst bleef onverbeterd). Trage luisteraars leveren hun tekst alsnog, na de verbeterde tekst en zonder ander werk op te houden.

**Nieuw in 1.0.323.** De tijd van een test blijft kloppen als er tussendoor antwoorden van voor een herstart worden overgenomen, en een vorige run van een seconde telt niet meer als schatting. K.16 wacht niet meer op trage luisteraars: hebben er vier iets gehoord, dan krijgen de andere nog 10 minuten. Opnieuw gevraagd luisteren alleen de luisteraars waarvan nog geen tekst is.

**Nieuw in 1.0.322.** Een liedje met voorrang (K.16) begint meteen, ook als er al drie tests lopen. De tijd van een test telt de antwoorden die bij de start al klaarlagen niet meer als tempo mee (C.19 toonde daardoor "1 min").

**Nieuw in 1.0.321.** Voorrang (K.16): loopt er een C.16-ronde op de kaart, dan stopt die na het bestand waar hij mee bezig is (wat gevraagd is blijft) en gaat later verder. De andere helpers wachten alleen zolang het liedje wordt beluisterd; daarna houdt alleen de pc met de kaart zich vrij. Het taalmodel krijgt nu wat elke luisteraar hoorde en de titel als hint: die wordt meestal in het liedje gezongen. Ook murmel krijgt de woorden van de titel mee. Een liedje dat opnieuw wordt gevraagd wordt opnieuw beluisterd als een luisteraar nog ontbreekt. Heb je `<naam>.txt` zelf verbeterd, dan blijft jouw versie bewaard als `<naam> - vorige <datum>.txt`. Een test die zelf geen tijd noemt (zoals C.19) krijgt op het bord een tijd uit het gemeten tempo van de laatste uren; het laatste tempo wordt bewaard voor na een herstart. C.19 bewaart de stem voor de murmel-ronde, zodat Demucs niet twee keer hoeft. K.14 slaat te lange video's en live-uitzendingen over voor het ophalen en bewaart de foutmelding van yt-dlp. Verbeter je `<naam>.txt` van een voorrangsliedje, dan komt binnen tien minuten in `_meting.csv` hoeveel woorden elke luisteraar en het taalmodel goed hadden. Is de opslag even weg tijdens het verwerken van antwoorden, dan probeert het programma het elke vijf minuten opnieuw, vier keer; daarna gaat het in de volgende ronde verder. M.19 haalt een keer per dag op de computer van de opslag de FLAC-scheidingen weg (definitief) van carnavalsliedjes die op 100 procent staan en waarvan het mp3, de karaokeversie en de teksttiming er zijn; nodig, dan worden ze opnieuw gemaakt. E.23 start na een update alleen nog als zijn eigen vraagwijze veranderde.

**Nieuw in 1.0.320.** Herstel van wat op 24 december misging. Voorrang (K.16): de vraag aan het taalmodel van het voorrangsliedje zelf bleef liggen, waardoor alles stil bleef staan; die gaat nu mee, kleine eigen taken van een helper ook, en een luisteraar die geen enkele helper kan draaien wordt na 10 minuten overgeslagen. Valt het programma om, dan gaan de helpers na hooguit 20 minuten vanzelf verder. Antwoorden van de nakijkers: het tellen gebeurt met een maplijst en op de computer van de opslag, niet meer elke 10 minuten bestand voor bestand over het netwerk. Een test die in de rij is gezet blijft bewaard bij een herstart of update. Een helper heeft nog maar een sleutelpaar, in zijn eigen map; een tweede wordt opzij gezet. murmel gebruikt voortaan een vast model: v5 (zoals C.19 steeds deed), en E.25 en K.16 luisteren ook met het nieuwere v7 ("murmel7"). murmel-rondes gaan naar elke helper die toegang heeft.

**Nieuw in 1.0.319.** Welke antwoorden van de nakijkers nog verwerkt moeten worden, zoekt de computer van de opslag (Pav) nu zelf op, op zijn eigen schijf, zonder netwerkverkeer (taak "settle_scan", M.18 op het bord). De naam van elk bestand komt uit de bestandsnaam, niet meer uit de inhoud. Het verwerken begint daardoor na een start binnen enkele minuten in plaats van na drie kwartier.

**Nieuw in 1.0.318.** Na de verhuizing van murmel en de andere onderdelen naar de map van de helper (1.0.317) zochten ze hun pakketten nog op de oude plek ("No module named 'murmel_flash'"); nu op de plek waar ze staan. De dagelijkse onderdelentest (M.17) werkt nu op de helpers (hij weigerde zijn opdracht).

**Nieuw in 1.0.317.** Antwoorden van de nakijkers voor de CD-collectie worden nu echt verwerkt: het programma zocht de CD alleen in karaokevideo\karaokecd, terwijl 90.050 CD's in kt_media\cd_collectie staan, en sloeg ze zonder melding over. Nu zoekt het ook daar (en in het register van bestanden); een CD die niet te vinden is wordt geteld en later opnieuw geprobeerd, en elke 1000 bestanden staat de voortgang in de log. Het logboek begint opnieuw (nakijken_taak\_verwerkt_v2.json). Een liedje met voorrang (K.16) laat alle andere rondes wachten tot het klaar is: elke helper neemt dan alleen de dringende rondes, verdeeld over wie er is. Het 35B-model op Pav wacht tot 15 minuten tot de rondes ernaast klaar zijn en er genoeg geheugen vrij is, in plaats van meteen op te geven. murmel: zegt Hugging Face "geen toegang", dan meldt die helper geen murmel meer en neemt hij geen murmel-rondes; hij probeert het na 6 uur of bij een nieuwe sleutel opnieuw, en de log toont de echte reden (zonder token). Een murmel-ronde die niets oplevert komt per liedje hoogstens 2 keer. Rondes van helpers via de website gaan niet meer onterecht terug in de rij ("al met iets anders bezig"). C.19 gaat door als een mp3 intussen weg is. BuzzASR en mixed-nl laden torchcodec niet meer. M.17: elke helper test dagelijks (04:30, en 10 minuten na de start) zijn onderdelen; het overzicht per pc staat in beheer\helper_onderdelen.md, samen met wat de rondes van de laatste 3 dagen deden. Onderdelen als murmel staan op een helper voortaan in zijn eigen map (KaraokeToolHelper\parts). In het venster van de helper toont elk blok van een baan wat de ronde gebruikt (bijvoorbeeld Demucs, Whisper, murmel) en sinds hoe laat, en elke melding begint met de tijd. De helper wordt bijgewerkt naar 1.0.317.

**Nieuw in 1.0.316.** Al het werk van de nakijkers wordt meteen verwerkt. Elk half uur neemt het programma de antwoorden over: van CD's en nu ook van video's (niet pas bij de volgende K.1-ronde). Wat verwerkt is, staat in nakijken_taak\_verwerkt.json, zodat een onderbreking (C.9) niet meer betekent dat alles opnieuw moet; het zoeken naar nieuwe antwoorden gaat met één lijst per map in plaats van een opzoeking per bestand over het netwerk. Een CD waarvan de open woorden geen tekst zijn (20 of meer, de helft of meer in letters die de lettertabel niet kent en de helft of meer geen woord) gaat niet meer naar het nakijken maar komt in nakijken_taak\_onleesbaar.json. Oorzaak: een lettertype dat de tabel nooit leerde, meestal omdat er geen passende songtekst was om van te leren (THM Karaoke het vaakst).

**Nieuw in 1.0.315.** K.16: alle luisteraars van E.25 beluisteren het liedje (Whisper, murmel, BuzzASR, mixed-nl, Parakeet en Canary, elk een ronde vóór alle andere). Naast het liedje in kt_media\voorrang staat per luisteraar een eigen tekst: '<naam> - whisper.txt', '<naam> - parakeet.txt' enzovoort. Een liedje dat al eerder klaar was, kan opnieuw in voorrang.txt: dan komen de teksten per luisteraar er alsnog bij.

**Nieuw in 1.0.314.** K.16: past het 35B-model niet naast wat er op de computer met de kaart loopt, dan verbetert het 9B-model de tekst. Een liedje dat al in kt_media\voorrang staat, kan opnieuw in voorrang.txt (met de naam van het mp3): dan wordt het niet opnieuw gedownload of beluisterd, alleen de tekst opnieuw verbeterd.

**Nieuw in 1.0.313.** K.16 - liedjes met voorrang: zet een YouTube-link of 'Artiest - Titel' in config\voorrang.txt (een regel per liedje). Het programma kijkt elke minuut, haalt het liedje op als mp3, laat het beluisteren (Whisper en murmel, vóór alle andere rondes) en laat het 35B-model de gehoorde tekst verbeteren; C.16 wacht zolang. In kt_media\voorrang komen het mp3, '<naam> - gehoord.txt' en '<naam>.txt' (voor Kladblok). Wat klaar is, staat in config\voorrang_gedaan.txt. K.14 haalt geen liedjes meer op die we al hebben (karaoke in de bibliotheek, carnaval_mp3 of usdb) en zet zulke liedjes uit kt_media\carnaval_<jaar> opzij naar _to_delete\carnaval_<datum>\al_aanwezig; K.14 zoekt ook de nieuwe liedjes van dit seizoen van bekende artiesten (15 per keer, ook 'Topic'-kanalen zonder 'carnaval' in de titel). Helper 1.0.313.

**Nieuw in 1.0.312.** Op de computer van de opslag (Pav) staan de taalmodellen op de eigen opslagschijf (G:\kt_models\llm_cache) in plaats van op C:; wat op C: stond, verhuist de eerste keer mee. Elke dag om 04:00 maakt die computer zelf de back-up van de originelen naar F:\kt_backup (cd_collectie, karaokevideo, karaokecd_read, karafun_read, carnaval_2027, video_clips); er wordt op F: nooit iets weggehaald, het logboek staat in F:\kt_backup. De melding "De computer stond stil (sliep?)" komt alleen nog als de computer echt sliep, niet als de helper even bezig was. Na het nakijken door Haiku wint bij een woord zonder duidelijke keuze de songtekst. Helper 1.0.312.

**Nieuw in 1.0.311.** Downloads lopen 's nachts om 02:00: de KaraFun-download, K.11, K.14 en K.15 (wat niet af is: de volgende nacht). Downloads via helpers met een ander internetadres om 14:00. yt-dlp wordt bijgewerkt bij elke start van het programma en van een helper, en meteen na een downloadfout (dan wordt die download nog een keer geprobeerd). Het nakijken van modellen, ffmpeg, Python en de pakketten op nieuwere versies doet het programma niet meer: dat is een maandtaak van Claude (ook nieuwe projecten). Weg uit tools: migrate_b299, migrate_texts, rename_module, rename_identifiers, media_to_storage en check_updates (eenmalig, gedaan). Helper 1.0.311.

**Nieuw in 1.0.310.** E.31: de nieuwere Qwen-modellen, Qwen3.6 35B-A3B (4-bit) en Qwen4 35B-A3B (3-bit, 31 GB in twee delen), op de set van E.29, op de computer met de kaart zonder iets ernaast; per groep naast Qwen2.5 7B, Qwen3.5 9B en 35B. Voor Qwen4 haalt het programma eerst een nieuwe llama.cpp. De dagelijkse modelcontrole zegt voortaan ook als Qwen een nieuwere lijn heeft dan het programma kent (log en config\model_updates.json); er wordt niets vanzelf omgezet.

**Nieuw in 1.0.309.** YouTube: hoogstens 450 downloads per dag per locatie (internetadres), alle soorten samen: de KaraFun-download, K.15 (USDB), K.14 (carnaval), K.12, de originelen (K.7) en de ondertitels (K.9), en de downloads van de helpers op hun eigen adres. Voorrang in die volgorde: KaraFun mag tot 450, USDB tot 350, carnaval tot 290, de rest tot 230 van de dag. Wat niet past, komt de volgende dag; is een adres vol, dan gaan helpers op een ander adres door. De telling staat in config\youtube_day.json.

**Nieuw in 1.0.308.** C.16 op de kaart: een run gaat voor een vast aantal woorden, ongeveer 2 uur werk op het tempo van dat model (een paar meer om het laatste bestand af te maken); 2 uur is het doel, geen harde grens (alleen na 3 uur stopt hij in elk geval). Het helpervenster laat het model zien, het soort woorden, het echte aantal en hoeveel bestanden er nog open staan, bijvoorbeeld "35B (zonder songtekst) - woorden 371 van 2000 - nog 40.900 bestanden open"; C.16C ook (model en woorden van het blok).

**Nieuw in 1.0.307.** K.15 (privé, bij KaraFun downloaden): de Nederlandse liedjes van USDB die je nog niet hebt of nog niet op 100%, gedownload van de YouTube-video waar hun timing bij hoort (hoogstens 60 per dag, de rest de volgende dag vanzelf). Ze komen in kt_media\usdb, met de UltraStar-.txt en de timing in seconden (.usdb.json) ernaast; C.19 luistert ze ook en gebruikt de tekst van USDB als er geen songtekst is. Overzicht in logs\usdb_download_k15.csv. E.30 leest de YouTube-link van USDB nu goed uit de .txt.

**Nieuw in 1.0.306.** C.16 op Pav: is een 9B-run al voor driekwart van zijn tijd door zijn woorden heen, dan laat het programma die woorden 6 uur verzamelen en draait de kaart in die tijd 35B (zonder songtekst). Daarna komt 9B weer aan de beurt.

**Nieuw in 1.0.305.** C.16C op de processors: een pc krijgt geen blok zolang er rondes wachten die hij zelf kan doen (zoals C.19), en een blok wijkt pas na 15 minuten werk voor ander werk (eerder laadde het model en week het meteen, met 0 woorden). Webhelpers krijgen blokken van ongeveer een half uur (hoogstens 45 minuten) en houden na elk bestand bij wat ze beantwoord hebben, zodat er weinig verloren gaat als ze uitgaan.

**Nieuw in 1.0.304.** De werkmappen van rondes in Temp (kt_alone_, kt_c19_, kt_jamendo_ enz.) worden opgeruimd: bij elke start van de helper en het programma gaan lege kt_-mappen die ouder zijn dan 10 minuten en kt_-mappen waarin 24 uur niets veranderde; een map die in gebruik is blijft staan. Lukt het opruimen aan het eind van een ronde niet (bestand nog vast), dan probeert het programma het na 5 s opnieuw. De log zegt hoeveel er weg ging. Helper 1.0.304.

**Nieuw in 1.0.303.** E.30 (privé, bij Getimede teksten): UltraStar (USDB). Je zet je USDB-naam en -wachtwoord zelf in Instellingen (door Windows beschermd, nooit naar de helpers). E.30 haalt de lijst van USDB op, zoekt welke van je liedjes (cd's, KaraFun, carnaval) er staan, haalt daarvan alleen de .txt en de YouTube-links op (hoogstens 500 per keer, de vaste sets eerst) en meet de woordtijden van USDB tegen de vaste sets van C.13 en K.13. Overzicht in kt_data\usdb\usdb_overlap.csv.

**Nieuw in 1.0.302.** C.16 gebruikt de Qwen-modellen samen, elk waar E.29 het het beste vond: zonder songtekst Qwen3.5 35B-A3B, gelezen woord = songtekstwoord Qwen3.5 9B, anders Qwen2.5 7B. Op de kaart van Pav runs van 2 uur, vier keer 9B en dan één keer 35B; bij 35B doet Pav niets anders en alleen als er 8 GB vrij is (anders 9B). Op de processors (C.16C): pc's met 12 GB of meer twee blokken 9B en dan één blok 7B, kleinere alleen 7B. Elk antwoord wordt per bestand meteen bewaard; een bestand is pas klaar als al zijn woorden gevraagd zijn. C.16C-blokken wijken alleen nog voor werk dat die pc's zelf kunnen doen. Na elke C.19-run leert het programma van alle goed gehoorde liedjes: hallucinatiewoorden (worden voortaan weggelaten), verkeerd gehoorde woordparen en dialectwoorden (config\heard_learned_nl.json). K.14: niet-Nederlandstalige liedjes in carnaval_2027 gaan naar nakijken als er twee of meer van dezelfde artiest zijn; bij één lied alleen als de artiest niet uit Nederland of België komt (MusicBrainz) en niet in je carnavalsmappen staat.

**Nieuw in 1.0.301.** Een stop of "stop na huidige" voor alle helpers blijft centraal staan: een helper die later aangaat (ook een webhelper) neemt dan geen werk; teruggenomen, met Verder, of bij een nieuwe start van het programma gaat hij weg. Liedjes helemaal scheiden (C.19, C.20, E.25, E.27, E.28) gaat alleen nog naar computers met 10 GB of meer. Een crash op een helper geeft geen Windows-venster meer (meteen een mislukte ronde). Een helper die de murmel-sleutel krijgt, meldt murmel zonder herstart. Tijdens een pauze telt het minutenveld af en kun je er een nieuw getal in zetten (na 30 s stil gaat het naar de helpers). C.16 wacht tijdens een pauze in plaats van te stoppen; C.16C gaat naar elke helper zonder werk. Helper 1.0.301.

**Nieuw in 1.0.300.** De computer met de kaart (Pav) wordt alleen voor C.16 vrijgehouden zolang C.16 loopt; anders doet hij ander werk. Een test die opnieuw gevraagd wordt terwijl zijn run net eindigt, begint daarna echt opnieuw. De log zegt wat er met elke gevraagde test gebeurt.

**Nieuw in 1.0.299.** Pauze: bij de stopknoppen (regel "programma + helpers") de knop Pauze met het aantal minuten (standaard 60). Alles pauzeert: het programma en alle helpers maken hun ronde af en nemen geen nieuwe; de uitslag van die ronde blijft op de computer en gaat pas weg als de pauze voorbij is, en er wordt niets in de opslag bewaard; er komen geen banen bij en er gaan er geen af, en de helpers blijven open. Na de gekozen tijd gaat alles vanzelf verder, ook als 'Verder' niet aankomt; met 'Verder' eerder. Op afstand: commands\pause.json ({"minutes": 60}) en commands\resume.json; status.json zegt tot wanneer. Helper 1.0.299.

**Nieuw in 1.0.298.** E.27 gebruikt de versie van Transformers die Mini-Roformer nodig heeft; E.25, E.27 en E.28 stoppen niet meer als één manier faalt; lukt de installatie naast het programma niet, dan staat in de uitslag wat pip zei. De murmel-sleutel wordt bij een helper waar het misging bij de volgende ronde opnieuw geprobeerd.

**Nieuw in 1.0.297.** Taken voor één computer komen nu ook aan bij computers met een streepje in de naam (EDE-1PY1TM4, EDE-JS6X0J4, Ninkear-Freek, Ninkear-Nel); daardoor kreeg EDE-1 de murmel-sleutel nooit. Taken naar meerdere computers stoppen niet meer als de eerste twee mislukken. Helper 1.0.297. Nieuw: E.29, de Qwen-modellen samen op een nieuwe set (de set van E.23 blijft bewaard).

**Nieuw in 1.0.296.** Een helper stopt niet meer als de laptop even niet bereikbaar is; hij wacht en gaat verder. Een helper-update stopt de helper pas als de laptop bereikbaar is; anders werkt hij door met de versie die hij heeft. Elke helper maakt een eigen sleutelpaar, zodat de Hugging Face-sleutel (murmel) en de inlog ook bij webhelpers aankomen; helpers zonder murmel krijgen de sleutel vanzelf opnieuw (hooguit eens per dag), en de log zegt per helper of het lukte. Extra banen van webhelpers die de website niet meer kent, staan niet meer op 'bezig'. Een test die via start.json in de rij komt terwijl de laatste test eindigt, begint nu ook. De helper schrijft op als de computer heeft stilgestaan (sliep), met of wakker houden aan stond.

**Nieuw in 1.0.295.** Tests voor de nieuwe modellen en versies uit de update-check: E.25 (Nederlandse luisteraars BuzzASR, whisper-large-v3-high-mixed-nl, Parakeet en Canary naast Whisper en murmel), E.26 (Qwen3.5 9B en 35B-A3B naast Qwen2.5 op de set van E.23), E.27 (stem eruit op de processor met Demucs ONNX en Mini-Roformer) en E.28 (PyTorch 2.13 naast het programma). E.3 meet ook rapid3_medium (PP-OCRv6 medium). Nieuwe modellen komen in een eigen map naast het programma en draaien in een eigen proces.

**Nieuw in 1.0.294.** De doorgifte naar de website voor helpers begint zelf opnieuw als hij langer dan 10 minuten hangt. Een herstart op afstand kan nu ook terwijl er tests lopen (restart.json met "now": true); de tests pauzeren en gaan daarna verder.

**Nieuw in 1.0.293.** C.16 blijft doorlopen en houdt de kaart. K.12 geeft een video na 2 mislukte pogingen op. De betere karaokeversie heeft geen tijdslimiet meer maar stopt als er een half uur niets gebeurt. Een update zet oude programmabestanden opzij. Songteksten van een andere uitvoering tellen mee waar ze passen (het taalmodel hoort het). C.21 zoekt na C.19 de songteksten van de carnavalsliedjes op wat gehoord is.

**Nieuw in 1.0.292.** K.12 valt niet meer om. Het venster hapert minder. Beluisteren (C.19/C.20) met Demucs; de karaokeversie (muziek zonder zang) komt naast elk beluisterd liedje in een map karaoke. Als er niets anders te doen is (C.16 gaat voor), maken helpers met Roformer een betere karaokeversie; de schoonste blijft.

**Nieuw in 1.0.291.** C.19 deelt meteen werk uit (telt alleen opnieuw wat veranderd is); de carnaval- en video-tests draaien in een eigen proces; C.20 vindt de cd's zonder beeld; C.16 op de processor stopt als er ander werk wacht; een helper-update probeert een mislukte kopie opnieuw.

**Nieuw in 1.0.290.** C.16 stopt niet meer als de opslag even wegvalt. De laatste ronde van C.3 raakt de bestanden van een ronde waar een helper aan werkt niet meer kwijt. E.17 kan een computer helemaal voor zijn script houden ("alone"). K.14 staat in Instellingen, met de zoektermen. Dialectliedjes: hun dialectwoorden tellen als bevestigd.

**Nieuw in 1.0.289.** K.14 haalt alleen carnaval van hier op (geen Braziliaanse, Spaanstalige en dergelijke); wat al was opgehaald en duidelijk van elders is, gaat naar kt_media\\carnaval_<jaar>\\nakijken, met een lijst in logs\\carnaval_youtube_nakijken.csv. Bij twijfel blijft een liedje staan.

**Nieuw in 1.0.288.** K.12 en K.14 (downloaden van YouTube) beginnen meteen naast de andere tests in plaats van in de rij te wachten.

**Nieuw in 1.0.287.** K.14 (privé) zoekt eens per week op YouTube naar liedjes en afspeellijsten met "carnaval <jaar>" en haalt het geluid als mp3 in de hoogste kwaliteit naar kt_media\\carnaval_<jaar>. Die map gaat niet mee naar het karaoke-luisteren.

**Nieuw in 1.0.286.** De Meldingen en Activiteit van het programma en de meldingen van de helpers gaan na 5 minuten zonder scrollen weer naar de nieuwste regels. Een nieuwe helperinstallatie ruimt eerst de restjes van een oude op en installeert Python 3.13 zonder te vragen (lukt winget niet, dan van python.org). Helpers via de website sturen hun logboeken bij elke start en eens per dag (naar logs\\helpers\\<computer>).

**Nieuw in 1.0.285.** C.16 begint meteen met vragen: bestanden die al beantwoord zijn, worden overgeslagen zonder ze opnieuw te lezen. Het helpervenster telt ook tijdens het nalopen.

**Nieuw in 1.0.284.** C.20 beluistert de video's waar V.1 geen tekst in las en de cd's zonder beeld (No Graphics), zoals C.19. Met zang wordt het een karaoke uit de zang (cd's komen terug uit _to_delete naar kt_media\\luisteren); zonder zang niet.

**Nieuw in 1.0.283.** Minder meldingen dat het venster niet reageert: M.15 zoekt cd's zonder beeld in het register in plaats van op de opslag, en de volgorde van de rondes wordt alleen bij verandering opnieuw geschreven. Een taak voor de videokaart gaat nooit naar een extra baan.

**Nieuw in 1.0.282.** E.24, de OCR-proef: wat het splitsen van raakletters, de songtekst en de woordenlijst elk toevoegen aan het lezen van cd's uit hun letters.

**Nieuw in 1.0.281.** Bij Instellingen staat nu "murmel (Hugging Face)": vul je gebruikersnaam en een toegangssleutel (token, soort read, van huggingface.co > Settings > Access Tokens) in; het programma zet hem hier en stuurt hem versleuteld naar alle helpers.

**Nieuw in 1.0.280.** C.19 laat murmel opnieuw lopen op een computer die er toegang toe heeft als het eerst niet lukte, en telt alle nummers opnieuw. Zonder (passende) songtekst is wat Whisper hoort de tekst, zeker waar murmel het ook hoort. V.1 gaat om en om met C.18 en C.19.

**Nieuw in 1.0.279.** De cijfers op de website worden weer elk uur bijgewerkt, ook als de bibliotheek nog wacht. Een update wacht niet meer op het lijsten van de opslag.

**Nieuw in 1.0.278.** C.19 legt gehoorde woorden op de songtekst op hun letters (dialect, een letter anders); een songtekst die niet bij het liedje hoort wordt herkend. C.16 wacht niet meer op de extra banen van Pav.

**Nieuw in 1.0.277.** Het taalmodel draait nu ook op de processor van Probook (config\\llm_cpu.json), naast de andere tests: eerst 500 woorden, daarna zoveel als in ongeveer 2 uur lukt.

**Nieuw in 1.0.276.** C.16 vindt zijn lopende taak terug na een herstart. C.19 gebruikt Roformer alleen op een computer met kaart; op de processor de gewone scheiding (Roformer duurde daar meer dan twee uur per nummer). Nummers zonder zang (instrumentaal) gaan naar _to_delete: geen tekst, geen karaoke.

**Nieuw in 1.0.275.** Het hoofdprogramma doet zelf alleen rondes van de soort van zijn eigen test (C.18 stopte doordat C.19 zijn songtekstrondes pakte).

**Nieuw in 1.0.274.** E.23 draait na een update alleen als de manier van vragen (of de test zelf) veranderd is.

**Nieuw in 1.0.273.** C.18 en C.19 gaan om en om: de helpers beluisteren nummers terwijl de songteksten worden opgehaald.

**Nieuw in 1.0.272.** C.19 loopt naast C.18: eerst de nummers met songtekst; een nummer waarvan de songtekst nog niet gezocht is, wacht. Een mp3 telt pas mee in de overzichten als C.19 90 procent of meer van de woorden zeker hoorde (dan naar carnaval_read).

**Nieuw in 1.0.271.** De KaraFun-tests (K.1, K.5, K.10, K.13) zitten in het privé-onderdeel; het uitlezen van video's blijft openbaar. Per computer en songtekstsite staat in nakijken\songteksten\sites.csv hoe de site antwoordt.

**Nieuw in 1.0.270.** C.19 beluistert de carnavalsnummers: de stem apart met Roformer, gehoord door Whisper en murmel; elk woord van de songtekst dat beide horen is zeker. Eerst de nummers met songtekst.

**Nieuw in 1.0.269.** Donkere modus, standaard aan (Instellingen bovenaan; bij de helper onderaan). Elk antwoord van C.16 krijgt de subversie mee (C.16.4). Na elke update draait E.23 eerst. Nieuw: V.1 leest de karaokevideo's die niet van KaraFun zijn, met de uitslag per maker.

**Nieuw in 1.0.268.** C.16 vraagt alleen woorden die nog niet gevraagd zijn. Computers met 10 GB of meer zonder geschikte kaart draaien het taalmodel op de processor, in blokken van ongeveer een uur, als er niets anders te doen is. Op computers met een kaart komt er een extra baan bij zolang processor en kaart samen onder 133 procent blijven. Artiestnamen zoals de meeste bestanden ze schrijven (Tim McGraw). Cd's zonder beeld (No Graphics) gaan naar _to_delete. Nieuw: C.18 voor de carnavalsnummers in carnaval_mp3.

**Nieuw in 1.0.267.** Een songtekstsite krijgt 60 seconden per lied; hangt hij, dan wordt hij op die computer een half uur overgeslagen. Per lied wordt hooguit 5 minuten gezocht. C.3 en C.11 gaan om en om. Elke helper kan één extra baan voor songteksten openen, ook als de processor druk is.

**Nieuw in 1.0.266.** C.16 vraagt open woorden neutraal: het taalmodel krijgt het gelezen woord en het songtekstwoord, zonder te zeggen waar ze vandaan komen. Een woord gaat alleen zonder nakijkers naar goed als de tweede lezer hetzelfde las. Alle eerdere antwoorden worden opnieuw gevraagd.

**Nieuw in 1.0.265.** E.23 meet ook de tweede lezer als poort en de neutrale vraag samen met die lezer. E.18 meet alleen nog of het hetzelfde lied is en de taal.

**Nieuw in 1.0.264.** Een keuze van het taalmodel telt als één stem. Een woord gaat zonder nakijkers naar goed als de tweede lezer het songtekstwoord ook las en het gelezen woord geen bestaand woord is, of als het taalmodel koos wat de tweede lezer las. Woorden die alleen het taalmodel had beslist, staan weer open (M.14). E.23 meet nu ook de neutrale vraag en de woordenlijst-poort.

**Nieuw in 1.0.263.** E.23 meet beide vraagwijzen van het taalmodel (regels per woord en de songtekstcorrector per regel) op een vaste set van 185 echte leesfouten van cd's op 100%, per soort fout en per zekerheid.

| C.21 | Carnaval: songteksten op wat gehoord is | Na C.19: zoekt voor liedjes met een songtekst van een ander lied (of geen) met stukken van wat Whisper en murmel hoorden; een passende tekst (ook van een andere artiest) telt mee en C.19 telt het liedje opnieuw (nakijken\\carnaval\\lyrics_heard.json). |
| C.23 | Losse liedjes: Qwen luistert mee | Na C.19: Qwen3-ASR hoort de liedjes die nog niet zeker zijn, 25 per keer op de kaart van de computer van de opslag, vanaf de bewaarde stem. Wat hij hoort telt als vierde luisteraar; daarna worden de woorden opnieuw gelegd en getimed. Is alles gehoord, dan mag C.16 weer op de kaart (`"C.16.card"` in `config\held_tests.json`). |
| C.24 | Echte naam van een liedje | Zoekt liedjes die onder bijna gelijke namen staan (de gelezen tekst beslist), vraagt MusicBrainz naar de echte artiest en titel en legt dat naast KaraFun, de toplijsten, LRCLIB en onze eigen bestanden: twee bronnen moeten het eens zijn. Lijst: `nakijken\namen\echte_namen.csv`. Hernoemt zoveel liedjes als `config\echte_namen.json` toestaat (`{"rename": 50}`), met alles wat bij de naam hoort; terug met `{"undo": "all"}` (oude namen in `nakijken\namen\hernoemd.csv`). |
| C.26 | Meezingversies | Voor elk liedje dat met zang binnenkwam (losse liedjes, USDB, cd's "with vocals"): bewaart de stem (`stem`) en de karaokeversie (`karaoke`) en maakt er een met zachte zang bij (`soft`, de stem op 20%). De computer van de opslag doet het, wat Kate al kan zingen eerst; wat er al is wordt overgeslagen. Start na C.19 en C.23 vanzelf. |
| C.25 | Vaste intro's en outro's van producenten | Zoekt op de computer van de opslag hetzelfde stukje geluid aan het begin of het einde van minstens drie verschillende losse liedjes. Lijst: `nakijken\carnaval\intros.csv`. Knipt zoveel liedjes als `config\intro.json` toestaat (`{"cut": 20}` of `"all"`; `"not"`: groepen die blijven), zonder opnieuw te coderen; ook de stem en de karaokeversie, en de tijden schuiven mee. Het oude bestand gaat naar `_to_delete\intros_<datum>` in de hoofdmap van de opslag. |
| C.22 | Open woorden door twee lezers | Knipt elk open woord van cd's en video's uit en laat het lezen door de eigen lezer (E.35) en OpenOCR 2; gelijk = bewezen, mits minstens 99% van de bekende woorden die meelezen goed is. Minste open woorden eerst. Verslag: `nakijken\ocr\c22.md`. |
| C.20 | Liedjes zonder tekst in beeld | Beluistert video's zonder gelezen tekst en cd's zonder beeld (stem apart, Whisper en murmel); met zang naar de luisterroute, zonder zang blijft weg (nakijken\\luisteren\\c20.csv). |
| E.24 | OCR-proef | Leest 150 cd's op 100 procent opnieuw uit hun letters, telkens met één deel uit (raakletters splitsen, songtekst, woordenlijst), en telt de goede woorden en probleemwoorden per manier (nakijken\\ocr\\e24.json). |
| E.23 | Taalmodel: twee vraagwijzen gemeten | nakijken\llm\e23.json, e23.csv |
| E.25 | Nieuwe Nederlandse luisteraars | BuzzASR/dutch, whisper-large-v3-high-mixed-nl, Parakeet TDT 0.6B v3 en Canary 1B v2 naast Whisper large-v3 en murmel, op eigen liedjes, originelen en carnavalsliedjes (e25.json) |
| E.26 | Qwen3.5 naast Qwen2.5 | De set van E.23 gevraagd aan Qwen3.5 9B en 35B-A3B (nakijken\llm\e26_<model>.json) |
| E.27 | Stem eruit op de processor | Demucs, Demucs ONNX en Mini-BS-RoFormer-V2 op carnavalsliedjes: seconden, woorden in de muziek, songtekst in de stem (e27.json) |
| E.29 | Qwen-modellen samen | Nieuwe set (andere cd's dan E.23, twee keer zoveel woorden) gevraagd aan Qwen2.5 7B, Qwen3.5 9B en 35B-A3B: elk alleen, keuze per groep, meerderheid, best mogelijk (nakijken\llm\e29_<model>.json) |
| E.31 | Nieuwere Qwen-modellen | De set van E.29 gevraagd aan Qwen3.6 35B-A3B (4-bit) en Qwen4 35B-A3B (3-bit), op de computer met de kaart zonder iets ernaast, per groep naast de drie modellen van E.29 (nakijken\llm\e31_<model>.json) |
| E.32 | Luisteraars: hoe zeker per woord | Een vaste set liedjes met betrouwbare songtekst; alle manieren om de zekerheid per woord te gebruiken naast elkaar, met en zonder taalmodel, met statistiek. Hoeveel liedjes: `config\e32.json`. Verslag: `nakijken\luisteraars\e32.md`. |
| E.33 | Tijden van beluisterde liedjes | Leert hoe vroeg of laat elke luisteraar is, neemt tijden van USDB en LRCLIB mee en laat de helpers de songtekst op de stem leggen. Geleerd: `config\timing_lags.json`. Verslag: `nakijken\timing\e33.md` en `e33.csv`. |
| E.34 | Nieuwe lezers op woorden uit cd's en video's | Knipt woorden uit waarvan de tekst vaststaat en laat ze lezen door PARSeq, RapidOCR, OpenOCR 2, PaddleOCR-VL, GLM-OCR en de eigen lezer. Verandert niets. Verslag: `nakijken\ocr\e34.md`. |
| E.35 | Eigen lezer bijleren | Een helper leert PARSeq bij op dezelfde plaatjes, zonder de lettertypen en video's waarmee E.34 toetst: 50 minuten per beurt, hoogstens 10 beurten. Wordt nog nergens gebruikt. Verslag: `nakijken\ocr\e35.md`. |
| E.36 | De uitlijner van Qwen3 | Legt de tekst van liedjes die iemand al per woord timede op de stem met MMS, WhisperX en Qwen3-ForcedAligner, per taal (Engels, Duits, Frans, Spaans, Italiaans, Portugees, en Nederlands dat hij niet kent). Verandert niets. Verslag: `nakijken\timing\e36.md`. |
| E.28 | PyTorch 2.13 naast het programma | Demucs en torchaudio met de PyTorch van nu en met 2.13 (e28.json) |

**Nieuw in 1.0.262.** Een test die je los stopt, begint na een herstart niet opnieuw, ook niet als hij intussen nog eens was gevraagd.

**Nieuw in 1.0.261.** Het taalmodel krijgt bij een open woord de regels mee: het woord is met OCR gelezen en kan fout zijn, de regel beslist, het woord uit de gedownloade songtekst is waarschijnlijk goed, een andere schrijfwijze (ol' voor all) houdt wat gelezen is, en nooit een spelfout. Het songtekstwoord en een andere schrijfwijze gaan direct naar 100%; een eigen verbetering telt als één stem. Alle eerdere antwoorden worden opnieuw gevraagd.

**Nieuw in 1.0.260.** Na elke ronde van C.16 verwerkt het programma de antwoorden meteen (of bij de volgende start), ook terwijl C.3 loopt; de cd's die in een ronde zitten, blijven voor C.3. C.16 houdt een update niet meer tegen en telt niet mee bij de drie tests tegelijk. Het helpervenster toont wanneer de taak van het taalmodel klaar is. Een test die zijn aantal al heeft gehaald maar nog doorgaat, toont hoeveel rondes nog wachten en bezig zijn.

**Nieuw in 1.0.259.** Songteksten worden gezocht zonder het makerlabel ("[SC Karaoke]"); dat stond eerst in de zoekvraag en daardoor vonden de sites duizenden liedjes niet. M.13 zet eenmalig wat al bewaard was onder de juiste naam; de liedjes die niet gevonden werden, worden opnieuw gevraagd. Het ophalen probeert meer zoekvragen (zonder "feat.", zonder wat na " - " staat, de titel ingekort) en onthoudt onder welke naam een lied gevonden werd.

**Nieuw in 1.0.258.** Liedjes waarvan geen enkele site de tekst heeft, worden een week lang niet opnieuw naar de helpers gestuurd (C.3 en C.15). Een test waarvan al rondes in de rij staan, gaat meteen verder naast de andere tests.

**Nieuw in 1.0.257.** Een helperupdate doet de proefscheiding met Roformer alleen nog als er aan het scheiden iets veranderde; dat scheelt 20 tot 80 seconden per helper. C.16 toont de resterende tijd van zijn ronde en wanneer alle open woorden klaar zijn.

**Nieuw in 1.0.256.** Met het vinkje "Wakker houden" blijft een helper ook tijdens een update wakker: een apart proces houdt de pc wakker tot de nieuwe helper het overneemt. Hebben de helpers ruimte over naast hun songtekstronde (één per helper), dan begint de volgende test al om die ruimte te vullen.

**Nieuw in 1.0.255.** De helpers via de website, de opdrachtbestanden en de YouTube-links zijn openbare onderdelen (map `parts`). De kleurlezer, het meten van het kleurfront en het leren van letters zijn algemeen voor karaokevideo's. C.16 wacht tot een half uur op een helper met een videokaart. Een opdrachtbestand `start.next.json` (of `start.json`) met `"from_version"` wacht tot het programma die versie draait; zo starten tests vanzelf na een installatie. De export naar GitHub neemt nooit databasebestanden, logboeken of half geschreven bestanden mee.

**Nieuw in 1.0.254.** C.17 haalt bij alle helpers de songteksten op van sites die nog niet gevraagd zijn en bewaart elke versie. Het programma meet maandelijks hoe betrouwbaar elke site is (M.12) en gebruikt dat bij het kiezen van de tekst. Een twijfelwoord dat een andere site wel zo heeft, telt als gelezen.

**Nieuw in 1.0.253.** Het taalmodel draait op elke helper met een geschikte kaart (vanaf 3,5 GB); de helper met de grootste kaart krijgt de taak, en het model past zich aan de kaart aan (7B, 14B of 32B).

**Nieuw in 1.0.252.** Het taalmodel blijft op Pav bewaard tussen de rondes (alleen opnieuw ophalen als het ontbreekt; na 30 dagen ongebruikt opgeruimd). Elke soort taak heeft een eigen kleur in het helpervenster.

**Nieuw in 1.0.251.** C.16 werkt in rondes van 4.000 woorden (blijft onder de grens van 3 uur per script); het helpervenster laat zien wat het taalmodel doet.

**Nieuw in 1.0.250.** De computer van het programma doet naast de helpers zelf lichte rondes (songteksten, cd's lezen en afronden), met lage voorrang zodat het venster vlot blijft.

**Nieuw in 1.0.249.** Een helper die voor één taak wordt vastgehouden, sluit zijn extra banen en start ze pas weer als hij vrij is. Het helpervenster laat zien wat het taalmodel doet, en zo'n taak heeft een eigen kleur. Test E.22 meet of het programma zijn timing kan bijstellen uit zijn eigen metingen.

**Nieuw in 1.0.248.** Test E.21 meet probleemwoorden via de tekst eromheen: uitlijnen op de songtekst, herhalingen in het lied en hetzelfde lied elders op 100%.

**Nieuw in 1.0.247.** Kan een gelezen cd niet op de opslag bewaard worden, dan wacht hij en wordt hij later alsnog bewaard. Een register met veel minder liedjes wordt niet over de reservekopie gezet.

**Nieuw in 1.0.246.** Als de opslag niet goed antwoordt, haalt de bibliotheek (M.5) geen bestanden meer weg. Het register van voor de nacht van 8 december wordt eenmalig teruggezet (M.11). Titels die het taalmodel te veel inkortte, zijn teruggedraaid.

**Nieuw in 1.0.245.** Kiest het taalmodel bij een open woord hetzelfde als de songtekst, dan telt dat als twee stemmen: het woord staat vast.

**Nieuw in 1.0.244.** Het programma start C.16 zelf elke nacht rond 02:00 (als het dan aan staat).

**Nieuw in 1.0.243.** C.16 laat het taalmodel op Pav titels opschonen, de taal van twijfelgevallen bepalen, tikfouten in artiesten beoordelen en een stem uitbrengen op open woorden. Site-regels als "17 jaar geleden toegevoegd" gaan uit de songteksten.

**Nieuw in 1.0.242.** Test E.20 meet wat het taalmodel op Pav nog meer kan: of een songtekst bij het lied hoort, de taal, tikfouten in artiesten, omgedraaide namen, niet-gezongen regels, het refrein, titels opschonen en woorden die op elkaar lijken. Uitkomst in nakijken\llm\e20.json.

**Nieuw in 1.0.241.** Tikfouten in artiestnamen worden samengevoegd volgens de nagekeken lijst (config\artiest_tikfouten_nagekeken.txt: "ja" of "nee" per paar); verkeerd samengevoegde artiesten staan weer apart; nieuwe namen worden bij binnenkomst getoetst. Twijfelgevallen komen in nakijken\namen\typos_new.txt.

**Nieuw in 1.0.240.** E.19 vraagt Word nu per woord in de taal van het liedje; E.18 en E.19 meten ook zonder songtekst en tellen hoe vaak twee manieren het eens zijn en dan goed zitten. Pav blijft na E.18 niet meer gereserveerd.

**Nieuw in 1.0.239.** De nagekeken omgedraaide namen (config\omgedraaid.txt) worden doorgevoerd; Orkestband-versies staan onder de echte artiest met "(orkestband)" achter de titel.

**Nieuw in 1.0.238.** Een update wacht op E.18, en na een herstart stuurt E.18 geen tweede taak naar Pav.

**Nieuw in 1.0.237.** E.19 meet hulp bij probleemwoorden (Microsoft Word, woordenlijst, vul-het-gat-model). Liedjes met titel en artiest omgedraaid worden samengevoegd met het goede lied; twijfelgevallen staan in nakijken\namen. Songteksten worden ook gezocht met "The" ervoor of weg en met de naam omgedraaid.

**Nieuw in 1.0.236.** Elke regel bij Activiteit begint met de tijd. E.18 meet nu een groter taalmodel (7B) op Pav.

**Nieuw in 1.0.235.** Artiesten staan onder één naam: omgedraaide namen ("Gaynor, Gloria"), met en zonder "The", en tikfouten worden samengevoegd (M.10; gevonden tikfouten staan in config\artiest_aliassen.txt om na te kijken). Op de website staan geen algemene namen als Children of Christmas meer bij de artiesten; index.php toont altijd de cijfers, het beheer zit op index.php?a=beheer. Het blokje van C.11 laat ook zien hoeveel cd's er in totaal nog te doen zijn.

**Nieuw in 1.0.234.** Een helper blijft tijdens het bijwerken altijd wakker, ook als "Slaapstand uit" niet aangevinkt is.

**Nieuw in 1.0.233.** E.18 meet het taalmodel ook op probleemwoorden en op verkeerd gesplitste regels, met de snelheid per woord en per zin.

**Nieuw in 1.0.232.** Songteksten worden volledig uitgeschreven ("refrein x2" wordt het refrein twee keer), ook de teksten die al in de database staan (M.9). C.15 zoekt songteksten voor liedjes die er nog geen hebben. Nieuwe cd-resultaten krijgen meteen de hoofdletterregels. Helpers ruimen zelf op wat ze niet meer nodig hebben.

**Nieuw in 1.0.231.** E.18 vindt nu de gekozen songteksten; zonder die fix mat hij niets.

**Nieuw in 1.0.230.** E.18 meet een klein taalmodel op de videokaart van Pav. Tijdens die test doet Pav niets anders; daarna ruimt hij het model weer op.

**Nieuw in 1.0.229.** Liedjes zonder taal krijgen bij het starten een taal uit hun uitgelezen tekst of songtekst (M.8), alleen als die duidelijk is.

**Nieuw in 1.0.228.** Het programma voor de webhelpers is weer klein: de database en de update-zips gaan niet meer mee.

**Nieuw in 1.0.227.** Als de nieuwe versie niet op de opslag gezet kan worden, gaat die via de website en lopen de rondes van de webhelpers gewoon door. Een webhelper zoekt de laptop nog maar één keer per uur in het netwerk. Oude kopieën van K.6 gaan na 7 dagen naar _to_delete.

**Nieuw in 1.0.226.** De webserver kan het nieuwe wachtwoord van de opslag nu ontvangen. Maak de serverbestanden, draai kt_server_setup.sh nog een keer en klik op 'Opslaan en opnieuw verbinden'.

**Nieuw in 1.0.225.** 'Stop na huidige rondes' is rood zolang de stop geldt, in het programma en op de helpers (ook als hij met de knop voor iedereen is gegeven); nog een keer klikken neemt hem terug. Bij een nieuwe start van het programma wordt een openstaande stop voor de helpers teruggenomen, zodat een helper die toen niet bereikt werd hem later niet alsnog krijgt. Na een stop starten de helpers geen extra baan meer.

**Nieuw in 1.0.224.** In Instellingen staat 'Aanmelden bij de shares': vul gebruiker en wachtwoord in (je Microsoft-account) en kies 'Opslaan en opnieuw verbinden'. Het wachtwoord wordt versleuteld bewaard, komt in het wachtwoordbeheer van Windows, gaat naar de webserver en versleuteld naar elke helper van de share. Maak daarvoor één keer opnieuw de serverbestanden en voer kt_server_setup.sh opnieuw uit op de server.

**Nieuw in 1.0.223.** De website laat zonder code de liedjes in cijfers zien: totalen, kwaliteit, talen, groei naar 100%, de artiesten met de meeste liedjes en wat er nu draait. Zonder merken en zonder namen van bestanden of computers. Het programma stuurt de cijfers elk uur. Maak daarvoor één keer opnieuw de serverbestanden en zet index.php op de server.

**Nieuw in 1.0.222.** Zonder project staan de helpers nu onder de stopknoppen, op de plek van de klankclusters, en alleen zoveel rijen als daar passen. Ze lopen niet meer over de knoppen heen.

**Nieuw in 1.0.221.** Zonder gekozen project verdwijnt het blok klankclusters. De stopknoppen krijgen dan ruimte en de helpers staan op meer rijen (maximaal 6), met bredere blokken waarop meer te lezen is. Terug naar het oude venster: zet in config\gui_layout.json {"helpers_wide": false}. Een helper toont nu zijn eigen versie (1.0.221). Rondes van een computer die 10 minuten niets meer zegt (slaapt of staat uit), gaan terug naar de anderen.

**Nieuw in 1.0.220.** Ook de laatste losse bestanden per liedje staan nu in de database: wat K.6, K.1 en K.10 per video lazen, wat C.8 van een cd las en de taal van de cd's. M.6 haalt ze één keer binnen en zet de bestanden opzij. De dagelijkse kopie van de database gaat niet meer helemaal door het geheugen.

**Nieuw in 1.0.219.** Wat er van een liedje bewaard wordt (cd-lezingen, KaraFun-afrondingen, songteksten) staat nu alleen nog in de database. Het programma, de helpers, Pav en de tests kijken daar. M.6 haalt bij de eerste start de oude bestanden nog één keer binnen en zet ze daarna opzij in _to_delete. De .txt-teksten, de timing op 100% en de plaatjes blijven bestanden.

**Nieuw in 1.0.218.** De bibliotheek is nu één database (kt_songs.db): artiesten, liedjes, bestanden, wat er van een bestand is gelezen, songteksten, koppelingen en wat er met een bestand gebeurde. Bij de eerste start zet M.6 eenmalig de losse bestanden erin (cd-lezingen, KaraFun-afrondingen, songteksten, tegenhangers, verplaatsingen naar 100 procent). De lijst library.csv is vervallen.

**Nieuw in 1.0.217.** Een test zoekt bij een (her)start niet meer alles opnieuw af. K.6 legt zijn plan één keer vast en gaat na een herstart meteen verder met wat nog niet gedaan is. De lijsten van KaraFun-video's en cd's komen uit de bibliotheek. Het register houdt per cd en KaraFun-video bij met welke programmaversie hij het laatst is uitgelezen.

**Nieuw in 1.0.216.** Op een helper met een grafische kaart lezen RapidOCR en PARSeq (K.6, C.11) op de kaart: op Pav 2,25 keer zo snel. Die baan pakt eerst de rondes die op de kaart kunnen. Terwijl de kaart werkt blijft de processor onder 70 procent: geen extra banen erbij, boven 70 procent stopt de nieuwste na zijn ronde (temperatuur). E.16 is weg; metingen gaan met E.17. Nieuwe helperversie 1.0.216.

**Nieuw in 1.0.215.** De bibliotheek (M.5): elk liedje één keer in het register, met al zijn bestanden als versies (100 procent, cdg, KaraFun, overige video; mp3 later), of er een eigen achtergrond kan, en de taal (een Nederlandse artiest telt als Nederlands). Het programma werkt hem meteen bij bij elke verhuizing naar 100 procent en elke download, en vergelijkt bij elke start de mappen op de opslag (door Pav). E.17 draait een script op een helper zonder nieuwe versie. M.2 kijkt van nieuwe helpers of hun grafische kaart beter geschikt is.

**Nieuw in 1.0.214.** E.16 ziet de kaart van Pav ook vanaf een extra baan.

**Nieuw in 1.0.213.** E.16 probeert de kaart van Pav (GTX 1650) met onnxruntime-gpu 1.22.

**Nieuw in 1.0.212.** E.16 zegt welke kaart Pav heeft en waarom de lezers er (nog) niet op draaien.

**Nieuw in 1.0.211.** E.16 meet of de tekstlezers van K.6 sneller zouden zijn op de grafische kaart van Pav. Er verandert niets.

**Nieuw in 1.0.210.** C.14 maakt een klein woord nooit groot meer (de eerste keer werden la, y en e in Spaanse liedjes LA, Y en E); de originelen zijn teruggezet en opnieuw goedgezet.

**Nieuw in 1.0.209.** Weigert YouTube het internetadres van de laptop voor die dag (daglimiet), dan gaat het KaraFun-downloaden verder via de helpers met een ander internetadres - per adres maar één helper tegelijk (M.4 op het bord). Elke dag kijkt M.2 ook of er van de modellen van Hugging Face (Whisper e.d.) een nieuwere versie is; dat staat dan in het log, het programma vervangt ze niet vanzelf. Een extra baan van een helper start meteen, zonder de versies na te kijken (nieuwe helperversie 1.0.209).

**Nieuw in 1.0.208.** C.14: namen van meer woorden (New York) houden hun hoofdletters; Duitse liedjes blijven zoals ze zijn (zelfstandige naamwoorden met een hoofdletter); I'ma en I’m tellen als I. De helpers kopiëren bij een update niet meer de mappen nakijken, updates, beheer en archief (nieuwe helperversie).

**Nieuw in 1.0.207.** Twee taken tegelijk voor Pav blokkeren elkaar niet meer. De eerste baan van Pav die vrijkomt pakt de taak (ook een extra baan); de andere banen maken af waar ze mee bezig zijn en pakken niets nieuws. Hiervoor krijgen de helpers een nieuwe versie (1.0.207).

**Nieuw in 1.0.206.** C.14 kijkt de hoofdletters van alle liedjes op 100 procent na: alleen een hoofdletter aan het begin van een zin, bij I en bij namen uit config\case_keep.txt; God en de woorden voor hem zoals ze staan, maar overal in het lied hetzelfde. Nieuwe liedjes op 100 procent krijgen dezelfde regels.

**Nieuw in 1.0.205.** Naast een test met voorrang loopt de rest van de rij gewoon door. Een taak voor Pav: Pav pakt niets anders op tot hij de taak begon. Pav krijgt er langer voor (30 minuten als hij weg is, 3 uur als hij bezig is).

**Nieuw in 1.0.204.** Een test die al wacht en voorrang krijgt, gaat naar voren en houdt dat na een herstart.

**Nieuw in 1.0.203.** De KaraFun-letters: de grootte van een lettertype gaat nu naar de kleine letters, en de meting lijnt de woorden uit (een gemiste spatie maakte alles erna fout). Het leren begint daarom opnieuw (glyphs3.json). K.6 doet eerst de video's die nog niet op 100 procent staan; van video's op 100 procent leest hij nog 8 regels in plaats van alle. Een test die voorrang had, houdt die na een herstart.

**Nieuw in 1.0.202.** K.6 kopieert de video's niet meer eerst naar de laptop: de helpers lezen ze op de opslag. Daardoor staan er 200 rondes klaar in plaats van 20. Rondes van K-tests gaan voor alle andere.

**Nieuw in 1.0.201.** Het programma ruimt zelf op (M.3, bij de start en daarna elke dag). Een opdracht in `commands` verdwijnt als hij is uitgevoerd. Oude updates (behalve de 2 nieuwste versies), logs ouder dan 30 dagen en restanten gaan naar `_to_delete\clear_up_<datum>`. K.6 haalt zijn video's uit het register en zoekt de opslag niet meer zelf af; de lijst van de video's maakt Pav.

**Nieuw in 1.0.200.** KaraFun-letters: K.6 leert de letters per lettertype (hoofd- en kleine letters apart, met hun hoogte en plaats op de regel) en leest elke regel er ook mee om te meten hoe vaak dat klopt. Pas als het 99 procent van minstens 500 woorden goed heeft, telt het als derde lezer voor K.1. K.13 legt geen lege set meer vast.

**Nieuw in 1.0.199.** KaraFun: een woord dat K.1 en een tweede lezer (PARSeq of RapidOCR) hetzelfde lezen, telt als bevestigd. De cd-regels voor de vergelijking haalt Pav op, alleen van de liedjes van de video's. In het register staat per video wat hem van 100 procent afhoudt. K.13 is de vaste meetset van 200 KaraFun-video's. De mappen uit C:/Muziek staan voortaan in C:/Muziek/KaraokeTool (beheer, archief, nakijken, updates, web).

**Nieuw in 1.0.198.** Het programma houdt een register bij van de cd's (data\kt_songs.db): waar ze staan, dubbel of niet, gelezen of waarom niet, compleet, taal. C.11 kijkt alleen nog naar wat nieuw of veranderd is en vinkt af wat er gebeurt; de dagelijkse hertelling is weg. Bij elke keer afsluiten (ook voor een update) en elk uur gaat er een kopie naar kt_media\_backup op de opslag. Een update wacht op werk dat niet onderbroken mag worden. In commands\status.json staat wat er nu loopt.

**Nieuw in 1.0.197.** Een test die na een herstart verdergaat, houdt niet meer al zijn antwoorden in het geheugen (C.11 liep op 2 december tot 23 GB). Een test die stopte omdat hij even niets van het programma hoorde, begint vanzelf opnieuw. Het programma bepaalt de volgorde van de rondes voor de helpers; nieuwe verdeelregels vragen daardoor geen nieuwe helperversie meer. Acties (M.1, M.2) verdwijnen 10 minuten nadat ze klaar zijn van het bord. C.13 vult de vaste set eenmalig aan tot 200.

**Nieuw in 1.0.196.** C.13 is de vaste meetset: 200 cd's die volledig aan hun gedownloade songtekst voldoen en waarvan elk woord zijn tijd van de cd zelf heeft. De lijst staat in config\vaste_set_cd.txt (een regel weghalen of erbij zetten mag). Elke keer dat C.13 draait, meet hij het programma tegen die vaste regels en tijden en schrijft een regel per versie in measures_c13.csv.

**Nieuw in 1.0.195.** Een gelezen cd wordt meteen bewaard, ook als het leren achterloopt. De tussenronde C.11T en het lezen krijgen elk de helft van de helperrijen.

**Nieuw in 1.0.194.** De tussenronde C.11T laat Pav kijken welke cd's gelezen en compleet zijn. De lijst voor de tweede nakijkers wordt apart gemaakt (hooguit 1x per uur). In het log staat waarom cd's (opnieuw) gelezen moeten worden, en per deel hoeveel lezingen mislukten.

**Nieuw in 1.0.193.** De tussenronde C.11T deelt na een herstart meteen al zijn rondes uit (geen proef van 2 rondes meer).

**Nieuw in 1.0.192.** Een stille test komt pas na een minuut in het log. Kan een helper niet bij de opslag, dan staat in het log het pad waar die helper zelf zocht.

**Nieuw in 1.0.191.** De tussenronde C.11T en het lezen van C.11 krijgen om en om een helper.

**Nieuw in 1.0.190.** C.11 loopt elke 5 delen de gelezen cd's na met wat tot dan toe geleerd is (C.11T, naast het lezen, de helpers houden werk); de eerste keer alles wat al gelezen is. Aan het einde gaan alle cd's die nog niet op 100 procent staan nog eens door de laatste ronde, met alles wat geleerd is. Het overzicht staat in c11t.csv.

**Nieuw in 1.0.189.** Het leren van de tekens van gelezen cd's gebeurt naast het uitdelen; de helpers wachten er niet meer op.

**Nieuw in 1.0.188.** C.11 zet 200 rondes klaar voor de helpers in plaats van 60.

**Nieuw in 1.0.187.** C.11 onthoudt wat nog gelezen moet worden en gaat na een herstart of update meteen verder; na 24 uur wordt de collectie opnieuw geteld. Wat Pav voor het programma doet, staat met voortgang in het venster. Songteksten ophalen doen de helpers, ook als alleen songteksten ontbreken, en het uitdelen loopt door terwijl hun antwoorden bewaard worden. De website neemt geen rondes meer weg voor helpers thuis die op werk wachten.

**Nieuw in 1.0.186.** De publieke kopie voor GitHub noemt de laptop MainPC; de export stopt daar niet meer op.

**Nieuw in 1.0.185.** De computer waar de opslag aan hangt (config\storage_host.json, bijvoorbeeld Pav) doet de start van C.11 op zijn eigen schijf; pakt hij het niet binnen tien minuten, dan doet het programma het zelf. De songteksten voor het lezen van cd's halen de helpers op.

**Nieuw in 1.0.184.** C.11 onthoudt de vingerafdrukken van de cd's, zodat zijn start niet meer uren duurt, en het bord laat elke stap van de start zien.

**Nieuw in 1.0.183.** Een test die tijdens zijn run opnieuw gevraagd wordt, draait alleen nog een keer als er daarna iets nieuws kwam. Een KaraFun-video op 100% wordt door één test afgerond. C.11 begint in minuten in plaats van uren. De server koppelt de opslag opnieuw als die bij het opstarten weg was (installatiescript van de server één keer opnieuw uitvoeren).

**Nieuw in 1.0.182.** C.11 pakt het volgende deel van 500 als de laatste rondes van het vorige uitgaan, zodat de wachtrij niet leegloopt. C.12 leest de cd's op 100% die nog met een oudere lezer gelezen zijn opnieuw. De kopie naar de opslag (M.1) en het bijwerken van de hulpprogramma's (M.2) staan met hun voortgang op het bord.

**Nieuw in 1.0.181.** K.1 neemt regels van de kleurlezer alleen over als die de video ongeveer even goed las als K.1 (uit K.10: zo blijven 758 van de 790 verbeteringen en verdwijnen 111 van de 150 verslechteringen); de tijden neemt hij altijd over. Het K.1-verslag zegt wat de kleur deed.

**Nieuw in 1.0.180.** De kopie naar de opslag (en daarmee de verhuizing) loopt weer; sinds 1.0.177 viel hij meteen om. Een website die het programma voor de helpers weigerde, wordt elk uur opnieuw geprobeerd.

**Nieuw in 1.0.179.** Weigert de website het programma voor de helpers, dan wordt het niet steeds opnieuw gestuurd.

**Nieuw in 1.0.178.** Het programma voor de helpers wordt één keer per versie op de website gezet (via de website zelf als die het op de opslag niet ziet).

**Nieuw in 1.0.177.** K.12 stopt voor die dag met zoeken als YouTube zegt dat er te veel gevraagd is; geweigerde artiesten komen de volgende dag eerst. Een artiest van de cd's telt pas als Nederlands bij twee Nederlandse cd's. Video's die YouTube nooit geeft, probeert K.12 niet opnieuw (config\nl_karaoke_geweigerd.txt). K.10 ruimt bij zijn start alle kopieën van video's op die geen ronde nu nodig heeft. De video's (KaraFun, cd's, wat gelezen is) en de kleine kopieën verhuizen naar de opslag: zodra alles er gelijk staat, werkt het programma daar en gaat het hier weg (config\storage_move.json; opslag niet bereikbaar: bij de volgende start opnieuw). Gebruiker en wachtwoord van de opslag staan bij Instellingen, Opslag (NAS).

**Nieuw in 1.0.176.** Zegt een test 20 seconden niets, dan staat op zijn balk waar hij in de code mee bezig is en hoe lang al. K.10 zegt wat hij doet en neemt de metingen van eerder over in plaats van alles opnieuw te meten.

**Nieuw in 1.0.175.** K.12 slaat een zoekopdracht die YouTube weigert over (met de reden in het log) en zoekt verder; alleen als de sleutel geweigerd wordt, stopt het zoeken voor die dag.

**Nieuw in 1.0.174.** Een stopbestand kan tests noemen (`{"tests": ["K.1"]}`): alleen die stoppen. Tests in `config\held_tests.json` start het programma niet zelf (wel met de hand). Helpers die via de website werken, werken zich daar bij, geven nooit op en gaan terug naar de laptop zodra die er is. K.10 slaat over wat al gelezen is. K.12 zoekt ook in kanalen, op Nederlandse artiesten en met meer zoektermen, en zegt waarom video's afvielen.

**Nieuw in 1.0.173.** yt-dlp en ffmpeg worden eens per dag via winget bijgewerkt (programma en helpers), de versies staan in het log; een helper met oudere hulpprogramma's start na zijn ronde opnieuw. Voor het downloaden van YouTube start het programma de PO-token-server van bgutil als die er is.

**Nieuw in 1.0.172.** Grote tests gaan in delen van 500 (C.3.1, C.3.2 ...) en zetten zichzelf weer in de rij. Nieuwe code kan naast het programma worden klaargezet: tests die daarna starten draaien erop, zonder het programma opnieuw te starten; de echte installatie volgt als niets loopt.

**Nieuw in 1.0.171.** K.11: ondertitels van de Disney-films waarvan we liedjes hebben (33 films, 133 liedjes) van OpenSubtitles, Nederlands gesproken versie eerst; het programma start hem zelf een dag en een minuut na de vorige keer en leert hoeveel downloads per dag mogen. Nieuw: K.12, Nederlandse karaoke van YouTube, tegen de tekst van onze cd's. Lukt de vertaling, dan komt er een kopie in karaokevideo\vertaald onder de Nederlandse titel (of met (Nederlands) erachter). Instellingen > Vertalen: de sleutel van OpenSubtitles en de lijst Nederlandse titels.

**Nieuw in 1.0.170.** C.3 haalt de songteksten van nieuwe cd's vier tegelijk op en zegt in het log hoe ver hij is. C.11 telt voor een taalmap alleen de cd's van de collectie.

**Nieuw in 1.0.169.** De cd-collectie op de opslag (kt_media\cd_collectie) doet mee: C.11 haalt cd's die we al hebben (zelfde grootte en inhoud) naar _dubbel, leest de nieuwe in porties (eerst 200) en zet talen behalve Engels en Nederlands vanaf 10 liedjes in een eigen map. Er wordt niets verwijderd.

**Nieuw in 1.0.168.** KaraFun-regels worden nu ook aan hun kleuren herkend: per video de zangkleur(en), wanneer elke regel komt, gezongen wordt en gaat. K.10 meet dat tegen de songtekst en geeft K.1 de juiste tijden van de regels en de regels die de lezing miste.

**Nieuw in 1.0.167.** Een helper met 'slaapstand uit' blijft nu ook wakker tijdens het updaten: de installatie zelf houdt de computer wakker zolang ze bezig is (hoogstens vier uur). KaraFun-video's worden beter gelezen: K.6 bekijkt een regel eerst terwijl hij nog wit is en nog eens als hij gezongen is, leest de strook van de regel ook op dubbele grootte, meet hoe de kleur door de regel loopt (woordtijden voor regels zonder kleurfront), zoekt in stukken zonder regel naar gemiste regels en leert de letters. K.8 houdt alles tegen de gouden set; K.9 kijkt naar de ondertitels op YouTube. nakijken_per_video.csv zet de open woorden per video, de kortste eerst.

**Nieuw in 1.0.166.** Een karaoke-CD van hetzelfde liedje bevestigt de woorden van een KaraFun-video die hij op dezelfde plek in de regel heeft (gelezen op de CD); zo'n woord telt dan ook niet meer als afwijkend van de songtekst. 3144 CD's van KaraFun-liedjes zijn erbij gekomen.

**Nieuw in 1.0.165.** K.6 leest nu ook de video's die nog niet op 100% staan (alleen de regels met een woord dat anders is dan de songtekst); wat PARSeq of rapid op het scherm lezen, beslist dat woord bij het afronden in K.1. Nieuwe actie K.7 Originelen ophalen: zoekt van de liedjes in config\originelen_gezocht.txt het origineel op YouTube (directe links in originelen_links.csv) en downloadt het geluid naar de map originelen, met een eigen archief.

**Nieuw in 1.0.164.** KaraFun-video's: een regel zonder kleurovergang krijgt de timing van de regel (woorden verdeeld over de tijd dat de regel in beeld is, gemarkeerd als regeltiming); regels uit de songtekst die de video niet toont, tellen niet mee als er in de video geen ruimte voor is. K.1 rondt alles opnieuw af. CD's: een woord dat PARSeq of rapid in C.10 net zo las als de CD, telt als gelezen.

**Nieuw in 1.0.163.** Een CD-woord dat een of twee letters korter is dan het woord in de songtekst op die plek ("te" voor "the", letters die elkaar raken), krijgt het woord uit de songtekst, ook als het exact gelezen was. C.9 zet de nieuwe lezing van CD's die compleet blijven in karaokecd_read (de oude gaan naar _to_delete); een tekst die je zelf veranderde, blijft staan.

**Nieuw in 1.0.162.** Elke helper in het netwerk krijgt een eigen sleutel op de website (met de naam van de computer), zodat hij net als een webhelper apart te zien en in te trekken is; het hoofdprogramma maakt die zelf. Een laatste regel die zonder kleur nog eens in beeld komt, telt niet meer als eindscherm.

**Nieuw in 1.0.161.** K.1 rondt elke video opnieuw af met de regels van 1.0.160.

**Nieuw in 1.0.160.** Video's: een refreinregel die later opnieuw in beeld komt, wordt niet meer weggelaten als 'echo' (alleen binnen 6 s van dezelfde gezongen regel); woorden die bij een letter met accent gesplitst werden (sensu alite) worden samengevoegd; KaraFun-regels bovenin tellen mee naast die in het midden. Webhelpers krijgen de rondes in dezelfde volgorde als de helpers thuis (eerst begonnen test eerst), en meer per webhelper.

**Nieuw in 1.0.159.** Helpers updaten weer (ook via de website): de installatie zoekt de helperversie van het programma, niet de programmaversie. Een wijziging die alleen het programma raakt, is geen update voor de helpers.

**Nieuw in 1.0.158.** Ook C.3, C.9, K.1 en K.5 draaien in een eigen proces. De kleine videokopieën van K.1 en E.3 gaan ook naar de opslag (`video_clips`), en helpers in het netwerk lezen ze daar. CD-teksten krijgen hoofdletters volgens de zinsregels (ook bij CD's in hoofdletters), i/l/I-verwisselingen worden hersteld (aii → all), aftellen en aanwijzingen ("- - - -", "4 bar", "break") staan niet meer in de tekst. Bij video's wint de songtekst een klein verschil (ook Brits/Amerikaans), de apostrof van het scherm blijft (evenin'). C.9 zet CD's die niet meer compleet zijn terug naar nakijken (karaokecd_read/sent_back_c9.csv).

**Nieuw in 1.0.157.** Tests van de wachtrij (C.10, K.6, E.3, E.13, E.14, E.15) draaien in een eigen proces (`python -m modules.test_child ... --test=C.10`), zodat het venster altijd reageert; hun logregels staan in het dagelijkse log met de testcode ervoor. De karaoke-video's, CD's en KaraFun-video's worden gekopieerd naar `kt_media` op de extra opslag (alleen nieuw of gewijzigd, er wordt daar nooit iets verwijderd); helpers in het netwerk lezen CD's en video's van C.3, C.10 en K.6 van daar.

**Nieuw in 1.0.156.** Tests worden afgemaakt in de volgorde waarin ze begonnen (binnen een test op gewicht). Het programma doet zelf geen rondes zolang er twee of meer helpers zijn: eerst het venster, dan het uitdelen. Een stille helper verdwijnt na een half uur uit beeld. Webhelpers krijgen meer rondes klaar. Een helper gaat pas na 15 minuten zonder gedeelde map naar de website, en pas terug als de map 15 minuten bereikbaar was. E.3 meet een vaste steekproef (40/30/40 video's).

**Nieuw in 1.0.155.** Een helper die langer dan 3 uur stil is, wordt niet meer gemeld en heeft geen blokje meer; een helper die zo lang weg was (uit, slaapstand) laat zijn ronde los. Helpers updaten alleen nog als er aan de helper zelf iets verandert (eigen helperversie); nieuwe tests hebben geen update nodig. K.6 kijkt naar een regel net na het verschijnen en zo nodig op drie latere momenten.

**Nieuw in 1.0.154.** E.3 meet nu alle video's met een waarheid, en ook "samen": rapid1, rapid3 en PARSeq lezen elk beeld en wat er twee gelijk lezen telt. Het updatevenster van een helper opent geminimaliseerd. Het helpervenster onthoudt zijn plek en grootte (in window.json naast de helper) en komt na een update of herstart daar terug, geminimaliseerd als het dat was.

**Nieuw in 1.0.153.** PARSeq ook voor video's: rapid vindt de regels, het programma knipt een regel op de ruimtes tussen de letters in woorden en PARSeq leest elk woord; rapid blijft de tweede meter. E.3 meet dit tegen de rapid-lezers; pas daarna wordt het de standaard. Nieuwe test K.6 leest de video's op 100% opnieuw met PARSeq en rapid; er verandert niets.

**Nieuw in 1.0.152.** De CD's worden gelezen met PARSeq, met rapid als tweede meter: lezen ze een woord anders, dan telt dat woord als onzeker. De Windows-tekstlezer is weg. Nieuwe test C.10 leest de CD's op 100% opnieuw met PARSeq en rapid en telt per CD de twijfelwoorden en de woorden waar een tweeling-CD een ander antwoord kreeg; er verandert niets. C.3 leert de letters nu ook van de antwoorden van de beoordelaars.

**Nieuw in 1.0.151.** De rondes staan op gewicht: hoe lang zo'n ronde gemiddeld duurt, daarna hoeveel geheugen hij vraagt. De grote computers (de snelste helft) pakken van boven, de zwaarste die ze aankunnen; de kleine computers en de extra banen pakken van onder, de lichtste eerst. Een soort ronde die nog nooit gedaan is telt als zwaarste. Geen voorrang meer voor CD- of K.1-rondes en geen verdeling per test; alleen een controle van een computer zelf gaat bij die computer voor. In het venster staan de helpers van groot naar klein.

**Nieuw in 1.0.150.** E.13 meet ook PARSeq en de Windows-tekstlezer; nieuwe metingen E.14 (zelfde lied op 100% als controle) en E.15 (CD-letters leren uit de antwoorden). De volgorde voor de tweede beoordeling gaat nu per woord met maar één antwoord.

**Nieuw in 1.0.149.** Het programma verwerkt de antwoorden van de beoordelaars elk half uur (niet tijdens C.3 of C.9), zonder de CD opnieuw te lezen; een CD die daardoor compleet is gaat naar karaokecd_read. Een helper stopt met een ronde waarvan de test al klaar is.

**Nieuw in 1.0.148.** Test E.13 leest de woorden die twee beoordelaars gelijk kozen opnieuw met elke tekstlezer, en laat zien of lezers samen hun eigen fouten opvangen.

**Nieuw in 1.0.147.** Ziet één baan van een helper een nieuwe versie, dan neemt geen enkele baan nog werk aan tot na de installatie. Helpers via de website starten nu ook extra banen als er ruimte is. Op de beheerpagina van de website maak je een gebruikerslink met een korte code: wie die opent, kan alleen een helper installeren (naam, Windows of Linux, download). Een nieuwe gebruikerslink maakt de oude ongeldig.

**Nieuw in 1.0.146.** Helpers via de website vielen sinds 1.0.140 om; dat is hersteld. Start een gestopte webhelper één keer opnieuw.

**Nieuw in 1.0.145.** De taken krijgen nooit meer een hele tekst, alleen losse woorden met twijfel; een CD zonder internettekst is af als elk woord bewezen is (door de beoordelaars of doordat de tekstlezer hetzelfde las). Video's worden gelezen met de nieuwste tekstlezer (sneller, betere spaties). E.5 is weg. Een helper die wordt verwijderd meldt dat zelf, en het programma ruimt hem meteen op; een helper op Linux die door het systeem wordt gestopt, meldt dat ook.

**Nieuw in 1.0.144.** Een helper waar een week niets van is gehoord, is verloren: zijn gegevens gaan weg en hij wordt niet meer gemeld. Komt hij terug, dan staat hij er gewoon weer. Een helper via de website pas na drie weken; dan trekt de site ook zijn sleutel in. Opnieuw installeren via de site zet dan alleen een nieuwe sleutel neer, de rest blijft staan.

**Nieuw in 1.0.143.** Een woord van een CD telt ook als goed als één beoordelaar koos wat zowel de letters van de CD als de tekstlezer lazen: twee losse lezingen van de CD zelf plus een beoordelaar. W.1 is weg.

**Nieuw in 1.0.142.** Het programma zet de bestanden die één keer zijn beoordeeld op een lijst (`_tweede_volgorde.txt`), met de minste open woorden bovenaan. De tweede beoordelaars werken die lijst van boven af af, zodat een CD of video zo snel mogelijk op 100% komt.

**Nieuw in 1.0.141.** Een woord geldt pas als goed als twee beoordelaars hetzelfde kozen, of één beoordelaar plus een geleerde regel. Taken 4 tot en met 7 beoordelen als tweede (map answers_haiku2). E.7 meet niet met een video die meer dan 10 seconden verschoven is (een andere versie).

**Nieuw in 1.0.140.** Een helper die niets heeft waarvoor hij genoeg geheugen heeft, neemt toch een ronde; lukt die niet, dan doet een grotere computer hem. Grotere helpers zonder werk doen zulke rondes aan het eind dubbel, netjes verdeeld (eerst elke ronde één keer). Hoeveel geheugen een ronde vraagt, volgt nu de laatste rondes in plaats van de zwaarste ooit. C.3 slaat CD's zonder beeld ("No Graphics") over.

**Nieuw in 1.0.139.** Een test die klaar is, ruimt niet meer de mappen op die een andere test nog nodig heeft (E.7 stopte op "pad niet gevonden" toen C.8 klaar was).

**Nieuw in 1.0.138.** De antwoorden van de tweede geplande taak (map answers_haiku) tellen nu ook mee. Het venster blijft niet meer seconden hangen terwijl het testoverzicht een tijd schat of het statusbestand schrijft. QQ Music wordt rustiger gevraagd en bij een weigering nog een keer.

**Nieuw in 1.0.137.** Naast de geplande taak kan Codex (en later Copilot) open woorden beoordelen, elk in een eigen map in nakijken_taak (answers_codex, answers_copilot). Het programma neemt hun antwoorden over zoals die van de taak; een woord dat ze verschillend beantwoorden blijft open.

**Nieuw in 1.0.136.** Twee nieuwe songtekstsites: QQ Music en YouTube Music (aan te zetten en uit te zetten zoals elke site bij de instellingen). E.4 vraagt niet meer alle KaraFun-video's, maar hooguit 300, en laat zijn voortgang zien; Kugou is eruit (vond bijna niets). Een helper neemt pas werk aan met minstens 7 GB geheugen. De installer voor Linux is voor een gewone Linux-computer (niet voor een live-cd): hij controleert vooraf geheugen en schijfruimte.

**Nieuw in 1.0.135.** Op de website kun je bij Nieuwe helper nu ook Linux kiezen: je krijgt een .sh-bestand, dat je op de Linux-computer start met bash bestand.sh (het vraagt een keer om het sudo-wachtwoord voor ffmpeg). Zo'n helper rekent alleen op de processor, zonder Roformer, videokaart of extra banen, en start vanzelf na het opstarten. Verwijderen: bash ~/.local/share/KaraokeToolHelper/app/helper/install_helper.sh /remove. Een helper die via de website is geïnstalleerd, trekt bij het verwijderen (ook op Windows) zijn sleutel op de website in.

**Nieuw in 1.0.134.** De videolezer leest alleen nog beelden die veranderd zijn (E.11: dezelfde regels, 17 procent minder kijken); test E.11 is weg. E.7 maakt geen karaoke meer met internettekst en videotekst samen (dat was slechter dan elk apart). E.4 vraagt Megalobiz niet meer, maar wel Kugou, QQ Music en YouTube Music (zonder account). Een ronde op een helper die zonder geheugen kwam of op het netwerk stukliep, wordt opnieuw gedaan. C.8 neemt alleen CD's mee die C.3 al gelezen heeft. Wat de geplande taak vaak genoeg op dezelfde manier oplost (minstens 20 keer, 99 procent dezelfde keus), doet het programma voortaan zelf; het houdt dat bij in nakijken_taak\learned.json.

**Nieuw in 1.0.133.** De variant 'Roformer karaoke, drie modellen samen' is uit 1.5.14 gehaald: die crashte te vaak. Zijn rondes die nog wachten, gaan uit de rij als 1.5.14 verdergaat. De computercontrole 1.5.18 laat de drie modellen samen nog maar op 15 seconden geluid lopen, zodat die proef kort blijft.

**Nieuw in 1.0.132.** De tijd van elke klaargekomen ronde telt meteen mee, ook van een test die nu niet draait; na de eerste ronde van een helper heeft de tweede dus een verwachte eindtijd. Een helper die een soort ronde nog nooit deed, krijgt de tijd die de anderen erover deden, en een soort ronde die nog niemand deed de tijd van verwante rondes. Extra banen op een helper nemen geen zware rondes meer (scheidingen, hele liedjes), ook niet als de processor erbij laag blijft omdat de videokaart het werk doet.

**Nieuw in 1.0.131.** Een test die al zijn kopieën heeft gemaakt, blijft niet meer wachten op rondes die nooit komen (K.1 stond zo uren stil). Het blokje van het hoofdprogramma zegt nu per test hoeveel rondes op een computer wachten, hoeveel er bij welke helper liggen en hoeveel het programma zelf doet, of dat de test nog nieuwe rondes moet klaarzetten.

**Nieuw in 1.0.130.** Het venster blijft minder vaak hangen (tijdschatting en opruimen kosten bijna niets meer) en K.1 leest op het hoofdprogramma geen hele video's meer. Een regel die in meerdere beelden is gelezen, stemt per woord. De lezer leert geen woordverbeteringen meer. Bij CD's telt een woord dat niet in de songtekst staat alleen als de tekstlezer op die plek hetzelfde las. Nieuwe test K.5 houdt de afgeronde KaraFun-video's opnieuw tegen de songtekst (fouten per duizend woorden). De tests C.2 en E.12 zijn weg. Letters die op een CD aan elkaar vastzitten worden uit elkaar gehaald met de losse letters van dezelfde CD. Woorden die daarna nog open staan gaan naar de map nakijken_taak (naast de map van het programma): in open staat per CD of video wat er te kiezen valt, in answers zet de geplande taak (of de chat) zijn keuze; het programma neemt een antwoord alleen over als het een van de aangeboden woorden is, of - bij een CD - als de tekentjes het woord echt spellen.

**Nieuw in 1.0.129.** Een helper wordt pas van een soort ronde uitgesloten na drie fouten in dezelfde test (was één), voor een uur (was drie), en een helper die opnieuw start - bijvoorbeeld na een wijziging in zijn instellingen - is nergens meer van uitgesloten. Een bestand close.json in kt_work\commands laat het programma zijn eigen ronde afmaken en daarna sluiten (voor een herstart van Windows); de tests gaan verder bij de volgende start.

**Nieuw in 1.0.128.** Een eigen ronde van het hoofdprogramma die tien keer zo lang duurt als verwacht (minstens een half uur), gaat terug naar de helpers; het logboek zegt waar hij stilstond. K.1 gaat niet verder met een afrondrun van voor 1.0.126 (andere regels), maar begint een nieuwe.

**Nieuw in 1.0.127.** De website voor helpers krijgt alleen rondes die een webhelper daar kan doen, en weegt per minuut hoogstens 40 nieuwe rondes; zo blijft hij niet hangen als een test veel rondes tegelijk uitzet. Het logboek noemt bij nieuw werk de test die vooraan komt.

**Nieuw in 1.0.126.** 100% is strenger: alleen tegen een songtekst (een woordenlijst alleen is geen bewijs), en een woord op een plek waar de songtekst een ander woord heeft telt niet als bevestigd (CD's en KaraFun-video's). Een KaraFun-video op 100% blijft naast zijn tekst, timing en geluid in karafun_read staan.

**Nieuw in 1.0.125.** Bij karaoke-CD's vormen twee letters die elkaar raken ("tt", "th", "ft") één tekentje dat als één letter geleerd was; daardoor stonden er CD's op 100% met "litle", "te" en "dow". Zo'n tekentje, veel breder dan zijn letter, telt nu als onbekend en het woord komt uit de songtekst. Een woord dat een letter of twee korter is dan het woord in de songtekst op die plek, telt niet meer als bevestigd door een woordenlijst of andere CD's (ook bij KaraFun-video's). Nieuwe test C.9 rondt alle CD's op 100% opnieuw af en registreert ze in karaokecd_read\nacontrole_c9.csv; er wordt niets verplaatst.

**Nieuw in 1.0.124.** In Instellingen, groep KaraFun downloaden, staat onder de volgende en de laatste keer wat de laatste ronde opleverde: nieuw geplaatst, beter vervangen, overgeslagen (waarvan al als CD en in een andere taal) en mislukt. Dubbelen gaan pas weg als er een versie op 100% staat: een tweede video of CD van hetzelfde liedje blijft ernaast staan als "(2)"; staat er een op 100%, dan gaan de mindere weg en blijft een betere staan tot hij zelf op 100% staat - pas dan vervangt hij. Bij video's telt een regel zonder kleurfront die buiten het deel van het beeld staat waar de gezongen regels staan (aftiteling, merktekens, woorden in een bewegende achtergrond), of die alleen de naam van een zanger is, niet meer als te controleren. Verbeteringen die de lezer leerde en die in een andere taal een echt woord zijn ("the" werd "che") gebruikt hij niet meer.

**Nieuw in 1.0.123.** Een test die na een update verdergaat, houdt wat hij al gemeten heeft, maar zijn rondes draaien voortaan met de nieuwste code.

**Nieuw in 1.0.122.** E.10 meet murmel tegen Whisper alleen nog op Nederlandse liedjes; alleen de murmel-rondes zijn aan de computers met toegang gebonden, Whisper draait op elke helper. Een test die door een pauze bleef staan, gaat verder na de tests die daarna gestart worden. Een ronde die op een kleine computer vastliep, gaat naar een computer met meer geheugen. Is er voor een soort ronde even geen computer, dan wacht de test tot de uitsluitingen vervallen.

**Nieuw in 1.0.121.** K.1 neemt de tekst van de site die bij de video past, ook een die eerder was afgevallen, en zoekt een liedje zonder passende tekst op titel en op de eigen regels (covers, filmliedjes, standards). De videolezer vindt het kleurvlak terug achter een bewegende achtergrond, maar alleen waar de kleur echt door de regel gaat; een video zonder verkleuring krijgt de tijd van zijn regels. C.3 telt leestekens van de CD en I/l-woorden die de songtekst bevestigt als gelezen. Een helper via de website installeert van de laptop, en anders van de website.

**Nieuw in 1.0.120.** C.3 leert de tekens alleen nog van songteksten die bij de CD passen en telt een woord een keer per CD; een liedje dat op de eigen regels gevonden wordt, telt alleen als de CD erbij past. Nieuwe statussen: `version` (past 60-70%: andere versie) en `no_text` (CD's "(No Graphics)"). De KaraFun-liedjeslijst is weg; in Instellingen staat nu de groep **KaraFun downloaden** met een vinkje voor elke week en de knop **Nu downloaden**. Een ronde van een test die al klaar is, blijft niet meer in de rij wachten.

**Nieuw in 1.0.119.** Een KaraFun-video waarvan elk woord gelezen, bevestigd en getimed is, telt als 100% ook als de songtekst van de site meer regels heeft (coupletten die KaraFun niet zingt) - behalve als de video tussen zijn regels ruimte heeft waar die regels hadden kunnen staan (een scherm dat niet gelezen is).

**Nieuw in 1.0.118.** K.1 rondt weer af: de stap die de songteksten voor het afronden ophaalt, viel om (twee keer op 5 november, na het lezen van alle video's).

**Nieuw in 1.0.117.** Elke ronde heeft de code van zijn test in de naam (bijvoorbeeld "#105 K.1 …"). Een helperbaan die stil valt terwijl hij een ronde had, staat als blokje in het venster met de ronde en "stil sinds"; zo zie je wat waar bezig is. Een ronde die teruggezet wordt, komt achteraan de lijst van zijn test; komt het antwoord toch nog, dan gaat hij weer uit de lijst. Een ronde die net gepakt is, wordt niet meer als "stil" teruggezet. Op elke computer draait nog maar één helper: start er een nieuwe (na een update), dan stopt de oude. Staat "Slaapstand uit" aan, dan blijft de pc ook wakker tijdens een update van de helper (tot twee minuten na de installatie, hoogstens een uur).

**Nieuw in 1.0.116.** K.1 zet nog maar 200 leesrondes tegelijk klaar in plaats van alle video's (7600). Een helperbaan die start, begint daardoor weer binnen een minuut aan een ronde; met duizenden wachtende rondes las elke baan die eerst allemaal over het netwerk (8 tot 30 minuten). Een test die na een herstart verdergaat, deelt zijn wachtende rondes opnieuw in porties uit.

**Nieuw in 1.0.115.** C.3 en K.1 overleven een update of afsluiten: het lezen en de laatste ronde gaan verder met de code waarmee ze begonnen, rondes die al bij de helpers liggen lopen gewoon door, en de laatste ronde van C.3 leert na een herstart niet opnieuw. Wordt een run toch opgegeven (opnieuw meten), dan gaan al zijn wachtende rondes uit de rij en stoppen de helpers meteen met zijn lopende rondes; een ronde van een afgesloten run komt nooit meer terug in de rij. Na "Nu stoppen" start een helper geen extra banen meer.

**Nieuw in 1.0.114.** Een ronde die al beantwoord is, gaat niet meer terug in de rij; komt er toch een tweede antwoord, dan telt het niet mee. Elke ronde die terug in de rij gaat, staat met de reden in het log. Zolang er geen webhelper is, rust de website: het programma kijkt er nog maar eens per 5 minuten. Het helpervenster heeft een blokje per baan; een extra baan alleen zolang hij werkt. De blokjes van de tests en de meldingen noemen het runnummer (bijvoorbeeld "K.1 #105"), en elke test zegt bij de start wat hij doet. De wekelijkse KaraFun-download neemt de YouTube-cookies uit Firefox (of uit `config\karafun_cookies.txt`) en kijkt bij de start en elke 2 uur of hij aan de beurt is. E.10 test murmel ook op de Nederlandse liedjes in `karaokevideo\originelen`. In het helpervenster staat "Slaapstand uit": zolang de helper draait gaat de pc niet slapen (het scherm mag wel uit). De knop "Nu opnieuw verbinden" staat er alleen nog als de helper wacht omdat hij het hoofdprogramma of de website niet bereikt.

**Nieuw in 1.0.113.** Het venster hapert niet meer door de rij blokjes. Een stop via het opdrachtbestand stopt alle tests, ook die nog wachten, en bij de volgende start gaat er niets vanzelf verder. Een helper start alleen extra banen als er rondes zijn die hij mag doen, en stopt ze als er niets meer is; 1.5.23 maakt geen rondes meer voor extra banen. Een computer die van een soort ronde was uitgesloten, mag het na 3 uur opnieuw proberen. K.1 deelt eerst de video's uit die hij nog nooit las. E.10 test murmel ook op eigen liedjes met een Nederlands origineel (gemeten met de songtekst) en EDE doet mee. Vindt een karaoke-CD geen songtekst, dan zoekt het programma ook met artiest en titel omgedraaid en met de regels die de CD zelf laat zien. Een woord van een gezongen KaraFun-regel zonder eigen tijd krijgt een tijd tussen de woorden eromheen.

**Nieuw in 1.0.112.** Met de standen High performance en Normaal scheidt het programma elk liedje op drie manieren (Roformer schone muziek, Demucs met schone muziek, Demucs). Heeft een project een eigen karaokeversie, dan maakt het ook de zang als verschil (origineel min karaoke). Voor de transcriptie neemt het de zang waarin Whisper het meest van de songtekst hoort; voor de karaoke uit het origineel de muziek met de minste zang en de minste gaten. Wat gekozen is, staat in het log. Dit kost meer tijd per liedje. Een nieuwe test draait eerst 2 liedjes; geven die fouten, dan slaat hij de rest over. De blokjes van de helpers lopen niet meer uit het venster: past het niet, dan staat er "+N" met de rest in de tooltip. Rondes die stil blijven liggen, gaan sneller terug in de rij, ook als een computer een ronde voor alleen hemzelf één keer liet hangen. Een test die stopt doordat het programma sluit, gaat bij de volgende start verder. K.2 is weg. 1.5.21 meet elke stap van het verbeteren apart, E.6 laat het programma kiezen tussen de video en zijn eigen timing, en E.7 gebruikt van een video alleen de gezongen regels.

**Nieuw in 1.0.111.** Een nieuw privé-onderdeel haalt eens per week nieuwe KaraFun-video's van YouTube en zet ze meteen met de goede naam in `karaokevideo\karafun` (zie de privé-onderdelen); daarna leest K.3 alleen die nieuwe video's. Het staat uit tot je het aanzet. Een KaraFun-video op 100% houdt zijn geluid zoals het in de video zat (.m4a of .opus) in plaats van een mp3; "Van 100%" en de CD-video's lezen die ook. LRCLIB wordt per liedje nog maar één keer gevraagd; is de site even te druk, dan wacht het programma 30 seconden en vraagt het opnieuw, en een liedje waarbij LRCLIB een fout gaf, wordt de volgende keer weer gevraagd. E.4 meldt fouten met één regel per ronde.

**Nieuw in 1.0.110.** De blokjes van de helpers en van de tests blijven op één rij en delen de breedte; past de tekst niet, dan eindigt hij op "…" en staat de hele tekst in de tooltip (muis erop). De statusregel onder de knoppen is weg en de stopknoppen houden hun hoogte. Een ronde die maar door één computer gedaan mag worden en daar twee keer vastliep, telt als mislukt, zodat de test verder kan.

**Nieuw in 1.0.108.** De blokjes van de helpers (en van de tests) staan weer allemaal in beeld; ze lagen op elkaar als ze verschenen terwijl hun rij nog verborgen was. Een test die na een herstart verdergaat, neemt wachtende rondes terug die hij niet meer vraagt (zoals de KaraFun-video's van 1.5.21, die nu van K.1 zijn).

**Nieuw in 1.0.107.** K.1 (en C.3) verbeteren gelezen woorden nu in stappen tegen de songtekst: een woord dat eerder in hetzelfde liedje verbeterd is, krijgt meteen dezelfde verbetering (refreinen); aan elkaar gelezen woorden worden gesplitst in de woorden die het meest voorkomen (songtekst, anders de woordenlijst); één letter ernaast, of het klinkt als één woord van de songtekst; en een stukje tussen woorden die wel kloppen wordt de songtekst als het evenveel woorden, dezelfde letters zonder spaties of evenveel lettergrepen heeft. Een gesplitst woord deelt de tijd die het had. De songteksten van de sites stemmen per woord: twee sites tegen één winnen, en een woord dat twee sites hebben telt ook als bevestigd. Het verslag van K.1 zegt per stap hoeveel woorden zo verbeterd zijn. 1.5.21 neemt geen KaraFun-video's meer mee (die zijn voor K.1) en zegt hoeveel regels er na zo'n verbetering gevonden worden. Een video die verplaatst of hernoemd is, wordt niet opnieuw gelezen: wat ervan gemeten is, gaat mee (op grootte en tijd van het bestand). Sluit het programma (ook voor een update), dan stopt het meteen in plaats van te wachten op werk dat nog liep; de tests gaan bij de volgende start verder. Sluit het toch niet, dan beëindigt de update het na drie minuten. Nieuw: E.11 en E.12 (zie de lijst van experimenten).

**Nieuw in 1.0.106.** Een helperbaan die start, ruimt niet meer de werkmap op van een ronde die een andere baan van dezelfde computer nog doet (op BarWin10 vielen daardoor rondes aan het eind om). Een logbestand van een helper dat op de laptop open staat, houdt het bijwerken van de website niet meer tegen; het komt de volgende minuut. Het venster leest de helpers naast zich en de testgeschiedenis alleen als die veranderd is, zodat het niet meer even stilstaat.

**Nieuw in 1.0.105.** Nieuwe cd's en KaraFun-video's zoekt het programma twee minuten na de start en als `config\new_files.flag` verschijnt, naast het venster (er is geen uurlijkse blik meer); is de opslag traag of onbereikbaar, dan blijft het venster bruikbaar. **Update plannen...** (naast "Update na huidige...") laat kiezen wanneer de klaarstaande versie wordt geïnstalleerd: na bepaalde tests (de tests die nu lopen of wachten), niet voor een tijdstip, of pas als er geen enkele test meer loopt; alles wat je aanvinkt moet waar zijn. Tot die tijd werkt het programma gewoon door; daarna maakt het zijn eigen ronde af, installeert en start opnieuw, en gaan de tests verder met dezelfde run. Een geplande update kun je in hetzelfde venster annuleren. Wie `install.json` zelf schrijft, zet er `"when": {"after_tests": ["1.5.21"], "from": "2026-11-04 06:00", "when_idle": true}` in. Het blokje per baan in het helpervenster toont de voortgang van de lopende taak en de geschatte resterende tijd ("45% · nog 3 min"; voorbij de schatting "99% · loopt uit (+12 min)"); de baannaam staat in de tooltip. Een update heeft nog maar 1 GB vrije schijfruimte nodig en wordt overgeslagen (de helper start weer zoals hij was) als dat er niet is. Een vergrendeling van een afgebroken installatie houdt de helper niet meer vast zodra er 20 minuten niets gebeurd is. Een computer die voor een update stopte en niet terugkwam staat als blokje in het venster ("wacht op herstart na update") en na een half uur in het log.

**Nieuw in 1.0.104.** Het helpervenster heeft een knop **Nu opnieuw proberen**: de wachttijd voor de volgende poging (adres of website) wordt afgebroken. Een helper meldt zich aan bij het einde van de installatie (naam, computer, versie, via de gedeelde map of de website); het programma zet in het log welke helpers aangemeld zijn maar niets laten horen en welke even stil zijn. Een helper die bijwerkt blijft in het venster staan. Kan een helper de installatie van de gedeelde map niet bereiken, dan haalt hij die van de website (`helper.py --web-update`). Een helper die alleen via de website werkt, bijwerken kan nu dus ook als het lokale adres niet bereikbaar is.

**Andere computers kunnen helpen** bij elke test. Deel de map waar
KaraokeTool in staat (bij de eigenaar `C:/Muziek` als `\\10.0.0.18\Tools`,
met recht om te wijzigen), en dubbelklik op de andere computer één keer
op `install_helper.bat` in de map `helper` van KaraokeTool op de gedeelde
map. Die installeert alles op die computer - met een NVIDIA-kaart de
versies die op de kaart werken - zet **KaraokeTool helper** op het
bureaublad en start hem. Laat het venster open staan: het wacht tot er
werk is, en terwijl een test loopt pakt het rondes, rekent ze uit en
geeft ze terug. Een computer met een werkende kaart doet twee rondes
tegelijk, een op de kaart en een op de processor. Een helper sluiten mag
altijd: zijn ronde gaat terug in de rij, en een die stil valt gaat na
vijf minuten terug. De helper houdt zichzelf bij: na elke ronde kijkt hij
of de gedeelde map een nieuwere versie heeft, stopt, draait het
installatieprogramma in een eigen venster en start weer. Krijgt de
laptop een ander adres, dan vindt de helper hem terug aan de naam van de
laptop, zijn laatst bekende adressen en ten slotte door zijn eigen
netwerk af te zoeken.

**De rij deelt uit op snelheid.** Uit de antwoorden weet hij hoe lang
elke computer over elke soort ronde doet. Een trage computer laat de
laatste rondes aan een snellere over als die eerder klaar zou zijn, en
een snelle computer die niets te doen heeft, doet ook een ronde waar een
trage nog mee bezig is, als hij ruim eerder klaar zou zijn; het eerste
goede antwoord telt.

**Deze computer en de helpers.** Het programma deelt de rondes uit en
bewaart de antwoorden; het doet zelf alleen een ronde als er geen helper
wacht die hem zou kunnen doen. De laatste ronde van het lezen van de
karaoke-CD's (C.3) gaat in rondes van twintig CD's naar de helpers; deze
computer doet daar zelf niets van zolang er een helper is, ook als de
helpers met andere tests bezig zijn. Intussen doet deze computer wel
rondes van de andere tests (bijvoorbeeld K.1) als er geen helper voor
wacht. Heeft deze computer geen eigen ronde, dan staat er wat hij wel
doet, bijvoorbeeld "K.1: kopie 412 van 650 maken" of "C.3: 2583 van 11120
rondes klaar, 402 uitgedeeld"; dat staat ook op zijn chip. K.1 deelt zijn
rondes al uit terwijl de kopieën van de video's nog gemaakt worden.
Een helper die netjes stopt (stoppen, na de ronde, stoppen voor, update)
meldt dat in het logboek, met de tijd en de reden, en verdwijnt uit het
venster. Een helper geeft elke 45 seconden zijn stand door, ook als hij
een ronde zoekt of lang met één ronde bezig is, zodat hij in beeld
blijft. In het helpervenster staat **Na het stoppen verwijderen**: aangevinkt
haalt de helper zichzelf van de computer zodra hij netjes gestopt is (Stop
nu, Stop na deze ronde of Stoppen voor); het vinkje blijft staan na een
update. Elke helper zoekt eerst de laptop (ook een helper die via de
website is geïnstalleerd: de laptop zegt via de website onder welke
gedeelde map hij te vinden is) en gaat pas via de website als de laptop
er niet is; komt de laptop terug, dan stapt hij na zijn ronde over. Verander je het adres van het hoofdprogramma in de helper, dan gaat hij na zijn ronde (of meteen als hij wacht) naar het nieuwe adres, zonder herstart. Geef als adres altijd de gedeelde map van de laptop (bijvoorbeeld `\\10.0.0.18\Tools\karaoketool`), niet een map op de helper zelf. Gebeurt er op het adres niets (geen rondes, geen andere computer in 10 minuten), dan probeert de helper ook de website; na elke ronde kijkt hij eerst weer naar het adres, en zonder ronde elke 5 minuten naar allebei (eerst het adres, dan de website). **Helpers via de website** krijgen de rondes met het minste te
versturen per minuut rekenwerk, en niet meer dan ze binnenkort kunnen
doen; rondes met veel data (video's, grote kopieën) blijven voor de
helpers thuis. Is een webhelper weg (gestopt of al een paar minuten
stil), dan gaan zijn rondes meteen terug naar de helpers thuis. **Gewoon werk** gebruikt de helpers
ook, waar dat eerder klaar is: de zang van de muziek scheiden en een
video maken gaan naar een helper die wacht en ruim eerder klaar zou zijn
dan deze computer.

**Het venster van de helper** toont per baan wat hij doet (wachten, de
ronde waar hij mee bezig is en hoe lang die nog duurt, afkoelen) en de
regels die hij schrijft. **Stoppen na huidige taak** laat elke baan zijn
ronde afmaken en sluit de helper dan af (nog een keer klikken neemt het
terug); **Nu stoppen** geeft de rondes meteen terug aan de rij. Het
venster sluiten vraagt welke van de twee. **Helper verwijderen** stopt de
helper en haalt hem van de computer af (zijn map, de snelkoppeling, de
gedownloade modellen, en ffmpeg en Python als de helper die zelf
installeerde).

**De instellingen van de helper** (het kleine knopje ⚙ linksonder in
zijn venster):

- **Adres van het hoofdprogramma...** - de map KaraokeTool op de
  gedeelde map waar de helper naar kijkt, bijvoorbeeld
  `\\10.0.0.18\Tools\KaraokeTool`. Binnen één netwerk vindt de helper de
  laptop zelf; zitten hoofdprogramma en helper een tijdje in een ander
  netwerk, typ of kies het adres dan hier. De helper onthoudt elk adres
  dat hij kreeg, zodat terugwisselen een keuze in de lijst is. Het telt
  vanaf de volgende keer dat de helper zoekt (binnen een minuut).
- **Website...** - alleen als het privé-onderdeel voor de website
  geïnstalleerd is: de site (kies er een die hij kent, of een nieuwe),
  het adres en de sleutel van deze helper, en **Aanmelden**, dat de site
  vraagt of die de sleutel kent en beide bewaart. De helper onthoudt
  elke site die hij gebruikte. Installeer je een helper vanaf een site
  terwijl er al een staat, dan neemt hij de nieuwe site over en bewaart
  hij de oude instellingen als backup (`relay.json.backup_<moment>`); de
  oude site blijft in de lijst.

Een kaart met minder dan 6 GB geheugen krijgt één baan ("kaart of
processor") die op de kaart scheidt en alle andere rondes op de
processor doet. Met `lanes.txt` in `%LOCALAPPDATA%\KaraokeToolHelper`
kies je `gpu,cpu` of `cpu`. Op een NVIDIA-kaart pakt een baan boven
80 °C geen nieuwe ronde, tot hij onder 70 °C is. Wat een helper deed,
staat op de laptop in `KaraokeTool\logs\helpers\<computer>`; logs ouder
dan 30 dagen gaan weg.

Terwijl een test loopt, toont de balk bovenaan hoe lang het nog duurt
en hoe laat het klaar is, uitgerekend over alle computers die meedoen.

## Karaoke-CD's en KaraFun-video's

De karaoke-CD's (CD+G: een `.cdg` met zijn `.mp3`) staan in
`karaokevideo\karaokecd`, met namen als `Artiest - Titel.cdg`. **C.3**
leest elke CD letter voor letter, vult aan wat hij niet kan lezen uit de
songteksten op internet en uit de woordenboeken (ook gezongen vormen
zoals "thinkin'"), en houdt het tegen die songteksten. Een CD die
helemaal gelezen is - elk woord gelezen of bevestigd - krijgt een `.txt`
en een `.timing.json` en gaat met zijn muziek naar
`C:/Muziek\karaokecd_read`. Wat niet zeker is, staat in
`cdg_text\controle\nakijken.csv`, met de reden. Nieuwe CD's worden
vanzelf gevonden: het programma kijkt twee minuten na de start, en
daarna alleen als `config\new_files.flag` verschijnt (het bestand dat na
het plaatsen van nieuwe CD's of video's wordt neergezet; het programma
ruimt het op), of er in `karaokecd` CD's staan die nog nooit gelezen zijn,
en zet C.3 dan vooraan in de rij. Dat kijken gebeurt naast het venster. Na een herstart of update gaat de laatste ronde van C.3 verder
met de CD's die nog niet af waren; de rondes van de vorige keer gaan uit
de rij. Het beeld van een CD (en van een KaraFun-video) wordt maar één
keer gelezen; opnieuw kijken is alleen het herkennen van de letters, en
een CD die al helemaal gelezen was, blijft zoals hij is. Een woord telt
als gelezen als de songtekst, een woordenlijst of andere CD's het
bevestigen; daarbij tellen ook uitgerekte woorden met puntjes
("ye...ah"), woorden met een leesteken of aanhalingsteken eraan,
gecensureerde woorden met sterretjes, twee woorden aan elkaar ("offkey"
voor "off key"), Britse en Amerikaanse spelling, aan elkaar geschreven
woorden die in de songtekst los staan, en een tikfout op de CD zelf
(één letter, alleen als alle letters van het woord zeker zijn). Staat een
letter van de CD steeds voor iets anders dan de songtekst nodig heeft
(een "th" in één letter gelezen als "tbh"), dan leert het programma dat
van CD tot CD en leest het daarna overal goed. Vindt het geen songtekst,
dan zoekt het ook zonder wat tussen haakjes staat ("(Live)", "(Radio
Version)"), met alleen de eerste artiest en met "The" voor- of achteraan. Wil je toch
alles opnieuw (een eindstand), vink dan "Opnieuw meten" aan. Bij K.1
betekent "Opnieuw meten": de nieuwste tekstlezer kijkt opnieuw naar de
stukken van elke video waar de letters onzeker waren - niet naar de hele
video.

**K.1** doet hetzelfde voor de KaraFun-video's in
`karaokevideo\karafun`: het leest de tekst van het beeld, met de tijden
van de woorden, en houdt die tegen de songteksten. Van een video die
helemaal gelezen is, blijft alleen het geluid, als `.mp3` (gekopieerd
als het al mp3 is, anders op de hoogste kwaliteit), met een `.txt` en
een `.timing.json`, in `C:/Muziek\karafun_read`. De video zelf gaat naar
`_to_delete\karafun_read_videos`; `karafun_read\read.json` onthoudt hem
(hash, grootte, beeld en geluid), zodat hetzelfde bestand niet opnieuw
gelezen wordt. Sinds 1.0.151 gaan de rondes van geen enkele test voor:
elke ronde heeft zijn gewicht (zie Helpers).

**C.7** trekt de tags van de muziek overal gelijk: alleen nog artiest,
titel en versie, zoals de bestandsnaam ze geeft (`Artiest (with vocals)
- Titel (Versie).mp3` geeft artiest "Artiest", titel "Titel" en versie
"with vocals, Versie"). Album, genre, opmerkingen, plaatjes en de rest
gaan eruit; het geluid zelf wordt gekopieerd zoals het is. De gelezen
teksten van de CD's krijgen dezelfde artiest, titel en versie.

De namen volgen een paar regels: `Artiest - Titel`; "Achternaam,
Voornaam" wordt "Voornaam Achternaam", maar "Beatles, The" blijft voor
een artiest (bij een titel gaat "The" naar voren: "The House Of The
Rising Sun"); versies staan tussen haakjes achter de artiest - "(with
vocals)", "(with backing vocals)", "(duet)" - of achter de titel. Twee
namen van hetzelfde liedje met dezelfde inhoud is een CD te veel; bij
een andere inhoud blijft de grootste CD.

## Karaoke-CD's naar video's

**2.7. Karaoke-CD's naar video's...** (de laatste knop in de rij op tabblad 2) maakt
video's van de karaoke-CD's voor een persoon, elk met zijn eigen
instellingen. Het venster:

- **Voor:** de persoon (een profiel). **Nieuw...** maakt er een (met de
  instellingen van de persoon die er staat als begin), **Andere naam...**
  en **Weghalen** spreken voor zich; een persoon weghalen laat zijn
  video's staan waar ze staan.
- **Instellingen van deze persoon:** de achtergrond (een van de bewaarde
  achtergronden, of geen), het lettertype (of zoals de
  video-instellingen), de letterkleuren - voor, zang, na en de
  achtergrondkleur; leeg is zoals de video-instellingen, **Standaard**
  maakt ze leeg - de letters (glad, of xBR: scherper), de kwaliteit en
  de uitvoermap.
- **Kwaliteit:** snel (960x540, 25 beelden/s), normaal (1280x720, 50
  beelden/s) of best (1920x1080, 50 beelden/s, langzamer). Daaronder
  zegt het venster hoeveel video's het gaat maken en ongeveer hoe lang
  dat duurt met de computers die er zijn, gemeten aan eerdere video's
  van die kwaliteit.
- **Wat maken:**
  - **Bijwerken** - nieuwe liedjes komen erbij, en een video van een
    liedje waarvoor sindsdien een betere bron is, wordt opnieuw gemaakt:
    een CD die helemaal gelezen is, vervangt een video die rechtstreeks
    van de CD gemaakt was.
  - **Opnieuw maken** - alles wat met andere instellingen gemaakt is
    (een andere achtergrond, andere letters of kleuren), wordt opnieuw
    gemaakt, naast het bijwerken. Dat kan lang duren.
  - **Gekozen liedjes** - alleen de liedjes die in de lijst aangevinkt
    zijn (met zoeken erboven).

Per liedje telt de beste bron: op onze manier van een CD die helemaal
gelezen is (onze letters, onze kleurovergang, de kleuren van de
zangers, uit zijn timing), op onze manier van een KaraFun-video die
helemaal gelezen is, of anders rechtstreeks van het beeld van de CD in
onze kleuren.

**Per klant op de opslag.** Zonder gekozen uitvoermap komen de video's
van een klant in `KaraokeTool_klanten\<naam>` op de opslag (naast
`KT_overflow`), zodat deze computer niet volloopt; is de opslag er niet,
dan in `karaokecd\cdg_videos\<naam>`. Per klant houdt het programma in `made.json` in zijn map
bij welke video uit welke bron gemaakt is, met welke instellingen en
wanneer; het venster toont de telling ("Voor ...: 120 video's gemaakt
(90 van de CD, 30 op onze manier) ... Nieuw: 5, te verbeteren: 12").
In dezelfde map staat de **catalogus** (`catalogus.json` en
`catalogus.csv`, met `;` te openen in Excel): per video die er staat de
artiest, titel, versie, taal, duet, duur, bron, kwaliteit, bestandsnaam
en wanneer gemaakt. Die is voor lijsten voor de klant en later voor een
afspeelprogramma; hij wordt na elke gemaakte video bijgewerkt.

Een video rechtstreeks van de CD krijgt onze eigen intro (titel,
artiest, de kleuren van de zangers) over het titelscherm van de CD en
het logo van de maker. Waar die intro eindigt, wordt per CD bijgehouden
in `karaokecd\cdg_text\intro.json` (`intro_end`, in seconden, naast de
eerste en laatste gezongen regel). Klopt het voor een CD niet, verander
`intro_end` daar dan en zet er `"fixed": true` bij: dan wordt die waarde
gebruikt.

De helpers maken de video's; de ronde wacht naast de tests die lopen
(hij komt vooraan in de rij) of begint meteen als er niets loopt.

## Tekstnotatie (karaoke_text.txt)

- **Eén logische zin per regel.** Breek regels nooit zomaar af.
- **Lege regel** = nieuw stuk (blok).
- `# commentaar` (bijv. `# Intro`, `# Couplet 2`): niet gezongen, niet
  getoond.
- **Crowd** (het publiek zingt mee): kleuren wit → rood → grijs.
  - Als blok:

        [crowd]
        La-la-la...
        Hey...
        [/crowd]

  - In een zin: `G Z R, G Z R [crowd]Waertje![/crowd]` blijft één zin;
    alleen dat stukje ("Waertje!") wordt rood in de video, de rest
    blijft groen. Een `[pause]` ervoor houdt de gewone kleur.
  - Een regel die helemaal `[crowd]...[/crowd]` is, telt als gewone
    regel in de zinskoppeling zodra het aantal karaokeregels in het blok
    (crowd meegeteld) precies gelijk is aan het aantal regels van de
    songtekst - hij koppelt dan één op één aan zijn tegenhanger (zeg, een
    parodie-refrein op de plek van "Met bloed, zweet en tranen"). Klopt
    het aantal niet, dan valt hij terug op een kort "roep"-plekje na de
    vorige zin en wordt hij, ter oriëntatie, in de golfvorm-editor (2.3. Timing bewerken (golfvorm)) gespiegeld in het spoor van de songtekst,
    met een rode stippelrand en het label "[crowd]", zodat duidelijk
    blijft dat het geen echte originele tekst is.
- **Achtergrondzang tegelijk** (`[bg]...[/bg]`): voor een tweede stem
  die *tegelijk* klinkt met de vorige regel - een achtergrondzanger die
  "Tonight, tonight" zingt terwijl de leadzang doorgaat, in songteksten
  vaak tussen haakjes geschreven, bijv. "Sunday, Bloody Sunday (Tonight,
  tonight)". Werkt in `lyrics.txt` (origineel) én in `karaoke_text.txt`
  (karaoke), los van elkaar.
  - Als blok:

        [bg]
        Tonight, tonight
        [/bg]

  - Of vast aan één regel: `[bg]Tonight, tonight[/bg]`.
  - Een `[bg]`-regel krijgt geen eigen plek in de zinskoppeling (hij telt
    niet mee in het aantal regels per blok) maar neemt hetzelfde
    tijdvak als de regel ervoor, en wordt standaard niet getoond in "2.2. Timing verfijnen" en niet in de video gezet (net als een
    uitgeschakelde regel) - de tekst helpt wel de herkenning door Whisper
    en de controle op hallucinaties. Wil je hem toch tonen of in de video
    zetten, zet dat dan per regel aan in de timing-editor.
- **`[pause]`** (of `[pauze]`): markeert een gezongen pauze binnen één
  logische zin, bijv. `Want as de zangers [pause] weer gaan hossen`. De
  zin blijft één geheel in de video, maar voor de plaatsing en de timing
  telt hij als twee delen met een eigen plekje voor de pauze. Op die plek
  in de video verschijnen puntjes die tijdens de pauze een voor een
  oplichten (op de gemiddelde tel). Werkt ook binnen een
  `[crowd]`-blok.
- **Klemtoon** *(optioneel; knop "2.1. Klemtoon bewerken" op het
  videotabblad)*: elk woord krijgt vanzelf de klemtoon op de eerste
  lettergreep. Klopt dat niet (ko-MEN in plaats van KO-men,
  bijvoorbeeld), klik dan de goede lettergreep aan; klik de gemarkeerde
  nog een keer om de klemtoon weg te halen. De beklemtoonde lettergreep
  krijgt een subtiel accent in de video. Sla je deze stap over, dan
  geldt overal de automatische klemtoon.

## De editors

Vier vensters doen het handwerk. Ze lijken op elkaar, maar ze **gaan
verschillend om met sluiten** - dat is het eerste om te onthouden:

| Venster | "Sluiten" (en Esc) |
| --- | --- |
| 1.2. Woorden koppelen | bewaart |
| 2.1. Klemtoon bewerken | bewaart |
| 2.3. Timing bewerken (golfvorm) | gooit niet-bewaard werk weg |
| Demping bewerken | gooit niet-bewaard werk weg |

### 1.2. Woorden koppelen

Bovenaan staan de woorden die Whisper hoorde, daaronder de songtekst.
Klik een woord boven en een onder aan om ze te koppelen; klik op een
lijn om hem weg te halen. Klik hetzelfde woord nog een keer om de keuze
los te laten. Staat een woord in een samengevoegd blok, dan komt je klik
terecht op het woord waar je echt op wijst (de stippellijnen in het blok
tonen de woordgrenzen), en een klik op de lijn laat de hele groep los.

De kleuren staan als **legenda** boven de rijen, met de rest van de
uitleg - niet als tekst voor de woorden zelf. De lijn tussen twee woorden
is groen bij een grote gelijkenis, oranje bij een middelmatige, rood bij
een kleine, en **blauw als je hem zelf trok**. Alleen die eigen
koppelingen worden bewaard; de automatische worden elke keer opnieuw
uitgerekend. Een rand om een woord betekent:

- **oranje stippel** - overgeslagen stopwoord;
- **roze/rode stippel** - geen overeenkomst gevonden;
- **paarse stippel** - als hallucinatie eruit gefilterd;
- **grijsblauwe stippel** - Whisper hoorde hier niets (een gat in de
  transcriptie);
- **blauwgroene stippel** - niet gekoppeld, maar getimed op het
  zangspoor: het programma mat zijn plek aan de energie van de zang.

Een **doorgestreept** woord in de bovenste rij is een herkend woord dat
eruit gefilterd is. Je mag het toch met de hand koppelen als het goed
blijkt te zijn.

Twee vakjes in de legenda zijn knoppen: **"als hallucinatie eruit
gefilterd"** en **"overgeslagen stopwoord"**. Kies een woord en klik op
een van beide om het zelf zo te markeren - hallucinatie op de bovenste
rij (wat Whisper vond), stopwoord op de onderste (de songtekst). Het
woord komt op de lijst van de taal van dit liedje, zodat elk later
liedje in die taal er wat aan heeft; nog een keer klikken haalt het
eraf. De andere drie markeringen zijn metingen en staan er alleen ter
uitleg.

**Knippen** splitst het gekozen woord in tweeën, **Samenvoegen** plakt
het aan zijn rechterbuur. Beide werken op de bovenste en de onderste
rij. Bewaren maakt de zinskoppeling, de timing en de video ongeldig;
knippen of samenvoegen in de songtekst maakt ook de bewaarde klemtonen en
de eigen regeltimings ongeldig, omdat de woorden opnieuw genummerd
worden.

**"Opnieuw horen..."** neemt elke plek waar de koppeling ontbreekt of
zwak is en probeert het opnieuw, alleen op die plek gericht. Wat goed
gekoppeld is en alles wat je met de hand koppelde, blijft precies zoals
het is - die woorden zijn de ankers die bepalen waar een plek begint en
eindigt en welke tekst erin hoort. Per plek maakt het programma tot drie
kandidaten: Whisper op alleen dat stuk van het zangspoor, met de regels
die erbij horen als hint; de bekende tekst door de uitlijner direct op de
zang gelegd; en een die de tekst zelf op de gezongen stukken legt, met
de pauzes als regelgrenzen - voor klanken als "jalala" die de uitlijner
niet kan volgen. Het zangspoor beoordeelt ze dan: liggen de woorden op
echte zang, hoeveel van de zang op die plek nemen ze in, klopt hun
aantal lettergrepen met de inzetten die het kan horen, en hoorde Whisper
de woorden echt of las hij alleen zijn hint terug. Een kandidaat die een
regel samenperst - meer lettergrepen per seconde dan iemand zingt - of
die een regel veel korter of langer maakt dan dezelfde regel elders,
wordt helemaal niet aangeboden; het log zegt welke en waarom. Er volgt
een venster met een rij per plek, de beste kandidaat gekozen en
aangevinkt; vink uit wat je niet wilt of kies een andere kandidaat, en
druk op **"Overnemen"**. Wat je niet overneemt, blijft zoals het is en
komt de volgende keer dat je op de knop drukt weer langs. Na het
overnemen moeten de zinskoppeling en de timing opnieuw; je eigen
koppelingen blijven op hun woord. Woorden die zo binnenkwamen, hebben
een eigen kleur in de bovenste rij: **lila** voor opnieuw gehoord,
**zand** voor op de zang gelegd. Onder de nieuwe plekken toont het
venster wat je eerder overnam, elk met een eigen vinkje; **"Aangevinkte
eerdere stukken wissen"** haalt alleen weg wat je aanvinkte, en daar
komen de eigen woorden van Whisper terug. Ga met de muis op een
kandidaat staan om te zien hoe zijn score tot stand kwam. **Stop**
tijdens het luisteren verandert niets.

Wat het nodig heeft: het zangspoor (Demucs, stap 1.1 met zangscheiding
aan) - zonder dat zegt de knop het en doet hij niets. De kandidaat van de
uitlijner heeft ook forced alignment nodig (aan in de instellingen), de
uitlijner (whisperx) geïnstalleerd, en een bekende taal van het liedje
(niet "auto"); zonder die dingen wordt alleen het antwoord van Whisper
aangeboden.

Stap 1.1 doet een deel hiervan al zelf bij een liedje dat voor het eerst
uitgeschreven wordt: waar de zang langer dan dertig seconden zonder
pauze doorgaat, luistert het in korte stukken van ongeveer twaalf
seconden, en een stuk van vijf seconden of meer gemeten zang dat nog
ongehoord is, krijgt de tekst die daar hoort door de uitlijner
opgelegd, gemarkeerd als uitgelijnd in plaats van gehoord. Een project
dat al eerder uitgeschreven was, houdt de oude manier; voor zo'n project
is "Opnieuw horen..." de weg.

### 2.1. Klemtoon bewerken

Klik de lettergreep aan die de klemtoon draagt; klik de gemarkeerde nog
een keer om hem weg te halen. Eén klemtoon per woord. De regels van het
origineel staan naast de karaokeregels, zodat de klemtoon van de
parodie op die van het origineel gezet kan worden. Bewaren verdeelt de
regelduur opnieuw op basis van de klemtonen.

### 2.3. Timing bewerken (golfvorm)

Vijf sporen boven elkaar: de golfvorm van het **origineel**, de
**songtekst**, de golfvorm van de **karaoke**, de **karaokeregels** en
het **zangspoor**. Het origineel en het zangspoor worden op de tijdlijn
van de karaoke gelegd, zodat de pieken recht boven elkaar staan, ook als
het tempo verschilt.

- **Klikken in een golfvorm, op de tijdbalk of in het zangspoor** zet de
  afspeelkop daar en laat een blijvend grijs streepje achter om op uit te
  lijnen. Het afspelen loopt door.
- **Slepen in het midden van een blok** verschuift de regel; zijn begin
  **springt naar de afspeelkop** als die dichtbij is.
- **Een rand slepen** (de cursor wordt ↔) rekt uit of krimpt in. Een
  regel wordt nooit korter dan 0,2 s en botst nooit met een andere
  regel; crowd-regels mogen overlappen, en over een uitgeschakelde regel
  heen mag ook.
- Sleep je een **zin van het origineel**, dan gaan de karaokeregels die
  eraan gekoppeld zijn mee. Andersom werkt het ook: een karaokeregel die
  één op één gekoppeld is, wordt in het spoor van het origineel
  gespiegeld.
- **Weergave: Blokken / Zinnen / Woorden / Lettergrepen.** In *Blokken*
  sleep je een heel blok tegelijk (de regels erin schalen mee), in
  *Zinnen* een enkele regel. In *Woorden* sleep of rek je één woord en in
  *Lettergrepen* één lettergreep: alleen zijn eigen letters schalen mee,
  de rest van de regel blijft staan, zodat je een pauze tussen twee
  woorden gewoon open sleept. Het eerste en het laatste woord zijn de
  randen van de zin en volgen dezelfde regels als in *Zinnen*.
- In *Woorden* toont een lijn onder de woorden welke woorden één zin
  vormen, en in *Lettergrepen* een lijn onder de lettergrepen welke één
  woord vormen. Een crowd-woord in een zin is in beide weergaven rood.
- **Gekoppelde blokken mee aanpassen**, een vinkje dat standaard aan
  staat: verschuif of rek een zin, een woord of een lettergreep in een
  blok, en dezelfde in de gekoppelde blokken gaat op dezelfde manier
  mee. Een heel blok verschuiven (de weergave *Blokken*) blijft per blok.
  Past de verandering niet, dan blijft dat gekoppelde blok zoals het was,
  en een melding onder de editor zegt welk blok.
- **Regel uit/aan** schakelt de gekozen regel (of het blok, of het
  woord) uit: hij wordt grijs, krijgt "[uit]" ervoor en blijft uit de
  video. Weer aanzetten maakt vanzelf ruimte tussen zijn buren.
- **De eigen woordtiming van het origineel** (in *Woorden*): sleep een
  woord in het spoor van het origineel om het te verplaatsen, of zijn
  rand om het op te rekken, tussen zijn buren - op de eigen klok van het
  origineel, de karaokeregels blijven staan. **Woordtiming origineel
  opslaan** bewaart deze woorden apart in `timing_original.json`, naast
  `timing.json` van de karaoketekst: voor tests, en voor een karaokevideo
  van het origineel (2.4. Video maken met de songtekst gebruikt hem als
  hij er is). Een zin die je niet aanraakte, houdt zijn woorden gelijk
  verdeeld.
- **Uit origineel terughalen** markeert de gekozen zin - of, in
  *Woorden* en *Lettergrepen*, het gekozen woord - zie hieronder bij
  "Uit origineel terughalen (2.3)". Een gemarkeerde zin gaat voor zijn
  losse woorden.
- **Herstel origineel-timing** gooit de eigen verbeteringen op het spoor
  van het origineel weg en bouwt de koppeling opnieuw. Let op: het zet
  ook de karaokeregels terug.
- **Opslaan (timing.json)** bewaart de regels plus alleen de zinnen van
  het origineel die veranderd zijn. **Sluiten bewaart niet.**

### Demping bewerken

Bereikbaar vanaf tabblad 1 zodra "1.1. Detecteer woorden" gedraaid
heeft. Rode blokken dempen een stuk karaoke; de groene blokken
(**"Terug uit origineel"**) doen het omgekeerde - daar wordt het
bijbehorende stuk van het origineel over de karaoke gelegd. Dat is voor
geluid dat Demucs weghaalde terwijl het had moeten blijven. Blauwe
blokken zijn hetzelfde, maar in de timing-editor gemarkeerd. Klik in de
golfvorm om de afspeelkop te zetten, sleep een blok of zijn rand, en
**Verwijderen** haalt het gekozen blok weg. Er ligt nooit een blok over
een ander. Tijdens het afspelen hoor je meteen wat de blokken doen, ook
voor het bewaren. **Opslaan en toepassen** past alles toe en exporteert
opnieuw; **Sluiten bewaart niet.**

## Welke liedjes gaan goed?

Het programma leunt op wat Whisper van het zangspoor maakt. Eén stem die
verstaanbaar zingt, geeft de beste koppeling. Liedjes worden lastig als
een achtergrondkoor tegelijk iets *anders* zingt, als er veel korte
kreten achter elkaar zijn, of als een outro bijna dezelfde regel zes of
zeven keer herhaalt. Whisper schrijft daar vaak niets op, of loopt vast
en herhaalt één woord tientallen keren.

Je ziet het in de koppel-editor: veel woorden met de blauwgroene rand
(getimed maar niet gekoppeld) of de roze rand (geen overeenkomst),
meestal tegen het einde van het liedje. Het programma zet die regels op
de energie van de zang, maar de plaatsing is dan een schatting, en de
golfvorm-editor is je gereedschap. Het begin en het midden van het
liedje kloppen meestal tot op een fractie van een seconde.

Overlapt een tweede stem echt, help hem dan met `[bg]` (zie
Tekstnotatie). Bij een strak gezongen liedje met één stem hoef je meestal
niets te doen.

## Keuzes en instellingen

Instellingen gelden voor het hele programma (niet per project), behalve
de titels en de artiest - die horen bij het liedje en staan op
tabblad 1.

- **Werkwijze (voor nieuwe projecten):** één keuze in plaats van een rij
  modelinstellingen. **High performance (standaard)** gebruikt de beste
  modellen en elk luisterpad dat als winst gemeten is, en kost de meeste
  tijd. **Normal** gebruikt iets snellere modellen en minder paden.
  **Quick and dirty** gebruikt de snelste modellen en alleen het best
  geteste pad. De keuze geldt alleen voor nieuwe projecten: een project
  volgt haar tot zijn eerste stap en houdt haar daarna. Onder de keuze
  staat of de Roformer-omgeving geïnstalleerd is.
- **Parallel herkennen:** origineel en karaoke tegelijk (sneller, meer
  geheugen; valt terug op een voor een).
- **Zangspoor-analyse** (onderdeel van High performance en Normal):
  gebruikt het losse zangspoor om aangehouden noten te verlengen, "na-na"
  regels die niet uitgeschreven zijn op hun energiepulsen te zetten,
  woorden van de songtekst die het exacte zoeken oversloeg toch een tijd
  te geven, en een geschat regelbegin op de inzet van de stem te zetten.
- **Het ritme van het liedje:** waar een liedje strak gezongen wordt,
  meet het programma zelf hoe lang een regel duurt en hoe lang een
  herhaalde zin hoort te zijn, zodat een refrein dat vier keer terugkomt
  overal even lang blijft. Er valt niets in te stellen.
- **Diagnostiek (alleen lokaal):** schrijft de geschiedenis van de
  transcriptie en `timing_diagnostiek.txt` naar
  `output/<titel>/diagnostiek/`. Er wordt niets verstuurd.
- **Bewaarde versies van je eigen werk:** `timing.json`,
  `timing_auto.json` en `project.json` worden gekopieerd voordat ze
  overschreven worden, naar `output/<titel>/settings/history/`, genoemd
  naar het moment waarop ze vervangen werden; de laatste tien van elk
  blijven. Heeft een ronde een timing verknoeid, sluit dan het programma,
  kopieer het bestand dat je wilt uit `history/` over het origineel en
  start opnieuw.
- **Cache:** "Cache wissen bij opstarten en afsluiten" staat standaard
  uit, en dat is met opzet - zonder transcriptie in de cache valt de
  timing terug op gelijk verdelen. **Nu legen** maakt hem één keer leeg,
  voor **alle** projecten.
- **Uitvoermap:** waar de projectmappen komen; een netwerkmap (UNC) mag
  ook. Verander je hem, dan gaan de bestaande projecten mee.
- **Taal van het programma:** Nederlands/Engels (los van de taal van het
  liedje, die uit de tekst herkend wordt). Werkt na een herstart. Alles
  wat het programma voor jou schrijft volgt haar: het venster, het log,
  de verslagen, deze handleiding.
- **Tekstkleuren en lettertype van de video:** de kleur voor, tijdens en
  na het zingen, de crowd-kleur en de video-achtergrond, plus het
  lettertype (`.ttf` uit `assets/fonts`). Naast elke tekstkleur staat de
  kleur van de **rand** om de letters van de regel die aan de beurt is;
  laat je die leeg, dan kiest het programma zelf de tegenkleur. **Terug
  naar standaard** zet kleuren, randen en lettertype terug.
- **Achtergrondafbeelding:** hoort bij het liedje. Een gekozen
  afbeelding wordt bewaard in een centrale verzameling (`background_001`,
  `background_002`, ...) en als kopie in het project. Klik een plaatje
  aan en druk op **Deze gebruiken** (of dubbelklik erop), of op
  **Opgeslagen achtergrond wissen** om het uit de verzameling te halen -
  projecten die het gebruiken houden hun eigen kopie. **Afbeelding
  verwijderen** haalt de achtergrond uit *dit* project; is er geen, dan
  zie je "Geen".
- **Interface-kleuren:** achtergrond, knoppen, en de kleur van een knop
  die bezig is.
- **Uit origineel terughalen (2.3):** wijs in de timing-editor een zin
  aan - of in de weergave per woord of lettergreep één woord - met **Uit
  origineel terughalen**. Hij wordt blauw in beide sporen, en bij **1.4. Karaoke aanpassen**
  ligt hij klaar als blauw blok: het geluid van het
  origineel komt één op één in de plaats van de karaoke, met een korte
  in- en uitfade. Handig voor kreten die uit de karaokeversie verdwenen
  zijn.
- **Muziek bij het maken van de video:** **Karaoke-muziek** (het geluid
  waartegen de timing gemaakt is), **Originele muziek** of **Alleen zang
  (vocal)**; daarnaast kies je welke tekst er komt: de karaoketekst of de
  songtekst.
- **Volume:** de gescheiden sporen houden het volume dat de scheiding ze
  gaf, zodat een stuk dat uit het origineel teruggehaald is zonder
  sprong past. Het volume van de video wordt één keer gezet, bij het
  maken.
- **Crowd-regels in de video** zijn rood vanaf het moment dat ze
  verschijnen, zodat het publiek weet dat zijn beurt komt. Terwijl een
  woord gezongen wordt, loopt het in de gewone zangkleur, en zodra het
  woord klaar is, is het weer rood.
- **Taal (fonetische timing):** de taal van het liedje wordt uit de
  songtekst herkend. Nederlands, Engels en Frans zijn ingebouwd; andere
  talen worden vanzelf gemaakt.

## Wat beïnvloedt wat

Alles komt uit vier bronbestanden via een keten van tussenstappen: het
origineel, de karaokeversie, de songtekst en de karaoketekst. Verander
je iets vooraan in zo'n keten, dan valt bijna alles erna weg, en zegt
het programma welke stappen opnieuw moeten. De volledige lijst staat in
`docs/dependencies.md`.

Twee van de verbanden zijn niet vanzelfsprekend, en ze verklaren de
meeste verrassingen:

- via de voorrang voor stopwoorden stuurt de **karaoketekst** ook de
  woordkoppeling van de songtekst, en daarmee de regeltimings;
- de **songtekst** gaat als begintekst naar Whisper en hoort dus bij de
  sleutel van de cache: het bestand vervangen kan een volledige nieuwe
  transcriptie afdwingen. Een verbetering in de koppel-editor doet dat
  met opzet *niet*.

Wat *niet* wegvalt, telt net zo zwaar: de parodietekst veranderen laat
de transcriptie en je eigen woordkoppelingen ongemoeid, een ander logo
maakt alleen de video verouderd, en een gemaakte video wordt nooit
vanzelf weggegooid.

## De diagnostiek gebruiken

Gaat de timing ergens mis, kijk dan in
`output/<titel>/diagnostiek/timing_diagnostiek.txt`: één regel per zin
met begin/eind/duur/aantal lettergrepen/kwaliteit plus automatische
markeringen (te kort, overlap). De bovenste regel toont de versie van het
programma en de gebruikte verschuiving. `transcriptie_<spoor>.json`
bewaart per herkenning een run met tijdstempel, zodat zichtbaar is of en
wanneer een stap opnieuw gedaan is. Is er onderweg een taal gemaakt, dan
staat die als `<code>.json` in dezelfde diagnostiekmap, zodat je de hele
map in één keer kunt opsturen. Het logboek van de dag staat in
`logs\<datum>.log`; bibliotheken die heel veel schrijven (zoals numba)
komen daar alleen met waarschuwingen in.
