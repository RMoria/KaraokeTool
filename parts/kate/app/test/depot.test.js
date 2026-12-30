// node --test test/
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {test} from 'node:test';
import {Depot, Refused, STOCK, folderName} from '../depot.js';
import {nameKey, plain, songOfFile} from '../names.js';
import {siteOf} from '../couple.js';

const room = () => fs.mkdtemp(path.join(os.tmpdir(), 'kate-'));
const settled = (depot) => new Promise((done) => {
    const look = () => (depot.running || depot.folder.looking ? setTimeout(look, 10) : done());
    setTimeout(look, 20);
});

/** A site with songs of ``size`` bytes; ``site.media`` counts the pieces. */
function made(home, {size = 1000, piece = 400} = {}) {
    const site = {asked: 0, names: new Map(), stamp: 'a', gone: new Set(), away: false};
    const depot = new Depot({
        home,
        ask: async (_what, {id}) => {
            if (site.away) {
                throw new Refused(503, 'away');
            }
            const [artist, title] = site.names.get(id);
            return {id, artist, title, versions: [{v: 0, kind: 'cdg', voice: false, parts: {sound: {size, stamp: site.stamp}, gfx: {size: 10, stamp: 'g'}}}]};
        },
        media: async ({id, part, offset}) => {
            site.asked++;
            const whole = part === 'gfx' ? 10 : size;
            if (site.gone.has(id)) {
                return new Response('', {status: 410});
            }
            if (site.breaks && site.asked > site.breaks) {
                throw new TypeError('no net');
            }
            return new Response(Buffer.alloc(Math.min(piece, whole - offset), id), {headers: {'X-Kate-Size': String(whole)}});
        },
    });
    return {site, depot};
}
const song = (site, id, artist, title) => {
    site.names.set(id, [artist, title]);
    return {id, artist, title};
};

test('names as the site writes them', () => {
    assert.equal(plain("Beyoncé & Jay-Z – ’03 Bønnie"), 'beyonce jay z 03 bonnie');
    assert.deepEqual(songOfFile('Queen - Bohemian Rhapsody (Karaoke Version).mp4'), {artist: 'Queen', title: 'Bohemian Rhapsody'});
    assert.deepEqual(songOfFile('A - B - C.mp4'), {artist: 'A', title: 'B - C'});
    assert.equal(songOfFile('zomaar.mp4'), null);
});

test('the coupling line', () => {
    assert.deepEqual(siteOf('https://site.nl/a/kate/#abcd-efgh'), {site: 'https://site.nl/a/kate/', code: 'ABCDEFGH'});
    assert.deepEqual(siteOf(' ABCD-EFGH ', 'https://site.nl/kate/'), {site: 'https://site.nl/kate/', code: 'ABCDEFGH'});
    assert.equal(siteOf('http://site.nl/kate/#ABCD-EFGH').site, '');
    assert.equal(siteOf('javascript:alert(1)#ABCD').site, '');
});

test('the queue first, kept, and there after a start', async () => {
    const home = await room();
    const {site, depot} = made(home);
    await depot.start();
    const [a, b] = [song(site, 1, 'Ä', 'Een'), song(site, 2, 'B', 'Twee')];
    depot.want({wanted: [a], popular: [b], maxGb: 1});
    await settled(depot);
    assert.deepEqual(depot.state().here.sort(), ['a|een', 'b|twee']);
    const {files, kind} = await depot.files('a|een');
    assert.equal(kind, 'cdg');
    assert.equal((await fs.stat(files.sound)).size, 1000);
    const again = made(home).depot;
    await again.start();
    assert.equal(again.count ?? again.state().count, 2);
    assert.equal(again.bytes, 2020);
});

test('a fetch that broke goes on where it was', async () => {
    const home = await room();
    const {site, depot} = made(home);
    await depot.start();
    site.breaks = 2;
    depot.want({wanted: [song(site, 1, 'A', 'B')], maxGb: 1});
    await settled(depot);
    assert.equal(depot.state().here.length, 0);
    site.breaks = 0;
    site.asked = 0;
    depot.want({});
    await settled(depot);
    assert.equal(depot.state().here.length, 1);
    assert.equal(site.asked, 2);                // the last piece of the sound, and the picture
});

test('numbers of another database fetch no other song', async () => {
    const {site, depot} = made(await room());
    await depot.start();
    site.names.set(1, ['Iemand', 'Anders']);
    depot.want({wanted: [{id: 1, artist: 'A', title: 'B'}], maxGb: 1});
    await settled(depot);
    assert.equal(depot.state().here.length, 0);
    assert.equal(depot.state().failed.length, 1);
});

test('the oldest make room, never the queue', async () => {
    const {site, depot} = made(await room());
    await depot.start();
    const all = [1, 2, 3].map((id) => song(site, id, 'A', `T${id}`));
    depot.want({wanted: all, maxGb: 1});
    await settled(depot);
    depot.wanted = [all[0]];
    depot.songs.get('a|t2').used = 5;
    depot.maxGb = 2500 / 1e9;
    await depot.room();
    assert.deepEqual(depot.state().here.sort(), ['a|t1', 'a|t3']);
});

