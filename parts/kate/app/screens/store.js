// Kate: the songs on this computer as the screens know them. The program
// keeps the files (depot.js); a song goes by its names here, because the
// site's numbers change when its database is made anew.

import {nameKey} from './names.js';

/** A small drawer in the window's own database. */
export const drawer = {
    open() {
        this.db ??= new Promise((done, wrong) => {
            const ask = indexedDB.open('kate', 1);
            ask.onupgradeneeded = () => ask.result.createObjectStore('kept');
            ask.onsuccess = () => done(ask.result);
            ask.onerror = () => wrong(ask.error);
        });
        return this.db;
    },
    async run(how, work) {
        const db = await this.open();
        return new Promise((done, wrong) => {
            const all = db.transaction('kept', how);
            const asked = work(all.objectStore('kept'));
            all.oncomplete = () => done(asked?.result);
            all.onabort = all.onerror = () => wrong(all.error);
        });
    },
    get(key) {
        return this.run('readonly', (box) => box.get(key));
    },
    set(key, value) {
        return this.run('readwrite', (box) => box.put(value, key));
    },
};

const keyOf = (song) => nameKey(song.artist, song.title);
const short = ({id, artist, title}) => ({id, artist, title});

export class Store {
    constructor(changed) {
        this.changed = changed;
        this.here = new Set();
        this.ready = new Set();             // videos made before, in the chosen folder
        this.busy = new Map();              // name -> share fetched (0..1)
        this.failed = new Map();
        this.bad = new Set();               // would not play this evening
        this.folder = {};
        this.count = this.bytes = 0;
        this.popular = [];
        this.may = {loose: true};
        this.maxGb = 20;
    }

    async load() {
        window.program.onDepot((state) => {
            this.take(state);
            this.changed(false);
        });
        this.take(await window.program.depot());
    }

    take(state) {
        this.here = new Set(state.here);
        this.ready = new Set(state.ready);
        this.busy = new Map(state.busy);
        this.failed = new Map(state.failed);
        this.folder = state.folder;
        this.count = state.count;
        this.bytes = state.bytes;
    }

    state(song) {
        const key = keyOf(song);
        if (this.bad.has(key)) {
            return 'no';
        }
        if (this.here.has(key) || this.ready.has(key)) {
            return 'yes';
        }
        return this.busy.has(key) ? 'busy' : this.failed.has(key) ? 'no' : 'wait';
    }

    share(song) {
        return this.busy.get(keyOf(song));
    }

    /** The songs of the queue in order; what may be fetched ahead after them. */
    want(songs) {
        window.program.want({wanted: songs.map(short), popular: this.popular.map(short), maxGb: this.maxGb, may: this.may});
    }

    retry() {
        this.bad.clear();
        window.program.retry();
    }

    /** The files of a song that is here, read whole: a disk that is pulled
     *  out does not stop a song that plays. {kind, sound: Blob, ...} */
    async files(song) {
        const key = keyOf(song);
        const found = this.bad.has(key) ? null : await window.program.files(key);
        if (!found) {
            return null;
        }
        const out = {kind: found.kind, voice: found.voice};
        try {
            for (const part of found.parts) {
                const answer = await fetch(`/song/${encodeURIComponent(key)}/${part}`);
                if (!answer.ok) {
                    return null;
                }
                out[part] = await answer.blob();
            }
        } catch {
            return null;
        }
        return out;
    }

    /** It will not play: thrown away, and not tried again this evening. */
    broken(song) {
        this.bad.add(keyOf(song));
        window.program.forget([keyOf(song)]);
    }

    clear(all) {
        return window.program.clear(all);
    }
}
