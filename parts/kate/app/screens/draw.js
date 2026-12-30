// Kate: the singers' screen - our own lyrics per syllable, a karaoke CD or
// a video, and what stands there between two songs. One Painter a window.

import {Disc} from './cdg.js';
import {t} from './texts.js';
import qrcode from './qrcode.js';

const SECOND_VOICES = ['#ff8f3a', '#4aa8ff', '#e05ad0'];
const SCROLL_S = 0.35;

/** The lines of a .timing.json: [{start, end, singer, bits: [{text, start, end}]}]. */
export function readTiming(data) {
    const lines = [];
    const voices = [];
    for (const line of data.lines || []) {
        const bits = [];
        (line.words || []).forEach((word, number) => {
            let parts = (word.syllables || []).filter((part) => part.text && part.start !== null && part.start !== undefined);
            if (parts.map((part) => part.text).join('') !== word.text) {
                parts = [word];
            }
            parts.forEach((part, piece) => bits.push({text: (number && !piece ? ' ' : '') + part.text,
                start: Number(part.start), end: Math.max(Number(part.end), Number(part.start) + 0.05)}));
        });
        if (!bits.length || bits.some((bit) => Number.isNaN(bit.start) || Number.isNaN(bit.end))) {
            continue;
        }
        const singer = line.singer ? String(line.singer) : '';
        if (singer && !voices.includes(singer)) {
            voices.push(singer);
        }
        lines.push({bits, start: bits[0].start, end: Math.max(...bits.map((bit) => bit.end)), singer});
    }
    lines.sort((a, b) => a.start - b.start);
    return {lines, voices};
}

/** The picture of a video runs along with the sound of the player. */
export function follow(element, view) {
    const url = view.phase === 'song' && view.kind === 'video' && view.video || '';
    if (element.dataset.url !== url) {
        element.dataset.url = url;
        url ? element.src = url : element.removeAttribute('src');
        url || element.load();
    }
    if (!url || element.readyState < 1) {
        return;
    }
    const late = view.raw - element.currentTime;
    if (Math.abs(late) > 0.6) {
        element.currentTime = view.raw;
    }
    element.playbackRate = Math.abs(late) > 0.04 ? Math.min(1.1, Math.max(0.9, 1 + late)) : 1;
    if (view.playing && element.paused) {
        element.play().catch(() => {});
    } else if (!view.playing && !element.paused) {
        element.pause();
    }
}

function fit(pen, text, font, size, wide) {
    let now = size;
    pen.font = `${now}px ${font}`;
    while (now > 10 && pen.measureText(text).width > wide) {
        now *= 0.94;
        pen.font = `${now}px ${font}`;
    }
    return now;
}

export class Painter {
    constructor(canvas) {
        this.canvas = canvas;
        this.pen = canvas.getContext('2d', {alpha: false});
        this.fonts = new Set();
        this.images = new Map();
        this.laid = null;
        this.disc = null;
    }

    font(name) {
        const family = 'kate-' + String(name || 'TitanOne-Regular').replace(/[^\w-]/g, '');
        if (!this.fonts.has(family)) {
            this.fonts.add(family);
            const face = new FontFace(family, `url("fonts/${family.slice(5)}.ttf")`);
            face.load().then(() => {
                document.fonts.add(face);
                this.laid = null;
            }).catch(() => { /* the plain letters then */ });
        }
        return `"${family}", "Segoe UI", sans-serif`;
    }

    image(url) {
        if (!url) {
            return null;
        }
        if (!this.images.has(url)) {
            const image = new Image();
            this.images.set(url, image);
            image.src = url;
        }
        const image = this.images.get(url);
        return image.complete && image.naturalWidth ? image : null;
    }

