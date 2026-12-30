// Kate, the karaoke player for Windows: the program around the screens.
//
// The screens (screens/) are ours and come from the program itself, under
// kate://app/; they have no way out but the questions to the site
// (kate://app/?a=...), which go through here: the key of this player stays
// on this side, kept by Windows (safeStorage = DPAPI).
//
// Everything Kate writes is in one folder (see DATA), so that taking the
// program away takes everything away.

import {app, BrowserWindow, dialog, ipcMain, Menu, net, powerSaveBlocker, protocol, safeStorage, screen, session, shell} from 'electron';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createReadStream, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import {Readable} from 'node:stream';
import {Depot, Refused} from './depot.js';
import {siteOf} from './couple.js';

const HERE = import.meta.dirname;
const SCREENS = path.join(HERE, 'screens');
const TEST = !app.isPackaged && process.env.KATE_DATA;
//: %LOCALAPPDATA%\Kate\data (the program is beside it, in program\)
const DATA = TEST || path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'Kate', 'data');
const KINDS = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.ttf': 'font/ttf', '.txt': 'text/plain'};
const RULES = "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'";

mkdirSync(DATA, {recursive: true});
app.setPath('userData', DATA);
app.setPath('sessionData', path.join(DATA, 'window'));
app.setAppUserModelId('nl.kate.player');
// the music and the picture go on when a window is behind another one, and
// start without somebody clicking first
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
app.commandLine.appendSwitch('disable-renderer-backgrounding');
app.commandLine.appendSwitch('disable-backgrounding-occluded-windows');
protocol.registerSchemesAsPrivileged([{scheme: 'kate', privileges: {standard: true, secure: true, supportFetchAPI: true, stream: true}}]);

let main = null, stage = null, depot = null, playing = false, blocker = null, leaving = false;

// -- what Kate keeps ------------------------------------------------------------

const KEPT = path.join(DATA, 'kate.json');
let kept = {};
try {
    kept = JSON.parse(readFileSync(KEPT, 'utf8'));
} catch { /* the first time */ }

function keep(values) {
    Object.assign(kept, values);
    try {
        writeFileSync(`${KEPT}.new`, JSON.stringify(kept));
        renameSync(`${KEPT}.new`, KEPT);
    } catch { /* a full disk: only this evening then */ }
}

const locked = () => safeStorage.isEncryptionAvailable() && !(process.platform === 'linux' && safeStorage.getSelectedStorageBackend() === 'basic_text');

function setKey(key) {
    if (key && !locked() && !TEST) {
        throw new Error('Windows cannot keep the key');
    }
    keep({key: !key ? '' : locked() ? safeStorage.encryptString(key).toString('base64') : `test:${key}`});
}

function getKey() {
    try {
        return !kept.key ? '' : kept.key.startsWith('test:') ? (TEST ? kept.key.slice(5) : '') : safeStorage.decryptString(Buffer.from(kept.key, 'base64'));
    } catch {
        return '';                          // of another user or computer
    }
}

// -- the site ---------------------------------------------------------------------

function siteUrl(values) {
    const url = new URL('index.php', kept.site);
    for (const [name, value] of Object.entries(values)) {
        url.searchParams.set(name, value);
    }
    return url.href;
}

/** A question to the site with the key of this player. */
function toSite(values, {body = null, wait = 20000} = {}) {
    if (!kept.site) {
        return Promise.resolve(new Response('{"error":"not coupled"}', {status: 401, headers: {'Content-Type': 'application/json'}}));
    }
    return net.fetch(siteUrl(values), {
        method: body === null ? 'GET' : 'POST', body: body ?? undefined, credentials: 'omit', cache: 'no-store', redirect: 'error',
        headers: {'X-Kate-Player': getKey(), 'X-Kate-App': app.getVersion(), ...(body === null ? {} : {'Content-Type': 'application/json', 'X-Kate': '1'})},
        signal: AbortSignal.timeout(wait), bypassCustomProtocolHandlers: true,
    });
}

async function askSite(action, values = {}, body = null) {
    const answer = await toSite({a: action, ...values}, {body: body && JSON.stringify(body)});
    if (!answer.ok) {
        let why = '';
        try {
            why = (await answer.json()).error || '';
        } catch { /* no reason given */ }
        throw new Refused(answer.status, why);
    }
    return answer.json();
}

const said = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}});

