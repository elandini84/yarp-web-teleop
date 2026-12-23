import {Socket} from "./socket.js";

const STALLED_MS = 4000;
const DRAG_PX = 8;
const SVG = "http://www.w3.org/2000/svg";

/** A video stream, with the clicks and the drags on it. */
export class View {
    /** `onPointer(message)` is called with the points in pixels of the image.
        `getButton(event)` tells which button to send, or null to ignore the event. */
    constructor(name, label, {canDrive, getButton, onPointer, onSize}) {
        this.name = name;
        this.label = label;
        this.root = document.querySelector(`[data-view="${name}"]`);
        this.canvas = this.root.querySelector("canvas");
        this.context = this.canvas.getContext("2d");
        this.marks = this.root.querySelector(".marks");
        this.lastFrame = 0;
        this.live = false;
        this.onSize = onSize;
        this.setState();

        this.socket = new Socket("/video/" + name, {
            message: (data) => this.receive(data),
            close: () => { this.live = false; this.setState(); },
        });
        setInterval(() => this.setState(), 1000);
        this.handlePointer(canDrive, getButton, onPointer);
    }

    get ratio() {
        return this.canvas.width / this.canvas.height;
    }

    async receive(data) {
        if (!(data instanceof ArrayBuffer)) {
            this.live = data.live;
            this.setState();
            return;
        }
        try {
            const image = await createImageBitmap(new Blob([data]));
            if (image.width !== this.canvas.width || image.height !== this.canvas.height) {
                this.canvas.width = image.width;
                this.canvas.height = image.height;
                this.onSize();
            }
            this.context.drawImage(image, 0, 0);
            image.close();
            this.lastFrame = performance.now();
            this.setState();
        } catch (e) {
            console.warn("Cannot show a frame of " + this.name, e);
        } finally {
            this.socket.send({shown: true});
        }
    }

    setState() {
        const fresh = this.lastFrame && performance.now() - this.lastFrame < STALLED_MS;
        const ok = this.live && fresh;
        this.root.classList.toggle("lost", !ok);
        const age = Math.round((performance.now() - this.lastFrame) / 1000);
        const text = ok ? "" : (this.lastFrame
            ? `${this.label} frozen: last image ${age} s ago`
            : `Waiting for the ${this.label.toLowerCase()}`);
        const state = this.root.querySelector(".view-state");
        if (state.textContent !== text) {
            state.textContent = text;
        }
        this.root.querySelector(".live").textContent = ok ? "live" : "not live";
        this.usable = ok;
    }

    /** Position of the event in the image, or null if it is outside. */
    imagePoint(e, clamp = false) {
        const box = this.canvas.getBoundingClientRect();
        const scale = Math.min(box.width / this.canvas.width, box.height / this.canvas.height);
        let x = (e.clientX - box.left - (box.width - this.canvas.width * scale) / 2) / scale;
        let y = (e.clientY - box.top - (box.height - this.canvas.height * scale) / 2) / scale;
        if (clamp) {
            x = Math.min(Math.max(x, 0), this.canvas.width - 1);
            y = Math.min(Math.max(y, 0), this.canvas.height - 1);
        } else if (x < 0 || y < 0 || x >= this.canvas.width || y >= this.canvas.height) {
            return null;
        }
        return {x: Math.floor(x), y: Math.floor(y)};
    }

    handlePointer(canDrive, getButton, onPointer) {
        let press = null;
        const cancel = () => { press = null; this.marks.replaceChildren(); };

        this.canvas.addEventListener("contextmenu", (e) => e.preventDefault());
        this.canvas.addEventListener("pointerdown", (e) => {
            if (press || !e.isPrimary) {
                return;
            }
            const button = getButton(e);
            const start = this.imagePoint(e);
            if (!button || !start || !this.usable || !canDrive()) {
                return;
            }
            this.canvas.setPointerCapture(e.pointerId);
            press = {button, start, x: e.clientX, y: e.clientY, dragged: false};
        });
        this.canvas.addEventListener("pointermove", (e) => {
            if (!press || !e.isPrimary) {
                return;
            }
            press.dragged ||= Math.hypot(e.clientX - press.x, e.clientY - press.y) >= DRAG_PX;
            if (press.dragged) {
                const from = this.local(press.x, press.y);
                const to = this.local(e.clientX, e.clientY);
                this.marks.replaceChildren(
                    shape("circle", {cx: from.x, cy: from.y, r: 6, class: "start"}),
                    shape("line", {x1: from.x, y1: from.y, x2: to.x, y2: to.y}));
            }
        });
        this.canvas.addEventListener("pointerup", (e) => {
            if (!press || !e.isPrimary) {
                return;
            }
            const {button, start, dragged, x, y} = press;
            cancel();
            const message = {type: "pointer", target: this.name, button, ...start};
            if (dragged) {
                const end = this.imagePoint(e, true);
                message.x_end = end.x;
                message.y_end = end.y;
            }
            if (onPointer(message) && !dragged) {
                const at = this.local(x, y);
                this.marks.replaceChildren(shape("circle", {cx: at.x, cy: at.y, r: 12, class: "click"}));
                setTimeout(() => { if (!press) { this.marks.replaceChildren(); } }, 800);
            }
        });
        this.canvas.addEventListener("pointercancel", cancel);
        window.addEventListener("blur", cancel);
        document.addEventListener("keydown", (e) => { if (e.key === "Escape") { cancel(); } });
    }

    local(x, y) {
        const box = this.marks.getBoundingClientRect();
        return {x: x - box.left, y: y - box.top};
    }
}

function shape(name, attributes) {
    const element = document.createElementNS(SVG, name);
    for (const [key, value] of Object.entries(attributes)) {
        element.setAttribute(key, value);
    }
    return element;
}
