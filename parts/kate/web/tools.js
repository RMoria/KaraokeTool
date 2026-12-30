// Kate: the small things every page uses.

const HERE = new URL('./', import.meta.url).href;
const ROOM = new URLSearchParams(location.search).get('z');

export class Refused extends Error {
    constructor(code, why) {
        super(why);
        this.code = code;
    }
}

export function address(action, values = {}) {
    const url = new URL(HERE);
    url.searchParams.set('a', action);
    if (ROOM) {
        url.searchParams.set('z', ROOM);
    }
    for (const [key, value] of Object.entries(values)) {
        url.searchParams.set(key, value);
    }
    return url.href;
}

/** Asks the site; with ``body`` a POST. Throws Refused (the site said no)
 *  or TypeError / AbortError (no site). */
export async function ask(action, values = {}, body = null, wait = 20000) {
    const answer = await fetch(address(action, values), {
        method: body ? 'POST' : 'GET',
        headers: body ? {'Content-Type': 'application/json', 'X-Kate': '1'} : {},
        body: body ? JSON.stringify(body) : undefined,
        cache: 'no-store', credentials: 'same-origin', signal: AbortSignal.timeout(wait),
    });
    if (!answer.ok) {
        let why = '';
        try {
            why = (await answer.json()).error || '';
        } catch { /* no reason given */ }
        throw new Refused(answer.status, why);
    }
    return answer.json();
}

/** An element: el('button.small', {onclick, title}, 'text', child ...). */
export function el(what, values = {}, ...inside) {
    const [name, ...classes] = what.split('.');
    const made = document.createElement(name || 'div');
    if (classes.length) {
        made.className = classes.join(' ');
    }
    for (const [key, value] of Object.entries(values)) {
        if (value === false || value === null || value === undefined) {
            continue;
        }
        if (key.startsWith('on')) {
            made.addEventListener(key.slice(2), value);
        } else if (key in made && key !== 'list' && key !== 'form') {
            made[key] = value;
        } else {
            made.setAttribute(key, value);
        }
    }
    made.append(...inside.flat().filter((item) => item !== null && item !== undefined && item !== false));
    return made;
}

export function minutes(seconds) {
    const whole = Math.max(0, Math.round(seconds || 0));
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

export function today() {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** What this computer keeps of itself; nothing kept is no error. */
export const kept = {
    get(key, otherwise = null) {
        try {
            const text = localStorage.getItem('kate_' + key);
            return text === null ? otherwise : JSON.parse(text);
        } catch {
            return otherwise;
        }
    },
    set(key, value) {
        try {
            if (value === null || value === undefined) {
                localStorage.removeItem('kate_' + key);
            } else {
                localStorage.setItem('kate_' + key, JSON.stringify(value));
            }
        } catch { /* full or not allowed: only this evening then */ }
    },
};

/** A message that goes away by itself. */
export function say(text, wrong = false) {
    document.querySelector('.toast')?.remove();
    const toast = el('div.toast' + (wrong ? '.wrong' : ''), {role: 'status'}, text);
    document.body.append(toast);
    setTimeout(() => toast.remove(), wrong ? 7000 : 3500);
}

/** A window in the page; close() or Esc ends it. */
export function dialog(title, ...inside) {
    const box = el('dialog.dialog', {}, el('header', {}, el('h2', {}, title),
        el('button.plain', {onclick: () => box.close(), 'aria-label': 'x'}, '✕')), ...inside);
    box.addEventListener('close', () => box.remove());
    document.body.append(box);
    box.showModal();
    return box;
}

/** The versions of a song by the number of its voice: karaoke, the singer of
 *  the record, him softly. */
export const VOICES = ['karaoke', 'sung', 'soft'];

/** Which of them there are, karaoke first (``way``: see kate_way). */
export function voicesOf(song) {
    return {1: [0, 1], 2: [1], 3: [0, 2, 1]}[Number(song.way)] || [0];
}

/** How somebody wants a song that is not there yet. */
export function wishField(t) {
    return el('select', {}, [['', 'any_way'], ['karaoke', 'karaoke'], ['sung', 'sung']].map(([value, name]) => el('option', {value}, t(name))));
}

export function secret(length = 16) {
    return Array.from(crypto.getRandomValues(new Uint8Array(length)), (n) => (n % 36).toString(36)).join('');
}
