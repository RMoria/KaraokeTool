// Kate: the page on the guests' phones - look for a song, get in the queue,
// ask for one that is not there.

import {ask, dialog, el, kept, say, secret, voicesOf, wishField, VOICES} from './tools.js';
import {kinds, languages, t} from './texts.js';

const page = document.getElementById('kate');
const who = kept.get('who') || secret(16);
kept.set('who', who);
let name = kept.get('name') || '';
let state = null, turn = 0, waiting = 0;

const typed = el('input.typed', {type: 'search', placeholder: t('search_hint'), autocomplete: 'off', oninput: () => {
    clearTimeout(waiting);
    waiting = setTimeout(() => looking(false), 160);
}, onkeydown: (event) => event.key === 'Enter' && (looking(true), typed.blur())});
const langs = el('div.langs', {}, languages().map(([code, label]) => el('button.chip', {'data-lang': code, onclick: () => {
    kept.set('lang', code);
    looking(false);
}}, label)));
let kind = 0;
const sorts = el('div.langs.kinds', {}, kinds().map(([bit, label]) => el('button.chip', {'data-kind': bit, onclick: () => {
    kind = bit;
    looking(false);
}}, label)));
const found = el('div.songs');
const queue = el('div.queue');
const title = el('h1');
const person = el('button.person', {onclick: () => askName()});

async function looking(done) {
    const mine = ++turn;
    const lang = kept.get('lang', '');
    for (const chip of langs.children) {
        chip.classList.toggle('on', chip.dataset.lang === lang);
    }
    for (const chip of sorts.children) {
        chip.classList.toggle('on', Number(chip.dataset.kind) === kind);
    }
    let got;
    try {
        got = await ask('search', {q: typed.value, lang, ...(kind ? {cat: kind} : {}), ...(done ? {done: 1} : {})});
    } catch {
        say(t('no_site'), true);
        return;
    }
    if (mine !== turn) {
        return;
    }
    const some = typed.value.trim().length >= 2;
    found.replaceChildren(...got.hits.map(row), ...(got.maybe.length ? [el('h3', {}, t('did_you_mean')), ...got.maybe.map(row)] : []),
        ...(got.popular.length ? [el('h3', {}, some ? t('nothing_popular') : kind ? kinds().find(([bit]) => bit === kind)[1] : t('popular')), ...got.popular.map(row)] : []),
        ...(some && got.hits.length < 4 ? [el('button.ask', {onclick: request}, t('ask_song'))] : []));
    if (some && !done && !kind && !got.hits.length) {
        waiting = setTimeout(() => ask('search', {q: typed.value, lang, done: 1}).catch(() => {}), 2500);
    }
}

function row(song) {
    return el('div.song', {}, el('div.name', {}, el('b', {}, song.title), el('span', {}, song.artist),
        song.way === 2 ? el('span.sung', {}, t('sung_only')) : null), el('button.main', {onclick: () => sing(song)}, t('sing_this')));
}

function askName(then = null) {
    const field = el('input', {value: name, maxLength: 40, placeholder: t('your_name'), autocomplete: 'nickname'});
    const box = dialog(t('your_name'), el('form', {onsubmit: (event) => {
        event.preventDefault();
        if (field.value.trim()) {
            name = field.value.trim();
            kept.set('name', name);
            box.close();
            showState();
            then?.();
        }
    }}, field, el('footer', {}, el('button.main', {}, t('keep')))));
    field.focus();
}

/** With or without the singer of the record, when there are both. */
function choose(song) {
    const pick = (voice) => el('button' + (voice ? '' : '.main'), {onclick: () => { box.close(); sing(song, voice); }}, t(VOICES[voice]));
    const box = dialog(`${song.artist} – ${song.title}`, el('div.menu', {}, voicesOf(song).map(pick)));
}

async function sing(song, voice = null) {
    if (!name) {
        askName(() => sing(song, voice));
        return;
    }
    if (voicesOf(song).length > 1 && voice === null) {
        choose(song);
        return;
    }
    try {
        await ask('guest', {}, {do: 'add', song: song.id, singer: name, who, typed: typed.value, voice: voice ?? voicesOf(song)[0]});
        say(t('in_queue'));
        setTimeout(look, 2500);
    } catch (wrong) {
        say(wrong.code === 403 ? t('closed') : wrong.code === 429 ? t('too_often') : t('no_site'), true);
    }
}

