// Kate: the window of who runs the evening - it plays here or works
// another player from afar.

import {Refused, ask, dialog, el, kept, minutes, say, voicesOf, wishField, VOICES} from './tools.js';
import {Engine, Remote} from './engine.js';
import {drawer} from './store.js';
import {Painter, follow} from './draw.js';
import {Layout} from './layout.js';
import {Search} from './search.js';
import {editLyrics} from './editor.js';
import {kinds, languages, t} from './texts.js';

const page = document.getElementById('kate');
const program = window.program;
let me, about = {}, engine, layout, search, stage = null, closing = null, newer = null;

// -- coupling ---------------------------------------------------------------------

function couple() {
    const code = el('input', {required: true, autocomplete: 'off', placeholder: about.site ? 'ABCD-EFGH' : 'https://.../kate/#ABCD-EFGH', maxLength: 300});
    const name = el('input', {required: true, maxLength: 40, placeholder: t('player_name_hint')});
    page.replaceChildren(el('form.card', {onsubmit: async (event) => {
        event.preventDefault();
        try {
            await ask('pair', {}, {code: code.value, name: name.value});
            location.reload();
        } catch (wrong) {
            say(wrong.code === 400 ? t('no_address') : wrong.code === 403 ? t('wrong_code') : wrong.code === 429 ? t('too_often') : t('no_site'), true);
        }
    }}, el('img', {src: 'icon-192.png', alt: '', width: 72, height: 72}), el('h1', {}, 'Kate'), el('p', {}, t('couple_note')),
        el('label', {}, t('code'), code), el('label', {}, t('player_name'), name), el('button.main', {}, t('couple'))));
}

/** Play here, or work another player of this customer. */
async function choose() {
    const list = el('div.list');
    page.replaceChildren(el('div.card', {}, el('h1', {}, 'Kate'), el('p', {}, me.customer.name),
        el('button.main', {onclick: () => { kept.set('mode', 'play'); run(); }}, t('play_here')), el('h2', {}, t('work_other')), list));
    try {
        const {players} = await ask('players');
        list.replaceChildren(...players.map((player) => el('button', {onclick: () => { kept.set('mode', player.id); run(); }},
            `${player.name} `, el('span.small', {}, player.online ? t('online') : t('offline')))));
        players.length || list.append(el('p.small', {}, t('no_players')));
    } catch {
        list.append(el('p.small', {}, t('no_site')));
    }
}

// -- the window --------------------------------------------------------------------

const parts = {};

function button(label, title, onclick, kind = '') {
    return el('button' + kind, {title, onclick, 'aria-label': title}, label);
}

function panel(name, title, ...inside) {
    return el('section.panel.' + name, {}, el('header', {}, el('h2', {}, title), el('span.tools')), ...inside);
}

const send = (command) => Promise.resolve(engine.send(command)).catch(() => say(t('no_site'), true));

function screenPanel() {
    parts.canvas = el('canvas', {title: t('double_click'), ondblclick: () => {
        document.fullscreenElement ? document.exitFullscreen() : parts.canvas.requestFullscreen();
    }});
    parts.video = el('video', {muted: true, playsInline: true, hidden: true});
    parts.play = button('▶', t('play'), () => send({do: 'toggle'}), '.main.round');
    parts.time = el('input.time', {type: 'range', min: 0, max: 1, step: 0.1, 'aria-label': t('place'),
        onchange: () => send({do: 'seek', to: Number(parts.time.value)}),
        onpointerdown: () => { parts.held = true; }, onpointerup: () => { parts.held = false; }});
    parts.left = el('span.clock');
    parts.volume = el('input', {type: 'range', min: 0, max: 1, step: 0.02, 'aria-label': t('volume'), title: t('volume'),
        oninput: () => send({do: 'volume', to: Number(parts.volume.value)})});
    parts.now = el('div.now');
    parts.shift = el('span.small');
    parts.detach = engine.remote ? null : button('⧉ ' + t('detach'), t('detach_note'), detach);
    const box = panel('screen', t('screen'), el('div.picture', {}, parts.canvas, parts.video), parts.now,
        el('div.bar', {}, button('⏮', t('again'), () => send({do: 'again'})), parts.play, button('⏭', t('next'), () => send({do: 'next'})),
            parts.time, parts.left, el('span', {'aria-hidden': 'true'}, '🔊'), parts.volume),
        el('div.bar.fine', {}, el('span.small', {}, t('lyrics_time')), button('−', t('later'), () => send({do: 'shift', by: -0.1})), parts.shift,
            button('+', t('earlier'), () => send({do: 'shift', by: 0.1})),
            button(t('lyrics'), t('lyrics_better'), () => engine.state.now && editLyrics(engine.state.now.song,
                () => send({do: 'refresh', song: engine.state.now?.song}), (to) => send({do: 'seek', to})))));
    box.querySelector('.tools').append(parts.detach || '');
    return box;
}

