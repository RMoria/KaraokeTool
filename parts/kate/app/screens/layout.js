// Kate: the windows in the page - moved with the lines between them (they
// light up under the mouse), changed places by dragging a title. Kept on
// this computer at once, and with the customer when asked; both can be
// taken away again.

import {el, kept} from './tools.js';

export const USUAL = {order: ['screen', 'search', 'queue', 'more'], middle: 0.5, left: 0.5, right: 0.6};

function sound(layout) {
    const order = Array.isArray(layout?.order) ? layout.order : [];
    if (order.length !== 4 || USUAL.order.some((name) => !order.includes(name))) {
        return null;
    }
    const share = (value, usual) => (value >= 0.1 && value <= 0.9 ? value : usual);
    return {order: [...order], middle: share(layout.middle, USUAL.middle), left: share(layout.left, USUAL.left), right: share(layout.right, USUAL.right)};
}

export class Layout {
    /** ``panels``: {name: element with a header}; ``customers()``: what the
     *  customer has kept. */
    constructor(panels, customers) {
        this.panels = panels;
        this.customers = customers;
        this.columns = [el('div.column'), el('div.column')];
        this.lines = {middle: this.line('middle', true), left: this.line('left', false), right: this.line('right', false)};
        this.box = el('main.panels', {}, this.columns[0], this.lines.middle, this.columns[1]);
        for (const [name, panel] of Object.entries(panels)) {
            this.movable(name, panel);
        }
        this.show();
    }

    get now() {
        return sound(kept.get('layout')) || sound(this.customers()) || sound(USUAL);
    }

    get here() {
        return Boolean(sound(kept.get('layout')));
    }

    keep(layout) {
        kept.set('layout', layout);
        this.show();
    }

    forget() {
        kept.set('layout', null);
        this.show();
    }

    show() {
        const {order, middle, left, right} = this.now;
        const places = [[order[0], this.lines.left, order[1]], [order[2], this.lines.right, order[3]]];
        places.forEach(([top, line, bottom], number) => {
            const column = this.columns[number];
            const wanted = [this.panels[top], line, this.panels[bottom]];
            if (wanted.some((item, place) => column.children[place] !== item)) {
                column.replaceChildren(...wanted);
            }
        });
        this.columns[0].style.flex = `${middle} 1 0`;
        this.columns[1].style.flex = `${1 - middle} 1 0`;
        for (const [number, share] of [[0, left], [2, right]]) {
            this.panels[order[number]].style.flex = `${share} 1 0`;
            this.panels[order[number + 1]].style.flex = `${1 - share} 1 0`;
        }
    }

    line(name, upright) {
        const line = el('div.split' + (upright ? '.upright' : ''), {role: 'separator', tabIndex: 0, 'aria-orientation': upright ? 'vertical' : 'horizontal'});
        const share = (event) => {
            const box = (upright ? this.box : line.parentElement).getBoundingClientRect();
            return upright ? (event.clientX - box.left) / box.width : (event.clientY - box.top) / box.height;
        };
        const set = (value) => this.keep({...this.now, [name]: Math.min(0.88, Math.max(0.12, value))});
        line.addEventListener('pointerdown', (event) => {
            line.setPointerCapture(event.pointerId);
            line.classList.add('held');
            event.preventDefault();
        });
        line.addEventListener('pointermove', (event) => line.hasPointerCapture(event.pointerId) && set(share(event)));
        line.addEventListener('lostpointercapture', () => line.classList.remove('held'));
        line.addEventListener('dblclick', () => set(USUAL[name]));
        line.addEventListener('keydown', (event) => {
            const by = {ArrowLeft: -0.02, ArrowUp: -0.02, ArrowRight: 0.02, ArrowDown: 0.02}[event.key];
            if (by) {
                event.preventDefault();
                set(this.now[name] + by);
            }
        });
        return line;
    }

    /** A window dragged by its title onto another: they change places. */
    movable(name, panel) {
        const title = panel.querySelector('header');
        const under = (event) => Object.keys(this.panels).find((other) => {
            const box = this.panels[other].getBoundingClientRect();
            return event.clientX >= box.left && event.clientX < box.right && event.clientY >= box.top && event.clientY < box.bottom;
        });
        const mark = (target) => {
            for (const [other, element] of Object.entries(this.panels)) {
                element.classList.toggle('target', other === target && other !== name);
            }
        };
        title.addEventListener('pointerdown', (event) => {
            if (event.target.closest('button, input, select, a')) {
                return;
            }
            title.setPointerCapture(event.pointerId);
        });
        title.addEventListener('pointermove', (event) => title.hasPointerCapture(event.pointerId) && mark(under(event)));
        title.addEventListener('pointerup', (event) => {
            if (!title.hasPointerCapture(event.pointerId)) {
                return;
            }
            const target = under(event);
            mark(null);
            if (target && target !== name) {
                const order = this.now.order.map((other) => (other === name ? target : other === target ? name : other));
                this.keep({...this.now, order});
            }
        });
    }
}