    /** ``view``: what the player says of itself (see engine.view()); a
     *  ``video`` element of this window when it plays one. */
    paint(view, video = null) {
        const box = this.canvas.getBoundingClientRect();
        const scale = Math.min(2, window.devicePixelRatio || 1);
        const wide = Math.max(320, Math.round((box.width || this.canvas.width) * scale));
        const high = Math.max(180, Math.round((box.height || this.canvas.height) * scale));
        if (this.canvas.width !== wide || this.canvas.height !== high) {
            this.canvas.width = wide;
            this.canvas.height = high;
            this.laid = null;
        }
        const pen = this.pen;
        const look = view.look || {};
        this.colours = {before: look.before || '#ffffff', vocal: look.vocal || '#3cb043', after: look.after || '#9e9e9e', back: look.back || '#0a0a0e'};
        this.family = this.font(look.font);
        if (view.phase === 'beat') {
            pen.fillStyle = view.lit ? '#ffffff' : '#101018';
            pen.fillRect(0, 0, wide, high);
            this.line(view.note, wide / 2, high / 2, high * 0.16, wide * 0.8, this.colours.vocal);
            return;
        }
        const own = view.phase !== 'song' || view.kind !== 'video';
        pen.fillStyle = own ? this.colours.back : '#000';
        pen.fillRect(0, 0, wide, high);
        const ground = own ? this.image(view.background) : null;
        if (ground) {
            const by = Math.max(wide / ground.naturalWidth, high / ground.naturalHeight);
            pen.drawImage(ground, (wide - ground.naturalWidth * by) / 2, (high - ground.naturalHeight * by) / 2,
                ground.naturalWidth * by, ground.naturalHeight * by);
        }
        if (view.phase !== 'song') {
            this.between(view, wide, high);
            return;
        }
        if (view.kind === 'video') {
            if (video && video.readyState >= 2) {
                const by = Math.min(wide / video.videoWidth, high / video.videoHeight);
                pen.drawImage(video, (wide - video.videoWidth * by) / 2, (high - video.videoHeight * by) / 2,
                    video.videoWidth * by, video.videoHeight * by);
            } else if (!video) {
                this.words([[view.now.title, 0.09], [view.now.artist, 0.05]], wide, high);
            }
        } else if (view.kind === 'cdg' && view.graphics) {
            if (!this.disc || this.disc.data.buffer !== view.graphics) {
                this.disc = new Disc(view.graphics);
            }
            this.disc.go(view.time);
            const by = Math.min(wide / 288, high / 192);
            pen.imageSmoothingEnabled = true;
            pen.imageSmoothingQuality = 'high';
            pen.drawImage(this.disc.picture(Boolean(ground)), (wide - 288 * by) / 2, (high - 192 * by) / 2, 288 * by, 192 * by);
        } else if (view.timing) {
            this.lyrics(view, wide, high);
        }
        if (view.strip && view.kind !== 'video') {
            this.line(view.strip, wide / 2, high * 0.965, high * 0.03, wide * 0.94, this.colours.before, 0.75);
        }
        if (view.note) {
            this.line(view.note, wide / 2, high * 0.06, high * 0.04, wide * 0.9, '#ffffff', 1);
        }
    }

    line(text, x, y, size, most, colour, strong = 1) {
        const pen = this.pen;
        pen.save();
        pen.globalAlpha = strong;
        pen.textAlign = 'center';
        pen.textBaseline = 'middle';
        const now = fit(pen, text, this.family, size, most);
        pen.lineJoin = 'round';
        pen.lineWidth = Math.max(2, now * 0.14);
        pen.strokeStyle = 'rgba(0,0,0,.8)';
        pen.strokeText(text, x, y);
        pen.fillStyle = colour;
        pen.fillText(text, x, y);
        pen.restore();
        return now;
    }

    words(rows, wide, high, middle = 0.45) {
        const total = rows.reduce((sum, [, size]) => sum + size * 1.35, 0);
        let y = high * (middle - total / 2);
        for (const [text, size, colour] of rows) {
            y += high * size * 0.675;
            if (text) {
                this.line(text, wide / 2, y, high * size, wide * 0.86, colour || this.colours.before);
            }
            y += high * size * 0.675;
        }
    }

