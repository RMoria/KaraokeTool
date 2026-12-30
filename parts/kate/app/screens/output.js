// Kate: where the sound comes out, how much later it gets there, and how
// loud a song is beside the others.
//
// A karaoke set over Bluetooth plays a moment later than the computer
// thinks: everything on the screen waits as long. How long is kept for
// every way out, by its name (its number changes when it is coupled anew).

import {kept} from './tools.js';

export const LATE = {least: -1, most: 3};
//: how loud every song is made (LUFS, as the videos the program makes), its
//: loudest moment no higher than PEAK, and never more than MOST times as loud
const LOUD = -16, PEAK = 0.9, MOST = 4;

export class Output {
    /** ``changed(name)``: another way out; ``name`` when it went away. */
    constructor(sound, changed) {
        this.sound = sound;
        this.volume = new Volume(sound);
        this.changed = changed;
        this.list = [];                     // names; the first is Windows' own
        this.wanted = kept.get('output', '');       // '' = what Windows uses
        this.late = kept.get('late') || {};
        this.now = '';
        navigator.mediaDevices?.addEventListener('devicechange', () => this.look());
    }

    async look() {
        let found = [];
        try {
            found = (await navigator.mediaDevices.enumerateDevices()).filter((one) => one.kind === 'audiooutput'
                && !['default', 'communications'].includes(one.deviceId) && one.label);
        } catch { /* Windows says nothing: its own way out */ }
        this.ways = new Map(found.map((one) => [one.label, one.deviceId]));
        this.list = [...this.ways.keys()];
        const to = this.ways.has(this.wanted) ? this.wanted : '';
        const gone = this.now && !to && this.wanted ? this.now : '';
        try {
            const id = to ? this.ways.get(to) : '';
            await this.volume.out(id);
            this.now = to;
        } catch {
            this.now = '';
        }
        this.changed(gone);
    }

    async choose(name) {
        this.wanted = String(name || '');
        kept.set('output', this.wanted);
        await this.look();
    }

    get wait() {
        return this.late[this.now] || 0;
    }

    move(by) {
        const to = Math.min(LATE.most, Math.max(LATE.least, Math.round((this.wait + Number(by)) * 10) / 10));
        this.late = {...this.late, [this.now]: to};
        kept.set('late', this.late);
    }
}

/** A tick every second, for setting by ear when the screen has to light up. */
export function ticks(seconds) {
    const rate = 8000, data = new Int16Array(rate * seconds);
    for (let second = 1; second < seconds; second++) {
        for (let at = 0; at < 320; at++) {
            data[second * rate + at] = Math.sin(at * 0.8) * 26000 * (1 - at / 320);
        }
    }
    const head = new DataView(new ArrayBuffer(44));
    const text = (at, letters) => [...letters].forEach((letter, n) => head.setUint8(at + n, letter.charCodeAt(0)));
    text(0, 'RIFF');
    head.setUint32(4, 36 + data.byteLength, true);
    text(8, 'WAVEfmt ');
    head.setUint32(16, 16, true);
    head.setUint16(20, 1, true);
    head.setUint16(22, 1, true);
    head.setUint32(24, rate, true);
    head.setUint32(28, rate * 2, true);
    head.setUint16(32, 2, true);
    head.setUint16(34, 16, true);
    text(36, 'data');
    head.setUint32(40, data.byteLength, true);
    return new Blob([head, data], {type: 'audio/wav'});
}

/** How many times as loud a song is to be played to sound as loud as every
 *  other: its loudness as broadcasters measure it (ITU-R BS.1770), so the
 *  ear's idea of loud and not the machine's. */
export async function level(file) {
    const heard = await new OfflineAudioContext(2, 1, 48000).decodeAudioData(await file.arrayBuffer());
    const many = Math.min(2, heard.numberOfChannels), piece = 4800, count = Math.floor(heard.length / piece);
    const room = new OfflineAudioContext(many, heard.length, 48000);
    const source = room.createBufferSource();
    source.buffer = heard;
    source.connect(room.createIIRFilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585]))
        .connect(room.createIIRFilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621])).connect(room.destination);
    source.start();
    const weighed = await room.startRendering();
    const power = new Float64Array(count);
    let peak = 0;
    for (let channel = 0; channel < many; channel++) {
        const ear = weighed.getChannelData(channel), plain = heard.getChannelData(channel);
        for (let n = 0; n < count; n++) {
            let sum = 0;
            for (let at = n * piece; at < (n + 1) * piece; at++) {
                sum += ear[at] * ear[at];
                const high = Math.abs(plain[at]);
                peak = high > peak ? high : peak;
            }
            power[n] += sum / piece;
            if (n % 300 === 299) {          // half a minute at a time: the picture goes on
                await new Promise((done) => setTimeout(done));
            }
        }
    }
    // one channel comes out of both boxes
    const by = LOUD - loudness(power, many === 1 ? 2 : 1);
    return Number.isFinite(by) ? Math.max(0.05, Math.min(10 ** (by / 20), MOST, Math.max(1, PEAK / (peak || 1)))) : 1;
}

/** LUFS of the power of every tenth of a second: blocks of 0.4 s, without
 *  the silent ones and those far below the rest. */
export function loudness(power, times = 1) {
    let blocks = [];
    for (let n = 0; n + 4 <= power.length; n++) {
        blocks.push(times * (power[n] + power[n + 1] + power[n + 2] + power[n + 3]) / 4);
    }
    const mean = (list) => list.reduce((sum, one) => sum + one, 0) / list.length;
    const lufs = (one) => -0.691 + 10 * Math.log10(one);
    blocks = blocks.filter((one) => lufs(one) > -70);
    const least = lufs(mean(blocks)) - 10;
    return lufs(mean(blocks.filter((one) => lufs(one) > least)));
}

/** The volume of ``sound``, also above what it is itself: then it goes
 *  through Windows' mixer in the browser, and stays there. */
export class Volume {
    constructor(sound) {
        this.sound = sound;
        this.gain = null;
    }

    set(to) {
        this.to = to;
        if (to > 1.01 && !this.gain && !this.trying) {
            this.trying = this.through().catch(() => {}).finally(() => {
                this.trying = null;
            });
        }
        this.sound.volume = Math.min(1, to);
        if (this.gain) {
            this.gain.gain.value = Math.max(1, to);
        }
    }

    async through() {
        const room = new AudioContext({latencyHint: 'interactive'});
        await Promise.race([room.resume(), new Promise((done) => setTimeout(done, 1500))]);
        if (room.state !== 'running') {     // no sound that way: as loud as it is
            room.close();
            return;
        }
        if (this.sound.sinkId) {
            await room.setSinkId(this.sound.sinkId);
        }
        const gain = room.createGain();
        room.createMediaElementSource(this.sound).connect(gain).connect(room.destination);
        room.addEventListener('statechange', () => room.state !== 'running' && room.resume().catch(() => {}));
        this.room = room;
        this.gain = gain;
        this.set(this.to);
    }

    /** Another way out. */
    async out(id) {
        if (this.sound.sinkId !== id) {
            await this.sound.setSinkId(id);
        }
        if (this.room && this.room.sinkId !== id) {
            await this.room.setSinkId(id);
        }
    }
}
