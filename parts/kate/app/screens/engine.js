// Kate: the player itself (Engine) - the queue, the music and what the
// singers' screen shows - and the same from another computer (Remote).
// Both have state, send(command), view() and changed(callback).

import {Refused, ask, kept, secret, today, voicesOf} from './tools.js';
import {Store} from './store.js';
import {nameKey, versionKey} from './names.js';
import {readTiming} from './draw.js';
import {t} from './texts.js';
import {Output, level, ticks} from './output.js';

const USUAL_S = 225;
export const OPTIONS = {auto: true, gap: 10, guests: true, approve: false, most: 0, fair: false, strip: true, even: true, gb: 20, ahead: 200};

class Teller {
    constructor() {
        this.hears = [];
    }

    changed(callback) {
        this.hears.push(callback);
    }

    tell(small = false) {
        for (const callback of this.hears) {
            callback(small);
        }
    }
}

function brief(song) {
    const way = Number(song.way) || 0;
    const voices = voicesOf({way});
    return {id: song.id, artist: String(song.artist), title: String(song.title), lang: song.lang || '', way, voice: voices.includes(Number(song.voice || 0)) ? Number(song.voice || 0) : voices[0]};
}

/** The queue in fair turns: where a song of ``singer`` belongs. */
export function fairPlace(queue, singer, now) {
    const had = new Map();
    const count = (name) => had.set(name, (had.get(name) || 0) + 1).get(name);
    if (now?.singer) {
        count(now.singer.toLowerCase());
    }
    const rounds = queue.map((entry) => count(entry.singer.toLowerCase()));
    const mine = (had.get(singer.toLowerCase()) || 0) + 1;
    const place = rounds.findIndex((round) => round > mine);
    return place < 0 ? queue.length : place;
}

const keyOf = (song) => nameKey(song.artist, song.title);

export class Engine extends Teller {
    constructor(me) {
        super();
        this.me = me;
        this.remote = false;
        const old = kept.get('evening') || {};
        this.state = {phase: 'idle', playing: false, volume: old.volume ?? 1, shift: 0, pos: 0, dur: 0, now: null, queue: [],
            ...old, options: {...OPTIONS, ...old.options}};
        this.state.playing = false;
        this.shifts = kept.get('shifts') || {};
        this.undo = [];
        this.counts = kept.get('counts') || {songs: [], missed: []};
        this.sound = new Audio();
        this.sound.preload = 'auto';
        this.levels = kept.get('loudness') || {};
        this.sound.addEventListener('ended', () => this.ended());
        this.sound.addEventListener('error', () => this.sound.src && this.trouble());
        this.output = new Output(this.sound, (gone) => {
            if (gone) {
                this.problem = t('output_gone').replace('{name}', gone);
            }
            this.fresh = true;
            this.tell();
        });
        this.loud();
        this.store = new Store((small) => this.tell(small));
        this.store.maxGb = this.state.options.gb;
        this.heard = 0;
        this.site = null;                   // null: not known yet
        this.media = null;
        this.link = '';
    }

    async start() {
        await this.store.load();
        this.windows();
        await this.output.look();
        if (this.state.now) {               // after a restart: ready where it was
            const pos = this.state.phase === 'song' ? this.state.pos : 0;
            await this.ready(pos);
        }
        this.fetching();
        this.clock = new Worker(new URL('./tick.js', import.meta.url));
        let turn = 0;
        this.clock.onmessage = () => {
            this.tick();
            if (++turn % 4 === 0) {
                this.talk();
            }
            if (turn % 240 === 20) {
                this.ahead();
                this.flush();
            }
        };
        this.ahead();
    }

    /** What Windows does by itself once it knows: the media keys, the title
     *  in its own controls. */
    windows() {
        const session = navigator.mediaSession;
        if (!session) {
            return;
        }
        for (const [name, what] of [['play', 'play'], ['pause', 'pause'], ['nexttrack', 'next'], ['previoustrack', 'again']]) {
            session.setActionHandler(name, () => this.send({do: what}));
        }
    }

    // -- the queue ------------------------------------------------------------

    save() {
        const {now, queue, phase, volume, options} = this.state;
        kept.set('evening', {now, queue, phase, volume, options, pos: this.state.pos});
    }