    /** Between two songs: who is next, after him, and how to join. */
    between(view, wide, high) {
        const next = view.phase === 'card' ? view.now : view.next[0];
        const after = (view.phase === 'card' ? view.next : view.next.slice(1)).slice(0, 2);
        const rows = next ? [[next.singer ? t('screen_next') : '', 0.035], [next.singer, 0.11, this.colours.vocal], [next.title, 0.075],
            [next.artist, 0.045]] : [[view.customer || 'Kate', 0.12, this.colours.vocal], [t('screen_empty'), 0.045]];
        if (view.phase === 'card' && view.count > 0) {
            rows.push([String(Math.ceil(view.count)), 0.09, this.colours.vocal]);
        }
        this.words(rows, wide, high, after.length || view.link ? 0.4 : 0.48);
        const left = view.link ? wide * 0.4 : wide / 2;
        after.forEach((entry, number) => this.line(`${number + 1}. ${entry.singer ? entry.singer + ' – ' : ''}${entry.title}`,
            left, high * (0.83 + number * 0.055), high * 0.035, wide * (view.link ? 0.62 : 0.86), this.colours.before, 0.85));
        if (view.link) {
            this.code(view.link, view.room, wide, high);
        }
    }

    code(link, room, wide, high) {
        if (this.coded !== link) {
            const made = qrcode(0, 'M');
            made.addData(link);
            made.make();
            this.coded = link;
            this.made = made;
        }
        const count = this.made.getModuleCount();
        const dot = Math.max(1, Math.floor(high * 0.24 / (count + 8)));
        const size = dot * (count + 8);
        const x = wide - size - high * 0.05, y = high - size - high * 0.075;
        const pen = this.pen;
        pen.fillStyle = '#fff';
        pen.fillRect(x, y, size, size);
        pen.fillStyle = '#000';
        for (let row = 0; row < count; row++) {
            for (let column = 0; column < count; column++) {
                if (this.made.isDark(row, column)) {
                    pen.fillRect(x + (column + 4) * dot, y + (row + 4) * dot, dot, dot);
                }
            }
        }
        this.line(`${t('screen_join')} ${room}`, x + size / 2, high - high * 0.045, high * 0.028, size * 1.15, '#ffffff');
    }

    /** The lines cut into rows that fit, once per song and size. */
    lay(view, wide, high) {
        const pen = this.pen;
        const size = high * 0.095;
        pen.font = `${size}px ${this.family}`;
        const most = wide * 0.9;
        const rows = [];
        view.timing.lines.forEach((line, number) => {
            // never cut inside a word: the bits of a word stay together
            const words = [];
            for (const bit of line.bits) {
                bit.text.startsWith(' ') || !words.length ? words.push([bit]) : words[words.length - 1].push(bit);
            }
            const wideOf = (some) => pen.measureText(some.flat().map((bit) => bit.text).join('').trim()).width;
            const count = Math.max(1, Math.ceil(wideOf(words) / most));
            const share = wideOf(words) / count;
            let row = [];
            const done = (bits) => rows.push({bits: bits.flat(), line: number, start: bits[0][0].start,
                end: Math.max(...bits.flat().map((bit) => bit.end)), voice: view.timing.voices.indexOf(line.singer)});
            for (const word of words) {
                if (row.length && (wideOf([...row, word]) > most || (count > 1 && wideOf(row) >= share * 0.92))) {
                    done(row);
                    row = [];
                }
                row.push(word);
            }
            if (row.length) {
                done(row);
            }
        });
        for (const row of rows) {
            let x = 0;
            row.size = size;
            row.places = row.bits.map((bit, number) => {
                const text = number ? bit.text : bit.text.trimStart();
                const place = {text, x, wide: pen.measureText(text).width, start: bit.start, end: bit.end};
                x += place.wide;
                return place;
            });
            row.wide = x;
            if (x > most) {                                 // one word wider than the screen
                row.shrink = most / x;
            }
        }
        this.laid = {timing: view.timing, rows, wide, high};
    }

