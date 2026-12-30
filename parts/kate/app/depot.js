// Kate: the songs on this computer, as plain files.
//
//   <home>/songs/<name>/song.json + its files     what was fetched
//   <chosen folder>/Kate-voorraad/<name>/...      the same, on a network
//                                                 folder or another disk
//   <chosen folder>/...                           videos made before (a
//                                                 customer's folder with its
//                                                 catalogus.json, or loose
//                                                 "Artist - Title.mp4"):
//                                                 only read, never touched
//
// What waits in the queue is fetched first, then what is sung most; the
// songs used longest ago make room.

import fs from 'node:fs/promises';
import {createWriteStream} from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {nameKey, songOfFile, versionKey} from './names.js';

export const STOCK = 'Kate-voorraad';
const PIECE = 4 * 1024 * 1024;
const VIDEO = /\.(mp4|m4v|webm)$/i;
//: A disk that does not answer is away; so deep and so many files are read.
const PATIENCE = 8000, DEEP = 4, MANY = 200000;
const TAIL = {sound: '.sound', gfx: '.cdg', timing: '.timing.json', video: '.mp4'};

export class Refused extends Error {
    constructor(code, why) {
        super(why);
        this.code = code;
    }
}

/** ``work``, or an error when the disk does not answer in time. */
function within(work, ms = PATIENCE) {
    let bell;
    const late = new Promise((_done, wrong) => {
        bell = setTimeout(() => wrong(new Error('the disk does not answer')), ms);
    });
    return Promise.race([work, late]).finally(() => clearTimeout(bell));
}

export function folderName(song) {
    const text = `${song.artist} - ${song.title}${['', ' (sung)', ' (soft)'][Number(song.voice) || 0]}`.replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_').slice(0, 80).replace(/[ .]+$/, '');
    return `${text} ${createHash('sha1').update(versionKey(song)).digest('hex').slice(0, 8)}`;
}

export class Depot {
    /** ``home``: Kate's own folder; ``ask(action, values)``: a question to
     *  the site; ``media(values)``: a Response with a piece of a file. */
    constructor({home, ask, media, changed = () => {}}) {
        this.home = path.join(home, 'songs');
        this.settings = path.join(home, 'folder.json');
        this.ask = ask;
        this.media = media;
        this.changed = changed;
        this.songs = new Map();             // key -> {dir, bytes, used, kind, files, voice, artist, title}
        this.ready = new Map();             // key -> {file, own}: videos made before
        this.folder = {path: '', stock: false, away: false, looking: false};
        this.may = {loose: true};
        this.busy = new Map();
        this.failed = new Map();
        this.wanted = [];
        this.popular = [];
        this.maxGb = 20;
        this.running = false;
    }

    async start() {
        await fs.mkdir(this.home, {recursive: true});
        try {
            Object.assign(this.folder, JSON.parse(await fs.readFile(this.settings, 'utf8')), {away: false, looking: false});
        } catch { /* none chosen */ }
        await this.read(this.home);
        this.look().catch(() => {});
    }

    /** The songs in a stock: every folder with a song.json. */
    async read(place) {
        let names = [];
        try {
            names = await within(fs.readdir(place));
        } catch {
            return 0;
        }
        let count = 0;
        for (let at = 0; at < names.length; at += 40) {
            await Promise.all(names.slice(at, at + 40).map(async (name) => {
                try {
                    const dir = path.join(place, name);
                    const song = JSON.parse(await fs.readFile(path.join(dir, 'song.json'), 'utf8'));
                    // what was asked for; of before 1.1.0: what it is
                    const key = versionKey({...song, voice: song.asked ?? song.voice});
                    if (!this.songs.has(key)) {
                        this.songs.set(key, {...song, dir});
                    }
                    count++;
                } catch { /* half fetched, or something else */ }
            }));
        }
        return count;
    }

    // -- the folder somebody chose ------------------------------------------------

    get stockThere() {
        return this.folder.path && this.folder.stock && !this.folder.away ? path.join(this.folder.path, STOCK) : '';
    }