    async send(command) {
        const state = this.state;
        const entry = state.queue.find((one) => one.qid === command.qid);
        const place = state.queue.indexOf(entry);
        const keep = () => {
            this.undo.push(JSON.stringify(state.queue));
            this.undo.splice(0, this.undo.length - 20);
        };
        switch (command.do) {
            case 'play':
                await this.play();
                break;
            case 'pause':
                this.pause();
                break;
            case 'toggle':
                state.playing ? this.pause() : await this.play();
                break;
            case 'next':
                await this.next();
                break;
            case 'again':
                this.seek(0);
                break;
            case 'seek':
                this.seek(Number(command.to) || 0);
                break;
            case 'volume':
                state.volume = Math.min(1, Math.max(0, Number(command.to)));
                this.loud();
                break;
            case 'output':
                await this.output.choose(command.name);
                break;
            case 'late':
                this.output.move(command.by);
                break;
            case 'beat':
                this.beat();
                break;
            case 'shift':
                if (state.now) {
                    state.shift = Math.round((state.shift + Number(command.by)) * 10) / 10;
                    this.shifts[versionKey(state.now.song)] = state.shift;
                    kept.set('shifts', this.shifts);
                }
                break;
            case 'add':
                keep();
                this.add(command);
                break;
            case 'move':
                if (entry) {
                    keep();
                    state.queue.splice(place, 1);
                    state.queue.splice(Math.min(state.queue.length, Math.max(0, Number(command.to))), 0, entry);
                }
                break;
            case 'now':
                if (entry) {
                    keep();
                    state.queue.splice(place, 1);
                    state.queue.unshift({...entry, approve: false, hold: false});
                    await this.next();
                }
                break;
            case 'remove':
                if (entry) {
                    keep();
                    state.queue.splice(place, 1);
                }
                break;
            case 'remove_own':
                if (entry && command.who && entry.who === command.who) {
                    keep();
                    state.queue.splice(place, 1);
                }
                break;
            case 'approve':
                entry && (entry.approve = false);
                break;
            case 'hold':
                entry && (entry.hold = !entry.hold);
                break;
            case 'singer':
                entry && (entry.singer = String(command.singer).slice(0, 40));
                break;
            case 'voice':                   // with the singer of the record, or without
                if (entry && voicesOf(entry.song).includes(Number(command.voice))) {
                    entry.song = {...entry.song, voice: Number(command.voice)};
                }
                break;
            case 'clear':
                keep();
                state.queue = [];
                break;
            case 'undo':
                if (this.undo.length) {
                    state.queue = JSON.parse(this.undo.pop());
                }
                break;
            case 'option':
                if (command.key in OPTIONS) {
                    state.options[command.key] = command.value;
                    this.store.maxGb = state.options.gb;
                    command.key === 'ahead' && this.ahead();
                    command.key === 'even' && this.loud();
                }
                break;
            case 'cache_clear':
                await this.store.clear(Boolean(command.all));
                break;
            case 'cache_stock':
                this.store.take(await window.program.folder({stock: Boolean(command.on)}));
                break;
            case 'cache_retry':
                this.store.retry();
                break;
            case 'refresh':                 // the lyrics of a song were made better
                await this.refresh(command.song);
                break;
            case 'evening':
                await this.evening();
                break;
            default:
                return;
        }
        this.fetching();
        this.save();
        this.fresh = true;
        this.tell();
    }

    add(command) {
        const state = this.state;
        const singer = String(command.singer || '').trim().slice(0, 40);
        const who = String(command.who || '');
        if (command.guest) {
            const mine = state.queue.filter((entry) => entry.who === who).length;
            if (!state.options.guests || (state.options.most && mine >= state.options.most)
                    || state.queue.some((entry) => entry.who === who && entry.song.id === command.song.id)) {
                return;
            }
        }
        const entry = {qid: secret(10), song: brief({...command.song, voice: command.voice}), singer, who, dur: 0,
            approve: Boolean(command.guest && state.options.approve)};
        const place = command.at === 'next' ? 0 : state.options.fair && singer
            ? fairPlace(state.queue, singer, state.now) : state.queue.length;
        state.queue.splice(place, 0, entry);
        this.count(entry.song.id, 'asked');
    }

    /** The first one who may: not one who waits for a yes or steps back. */
    first() {
        return this.state.queue.find((entry) => !entry.approve && !entry.hold);
    }

    async evening() {
        this.stop();
        Object.assign(this.state, {now: null, queue: [], phase: 'idle', pos: 0, dur: 0});
        this.undo = [];
        kept.set('sung', []);
        try {
            this.me.player.room = (await ask('new_room', {}, {})).room;
        } catch { /* the old room stays */ }
    }

    // -- playing -----------------------------------------------------------------