    lyrics(view, wide, high) {
        if (!this.laid || this.laid.timing !== view.timing) {
            this.lay(view, wide, high);
        }
        const {rows} = this.laid;
        if (!rows.length) {
            return;
        }
        const time = view.time;
        // the row being sung; in a pause the next one comes up in time
        let now = rows.findIndex((row) => row.end > time);
        if (now < 0) {
            now = rows.length - 1;
        }
        let place = now;
        const before = now ? Math.min(rows[now - 1].end, rows[now].start) : 0;
        const moved = now ? Math.min(1, Math.max(0, (time - before) / SCROLL_S)) : 1;
        place = now - 1 + (1 - (1 - moved) ** 3);
        const resting = rows[now].start - before > 4 && time > before + 0.8;
        const step = high * 0.155;
        const middle = high * 0.36;
        for (let n = Math.max(0, now - 2); n < Math.min(rows.length, now + 5); n++) {
            const y = middle + (n - place) * step;
            if (y > high * 0.05 && y < high * 0.93) {
                const far = n - place;
                if (n < now && resting) {
                    continue;                               // the dots stand there now
                }
                this.row(rows[n], y, time, wide, far < -0.3 ? Math.max(0, 1 + (far + 0.3) * 0.75) : far > 2.6 ? Math.max(0, 1 - (far - 2.6)) : 1);
            }
        }
        const wait = rows[now].start - time;
        const pause = rows[now].start - before;
        if (wait > 0 && (pause > 4 || (!now && rows[0].start > 3))) {
            this.dots(wait, wide, middle - step * 0.8, high);
        }
    }

    row(row, y, time, wide, strong) {
        const pen = this.pen;
        const vocal = row.voice > 0 ? SECOND_VOICES[(row.voice - 1) % SECOND_VOICES.length] : this.colours.vocal;
        pen.save();
        pen.globalAlpha = strong;
        pen.textBaseline = 'middle';
        pen.textAlign = 'left';
        pen.font = `${row.size}px ${this.family}`;
        pen.translate(wide / 2, y);
        if (row.shrink) {
            pen.scale(row.shrink, row.shrink);
        }
        pen.translate(-row.wide / 2, 0);
        pen.lineJoin = 'round';
        pen.lineWidth = row.size * 0.14;
        pen.strokeStyle = 'rgba(0,0,0,.85)';
        const over = time > row.end;
        const all = row.places.map((place) => place.text).join('');
        pen.strokeText(all, 0, 0);
        pen.fillStyle = over ? this.colours.after : row.voice > 0 ? vocal : this.colours.before;
        if (row.voice > 0 && !over) {
            pen.globalAlpha = strong * 0.75;
        }
        pen.fillText(all, 0, 0);
        pen.globalAlpha = strong;
        if (!over && time > row.start) {
            // how far it is sung, from the left
            let far = 0;
            for (const place of row.places) {
                if (time >= place.end) {
                    far = place.x + place.wide;
                } else if (time > place.start) {
                    far = place.x + place.wide * (time - place.start) / (place.end - place.start);
                    break;
                } else {
                    break;
                }
            }
            pen.beginPath();
            pen.rect(-row.size, -row.size, far + row.size, row.size * 2);
            pen.clip();
            pen.fillStyle = vocal;
            pen.fillText(all, 0, 0);
        }
        pen.restore();
    }

    /** Three dots that go out one by one before the singing begins. */
    dots(wait, wide, y, high) {
        const pen = this.pen;
        const size = high * 0.013;
        for (let n = 0; n < 3; n++) {
            pen.beginPath();
            pen.arc(wide / 2 + (n - 1) * size * 4, y, size, 0, Math.PI * 2);
            pen.fillStyle = wait > 3 - n ? this.colours.vocal : 'rgba(255,255,255,.25)';
            pen.fill();
        }
    }
}