    async choose(folder, stock) {
        this.folder = {path: folder || '', stock: Boolean(folder && stock), away: false, looking: false};
        await fs.writeFile(this.settings, JSON.stringify({path: this.folder.path, stock: this.folder.stock}));
        // for who takes the program away: the stock that is not in its own folder
        await fs.writeFile(path.join(path.dirname(this.settings), 'stock.txt'),
            Buffer.from(`\ufeff${this.folder.stock ? path.join(this.folder.path, STOCK) : ''}`, 'utf16le'));
        this.ready = new Map();
        for (const [key, song] of this.songs) {
            if (!song.dir.startsWith(this.home + path.sep)) {
                this.songs.delete(key);
            }
        }
        await this.look();
    }

    /** Is it there, and what is in it? Now and then, and after a change. */
    async look() {
        const {folder} = this;
        if (!folder.path || folder.looking) {
            return;
        }
        folder.looking = true;
        try {
            const there = await within(fs.stat(folder.path)).then((stat) => stat.isDirectory(), () => false);
            if (folder !== this.folder) {
                return;
            }
            if (!there) {
                this.gone();
                return;
            }
            if (folder.stock) {
                await within(fs.mkdir(path.join(folder.path, STOCK), {recursive: true})).catch(() => {
                    folder.readonly = true;
                });
            }
            folder.away = false;
            const ready = await this.scan(folder.path);
            if (folder !== this.folder) {
                return;
            }
            this.ready = ready;
            await this.read(path.join(folder.path, STOCK));
            // the chosen folder may be the stock of another Kate itself
            await this.read(folder.path);
            this.work();
        } finally {
            folder.looking = false;
            this.changed();
        }
    }

    /** The disk or the network is away: on with what is here. */
    gone() {
        this.folder.away = true;
        this.ready = new Map();
        for (const [key, song] of this.songs) {
            if (!song.dir.startsWith(this.home + path.sep)) {
                this.songs.delete(key);
            }
        }
        this.changed();
    }

    async scan(root) {
        const found = new Map();
        const own = new Set();
        try {               // a customer's folder: made with his own background
            const list = JSON.parse(await within(fs.readFile(path.join(root, 'catalogus.json'), 'utf8')));
            for (const row of list.songs || []) {
                const file = path.resolve(root, String(row.video || ''));
                if (row.video && file.startsWith(path.resolve(root) + path.sep)) {
                    own.add(file);
                    const key = nameKey(row.artist, row.title);
                    found.has(key) || found.set(key, {file, own: true});
                }
            }
        } catch { /* no such list */ }
        let count = 0;
        const walk = async (dir, deep) => {
            let rows = [];
            try {
                rows = await within(fs.readdir(dir, {withFileTypes: true}), 30000);
            } catch {
                return;
            }
            for (const row of rows) {
                if (++count > MANY) {
                    return;
                }
                const file = path.join(dir, row.name);
                if (row.isDirectory()) {
                    if (deep < DEEP && row.name !== STOCK && !row.name.startsWith('.') && !row.name.startsWith('$')) {
                        await walk(file, deep + 1);
                    }
                } else if (VIDEO.test(row.name) && !own.has(file)) {
                    const song = songOfFile(row.name);
                    const key = song && nameKey(song.artist, song.title);
                    if (key && !found.has(key)) {
                        found.set(key, {file, own: false});
                    }
                }
            }
        };
        await walk(root, 1);
        return found;
    }

    /** A video made before that this customer may play. */
    made(key) {
        const video = this.ready.get(key);
        return video && (video.own || this.may.loose) ? video : null;
    }

    has(key) {
        return this.songs.has(key) || Boolean(this.made(key));
    }

    // -- what is here ----------------------------------------------------------------

    /** Fetched by Kate: in her own folder, or in the stock somebody told her
     *  to keep on the chosen disk. Anything else is only read. */
    mine(song) {
        const parent = path.dirname(song.dir);
        return parent === this.home || (this.stockThere !== '' && parent === this.stockThere);
    }

    get bytes() {
        let sum = 0;
        for (const song of this.songs.values()) {
            sum += this.mine(song) ? song.bytes : 0;
        }
        return sum;
    }