    async play() {
        const state = this.state;
        if (state.phase === 'song' && this.media) {
            await this.sound.play().catch((wrong) => this.blocked(wrong));
            state.playing = !this.sound.paused;
        } else if (state.phase === 'card' && this.media) {
            await this.begin();
        } else {
            await this.next(true);
        }
    }

    blocked(wrong) {
        if (wrong.name === 'NotAllowedError') {
            this.problem = t('click_first');
        } else if (wrong.name !== 'AbortError') {
            this.trouble();
        }
    }

    pause() {
        this.sound.pause();
        this.state.playing = false;
        this.until = 0;
    }

    stop() {
        this.sound.pause();
        this.sound.removeAttribute('src');
        for (const url of this.urls || []) {
            URL.revokeObjectURL(url);
        }
        this.urls = [];
        this.media = null;
        this.until = 0;
        this.state.playing = false;
    }

    seek(to) {
        if (this.media && this.state.phase === 'song') {
            this.sound.currentTime = Math.min(Math.max(0, to), this.sound.duration || to);
            this.state.pos = this.sound.currentTime;
        }
    }

    /** The song after this one: its card first, or at once with ``begin``. */
    async next(begin = false) {
        const state = this.state;
        this.beating = false;
        this.stop();
        const entry = this.first();
        state.now = entry || null;
        state.pos = state.dur = 0;
        state.phase = entry ? 'card' : 'idle';
        if (!entry) {
            return;
        }
        state.queue.splice(state.queue.indexOf(entry), 1);
        this.fetching();
        if (await this.ready(0) && state.now === entry) {
            if (begin === true) {
                await this.begin();
            } else {
                this.until = Date.now() + state.options.gap * 1000;
            }
        }
    }

    /** The files of the song that is next, made ready. */
    async ready(pos) {
        const state = this.state;
        const entry = state.now;
        let files = await this.store.files(entry.song);
        if (!files) {
            this.waiting = entry.qid;       // tick() goes on when it is here
            state.phase = 'card';
            return false;
        }
        this.waiting = null;
        const media = {kind: files.kind, voice: files.voice};
        try {
            if (files.timing) {
                media.timing = readTiming(JSON.parse(await files.timing.text()));
            }
            if (files.gfx) {
                media.graphics = await files.gfx.arrayBuffer();
            }
        } catch {
            files = {};
        }
        if (state.now !== entry) {
            return false;
        }
        const heard = files.sound || files.video;
        if (!heard) {
            this.trouble();
            return false;
        }
        this.stop();
        const url = URL.createObjectURL(new Blob([heard], {type: files.video ? 'video/mp4' : ''}));
        this.urls = [url];
        media.video = files.video ? url : '';
        this.media = media;
        this.beating = false;
        this.sound.src = url;
        this.loud();
        this.measure(entry.song, heard);
        state.shift = this.shifts[versionKey(entry.song)] || 0;
        if (pos > 0) {
            this.sound.currentTime = pos;
            state.phase = 'song';
        }
        if (navigator.mediaSession) {
            navigator.mediaSession.metadata = new MediaMetadata({title: entry.song.title, artist: entry.song.artist, album: entry.singer});
        }
        return true;
    }

    /** The volume, every song as loud as the others. */
    loud() {
        const song = this.state.now?.song;
        const by = song && !this.beating && this.state.options.even ? this.levels[versionKey(song)] ?? 1 : 1;
        this.output.volume.set(this.state.volume * by);
    }

    async measure(song, file) {
        const key = versionKey(song);
        if (key in this.levels || file.size > 3e8) {
            return;
        }
        try {
            const by = Math.round(await level(file) * 100) / 100;
            // the songs asked last stay known
            this.levels = Object.fromEntries([...Object.entries(this.levels).slice(-2000), [key, by]]);
            kept.set('loudness', this.levels);
        } catch {
            return;                         // cannot be told: as it is
        }
        this.loud();
    }

    /** Ticks and a light on the screen, to set the way out by ear. */
    beat() {
        if (this.state.phase !== 'idle') {
            return;
        }
        this.stop();
        this.beating = !this.beating;
        if (this.beating) {
            const url = URL.createObjectURL(ticks(60));
            this.urls = [url];
            this.sound.src = url;
            this.loud();
            this.sound.play().catch((wrong) => this.blocked(wrong));
        }
    }

    async begin() {
        this.until = 0;
        this.state.phase = 'song';
        this.problem = '';
        await this.sound.play().catch((wrong) => this.blocked(wrong));
        this.state.playing = !this.sound.paused;
        this.fresh = true;
        this.tell();
    }

