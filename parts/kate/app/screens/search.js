// Kate: the player's own search, for when the site is away. The same rules
// as search.php (the site): words that begin so, else what looks or sounds
// like it.

const SMALL = new Set(['the', 'de', 'het', 'een', 'a', 'an', 'and', 'en', 'feat', 'ft', 'und', 'la', 'le', 'los']);
const LETTERS = {'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'đ': 'd', 'ł': 'l', 'ı': 'i'};
const SOUNDS = [[/ph/g, 'f'], [/th/g, 't'], [/qu/g, 'kw'], [/q/g, 'k'], [/x/g, 'ks'], [/sch/g, 'sg'], [/ch|gh/g, 'g'],
    [/ck/g, 'k'], [/c(?=[eiy])/g, 's'], [/c/g, 'k'], [/z/g, 's'], [/v/g, 'f'], [/ij|ei|ey|ai|ay|uy/g, '1'],
    [/au|ou|ow/g, '2'], [/oe|oo|uu|ew/g, 'u'], [/ie|ee|ea|y/g, 'i'], [/aa/g, 'a'], [/dt?$/, 't'], [/(.)\1+/g, '$1'],
    [/(?<=.)h/g, ''], [/(?<=..)e$/, '']];

export function plain(text) {
    return String(text).toLowerCase().replace(/[øæœßđłı]/g, (letter) => LETTERS[letter])
        .normalize('NFD').replace(/[\u0300-\u036f'’‘`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
}

export function sound(word) {
    return SOUNDS.reduce((text, [from, to]) => text.replace(from, to), word);
}

function grams(word) {
    const out = new Set();
    for (const [mark, text] of [['', `^${word}$`], ['~', `^${sound(word)}$`]]) {
        for (let i = 0; i < text.length - 1; i++) {
            out.add(mark + text.slice(i, i + 2));
        }
    }
    return out;
}

export function distance(a, b) {
    let before = [];
    let row = Array.from({length: b.length + 1}, (_, n) => n);
    for (let i = 1; i <= a.length; i++) {
        const older = before;
        before = row;
        row = [i];
        for (let j = 1; j <= b.length; j++) {
            row[j] = Math.min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
            if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
                row[j] = Math.min(row[j], older[j - 2] + 1);
            }
        }
    }
    return row[b.length];
}

/** More when what was typed is the whole name or the whole title. */
function named(song, typed) {
    return [song.nart, song.ntit].some((name) => name && Math.abs(name.length - typed.length) <= 2
        && distance(sound(name), sound(typed)) <= 1) ? 1 : 0;
}

export class Search {
    /** ``rows``: [id, artist, title, lang, pop, also, way, cats] of every song. */
    constructor(rows) {
        this.songs = rows.map(([id, artist, title, lang, pop, also, way, cats]) => ({
            id, artist, title, lang, pop, way: way || 0, cats: cats || 0, nart: plain(artist), ntit: plain(title), also: plain(also || '')}));
        this.words = new Map();             // word -> [song numbers]
        this.songs.forEach((song, number) => {
            const every = new Set();
            for (const text of [song.nart, song.ntit, song.also]) {
                const words = text.split(' ').filter(Boolean);
                words.forEach((word, place) => {
                    every.add(word);
                    const next = words[place + 1];
                    if (next && word.length <= 3 && next.length <= 3) {
                        every.add(word + next);
                    }
                });
            }
            for (const word of every) {
                const list = this.words.get(word);
                list ? list.push(number) : this.words.set(word, [number]);
            }
        });
        this.sorted = [...this.words.keys()].sort();
        this.pairs = null;
    }

    beginning(word) {
        let low = 0;
        let high = this.sorted.length;
        while (low < high) {
            const middle = (low + high) >> 1;
            this.sorted[middle] < word ? low = middle + 1 : high = middle;
        }
        const out = [];
        while (low < this.sorted.length && this.sorted[low].startsWith(word)) {
            out.push(this.sorted[low++]);
        }
        return out;
    }

    fitting(word) {
        const found = this.beginning(word);
        return found.length || word.length < 4 ? found : this.sorted.filter((other) => other.includes(word));
    }

    alike(word) {
        if (!this.pairs) {
            this.pairs = new Map();
            this.sounds = new Map();
            for (const other of this.sorted) {
                for (const gram of grams(other)) {
                    const list = this.pairs.get(gram);
                    list ? list.push(other) : this.pairs.set(gram, [other]);
                }
                const how = sound(other);
                const same = this.sounds.get(how);
                same ? same.push(other) : this.sounds.set(how, [other]);
            }
        }
        const out = new Map();
        for (const other of this.sounds.get(sound(word)) || []) {
            out.set(other, [other === word ? 0 : 0.6, other === word ? 'same' : 'sound']);
        }
        for (const other of this.beginning(word).slice(0, 200)) {
            out.has(other) || out.set(other, [0.1, 'same']);
        }
        const count = new Map();
        for (const gram of grams(word)) {
            for (const other of this.pairs.get(gram) || []) {
                count.set(other, (count.get(other) || 0) + 1);
            }
        }
        const near = [...count].sort((a, b) => b[1] - a[1]
            || Math.abs(a[0].length - word.length) - Math.abs(b[0].length - word.length)).slice(0, 250);
        const heard = sound(word);
        const most = word.length >= 8 ? 3 : word.length >= 5 ? 2 : 1;
        for (const [other] of near) {
            let steps = distance(word, other);
            if (other.length > word.length + 1 && word.length >= 4) {
                steps = Math.min(steps, distance(word, other.slice(0, word.length)) + 0.5);
            }
            if (heard.length >= 5) {
                steps = Math.min(steps, distance(heard, sound(other)) + 0.7);
            }
            if (steps <= most) {
                const cost = steps * (other[0] === word[0] ? 1 : 1.4);
                if (!out.has(other) || out.get(other)[0] > cost) {
                    out.set(other, [cost, 'typing']);
                }
            }
        }
        return [...out].sort((a, b) => a[1][0] - b[1][0]).slice(0, 40);
    }

    find(typed, lang = '', cat = 0, most = 40) {
        const text = plain(typed).slice(0, 80);
        const wanted = (song) => (!lang || song.lang === lang) && (!cat || (song.cats & cat) !== 0);
        if (text.length < 2) {
            return {hits: [], maybe: [], popular: text ? [] : this.popular(wanted, cat ? 60 : 20)};
        }
        const every = text.split(' ').slice(0, 8);
        const chosen = every.filter((word) => !SMALL.has(word));
        const words = [...new Set(chosen.length ? chosen : every)];
        let left = null;
        for (const word of words) {
            const here = new Set();
            for (const other of this.fitting(word)) {
                for (const number of this.words.get(other)) {
                    if (!left || left.has(number)) {
                        here.add(number);
                    }
                }
            }
            left = here;
        }
        const worth = (song) => (song.ntit === text ? 4 : 0) + (song.ntit.startsWith(text) ? 2 : 0) + (song.nart.startsWith(text) ? 2 : 0);
        const hits = [...left].map((number) => this.songs[number]).filter(wanted)
            .sort((a, b) => worth(b) - worth(a) || b.pop - a.pop || (a.nart + a.ntit < b.nart + b.ntit ? -1 : 1)).slice(0, most);
        const maybe = hits.length < 4 && text.length >= 3 ? this.maybe(words, text, wanted, new Set(hits.map((song) => song.id))) : [];
        return {hits, maybe, popular: hits.length || maybe.length ? [] : this.popular(wanted, 4)};
    }

    maybe(words, typed, wanted, not, most = 4) {
        const score = new Map();
        for (const word of words) {
            const per = new Map();
            for (const [other, [cost, how]] of this.alike(word)) {
                const worth = (3.2 - cost) * Math.min(1.6, 0.4 + word.length / 6);
                for (const number of this.words.get(other)) {
                    if (worth > (per.get(number)?.[0] || 0)) {
                        per.set(number, [worth, how]);
                    }
                }
            }
            for (const [number, [worth, how]] of per) {
                const had = score.get(number) || [0, 0, 'typing'];
                score.set(number, [had[0] + worth, had[1] + 1, how === 'same' ? had[2] : how]);
            }
        }
        const need = words.length > 2 ? words.length - 1 : words.length;
        const right = [...score].filter(([number]) => wanted(this.songs[number]) && !not.has(this.songs[number].id));
        const fitting = right.filter(([, [, fits]]) => fits >= need);
        const rows = (fitting.length || not.size ? fitting : right.sort((a, b) => b[1][0] - a[1][0]).slice(0, 500))
            .map(([number, [worth, , how]]) => ({...this.songs[number], how,
                score: worth + Math.min(1.2, Math.log(1 + this.songs[number].pop) / 4) + named(this.songs[number], typed)}))
            .sort((a, b) => b.score - a.score).slice(0, 120);
        const out = [];
        const seen = new Map();
        for (const times of [1, 2, 99]) {
            for (const row of rows) {
                const artist = 'a' + row.nart;
                const title = 't' + row.ntit;
                if (out.length >= most) {
                    return out;
                }
                if (!out.includes(row) && (seen.get(artist) || 0) < times && (seen.get(title) || 0) < times) {
                    out.push(row);
                    seen.set(artist, (seen.get(artist) || 0) + 1);
                    seen.set(title, (seen.get(title) || 0) + 1);
                }
            }
        }
        return out;
    }

    popular(wanted, most) {
        return this.songs.filter((song) => song.pop > 0 && wanted(song))
            .sort((a, b) => b.pop - a.pop).slice(0, most);
    }
}
