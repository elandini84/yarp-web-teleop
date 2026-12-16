import {hold} from "./hold.js";

const REPEAT_MS = 100;      // the server stops the robot after 300 ms without commands

const KEYS = {
    w: ["forward", 1], arrowup: ["forward", 1],
    a: ["left", 1], arrowleft: ["left", 1], q: ["left", 0.5],
    d: ["right", 1], arrowright: ["right", 1], e: ["right", 0.5],
};

/** Direction buttons, keyboard and speed. */
export class Drive {
    constructor(send, canDrive) {
        this.send = send;
        this.canDrive = canDrive;
        this.held = new Map();      // what is pressed -> [direction, scale]
        this.timer = null;

        this.speed = document.getElementById("speed");
        const value = document.getElementById("speedValue");
        this.speed.addEventListener("input", () => { value.textContent = this.speed.value + "%"; });

        this.buttons = [...document.querySelectorAll("[data-drive]")];
        for (const button of this.buttons) {
            const direction = button.dataset.drive;
            hold(button, () => this.press("button-" + direction, [direction, 1]),
                 () => this.release("button-" + direction));
        }

        document.addEventListener("keydown", (e) => this.keyDown(e));
        document.addEventListener("keyup", (e) => this.release(e.key.toLowerCase()));
        window.addEventListener("blur", () => this.releaseAll());
        document.addEventListener("visibilitychange", () => this.releaseAll());
    }

    keyDown(e) {
        const key = e.key.toLowerCase();
        if (!(key in KEYS) || e.ctrlKey || e.altKey || e.metaKey) {
            return;
        }
        const input = e.target.closest("input, select, textarea");
        const usesArrows = input && ["range", "radio"].includes(input.type);
        if (input && !(usesArrows && !key.startsWith("arrow"))) {
            return;
        }
        e.preventDefault();
        if (!e.repeat) {
            this.press(key, KEYS[key]);
        }
    }

    press(source, command) {
        if (!this.canDrive()) {
            return;
        }
        this.held.set(source, command);
        this.update();
        this.timer ??= setInterval(() => this.sendVelocity(), REPEAT_MS);
    }

    release(source) {
        if (this.held.delete(source)) {
            this.update();
        }
    }

    releaseAll() {
        if (this.held.size) {
            this.held.clear();
            this.update();
        }
    }

    update() {
        this.sendVelocity();
        if (!this.held.size) {
            clearInterval(this.timer);
            this.timer = null;
        }
        const directions = [...this.held.values()].map(([direction]) => direction);
        for (const button of this.buttons) {
            button.classList.toggle("active", directions.includes(button.dataset.drive));
        }
    }

    sendVelocity() {
        const velocity = {left: 0, right: 0, forward: 0};
        for (const [direction, scale] of this.held.values()) {
            velocity[direction] = Math.max(velocity[direction], Math.round(this.speed.value * scale));
        }
        if (velocity.left && velocity.right) {
            velocity.left = velocity.right = 0;
        }
        this.send({type: "drive", ...velocity});
    }
}