    ended() {
        if (this.beating) {
            this.beating = false;
            this.stop();
            this.tell();
            return;
        }
        this.sung();
        this.leave();
    }

    leave() {
        const more = this.first();
        this.stop();
        if (more && this.state.options.auto) {
            this.next().then(() => this.after());
        } else {
            Object.assign(this.state, {now: null, phase: 'idle', pos: 0, dur: 0});
            this.after();
        }
    }

    after() {
        this.save();
        this.fresh = true;
        this.tell();
    }

    /** A file that will not play: said on the screen, on with the next. */
    trouble() {
        const entry = this.state.now;
        if (!entry || this.broken === entry.qid) {
            return;
        }
        this.broken = entry.qid;
        this.problem = `${t('cannot_play')}: ${entry.song.artist} – ${entry.song.title}`;
        this.store.broken(entry.song);
        this.leave();
    }

    sung() {
        const song = this.state.now?.song;
        if (song) {
            this.count(song.id, 'sung');
            // which songs were sung, for who pays the rights afterwards - no names
            const list = kept.get('history') || [];
            list.push({at: new Date().toISOString().slice(0, 16), artist: song.artist, title: song.title});
            kept.set('history', list.slice(-3000));
        }
    }

    // -- the clock ---------------------------------------------------------------------

    tick() {
        const state = this.state;
        if (state.phase === 'song' && this.media) {
            state.pos = this.sound.currentTime;
            state.dur = this.sound.duration || state.dur;
            if (state.playing === this.sound.paused && !this.sound.ended) {
                state.playing = !this.sound.paused;         // a headset or Windows did it
                this.fresh = true;
            }
        }
        if (state.phase === 'card' && this.waiting && state.now?.qid === this.waiting && !this.making) {
            const how = this.store.state(state.now.song);
            if (how === 'yes') {
                this.making = true;
                this.ready(0).then((ready) => {
                    this.making = false;
                    if (ready) {
                        this.until = Date.now() + Math.min(4, state.options.gap) * 1000;
                        this.after();
                    }
                });
            } else if (how === 'no') {
                this.trouble();
            }
        }
        if (state.phase === 'card' && this.until && Date.now() >= this.until) {
            this.begin();
        }
        const busy = state.phase !== 'idle';
        if (this.said !== `${state.playing}${busy}`) {      // no sleep, no closing by accident
            this.said = `${state.playing}${busy}`;
            window.program.playing(state.playing, busy);
        }
        this.tell(true);
    }

    /** What the screens draw now. */
    view() {
        const {state} = this;
        const next = state.queue.filter((entry) => !entry.approve && !entry.hold).slice(0, 3)
            .map((entry) => ({singer: entry.singer, title: entry.song.title, artist: entry.song.artist}));
        const now = state.now && {singer: state.now.singer, title: state.now.song.title, artist: state.now.song.artist};
        const open = state.options.guests && this.link;
        // what is on the screen waits for the sound that is still underway
        const heard = Math.max(0, (this.sound.currentTime || 0) - this.output.wait);
        if (this.beating) {
            return {phase: 'beat', lit: heard >= 1 && heard % 1 < 0.12, next, look: this.me.customer.look, note: `${this.output.wait.toFixed(1)} s`};
        }
        return {phase: state.phase === 'card' && state.now ? 'card' : state.phase === 'song' && this.media ? 'song' : 'idle', now, next,
            time: heard + state.shift, raw: heard, playing: state.playing,
            count: this.until ? (this.until - Date.now()) / 1000 : 0, kind: this.media?.kind === 'bought' || this.media?.kind === 'video' ? 'video' : this.media?.graphics && !this.media.timing ? 'cdg' : 'timing',
            timing: this.media?.timing, graphics: this.media?.graphics, video: this.media?.video,
            look: this.me.customer.look, background: this.background, customer: this.me.customer.name,
            strip: state.options.strip && next[0] ? `${t('screen_after')}: ${next[0].singer ? next[0].singer + ' – ' : ''}${next[0].title}` : '',
            link: open ? this.link : '', room: this.me.player.room, note: this.waiting ? t('fetching') : ''};
    }

    // -- the songs here, and the site ---------------------------------------------------

    fetching() {
        const songs = this.state.queue.map((entry) => entry.song);
        if (this.state.now) {
            songs.unshift(this.state.now.song);
        }
        this.store.may = {loose: this.me.customer.loose};
        this.store.want(songs);
    }