/** Coupling: the line of the customers' page has the site and the code. */
async function couple(request) {
    const given = await request.json();
    const {site, code} = siteOf(given.code, kept.site);
    if (!site) {
        return said({error: 'no address'}, 400);
    }
    const before = kept.site;
    kept.site = site;
    try {
        const answer = await toSite({a: 'pair'}, {body: JSON.stringify({code, name: given.name})});
        if (!answer.ok) {
            kept.site = before;
            return said({error: 'refused'}, answer.status);
        }
        const {key} = await answer.json();
        setKey(key);
        keep({site});
        return said({ok: true});
    } catch (wrong) {
        kept.site = before;
        throw wrong;
    }
}

/** The customer's own background, also when there is no site. */
async function background(url) {
    const stamp = String(url.searchParams.get('n')).replace(/\D/g, '');
    const file = path.join(DATA, `background_${stamp}`);
    try {
        const {type} = kept.background || {};
        if (kept.background?.stamp === stamp) {
            return new Response(await fs.readFile(file), {headers: {'Content-Type': type}});
        }
    } catch { /* fetched again */ }
    const given = await toSite({a: 'background', n: stamp});
    if (!given.ok) {
        return new Response('', {status: given.status});
    }
    const data = Buffer.from(await given.arrayBuffer());
    const type = given.headers.get('Content-Type') || 'image/jpeg';
    for (const name of await fs.readdir(DATA)) {
        /^background_\d*$/.test(name) && await fs.rm(path.join(DATA, name), {force: true});
    }
    await fs.writeFile(file, data);
    keep({background: {stamp, type}});
    return new Response(data, {headers: {'Content-Type': type}});
}