function request() {
    const artist = el('input', {maxLength: 100}), song = el('input', {value: typed.value, maxLength: 120});
    const link = el('input', {maxLength: 200, placeholder: t('link_hint')}), lyrics = el('textarea', {rows: 5, placeholder: t('request_lyrics_hint')});
    const wish = wishField(t);
    const box = dialog(t('ask_song'), el('form', {onsubmit: async (event) => {
        event.preventDefault();
        try {
            await ask('request', {}, {artist: artist.value, title: song.value, link: link.value, lyrics: lyrics.value, wish: wish.value});
            box.close();
            say(t('asked_note'));
            requests();
        } catch (wrong) {
            say(wrong.code === 400 ? t('artist_and_title') : wrong.code === 429 ? t('too_often') : t('no_site'), true);
        }
    }}, el('label', {}, t('artist'), artist), el('label', {}, t('title'), song), el('label', {}, t('wish'), wish),
        el('label', {}, 'YouTube', link), el('label', {}, t('lyrics'), lyrics), el('footer', {}, el('button.main', {}, t('ask')))));
}

const wished = el('div.queue');
async function requests() {
    const got = await ask('requests').catch(() => null);
    if (got) {
        wished.replaceChildren(...(got.requests.length ? [el('h2', {}, t('tab_requests'))] : []), ...got.requests.slice(0, 20).map((one) =>
            el('div.entry', {}, el('div.name', {}, el('b', {}, one.title), el('span', {}, one.artist)), el('span.small', {}, t('state_' + one.state)))));
    }
}

function showState() {
    person.textContent = name || t('your_name');
    if (!state) {
        return;
    }
    title.textContent = state.customer;
    const line = (entry, place) => el('div.entry' + (entry.mine ? '.mine' : ''), {}, el('span.number', {}, place),
        el('div.name', {}, el('b', {}, entry.singer || '–'), el('span', {}, `${entry.title} – ${entry.artist}${entry.voice ? ` · ${t(VOICES[Number(entry.voice)])}` : ''}`)),
        el('span.small', {}, entry.approve ? t('waits_yes') : entry.wait ? `± ${Math.max(1, Math.round(entry.wait / 60))} min` : ''),
        entry.mine && place !== '▶' ? el('button', {onclick: () => take(entry), 'aria-label': t('remove')}, '✕') : null);
    queue.replaceChildren(el('h2', {}, t('queue')), ...(state.open ? [] : [el('p.note', {}, t('closed'))]), ...(state.online ? [] : [el('p.note', {}, t('player_away'))]),
        ...(state.now ? [line(state.now, '▶')] : []), ...state.queue.map((entry, place) => line(entry, place + 1)),
        ...(state.now || state.queue.length ? [] : [el('p.small', {}, t('queue_empty'))]));
    const place = state.queue.findIndex((entry) => entry.mine);
    if (place === 0 && kept.get('told') !== state.queue[0].qid) {
        kept.set('told', state.queue[0].qid);
        say(t('nearly'));
        navigator.vibrate?.(300);
    }
}

async function take(entry) {
    await ask('guest', {}, {do: 'remove_own', qid: entry.qid, who}).catch(() => say(t('no_site'), true));
    setTimeout(look, 2500);
}

async function look() {
    if (document.visibilityState !== 'visible') {
        return;
    }
    try {
        state = await ask('room', {who});
        showState();
    } catch (wrong) {
        if (wrong.code === 404) {
            page.replaceChildren(el('div.card', {}, el('h1', {}, 'Kate'), el('p', {}, t('evening_over'))));
        }
    }
}

document.body.classList.add('guest');
page.replaceChildren(el('header.top', {}, title, person), typed, langs, sorts, found, queue, wished);
showState();
look();
looking(false);
requests();
setInterval(look, 8000);
setInterval(requests, 60000);
document.addEventListener('visibilitychange', look);