    async ahead() {
        if (!this.state.options.ahead) {
            this.store.popular = [];
            return;
        }
        try {
            const found = await ask('popular', {most: this.state.options.ahead});
            this.store.popular = found.songs.map(brief);
        } catch { /* later */ }
        this.fetching();
    }

    /** The numbers of the songs are those of the site's database; made anew
     *  it has other ones, and the queue goes by the names. */
    numbers(rows) {
        const songs = [this.state.now?.song, ...this.state.queue.map((entry) => entry.song)].filter(Boolean);
        const left = new Map(songs.map((song) => [song.id, song]));
        for (const [id, artist, title] of rows) {
            const song = left.get(id);
            if (song && song.artist === artist && song.title === title) {
                left.delete(id);
            }
        }
        if (!left.size) {
            return;
        }
        const wanted = new Set([...left.values()].map(keyOf));
        const now = new Map();
        for (const [id, artist, title] of rows) {
            const key = nameKey(artist, title);
            wanted.has(key) && now.set(key, id);
        }
        for (const song of songs) {
            song.id = left.has(song.id) ? now.get(keyOf(song)) ?? song.id : song.id;
        }
        this.save();
        this.store.retry();
    }

    async refresh(song) {
        const id = song?.id;
        if (this.state.now?.song.id === id && this.state.phase === 'song') {
            const found = await ask('text', {id}).catch(() => null);
            if (found && this.media) {
                this.media.timing = readTiming(found);
            }
        }
        for (const voice of song ? [0, 1, 2] : []) {
            if (this.store.here.has(versionKey({...song, voice}))) {
                await window.program.again({id, artist: song.artist, title: song.title, voice}).catch(() => {});
            }
        }
    }

    count(song, what) {
        const day = today();
        const row = this.counts.songs.find((one) => one.song === song && one.day === day);
        row ? row[what] = (row[what] || 0) + 1 : this.counts.songs.push({song, day, [what]: 1});
        kept.set('counts', this.counts);
    }

    missed(typed) {
        this.counts.missed.push(typed);
        this.counts.missed.splice(0, this.counts.missed.length - 100);
        kept.set('counts', this.counts);
    }

    async flush() {
        const {songs, missed} = this.counts;
        if (!songs.length && !missed.length) {
            return;
        }
        this.counts = {songs: [], missed: []};
        try {
            await ask('count', {}, {songs, missed});
        } catch {
            this.counts = {songs: [...songs, ...this.counts.songs], missed: [...missed, ...this.counts.missed]};
        }
        kept.set('counts', this.counts);
    }

    /** What others see: the queue with how long it lasts until each turn. */
    summary() {
        const {state} = this;
        let wait = state.phase === 'idle' ? 0 : Math.max(0, (state.dur || USUAL_S) - state.pos);
        const queue = state.queue.map((entry) => {
            const out = {qid: entry.qid, id: entry.song.id, artist: entry.song.artist, title: entry.song.title, lang: entry.song.lang, singer: entry.singer, way: entry.song.way, voice: entry.song.voice,
                who: entry.who, approve: entry.approve, hold: entry.hold, wait: Math.round(wait), here: this.store.state(entry.song)};
            if (!entry.approve && !entry.hold) {
                wait += USUAL_S + state.options.gap;
            }
            return out;
        });
        const now = state.now && {qid: state.now.qid, id: state.now.song.id, artist: state.now.song.artist, title: state.now.song.title,
            singer: state.now.singer, who: state.now.who};
        return {phase: state.phase, playing: state.playing, pos: Math.round(state.pos * 10) / 10, dur: Math.round(state.dur), volume: state.volume,
            shift: state.shift, options: state.options, now, queue, problem: this.problem || '', undo: this.undo.length > 0,
            output: {list: this.output.list, now: this.output.now, wanted: this.output.wanted, late: this.output.wait, beat: Boolean(this.beating)},
            kind: this.media ? this.view().kind : '', cache: {songs: this.store.count, bytes: this.store.bytes, folder: this.store.folder}};
    }

