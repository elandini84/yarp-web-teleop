import {hold} from "./hold.js";
import {Socket} from "./socket.js";

const MAX_DELAY = 1;        // seconds of audio waiting to be played before skipping some

/** From the microphone to the robot: the first click turns it on, then hold to talk. */
export class Microphone {
    constructor(bufferLength, canDrive, toast) {
        this.button = document.getElementById("talk");
        this.label = document.getElementById("talkLabel");
        this.bufferLength = bufferLength;
        this.toast = toast;
        this.ready = false;
        this.talking = false;
        this.socket = new Socket("/wsa", {close: () => this.stop()});

        this.button.addEventListener("click", () => { if (!this.ready) { this.turnOn(); } });
        hold(this.button, () => { if (this.ready && canDrive()) { this.start(); } }, () => this.stop());
        window.addEventListener("blur", () => this.stop());
    }

    async turnOn() {
        if (!navigator.mediaDevices) {
            this.toast("The browser allows the microphone only over HTTPS");
            return;
        }
        this.button.disabled = true;
        try {
            const stream = await navigator.mediaDevices.getUserMedia({audio: true});
            const context = new AudioContext();
            await context.audioWorklet.addModule("/static/js/downsampling-processor.js");
            const node = new AudioWorkletNode(context, "downsampling-processor",
                                              {processorOptions: {bufferLength: this.bufferLength}});
            node.port.onmessage = (e) => { if (this.talking) { this.socket.send(e.data); } };
            context.createMediaStreamSource(stream).connect(node).connect(context.destination);
            await context.resume();
            this.ready = true;
            this.label.textContent = "Hold to talk";
        } catch (e) {
            this.toast(e.name === "NotAllowedError" ? "The browser did not allow the microphone"
                                                    : "Cannot use the microphone: " + e.message);
        } finally {
            this.button.disabled = false;
        }
    }

    start() {
        this.talking = true;
        this.button.classList.add("active");
        this.label.textContent = "Talking…";
    }

    stop() {
        if (this.talking) {
            this.talking = false;
            this.button.classList.remove("active");
            this.label.textContent = "Hold to talk";
            this.socket.send({end: true});
        }
    }
}

/** From the robot to the speakers. */
export class Speaker {
    constructor(toast) {
        this.button = document.getElementById("listen");
        this.label = document.getElementById("listenLabel");
        this.source = document.getElementById("audioSource");
        this.context = null;
        this.format = null;
        this.next = 0;
        this.socket = new Socket("/wsc", {
            open: () => { if (this.context) { this.request(true); } },
            message: (data) => {
                if (data instanceof ArrayBuffer) {
                    this.play(data);
                } else if (data.type === "format") {
                    this.format = data;
                } else {
                    toast(data.message);
                }
            },
        });
        this.button.addEventListener("click", () => this.toggle());
        this.source.addEventListener("change", () => { if (this.context) { this.request(true); } });
    }

    request(play) {
        this.socket.send({play, audioPort: this.source.value.trim()});
    }

    toggle() {
        if (this.context) {
            this.context.close();
            this.context = null;
        } else {
            this.context = new AudioContext();
            this.next = 0;
        }
        const on = this.context !== null;
        this.request(on);
        this.button.setAttribute("aria-pressed", on);
        this.label.textContent = on ? "Listening" : "Listen";
    }

    play(data) {
        if (!this.context || !this.format) {
            return;
        }
        const {samples, channels, frequency} = this.format;
        const input = new Int16Array(data);
        const buffer = this.context.createBuffer(channels, samples, frequency);
        for (let channel = 0; channel < channels; channel++) {
            const output = buffer.getChannelData(channel);
            for (let i = 0; i < samples; i++) {
                output[i] = input[channel * samples + i] / 32768;
            }
        }
        // One after the other, with a small margin for the irregular arrivals
        const now = this.context.currentTime;
        if (this.next < now) {
            this.next = now + 0.05;
        } else if (this.next > now + MAX_DELAY + buffer.duration) {
            return;
        }
        const source = this.context.createBufferSource();
        source.buffer = buffer;
        source.connect(this.context.destination);
        source.start(this.next);
        this.next += buffer.duration;
    }
}