    state() {
        return {here: [...this.songs.keys()], ready: [...this.ready].filter(([, video]) => video.own || this.may.loose).map(([key]) => key),
            busy: [...this.busy], failed: [...this.failed], bytes: this.bytes, count: this.songs.size,
            folder: {path: this.folder.path, stock: this.folder.stock, away: this.folder.away, looking: this.folder.looking,
                readonly: Boolean(this.folder.readonly), videos: this.ready.size}};
    }

    /** The files of a song that is here: {kind, voice, files: {part: path}}. */
    async files(key) {
        const here = this.songs.get(key);
        if (here) {
            const files = Object.fromEntries(Object.entries(here.files).map(([part, name]) => [part, path.join(here.dir, name)]));
            try {
                await within(Promise.all(Object.values(files).map((file) => fs.access(file))));
                here.used = Date.now();
                this.note(here).catch(() => {});
                return {kind: here.kind, voice: here.voice, files};
            } catch {
                this.songs.delete(key);     // thrown away, or the disk is out
                this.changed();
            }
        }
        const video = this.made(key);
        if (video) {
            try {
                await within(fs.access(video.file));
                return {kind: 'video', voice: 0, files: {video: video.file}};
            } catch {
                this.ready.delete(key);
                this.look().catch(() => {});
            }
        }
        return null;
    }

    note(song) {
        if (!this.mine(song)) {
            return Promise.resolve();
        }
        const {dir, ...rest} = song;
        return within(fs.writeFile(path.join(dir, 'song.json'), JSON.stringify(rest)));
    }

    // -- fetching --------------------------------------------------------------------------

    /** The songs of the queue in order ({id, artist, title}), and what may be
     *  fetched ahead. */
    want({wanted, popular, maxGb, may}) {
        this.wanted = wanted || this.wanted;
        this.popular = popular || this.popular;
        this.maxGb = maxGb || this.maxGb;
        this.may = may || this.may;
        this.work();
    }

    due(song) {
        const key = versionKey(song);
        return !this.has(key) && !this.failed.has(key);
    }

    async work() {
        if (this.running) {
            return;
        }
        this.running = true;
        try {
            for (;;) {
                const next = this.wanted.find((song) => this.due(song))
                    ?? (this.bytes < this.maxGb * 5e8 ? this.popular.find((song) => this.due(song)) : undefined);
                if (!next) {
                    break;
                }
                const key = versionKey(next);
                try {
                    await this.fetch(next);
                } catch (wrong) {
                    if (!(wrong instanceof Refused) || wrong.code >= 500 || wrong.code === 429 || wrong.code === 401) {
                        this.trouble = wrong.message;
                        break;                              // no site now: the next look tries again
                    }
                    this.failed.set(key, wrong.message);
                } finally {
                    this.busy.delete(key);
                }
                this.changed();
            }
        } finally {
            this.running = false;
            this.changed();
        }
    }

    retry() {
        this.failed.clear();
        this.look().catch(() => {});
        this.work();
    }

    async fetch(song) {
        const key = versionKey(song);
        const given = await this.ask('song', {id: song.id});
        if (nameKey(given.artist, given.title) !== nameKey(song.artist, song.title)) {
            throw new Refused(409, 'another song');         // numbers of an older database
        }
        let last = null;
        // with the singer, softly or without, as asked; not there: another
        const fits = given.versions.filter((version) => Number(version.voice || 0) === Number(song.voice || 0));
        for (const version of fits.length ? fits : given.versions) {
            try {
                await this.version(song, key, version);
                await this.room();
                return;
            } catch (wrong) {
                if (!(wrong instanceof Refused) || wrong.code !== 410) {
                    throw wrong;
                }
                last = wrong;                               // that file is gone: the next version
            }
        }
        throw last || new Refused(404, 'no version');
    }

