// Kate: the words of a song made better, line by line. The times stay: a
// line with as many words keeps them, else its time is shared out again.

import {ask, dialog, el, say} from './tools.js';
import {t} from './texts.js';

export function changed(line, text) {
    const words = text.trim().split(/\s+/).filter(Boolean);
    const old = line.words || [];
    if (words.join(' ') === old.map((word) => word.text).join(' ')) {
        return line;
    }
    if (words.length === old.length) {
        return {...line, words: old.map((word, number) => (word.text === words[number] ? word
            : {text: words[number], start: word.start, end: word.end}))};
    }
    const start = Number(old[0].start), end = Number(old[old.length - 1].end);
    const total = words.reduce((sum, word) => sum + word.length + 1, 0);
    let at = start;
    return {...line, words: words.map((word) => {
        const long = (end - start) * (word.length + 1) / total;
        const made = {text: word, start: Math.round(at * 1000) / 1000, end: Math.round((at + long * 0.95) * 1000) / 1000};
        at += long;
        return made;
    })};
}

/** ``hear(seconds)``: play from there, when this song is on. */
export async function editLyrics(song, done, hear = null) {
    let timing;
    try {
        timing = await ask('text', {id: song.id});
    } catch {
        say(t('no_own_lyrics'), true);
        return;
    }
    const lines = (timing.lines || []).filter((line) => (line.words || []).length);
    const fields = lines.map((line) => el('input.lyric', {value: line.words.map((word) => word.text).join(' '), spellcheck: true}));
    const keep = el('button.main', {onclick: async () => {
        const better = lines.map((line, number) => (fields[number].value.trim() ? changed(line, fields[number].value) : null)).filter(Boolean);
        keep.disabled = true;
        try {
            await ask('fix', {}, {song: song.id, timing: {...timing, lines: better}});
            box.close();
            say(t('lyrics_sent'));
            done();
        } catch {
            keep.disabled = false;
            say(t('no_site'), true);
        }
    }}, t('keep'));
    const box = dialog(`${song.artist} – ${song.title}`, el('p.small', {}, t('lyrics_note')),
        el('div.lyrics', {}, fields.map((field, number) => el('div.row', {}, hear && el('button.plain', {title: t('hear'),
            onclick: () => hear(Number(lines[number].words[0].start))}, '▶'), field))),
        el('footer', {}, keep));
}