    /** Every second with somebody at the other end, else every four. */
    async talk() {
        this.turn = (this.turn || 0) + 1;
        if (this.turn % 5 === 0 && this.state.playing) {
            this.save();                    // where it was, for after a crash
        }
        // a slow server is asked less often: the evening does not need it
        const rest = this.slow || 1;
        if (this.talking || this.turn % rest || (!this.fresh && !this.watched && this.turn % (4 * rest))) {
            return;
        }
        this.talking = true;
        const began = performance.now();
        const often = this.watched && this.turn % 5 === 0;
        const say = this.fresh || often || !this.told ? {state: this.summary(), heard: this.heard} : {heard: this.heard};
        this.fresh = false;
        try {
            const answer = await ask('tell', {}, say, 8000);
            this.told = answer.has_state;
            this.watched = answer.watched;
            this.requests = answer.requests;
            const back = this.site === false;
            this.site = true;
            for (const {id, ...command} of answer.commands) {
                if (id > this.heard) {
                    this.heard = id;
                    await this.send(command);
                }
            }
            if (back) {
                this.store.retry();
            }
            if (answer.stamp !== this.me.customer.stamp || answer.songs_rev !== this.me.songs_rev) {
                this.onnews?.(answer);
            }
        } catch (wrong) {
            this.fresh = this.fresh || Boolean(say.state);
            this.site = false;
            if (wrong instanceof Refused && wrong.code === 401) {
                this.onlost?.();
            }
        } finally {
            this.talking = false;
            this.slow = Math.min(8, Math.max(1, Math.round((performance.now() - began) / 1000)));
        }
    }
}

/** Another player of the same customer, worked from here. */
export class Remote extends Teller {
    constructor(me, player) {
        super();
        this.me = me;
        this.player = player;
        this.remote = true;
        this.rev = '';
        this.site = null;
        this.state = {phase: 'idle', playing: false, queue: [], now: null, options: {...OPTIONS}, volume: 1, pos: 0, dur: 0, shift: 0};
        this.media = null;
        this.link = '';
    }

    async start() {
        this.clock = new Worker(new URL('./tick.js', import.meta.url));
        let turn = 0;
        this.clock.onmessage = () => {
            this.tell(true);
            if (++turn % 3 === 0) {
                this.look();
            }
        };
        await this.look();
    }

    stop() {
        this.clock?.terminate();
    }

    async send(command) {
        // shown at once; the player's answer puts it right
        const {state} = this;
        const place = state.queue.findIndex((entry) => entry.qid === command.qid);
        if (command.do === 'move' && place >= 0) {
            state.queue.splice(Math.max(0, command.to), 0, ...state.queue.splice(place, 1));
        } else if (command.do === 'remove' && place >= 0) {
            state.queue.splice(place, 1);
        } else if (command.do === 'option') {
            state.options[command.key] = command.value;
        } else if (command.do === 'volume') {
            state.volume = command.to;
        }
        this.tell();
        await ask('send', {player: this.player}, command);
        this.look();
    }

    async look() {
        if (this.looking) {
            return;
        }
        this.looking = true;
        try {
            const answer = await ask('watch', {player: this.player, rev: this.rev}, null, 8000);
            this.site = answer.online;
            this.name = answer.name;
            this.me.player.room = answer.room;
            this.rev = answer.rev;
            if (answer.state) {
                const song = answer.state.now?.id;
                const queue = answer.state.queue.map((entry) => ({...entry, song: brief(entry)}));
                this.state = {...answer.state, queue, now: answer.state.now && {...answer.state.now, song: brief(answer.state.now)}};
                this.requests = null;
                this.since = performance.now();
                if (song !== this.song) {
                    this.song = song;
                    this.media = null;
                    this.text(song);
                }
                this.tell();
            }
        } catch (wrong) {
            this.site = false;
            if (wrong instanceof Refused && wrong.code === 401) {
                this.onlost?.();
            }
            this.tell();
        } finally {
            this.looking = false;
        }
    }

    /** Only the lyrics come over the line, never the music. */
    async text(song) {
        if (song === undefined || song === null) {
            return;
        }
        const found = await ask('text', {id: song}).catch(() => null);
        if (found && song === this.song) {
            this.media = {timing: readTiming(found)};
        }
    }

    view() {
        const {state} = this;
        const time = state.pos + (state.playing ? (performance.now() - (this.since || 0)) / 1000 : 0);
        const next = state.queue.filter((entry) => !entry.approve && !entry.hold).slice(0, 3)
            .map((entry) => ({singer: entry.singer, title: entry.title, artist: entry.artist}));
        return {phase: state.phase, now: state.now, next, time: time + state.shift, raw: time, playing: state.playing, count: 0,
            kind: this.media?.timing ? 'timing' : 'video', timing: this.media?.timing, look: this.me.customer.look, background: this.background,
            customer: this.me.customer.name, strip: '', link: '', note: ''};
    }

    missed() { /* the site counts what was looked for */ }
}
