// Kate: the singers' screen in a window of its own, for a second monitor or
// a projector. The window that opened it has the music and says what to
// show; the picture is drawn here, so it goes on when that one is put away.

import {Painter, follow} from './draw.js';
import {t} from './texts.js';

const canvas = document.createElement('canvas');
const video = document.createElement('video');
video.muted = true;
video.playsInline = true;
document.body.className = 'stage';
document.body.replaceChildren(canvas, video);
document.title = 'Kate – ' + t('screen');
const painter = new Painter(canvas);

let away = 0;
function draw() {
    let view = null;
    try {
        view = window.opener && !window.opener.closed ? window.opener.kate?.view() : null;
    } catch { /* the player is starting anew */ }
    if (view) {
        away = 0;
        follow(video, view);
        painter.paint(view, video);
    } else if (++away > 600) {
        window.close();                     // the player is gone
    }
    requestAnimationFrame(draw);
}

canvas.addEventListener('dblclick', () => {
    window.program.full();
});
let still = 0;
window.addEventListener('mousemove', () => {
    document.body.classList.add('moving');
    clearTimeout(still);
    still = setTimeout(() => document.body.classList.remove('moving'), 1500);
});
window.addEventListener('keydown', (event) => {
    if (event.key === ' ') {
        event.preventDefault();
        window.opener?.kate?.send({do: 'toggle'});
    } else if (event.key === 'Escape') {
        window.program.small();
    }
});
window.kateCanvas = canvas;
requestAnimationFrame(draw);