function searchPanel() {
    parts.typed = el('input.typed', {type: 'search', placeholder: t('search_hint'), autocomplete: 'off', oninput: () => looking(false),
        onkeydown: (event) => event.key === 'Enter' && looking(true)});
    parts.langs = el('div.langs', {}, languages().map(([code, name]) => el('button.chip', {'data-lang': code, onclick: () => {
        kept.set('lang', code);
        looking(false);
    }}, name)));
    parts.kinds = el('div.langs', {}, kinds().map(([bit, name]) => el('button.chip', {'data-kind': bit, onclick: () => {
        kind = bit;
        looking(false);
    }}, name)));
    parts.found = el('div.songs');
    return panel('search', t('songs'), el('div.bar', {}, parts.typed), parts.langs, parts.kinds, parts.found);
}

let asking = 0, waiting = 0, kind = 0;

/** What fits while somebody types: the songs known here at once, or the
 *  site when they are not here yet. */
async function looking(done) {
    const typed = parts.typed.value;
    const lang = kept.get('lang', '');
    for (const chip of parts.langs.children) {
        chip.classList.toggle('on', chip.dataset.lang === lang);
    }
    for (const chip of parts.kinds.children) {
        chip.classList.toggle('on', Number(chip.dataset.kind) === kind);
    }
    const turn = ++asking;
    clearTimeout(waiting);
    let found = null;
    if (search) {
        found = search.find(typed, lang, kind);
    } else {
        try {
            found = await ask('search', {q: typed, lang, ...(kind ? {cat: kind} : {})});
        } catch {
            found = {hits: [], maybe: [], popular: []};
        }
    }
    if (turn !== asking) {
        return;
    }
    const nothing = !found.hits.length && typed.trim().length >= 2;
    parts.found.replaceChildren(
        ...found.hits.map(songRow),
        ...(found.maybe.length ? [el('h3', {}, t('did_you_mean')), ...found.maybe.map(songRow)] : []),
        ...(found.popular.length ? [el('h3', {}, typed.trim() ? t('nothing_popular') : kind ? kinds().find(([bit]) => bit === kind)[1] : t('popular')), ...found.popular.map(songRow)] : []),
        ...(nothing || (typed && found.hits.length < 4) ? [el('button.ask', {onclick: () => request(typed)}, t('ask_song'))] : []));
    if (nothing && !kind) {
        waiting = setTimeout(() => engine.missed(typed), done ? 0 : 2500);
    }
}

function songRow(song) {
    return el('div.song', {ondblclick: () => singer(song, 'end')}, el('div.name', {}, el('b', {}, song.title), el('span', {}, song.artist),
        song.way ? el('span.sung', {}, song.way === 2 ? t('sung_only') : voicesOf(song).map((voice) => t(VOICES[voice])).join(' / ')) : null),
        button('↥', t('add_next'), () => singer(song, 'next')), button('+', t('add'), () => singer(song, 'end'), '.main'));
}