test('a folder with ready videos: used, never touched', async () => {
    const disk = await room();
    await fs.mkdir(path.join(disk, 'meer'));
    await fs.writeFile(path.join(disk, 'meer', 'Queen - Radio Ga Ga (Karaoke).mp4'), 'x');
    await fs.writeFile(path.join(disk, 'eigen.mp4'), 'y');
    await fs.writeFile(path.join(disk, 'catalogus.json'), JSON.stringify({songs: [{artist: 'Wij', title: 'Zelf', video: 'eigen.mp4'},
        {artist: 'Weg', title: 'Buiten', video: '../../../etc/passwd'}]}));
    const {site, depot} = made(await room());
    await depot.start();
    await depot.choose(disk, false);
    depot.want({wanted: [song(site, 1, 'Queen', 'Radio Ga Ga'), song(site, 2, 'Wij', 'Zelf')], maxGb: 1});
    await settled(depot);
    assert.equal(site.asked, 0);
    assert.deepEqual(depot.state().ready.sort(), ['queen|radio ga ga', 'wij|zelf']);
    assert.equal((await depot.files('queen|radio ga ga')).kind, 'video');
    // the customer may not have loose videos: his own still
    depot.want({may: {loose: false}, wanted: []});
    assert.deepEqual(depot.state().ready, ['wij|zelf']);
    await depot.clear(true);
    assert.equal(await fs.readFile(path.join(disk, 'eigen.mp4'), 'utf8'), 'y');
    assert.deepEqual((await fs.readdir(disk)).sort(), ['catalogus.json', 'eigen.mp4', 'meer']);
});

test('the stock on the chosen disk, and the disk pulled out', async () => {
    const [disk, home] = [await room(), await room()];
    const {site, depot} = made(home);
    await depot.start();
    await depot.choose(disk, true);
    depot.want({wanted: [song(site, 1, 'A', 'B')], maxGb: 1});
    await settled(depot);
    assert.equal((await fs.readdir(path.join(disk, STOCK))).length, 1);
    assert.equal((await fs.readdir(path.join(home, 'songs'))).length, 0);
    assert.ok((await fs.readFile(path.join(home, 'stock.txt'))).toString('utf16le').endsWith(STOCK));
    // another Kate finds it there, and does not throw it away
    const other = made(await room()).depot;
    await other.start();
    await other.choose(disk, false);
    await settled(other);
    assert.equal(other.state().here.length, 1);
    await other.clear(true);
    assert.equal((await fs.readdir(path.join(disk, STOCK))).length, 1);
    // away: fetched to the own folder, and back
    await fs.rename(disk, `${disk}.uit`);
    await depot.look();
    assert.equal(depot.folder.away, true);
    await settled(depot);
    depot.want({});
    await settled(depot);
    assert.equal((await fs.readdir(path.join(home, 'songs'))).length, 1);
    await fs.rename(`${disk}.uit`, disk);
    await depot.look();
    assert.equal(depot.folder.away, false);
});

test('a better version takes the place of the old', async () => {
    const {site, depot} = made(await room());
    await depot.start();
    const one = song(site, 1, 'A', 'B');
    depot.want({wanted: [one], maxGb: 1});
    await settled(depot);
    site.stamp = 'b';
    await depot.fetch(one);
    const {files} = await depot.files('a|b');
    assert.equal((await fs.readdir(path.dirname(files.sound))).length, 3);
});

test('a folder name that every disk takes', () => {
    assert.match(folderName({artist: 'AC/DC', title: 'What? <x>. '}), /^AC_DC - What_ _x_ [0-9a-f]{8}$/);
    assert.notEqual(folderName({artist: 'A', title: 'b?'}), folderName({artist: 'A', title: 'c'}));
    assert.equal(nameKey('Hé', 'Ja!'), 'he|ja');
});

test('with the singer and without: two songs to the stock', async () => {
    const home = await room();
    const {site, depot} = made(home);
    const plainAsk = depot.ask;
    depot.ask = async (...given) => {
        const song = await plainAsk(...given);
        return {...song, versions: [...song.versions, {...song.versions[0], v: 1, kind: 'mp3', voice: true}]};
    };
    await depot.start();
    const one = song(site, 1, 'A', 'B');
    depot.want({wanted: [{...one, voice: true}], maxGb: 1});
    await settled(depot);
    assert.deepEqual(depot.state().here, ['a|b|sung']);
    assert.equal((await depot.files('a|b|sung')).kind, 'mp3');
    depot.want({wanted: [one]});
    await settled(depot);
    assert.deepEqual(depot.state().here.sort(), ['a|b', 'a|b|sung']);
    assert.equal((await depot.files('a|b')).kind, 'cdg');
    const again = made(home).depot;
    await again.start();
    assert.deepEqual(again.state().here.sort(), ['a|b', 'a|b|sung']);
});

test('only the other one is there: that one, and once', async () => {
    const {site, depot} = made(await room());
    await depot.start();
    depot.want({wanted: [{...song(site, 1, 'A', 'B'), voice: true}], maxGb: 1});
    await settled(depot);
    assert.deepEqual(depot.state().here, ['a|b|sung']);
    assert.equal((await depot.files('a|b|sung')).voice, 0);
});

test('three versions: karaoke, the singer, him softly', async () => {
    const {site, depot} = made(await room());
    const ask = depot.ask;
    depot.ask = async (what, values) => {
        const song = await ask(what, values);
        return {...song, versions: [0, 1, 2].map((voice) => ({...song.versions[0], v: voice, kind: ['made', 'mp3', 'soft'][voice], voice}))};
    };
    await depot.start();
    const one = song(site, 1, 'A', 'B');
    depot.want({wanted: [2, 0, 1].map((voice) => ({...one, voice})), maxGb: 1});
    await settled(depot);
    assert.deepEqual(depot.state().here, ['a|b|soft', 'a|b', 'a|b|sung']);
    assert.equal((await depot.files('a|b|soft')).kind, 'soft');
    assert.equal((await depot.files('a|b')).kind, 'made');
});