    async version(song, key, version) {
        const names = Object.keys(version.parts);
        const total = names.reduce((sum, name) => sum + version.parts[name].size, 0) || 1;
        const old = this.songs.get(key);
        // where the stock is; the disk full or read only: the own folder
        const places = [this.stockThere, this.home].filter(Boolean);
        for (const place of places) {
            const dir = path.join(place, folderName(song));
            const here = {artist: song.artist, title: song.title, kind: version.kind, voice: Number(version.voice || 0), asked: Number(song.voice || 0), bytes: 0, used: Date.now(), files: {}};
            try {
                await within(fs.mkdir(dir, {recursive: true}));
                let done = 0;
                for (const name of names) {
                    const part = version.parts[name];
                    const mark = createHash('sha1').update(`${version.kind}|${part.stamp}`).digest('hex').slice(0, 8);
                    const file = `${name}_${mark}${TAIL[name] || ''}`;
                    const size = await this.part(path.join(dir, file), {id: song.id, v: version.v, part: name}, part.size, (bytes) => {
                        this.busy.set(key, Math.min(1, (done + bytes) / total));
                        this.changed(true);
                    });
                    done += size;
                    here.files[name] = file;
                    here.bytes += size;
                }
                await this.note({...here, dir});
                this.songs.set(key, {...here, dir});
                await this.sweep(old, {...here, dir});
                return;
            } catch (wrong) {
                if (wrong instanceof Refused || !wrong.code || place === this.home || typeof wrong.code !== 'string' || /^(ECONN|ENOTFOUND|ETIME|ERR_)/.test(wrong.code)) {
                    throw wrong;
                }
            }
        }
    }

    /** One file in pieces; it goes on where it was after a break. */
    async part(file, values, size, tell) {
        const there = await fs.stat(file).catch(() => null);
        if (there) {
            return there.size;
        }
        const half = `${file}.part`;
        let offset = (await fs.stat(half).catch(() => null))?.size || 0;
        if (offset > size) {
            await fs.rm(half);
            offset = 0;
        }
        while (offset < size) {
            const response = await this.media({...values, offset, length: PIECE});
            if (!response.ok) {
                throw new Refused(response.status, 'media');
            }
            size = Number(response.headers.get('X-Kate-Size')) || size;
            const piece = Buffer.from(await response.arrayBuffer());
            if (!piece.length) {
                break;
            }
            await new Promise((done, wrong) => {
                const out = createWriteStream(half, {flags: 'a'});
                out.on('error', wrong);
                out.end(piece, done);
            });
            offset += piece.length;
            tell(offset);
        }
        if (offset !== size) {
            await fs.rm(half, {force: true});
            throw new Refused(502, 'not whole');
        }
        await fs.rename(half, file);
        return size;
    }

    /** Files of the version of before go. */
    async sweep(old, now) {
        if (old && old.dir !== now.dir) {
            await this.remove(old);
            return;
        }
        const kept = new Set([...Object.values(now.files), 'song.json']);
        for (const name of await fs.readdir(now.dir)) {
            if (!kept.has(name)) {
                await fs.rm(path.join(now.dir, name), {force: true});
            }
        }
    }

    // -- making room ------------------------------------------------------------------------

    async remove(song) {
        if (!this.mine(song)) {
            return;
        }
        for (const name of [...Object.values(song.files), 'song.json']) {
            await within(fs.rm(path.join(song.dir, name), {force: true})).catch(() => {});
        }
        await within(fs.rmdir(song.dir)).catch(() => {});
    }

    async forget(keys) {
        for (const key of keys) {
            const song = this.songs.get(key);
            this.songs.delete(key);
            if (song) {
                await this.remove(song);
            }
        }
        this.changed();
    }

    async room() {
        const most = this.maxGb * 1e9;
        let left = this.bytes;
        if (left <= most) {
            return;
        }
        const wanted = new Set(this.wanted.map(versionKey));
        const out = [];
        for (const [key, song] of [...this.songs].filter(([key, song]) => !wanted.has(key) && this.mine(song)).sort((a, b) => a[1].used - b[1].used)) {
            if (left <= most) {
                break;
            }
            out.push(key);
            left -= song.bytes;
        }
        await this.forget(out);
    }

    /** Everything Kate fetched, or all but the queue; half fetched files too. */
    async clear(all) {
        const wanted = new Set(this.wanted.map(versionKey));
        await this.forget([...this.songs].filter(([key, song]) => (all || !wanted.has(key)) && this.mine(song)).map(([key]) => key));
        if (all) {
            await fs.rm(this.home, {recursive: true, force: true});
            await fs.mkdir(this.home, {recursive: true});
        }
    }
}