/** Who sings it; the names of this evening are a click away. */
function singer(song, at) {
    const names = [...new Set([...kept.get('singers', []), ...engine.state.queue.map((entry) => entry.singer)].filter(Boolean))].slice(0, 24);
    const add = (name) => {
        box.close();
        name = name.trim();
        name && kept.set('singers', [name, ...names.filter((other) => other !== name)].slice(0, 60));
        send({do: 'add', song: {id: song.id, artist: song.artist, title: song.title, lang: song.lang, way: song.way}, voice, singer: name, at});
        parts.typed.select();
    };
    // with the singer of the record too: karaoke unless somebody says so
    let [voice] = voicesOf(song);
    const ways = voicesOf(song).length < 2 ? null : el('div.chips', {}, voicesOf(song).map((one) => el('button.chip' + (one ? '' : '.on'), {onclick: (event) => {
        voice = one;
        [...event.target.parentNode.children].forEach((one) => one.classList.toggle('on', one === event.target));
    }}, t(VOICES[one]))));
    const field = el('input', {placeholder: t('singer'), maxLength: 40, onkeydown: (event) => event.key === 'Enter' && add(field.value)});
    const box = dialog(`${song.artist} – ${song.title}`, ways || '', el('div.bar', {}, field, el('button.main', {onclick: () => add(field.value)}, t('add'))),
        el('div.chips', {}, names.map((name) => el('button.chip', {onclick: () => add(name)}, name))));
    field.focus();
}

function queuePanel() {
    parts.queue = el('div.queue');
    const box = panel('queue', t('queue'), parts.queue);
    parts.undo = button('↶', t('undo'), () => send({do: 'undo'}));
    box.querySelector('.tools').append(parts.undo);
    return box;
}

const HERE = {yes: '●', busy: '◔', wait: '○', no: '✕'};

function showQueue() {
    if (parts.dragging) {
        return;
    }
    const {queue} = engine.state;
    const rows = queue.map((entry, place) => {
        const how = engine.remote ? entry.here : engine.store.state(entry.song);
        const share = engine.remote ? 0 : engine.store.share(entry.song);
        const row = el('div.entry' + (entry.approve ? '.approve' : '') + (entry.hold ? '.hold' : ''), {'data-qid': entry.qid},
            el('span.grip', {title: t('drag'), onpointerdown: (event) => drag(event, entry, place)}, '⠿'),
            el('div.name', {}, el('b', {}, entry.singer || '–'), el('span', {}, `${entry.song.title} – ${entry.song.artist}`),
                entry.song.voice ? el('span.sung', {}, t(VOICES[Number(entry.song.voice)])) : null),
            el('span.here.' + how, {title: t('here_' + how)}, share ? `${Math.round(share * 100)}%` : HERE[how]));
        if (entry.approve) {
            row.append(button('✓', t('approve'), () => send({do: 'approve', qid: entry.qid}), '.main'));
        }
        row.append(button('⋯', t('more'), () => entryMenu(entry, place)), button('✕', t('remove'), () => send({do: 'remove', qid: entry.qid})));
        return row;
    });
    parts.queue.replaceChildren(...rows, ...(rows.length ? [] : [el('p.small', {}, t('queue_empty'))]));
    parts.undo.disabled = engine.remote ? !engine.state.undo : !engine.undo.length;
}

function entryMenu(entry, place) {
    const act = (label, command) => el('button', {onclick: () => { box.close(); send({qid: entry.qid, ...command}); }}, label);
    const field = el('input', {value: entry.singer, maxLength: 40});
    const box = dialog(entry.song.title, el('div.menu', {}, act(t('sing_now'), {do: 'now'}), act(t('to_top'), {do: 'move', to: 0}),
        act(t('one_up'), {do: 'move', to: place - 1}), act(t('one_down'), {do: 'move', to: place + 1}),
        act(t('to_bottom'), {do: 'move', to: 9999}), act(entry.hold ? t('hold_off') : t('hold'), {do: 'hold'}),
        ...voicesOf(entry.song).filter((voice) => voice !== Number(entry.song.voice || 0)).map((voice) => act(t('to_' + VOICES[voice]), {do: 'voice', voice})),
        el('button', {onclick: () => { box.close(); editLyrics(entry.song, () => send({do: 'refresh', song: entry.song})); }}, t('lyrics_better'))),
        el('div.bar', {}, field, el('button', {onclick: () => { box.close(); send({do: 'singer', qid: entry.qid, singer: field.value}); }}, t('rename'))));
}

