// Kate: the pictures of a karaoke CD (CD+G), drawn as the music plays.

const WIDE = 300, HIGH = 216, PER_SECOND = 300;

export class Disc {
    /** ``data``: the .cdg file (ArrayBuffer). */
    constructor(data) {
        this.data = new Uint8Array(data);
        this.length = Math.floor(this.data.length / 24);
        this.seconds = this.length / PER_SECOND;
        this.canvas = null;
        this.reset();
    }

    reset() {
        this.at = 0;
        this.dots = new Uint8Array(WIDE * HIGH);
        this.colours = new Uint8Array(48);
        this.ground = 0;
        this.shiftX = this.shiftY = 0;
        this.changed = true;
    }

    /** The picture at ``time`` seconds. */
    go(time) {
        const until = Math.min(this.length, Math.max(0, Math.floor(time * PER_SECOND)));
        if (until < this.at) {
            this.reset();
        }
        for (; this.at < until; this.at++) {
            const from = this.at * 24;
            if ((this.data[from] & 0x3f) === 9) {
                this.one(this.data[from + 1] & 0x3f, from + 4);
            }
        }
    }

    one(what, from) {
        const data = this.data;
        if (what === 1) {                                   // the whole screen one colour
            this.ground = data[from] & 15;
            this.dots.fill(this.ground);
        } else if (what === 2) {                            // its edge
            const colour = data[from] & 15;
            for (let y = 0; y < HIGH; y++) {
                for (let x = 0; x < WIDE; x++) {
                    if (x < 6 || x >= WIDE - 6 || y < 12 || y >= HIGH - 12) {
                        this.dots[y * WIDE + x] = colour;
                    }
                }
            }
        } else if (what === 6 || what === 38) {             // a tile, or a tile over it (xor)
            const zero = data[from] & 15, one = data[from + 1] & 15;
            const top = (data[from + 2] & 31) * 12, left = (data[from + 3] & 63) * 6;
            if (top > HIGH - 12 || left > WIDE - 6) {
                return;
            }
            for (let row = 0; row < 12; row++) {
                const bits = data[from + 4 + row] & 0x3f;
                for (let x = 0; x < 6; x++) {
                    const colour = bits & (32 >> x) ? one : zero;
                    const place = (top + row) * WIDE + left + x;
                    this.dots[place] = what === 38 ? this.dots[place] ^ colour : colour;
                }
            }
        } else if (what === 20 || what === 24) {            // moved
            this.move(data[from] & 15, data[from + 1] & 63, data[from + 2] & 63, what === 24);
        } else if (what === 30 || what === 31) {            // eight colours
            for (let n = 0; n < 8; n++) {
                const high = data[from + 2 * n] & 63, low = data[from + 2 * n + 1] & 63;
                const place = ((what === 31 ? 8 : 0) + n) * 3;
                this.colours[place] = (high >> 2) * 17;
                this.colours[place + 1] = (((high & 3) << 2) | (low >> 4)) * 17;
                this.colours[place + 2] = (low & 15) * 17;
            }
        } else {
            return;
        }
        this.changed = true;
    }

    move(colour, across, down, round) {
        const right = across >> 4, below = down >> 4;
        this.shiftX = Math.min(5, across & 7);
        this.shiftY = Math.min(11, down & 15);
        const x = right === 1 ? 6 : right === 2 ? -6 : 0;
        const y = below === 1 ? 12 : below === 2 ? -12 : 0;
        if (!x && !y) {
            return;
        }
        const old = this.dots.slice();
        for (let row = 0; row < HIGH; row++) {
            for (let column = 0; column < WIDE; column++) {
                let fromX = column - x, fromY = row - y;
                const outside = fromX < 0 || fromX >= WIDE || fromY < 0 || fromY >= HIGH;
                fromX = (fromX + WIDE) % WIDE;
                fromY = (fromY + HIGH) % HIGH;
                this.dots[row * WIDE + column] = outside && !round ? colour : old[fromY * WIDE + fromX];
            }
        }
    }

    /** As a canvas of 288 x 192; with ``clear`` the colour behind the words
     *  lets the customer's background through. */
    picture(clear) {
        if (!this.canvas) {
            this.canvas = document.createElement('canvas');
            this.canvas.width = 288;
            this.canvas.height = 192;
        }
        if (this.changed || this.clear !== clear) {
            const pen = this.canvas.getContext('2d');
            const image = pen.createImageData(288, 192);
            for (let y = 0; y < 192; y++) {
                for (let x = 0; x < 288; x++) {
                    const colour = this.dots[(y + 12 + this.shiftY) % HIGH * WIDE + (x + 6 + this.shiftX) % WIDE];
                    const to = (y * 288 + x) * 4;
                    image.data[to] = this.colours[colour * 3];
                    image.data[to + 1] = this.colours[colour * 3 + 1];
                    image.data[to + 2] = this.colours[colour * 3 + 2];
                    image.data[to + 3] = clear && colour === this.ground ? 0 : 255;
                }
            }
            pen.putImageData(image, 0, 0);
            this.changed = false;
            this.clear = clear;
        }
        return this.canvas;
    }
}