/** Everything the screens ask for: their own files, the site, the songs. */
async function answer(request) {
    const url = new URL(request.url);
    if (url.host !== 'app') {
        return new Response('', {status: 404});
    }
    const action = url.searchParams.get('a');
    if (action === 'pair') {
        return couple(request);
    }
    if (action === 'background') {
        return background(url);
    }
    if (action) {
        const body = request.method === 'POST' ? await request.text() : null;
        const given = await toSite(Object.fromEntries(url.searchParams), {body, wait: action === 'songs' ? 120000 : 20000});
        if (action === 'leave' && given.ok) {
            setKey('');
            await depot.clear(true);        // another customer does not get these songs
        }
        const kind = given.headers.get('Content-Type') || 'application/json';
        return new Response(given.body, {status: given.status, headers: {'Content-Type': kind, 'Cache-Control': 'no-store'}});
    }
    if (url.pathname.startsWith('/song/')) {
        const [, , name, part] = url.pathname.split('/');
        const files = (await depot.files(decodeURIComponent(name)))?.files;
        if (!files?.[part]) {
            return new Response('', {status: 404});
        }
        return new Response(Readable.toWeb(createReadStream(files[part])), {headers: {'Cache-Control': 'no-store'}});
    }
    const file = path.join(SCREENS, path.normalize(decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(SCREENS + path.sep)) {
        return new Response('', {status: 404});
    }
    try {
        return new Response(await fs.readFile(file), {headers: {'Content-Type': KINDS[path.extname(file)] || 'application/octet-stream',
            'Content-Security-Policy': RULES, 'Cache-Control': 'no-cache'}});
    } catch {
        return new Response('', {status: 404});
    }
}

// -- the windows --------------------------------------------------------------------

/** A place that is still on a monitor, else none. */
function place(name, usual) {
    const old = kept[name];
    if (!old) {
        return usual;
    }
    const there = screen.getAllDisplays().some(({workArea: area}) => old.x + old.width > area.x + 60 && old.x < area.x + area.width - 60
        && old.y >= area.y - 20 && old.y < area.y + area.height - 40);
    return there ? {x: old.x, y: old.y, width: old.width, height: old.height} : usual;
}

function remember(window, name) {
    let wait = 0;
    const now = () => {
        clearTimeout(wait);
        wait = setTimeout(() => {
            if (!window.isDestroyed() && !window.isMinimized()) {
                keep({[name]: {...window.getNormalBounds(), full: window.isFullScreen(), most: window.isMaximized()}});
            }
        }, 400);
    };
    for (const what of ['move', 'resize', 'maximize', 'unmaximize', 'enter-full-screen', 'leave-full-screen']) {
        window.on(what, now);
    }
    window.on('close', () => clearTimeout(wait));
}

const SAFE = {preload: path.join(HERE, 'preload.cjs'), contextIsolation: true, sandbox: true, nodeIntegration: false, backgroundThrottling: false, spellcheck: false};

function openMain() {
    main = new BrowserWindow({...place('main', {width: 1280, height: 820}), minWidth: 640, minHeight: 480, title: 'Kate', backgroundColor: '#14131a',
        autoHideMenuBar: true, show: false, icon: path.join(HERE, 'icon.png'), webPreferences: SAFE});
    if (kept.main?.most) {
        main.maximize();
    }
    remember(main, 'main');
    main.once('ready-to-show', () => main.show());
    main.webContents.setWindowOpenHandler(({url}) => {
        if (url === 'kate://app/stage.html') {
            return {action: 'allow', overrideBrowserWindowOptions: {...stagePlace(), title: 'Kate', backgroundColor: '#000000', autoHideMenuBar: true,
                parent: undefined, icon: path.join(HERE, 'icon.png'), webPreferences: SAFE}};
        }
        // the page for the guests, in the browser of Windows
        if (kept.site && url.startsWith(kept.site)) {
            shell.openExternal(url);
        }
        return {action: 'deny'};
    });
    main.webContents.on('did-create-window', (window) => {
        stage = window;
        stage.setMenuBarVisibility(false);
        if (kept.stage?.full) {
            stage.setFullScreen(true);
        }
        remember(stage, 'stage');
        stage.on('closed', () => { stage = null; });
        guard(stage);
    });
    // a window that crashed comes back where the evening was
    main.webContents.on('render-process-gone', (_event, why) => why.reason !== 'clean-exit' && setTimeout(() => !main?.isDestroyed() && main.reload(), 500));
    main.on('close', (event) => {
        if (playing && !leaving) {
            const dutch = !app.getLocale().startsWith('en');
            const pick = dialog.showMessageBoxSync(main, {type: 'question', title: 'Kate', cancelId: 0, defaultId: 0, noLink: true,
                message: dutch ? 'Er speelt een liedje. Toch sluiten?' : 'A song is playing. Close anyway?',
                buttons: dutch ? ['Doorspelen', 'Sluiten'] : ['Play on', 'Close']});
            if (pick === 0) {
                event.preventDefault();
                return;
            }
        }
        stage?.destroy();
    });
    main.on('closed', () => { main = null; app.quit(); });
    guard(main);
    main.loadURL('kate://app/');
}

/** The singers' screen: where it was, else on the other monitor. */
function stagePlace() {
    const here = screen.getDisplayMatching(main.getBounds());
    const other = screen.getAllDisplays().find((one) => one.id !== here.id);
    const area = (other || here).workArea;
    return place('stage', {x: area.x + 40, y: area.y + 40, width: Math.round(area.width * 0.7), height: Math.round(area.height * 0.7)});
}

/** The window stays on our own pages. */
function guard(window) {
    window.webContents.on('will-navigate', (event, url) => {
        if (!String(url).startsWith('kate://app/')) {
            event.preventDefault();
        }
    });
    window.webContents.on('will-attach-webview', (event) => event.preventDefault());
}

// -- what the screens may ask of the program ---------------------------------------------

/** Only our own pages. */
function hear(name, work) {
    ipcMain.handle(name, (event, ...values) => {
        if (!event.senderFrame?.url.startsWith('kate://app/')) {
            throw new Error('not for you');
        }
        return work(...values);
    });
}

function awake(on) {
    if (on && blocker === null) {
        blocker = powerSaveBlocker.start('prevent-display-sleep');
    } else if (!on && blocker !== null) {
        powerSaveBlocker.stop(blocker);
        blocker = null;
    }
}

let newer = null;

/** Is there a newer Kate on the site? */
async function look() {
    const found = await askSite('app');
    const parts = (text) => String(text).split('.').map(Number);
    const [mine, theirs] = [parts(app.getVersion()), parts(found.version)];
    const at = theirs.findIndex((number, place) => number !== (mine[place] || 0));
    newer = at >= 0 && theirs[at] > (mine[at] || 0) ? found : null;
    return {version: newer?.version || ''};
}

/** Fetches the new one, sees that it is whole, and lets it take over.
 *  Never while somebody sings. */
async function renew() {
    if (!newer || playing || process.platform !== 'win32') {
        return false;
    }
    const folder = path.join(DATA, 'new');
    await fs.rm(folder, {recursive: true, force: true});
    await fs.mkdir(folder, {recursive: true});
    // (a program only by name once it is whole: a virus scanner holds an
    // .exe that is still being written)
    const file = path.join(folder, 'Kate-Setup.ex_'), program = path.join(folder, 'Kate-Setup.exe');
    const sum = createHash('sha256');
    const out = await fs.open(file, 'w');
    try {
        for (let offset = 0; offset < newer.size;) {
            const piece = await toSite({a: 'app_get', offset, length: 4194304}, {wait: 120000});
            const data = piece.ok ? Buffer.from(await piece.arrayBuffer()) : Buffer.alloc(0);
            if (!data.length) {
                throw new Error('the new version did not come over');
            }
            sum.update(data);
            await out.write(data);
            offset += data.length;
            main?.webContents.send('renewing', offset / newer.size);
        }
    } finally {
        await out.close();
    }
    if (sum.digest('hex') !== newer.sha256) {
        await fs.rm(folder, {recursive: true, force: true});
        throw new Error('the new version is not whole');
    }
    if (playing) {
        return false;                       // somebody began to sing
    }
    await fs.rename(file, program);
    spawn(program, ['/S', '/again'], {detached: true, stdio: 'ignore'}).unref();
    leaving = true;
    app.quit();
    return true;
}

function answers() {
    hear('about', () => ({version: app.getVersion(), site: kept.site || '', coupled: Boolean(getKey())}));
    hear('depot', () => depot.state());
    hear('files', async (key) => {
        const found = await depot.files(String(key));
        return found && {kind: found.kind, voice: found.voice, parts: Object.keys(found.files)};
    });
    hear('want', (values) => depot.want(values));
    hear('retry', () => depot.retry());
    hear('forget', (keys) => depot.forget(keys));
    hear('again', (song) => depot.fetch(song));
    hear('clear', (all) => depot.clear(Boolean(all)));
    hear('folder', async (what) => {
        if (what === 'choose') {
            const pick = await dialog.showOpenDialog(main, {properties: ['openDirectory'], defaultPath: depot.folder.path || undefined});
            if (pick.canceled || !pick.filePaths[0]) {
                return depot.state();
            }
            depot.choose(pick.filePaths[0], depot.folder.stock);
        } else if (what === 'none') {
            depot.choose('', false);
        } else if (typeof what?.stock === 'boolean') {
            depot.choose(depot.folder.path, what.stock);
        } else if (typeof what?.path === 'string') {        // typed: \\server\folder
            depot.choose(what.path.trim(), depot.folder.stock);
        }
        return depot.state();
    });
    hear('playing', (on, busy) => { playing = Boolean(on); awake(Boolean(on || busy)); });
    hear('full', () => { stage?.setFullScreen(!stage.isFullScreen()); });
    hear('small', () => { stage?.setFullScreen(false); });
    hear('look', () => look().catch(() => ({failed: true})));
    hear('renew', renew);
}

// -- on --------------------------------------------------------------------------------------

if (process.argv.includes('--leave')) {
    // the program is being taken away: this player is no player any more
    app.disableHardwareAcceleration();
    app.whenReady().then(async () => {
        if (getKey()) {
            await toSite({a: 'leave'}, {body: '{}', wait: 8000}).catch(() => {});
        }
    }).finally(() => app.exit(0));
} else if (!app.requestSingleInstanceLock()) {
    app.quit();
} else {
    app.on('second-instance', () => {
        if (main) {
            main.isMinimized() && main.restore();
            main.focus();
        }
    });
    app.on('window-all-closed', () => app.quit());
    app.on('before-quit', () => session.defaultSession.flushStorageData());
    app.whenReady().then(async () => {
        Menu.setApplicationMenu(null);
        protocol.handle('kate', (request) => answer(request).catch((wrong) => said({error: String(wrong.message).slice(0, 200)}, 503)));
        session.defaultSession.setSpellCheckerEnabled(false);       // it fetches word lists elsewhere
        session.defaultSession.setPermissionRequestHandler((_contents, what, done) => done(what === 'fullscreen' || what === 'speaker-selection'));
        session.defaultSession.setPermissionCheckHandler((_contents, what) => ['fullscreen', 'media', 'speaker-selection'].includes(what));
        let told = 0;
        depot = new Depot({home: DATA, ask: askSite, media: (values) => toSite({a: 'media', ...values}, {wait: 120000}), changed: (small) => {
            if (!small || Date.now() - told > 250) {
                told = Date.now();
                main?.webContents.send('depot', depot.state());
            }
        }});
        await depot.start();
        setInterval(() => depot.look().catch(() => {}), 10 * 60000);
        fs.rm(path.join(DATA, 'new'), {recursive: true, force: true}).catch(() => {});
        answers();
        // the projector is pulled out: the picture is in the main window again
        screen.on('display-removed', () => setTimeout(() => {
            if (stage && screen.getAllDisplays().length < 2) {
                stage.close();
            }
        }, 1500));
        openMain();
    });
}