/** A line of the queue dragged to another place. */
function drag(event, entry, place) {
    const row = event.target.closest('.entry');
    event.preventDefault();
    parts.dragging = true;
    row.classList.add('dragged');
    let to = place;
    const move = (at) => {
        const others = [...parts.queue.querySelectorAll('.entry:not(.dragged)')];
        to = others.findIndex((other) => {
            const box = other.getBoundingClientRect();
            return at.clientY < box.top + box.height / 2;
        });
        to = to < 0 ? others.length : to;
        parts.queue.insertBefore(row, others[to] || null);
        const box = parts.queue.getBoundingClientRect();
        parts.queue.scrollTop += at.clientY < box.top + 30 ? -12 : at.clientY > box.bottom - 30 ? 12 : 0;
    };
    const end = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', end);
        window.removeEventListener('pointercancel', end);
        parts.dragging = false;
        to === place ? showQueue() : send({do: 'move', qid: entry.qid, to});
    };
    // on the window: a line that moves in the page loses its own pointer
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
}

// -- requests, settings ----------------------------------------------------------------

function morePanel() {
    parts.more = el('div.more');
    parts.tabs = ['requests', 'evening', 'sound', 'cache', 'windows'].map((name) => el('button.tab', {'data-tab': name, onclick: () => tab(name)}, t('tab_' + name)));
    return panel('more', t('rest'), el('nav.tabs', {}, parts.tabs), parts.more);
}

function tab(name) {
    parts.tab = name;
    parts.tabs.forEach((one) => one.classList.toggle('on', one.dataset.tab === name));
    ({requests: showRequests, evening: showEvening, sound: showSound, cache: showCache, windows: showWindows})[name]();
}

async function showRequests() {
    const list = el('div.list', {}, t('fetching'));
    parts.more.replaceChildren(el('button', {onclick: () => request('')}, t('ask_song')), list);
    try {
        const {requests} = await ask('requests');
        list.replaceChildren(...requests.map((row) => el('div.entry', {}, el('div.name', {}, el('b', {}, row.title), el('span', {}, row.artist)),
            el('span.small', {}, `${row.votes}×${row.wish ? ' · ' + t(row.wish) : ''} · ${t('state_' + row.state)}`),
            ...(row.state === 'new' ? [button(t('have_made'), t('have_made_note'), () => decide(row, 'approved'), '.main'),
                button(t('lyrics'), t('request_lyrics'), () => requestLyrics(row)), button('✕', t('refuse'), () => decide(row, 'refused'))] : []))));
        requests.length || list.append(el('p.small', {}, t('no_requests')));
    } catch {
        list.replaceChildren(el('p.small', {}, t('no_site')));
    }
}

async function decide(row, state, lyrics) {
    try {
        await ask('request_set', {}, {id: row.id, state, lyrics});
    } catch {
        say(t('no_site'), true);
    }
    showRequests();
}

function requestLyrics(row) {
    const text = el('textarea', {rows: 16, value: row.lyrics, placeholder: t('request_lyrics_hint')});
    const box = dialog(`${row.artist} – ${row.title}`, text, el('footer', {}, el('button.main', {onclick: () => {
        box.close();
        decide(row, 'approved', text.value);
    }}, t('have_made'))));
}

function request(typed) {
    const [artist, title] = [el('input', {placeholder: t('artist'), maxLength: 100}), el('input', {value: typed, placeholder: t('title'), maxLength: 120})];
    const link = el('input', {placeholder: t('link_hint'), maxLength: 200}), wish = wishField(t);
    const box = dialog(t('ask_song'), el('form', {onsubmit: async (event) => {
        event.preventDefault();
        try {
            await ask('request', {}, {artist: artist.value, title: title.value, link: link.value, wish: wish.value});
            box.close();
            say(t('asked'));
            parts.tab === 'requests' && showRequests();
        } catch (wrong) {
            say(wrong.code === 400 ? t('artist_and_title') : t('no_site'), true);
        }
    }}, el('label', {}, t('artist'), artist), el('label', {}, t('title'), title), el('label', {}, t('wish'), wish), el('label', {}, 'YouTube', link),
        el('footer', {}, el('button.main', {}, t('ask')))));
}

function option(key, label, kind, more = {}) {
    const value = engine.state.options[key];
    const field = kind === 'tick' ? el('input', {type: 'checkbox', checked: Boolean(value), onchange: () => send({do: 'option', key, value: field.checked})})
        : el('input.number', {type: 'number', value, ...more, onchange: () => send({do: 'option', key, value: Math.min(more.max, Math.max(more.min, Number(field.value) || 0))})});
    return el('label.option', {}, field, label);
}

function showEvening() {
    const room = `${about.site}?z=${me.player.room}`;
    parts.more.replaceChildren(option('guests', t('opt_guests'), 'tick'), option('approve', t('opt_approve'), 'tick'),
        option('fair', t('opt_fair'), 'tick'), option('auto', t('opt_auto'), 'tick'), option('strip', t('opt_strip'), 'tick'),
        option('gap', t('opt_gap'), 'number', {min: 0, max: 120}), option('most', t('opt_most'), 'number', {min: 0, max: 20}),
        el('p', {}, t('room'), ' ', el('b', {}, me.player.room), ' ', el('a', {href: room, target: '_blank', rel: 'noopener'}, t('guest_page'))),
        el('div.bar', {}, el('button', {onclick: () => sure(t('new_evening_ask'), () => send({do: 'evening'}).then(showEvening))}, t('new_evening')),
            el('button', {onclick: () => sure(t('clear_ask'), () => send({do: 'clear'}))}, t('clear_queue')),
            engine.remote ? null : el('button', {onclick: history}, t('history'))),
        el('p.small', {}, me.customer.name, ' · ', me.player.name, engine.remote ? ` → ${engine.name || ''}` : '', ` · Kate ${about.version} `, el('button', {onclick: () => look(true)}, t('look_now'))),
        el('div.bar', {}, el('button', {onclick: () => { kept.set('mode', null); location.reload(); }}, t('other_way')),
            el('button', {onclick: () => sure(t('leave_ask'), async () => {
                await ask('leave', {}, {}).catch(() => {});
                kept.set('mode', null);
                location.reload();
            })}, t('leave'))));
}

function sure(question, yes) {
    const box = dialog(question, el('footer', {}, el('button', {onclick: () => box.close()}, t('no')),
        el('button.main', {onclick: () => { box.close(); yes(); }}, t('yes'))));
}

/** The songs of the evenings, to give to who asks for them; no names. */
function history() {
    const rows = kept.get('history') || [];
    const lines = ['﻿' + [t('when'), t('artist'), t('title')].join(';'),
        ...rows.map((row) => [row.at.replace('T', ' '), row.artist, row.title].map((text) => `"${String(text).replaceAll('"', '""')}"`).join(';'))];
    const url = URL.createObjectURL(new Blob([lines.join('\r\n')], {type: 'text/csv'}));
    el('a', {href: url, download: 'kate_gezongen.csv'}).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/** Where the sound comes out, and how much later it gets there. */
function showSound() {
    const out = engine.remote ? engine.state.output : engine.summary().output;
    if (!out) {
        parts.more.replaceChildren(el('p.small', {}, t('no_site')));
        return;
    }
    const change = (command) => send(command).then(() => setTimeout(() => parts.tab === 'sound' && showSound(), engine.remote ? 1500 : 50));
    const names = out.wanted && !out.list.includes(out.wanted) ? [...out.list, out.wanted] : out.list;
    const pick = el('select', {onchange: () => change({do: 'output', name: pick.value})}, el('option', {value: ''}, t('output_windows')),
        ...names.map((name) => el('option', {value: name}, out.list.includes(name) ? name : `${name} (${t('output_away')})`)));
    pick.value = out.wanted;
    const idle = engine.state.phase === 'idle';
    parts.more.replaceChildren(el('label', {}, t('output'), pick), el('p', {}, t('late').replace('{name}', out.now || t('output_windows'))),
        el('div.bar.late', {}, button('−', t('late_less'), () => change({do: 'late', by: -0.1})), el('b', {}, `${out.late > 0 ? '+' : ''}${out.late.toFixed(1)} s`),
            button('+', t('late_more'), () => change({do: 'late', by: 0.1})),
            el('button', {disabled: !idle && !out.beat, onclick: () => change({do: 'beat'})}, t(out.beat ? 'beat_stop' : 'beat'))),
        el('p.small', {}, t(idle || out.beat ? 'late_note' : 'beat_busy')), option('even', t('opt_even'), 'tick'));
}

function showCache() {
    const cache = engine.remote ? engine.state.cache || {songs: 0, bytes: 0} : {songs: engine.store.count, bytes: engine.store.bytes, folder: engine.store.folder};
    parts.more.replaceChildren(el('p', {}, t('cache_now').replace('{songs}', cache.songs).replace('{gb}', (cache.bytes / 1e9).toFixed(1))),
        option('gb', t('opt_gb'), 'number', {min: 1, max: 500}), option('ahead', t('opt_ahead'), 'number', {min: 0, max: 1000}),
        el('p.small', {}, t('cache_note')),
        el('div.bar', {}, el('button', {onclick: () => sure(t('cache_rest_ask'), () => send({do: 'cache_clear'}).then(showCache))}, t('cache_rest')),
            el('button', {onclick: () => sure(t('cache_all_ask'), () => send({do: 'cache_clear', all: true}).then(showCache))}, t('cache_all')),
            el('button', {onclick: () => send({do: 'cache_retry'})}, t('cache_retry'))),
        folder(cache.folder || {}));
}

/** A network folder or another disk with videos made before; and, ticked,
 *  the stock itself on it. */
function folder(now) {
    const change = async (what) => {
        engine.store.take(await program.folder(what));
        showCache();
    };
    const typed = el('input', {value: now.path || '', placeholder: '\\\\server\\map', onkeydown: (event) => event.key === 'Enter' && change({path: typed.value})});
    const how = !now.path ? '' : now.looking ? t('folder_looking') : now.away ? t('folder_away') : t('folder_there').replace('{videos}', now.videos || 0);
    return el('div.folder', {}, el('h3', {}, t('folder')), el('p.small', {}, t('folder_note')),
        engine.remote ? el('p', {}, now.path || t('folder_none')) : el('div.bar', {}, typed, el('button', {onclick: () => change('choose')}, t('folder_choose')),
            now.path ? el('button', {onclick: () => change('none')}, t('folder_leave')) : null),
        how ? el('p.small' + (now.away ? '.wrong' : ''), {}, how) : null,
        now.path ? el('label.option', {}, el('input', {type: 'checkbox', checked: Boolean(now.stock),
            onchange: (event) => send({do: 'cache_stock', on: event.target.checked}).then(() => setTimeout(showCache, 600))}), t('folder_stock')) : null,
        now.stock && now.readonly ? el('p.small.wrong', {}, t('folder_readonly')) : null);
}

function showWindows() {
    const give = async (now, done) => {
        try {
            await ask('layout', {}, {layout: now});
            me.customer.look.layout = now;
            me.customer.stamp++;
            layout.show();
            say(done);
        } catch {
            say(t('no_site'), true);
        }
        showWindows();
    };
    const theirs = Boolean(me.customer.look.layout);
    parts.more.replaceChildren(el('p.small', {}, t('layout_note')),
        el('p', {}, layout.here ? t('layout_here') : theirs ? t('layout_customer') : t('layout_usual')),
        el('div.menu', {}, el('button.main', {onclick: () => give(layout.now, t('layout_kept'))}, t('layout_give')),
            el('button', {disabled: !layout.here, onclick: () => { layout.forget(); showWindows(); }}, t('layout_forget_here')),
            el('button', {disabled: !theirs, onclick: () => give(null, t('layout_gone'))}, t('layout_forget_customer'))));
}

// -- the screen in a window of its own ------------------------------------------------------

function detach() {
    if (stage && !stage.closed) {
        stage.close();
        return;
    }
    stage = window.open('kate://app/stage.html', 'kate_screen');    // the program knows where
    clearInterval(closing);
    const label = () => { parts.detach.textContent = stage ? '⧈ ' + t('attach') : '⧉ ' + t('detach'); };
    label();
    closing = setInterval(() => {
        if (!stage || stage.closed) {
            clearInterval(closing);
            stage = null;
            frame();
            label();
        }
    }, 400);
}

/** The small picture: drawn here, or what the other window shows. */
let painter, last = 0;
function frame(at = 0) {
    if (document.visibilityState === 'visible' && parts.canvas) {
        const other = stage && !stage.closed ? stage.kateCanvas : null;
        if (other) {
            follow(parts.video, {phase: 'idle'});
            if (at - last > 90) {
                last = at;
                parts.canvas.width = 640;
                parts.canvas.height = Math.round(640 * other.height / Math.max(1, other.width));
                parts.canvas.getContext('2d').drawImage(other, 0, 0, parts.canvas.width, parts.canvas.height);
            }
        } else {
            const view = engine.view();
            follow(parts.video, view);
            painter.paint(view, engine.remote ? null : parts.video);
        }
    }
}

function loop(at) {
    try {
        frame(at);
    } finally {
        requestAnimationFrame(loop);
    }
}

// -- what is on ---------------------------------------------------------------------------------

function show(small) {
    const {state} = engine;
    const view = engine.view();
    parts.play.textContent = state.playing ? '⏸' : '▶';
    parts.play.title = state.playing ? t('pause') : t('play');
    if (!parts.held) {
        parts.time.max = state.dur || 1;
        parts.time.value = state.phase === 'song' ? view.raw : 0;
    }
    parts.left.textContent = state.phase === 'song' ? `${minutes(view.raw)} / ${minutes(state.dur)}` : '';
    if (document.activeElement !== parts.volume) {
        parts.volume.value = state.volume;
    }
    parts.shift.textContent = `${state.shift > 0 ? '+' : ''}${(state.shift || 0).toFixed(1)} s`;
    const problem = engine.remote ? state.problem : engine.problem;
    parts.now.textContent = problem || (state.now ? `${state.now.singer ? state.now.singer + ' · ' : ''}${state.now.song.title} – ${state.now.song.artist}` : t('nothing_on'));
    parts.now.classList.toggle('wrong', Boolean(problem));
    parts.site.className = 'site ' + (engine.site === false ? 'off' : 'on');
    parts.site.textContent = engine.site === false ? (engine.remote ? t('player_away') : t('no_site_plays')) : '';
    parts.renew.hidden = !newer || state.playing;
    parts.renew.textContent = newer ? t('renew').replace('{version}', newer.version) : '';
    const waits = engine.requests || 0;
    parts.tabs[0].textContent = t('tab_requests') + (waits ? ` (${waits})` : '');
    if (!small || (!engine.remote && engine.store.busy.size)) {
        const stamp = JSON.stringify([state.queue, engine.remote ? 0 : [...engine.store.busy].map(([id, share]) => [id, Math.round(share * 20)]), engine.undo?.length,
            engine.remote ? 0 : state.queue.map((entry) => engine.store.state(entry.song))]);
        if (stamp !== parts.stamp) {
            parts.stamp = stamp;
            showQueue();
        }
    }
}

async function songs() {
    const old = await drawer.get('songs').catch(() => null);
    if (old?.songs) {
        search = new Search(old.songs);
        looking(false);
    }
    try {
        const found = await ask('songs', {rev: old?.rev || ''}, null, 120000);
        if (found.songs) {
            search = new Search(found.songs);
            engine.numbers?.(found.songs);
            await drawer.set('songs', found).catch(() => {});
        }
    } catch { /* the list of before */ }
    looking(false);
}

/** A newer Kate on the site: said, and put in when somebody asks for it -
 *  never while there is singing. */
async function look(asked = false) {
    const found = await program.look().catch(() => ({failed: true}));
    newer = found.version ? found : found.failed ? newer : null;
    clearTimeout(looks.wait);
    // a slow server: once more after 1, 5 and 15 minutes, then as usual
    looks.failed = found.failed ? looks.failed + 1 : 0;
    looks.wait = setTimeout(look, (found.failed && [1, 5, 15][looks.failed - 1] || 360) * 60000);
    if (asked) {
        say(found.failed ? t('no_site') : newer ? t('renew').replace('{version}', newer.version) : t('look_newest'), found.failed);
    }
    engine ? show(false) : showNewer();
}

const looks = {wait: 0, failed: 0};

/** Also before somebody chose what this computer does. */
function showNewer() {
    const card = page.querySelector('.card');
    if (newer && card && !card.querySelector('.renew')) {
        card.append(el('button.renew', {onclick: renew}, t('renew').replace('{version}', newer.version)));
    }
}

function renew() {
    sure(t('renew_ask').replace('{version}', newer.version), async () => {
        try {
            await program.renew() || say(t('renew_later'), true);
        } catch {
            say(t('renew_wrong'), true);
        }
    });
}

async function ground() {
    if (!me.customer.look.background) {
        engine.background = '';
        return;
    }
    const url = new URL('./', location.href);
    url.searchParams.set('a', 'background');
    url.searchParams.set('n', me.customer.stamp);
    engine.background = url.href;
}

async function news() {
    const old = me.songs_rev;
    const room = me.player.room;
    const fresh = await ask('me').catch(() => null);
    if (!fresh) {
        return;
    }
    Object.assign(me, fresh);
    if (engine.remote) {
        me.player.room = room;
    }
    drawer.set('me', me).catch(() => {});
    ground();
    layout.show();
    old !== me.songs_rev && songs();
}

async function run() {
    const mode = kept.get('mode');
    if (mode === null) {
        await choose();
        look();
        return;
    }
    engine = mode === 'play' ? new Engine(me) : new Remote(me, Number(mode));
    window.kate = engine;                                   // the other window asks it what to show
    parts.site = el('span.site');
    parts.renew = el('button.renew', {hidden: true, onclick: renew});
    const panels = {screen: screenPanel(), search: searchPanel(), queue: queuePanel(), more: morePanel()};
    layout = new Layout(panels, () => me.customer.look.layout);
    page.replaceChildren(layout.box, parts.site, parts.renew);
    painter = new Painter(parts.canvas);
    engine.changed(show);
    engine.onnews = news;
    engine.onlost = couple;
    Object.defineProperty(engine, 'link', {get: () => (engine.remote ? '' : `${about.site}?z=${me.player.room}`)});
    ground();
    tab('evening');
    songs();
    await engine.start();
    show();
    requestAnimationFrame(loop);
    look();
    program.onRenewing((share) => say(`${t('renewing')} ${Math.round(share * 100)}%`));
}

window.addEventListener('keydown', (event) => {
    if (event.key === ' ' && !event.target.closest('input, textarea, button, dialog') && engine) {
        event.preventDefault();
        send({do: 'toggle'});
    }
});

async function begin() {
    about = await program.about();
    try {
        me = await ask('me');
        drawer.set('me', me).catch(() => {});
    } catch (wrong) {
        if (wrong instanceof Refused && wrong.code === 401) {
            couple();
            return;
        }
        me = await drawer.get('me').catch(() => null);      // no site: as it was
        if (!me) {
            page.replaceChildren(el('div.card', {}, el('h1', {}, 'Kate'), el('p', {}, wrong instanceof Refused ? wrong.message : t('no_site')),
                el('button.main', {onclick: () => location.reload()}, t('once_more'))));
            return;
        }
    }
    await run();
}

begin();
