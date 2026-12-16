const RETRY_MS = 2000;

/** A WebSocket that reconnects by itself. `handlers` can have open, message and close. */
export class Socket {
    constructor(path, handlers) {
        this.url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + path;
        this.handlers = handlers;
        this.connect();
    }

    connect() {
        this.ws = new WebSocket(this.url);
        this.ws.binaryType = "arraybuffer";
        this.ws.onopen = () => this.handlers.open?.();
        this.ws.onmessage = (event) => this.handlers.message?.(
            typeof event.data === "string" ? JSON.parse(event.data) : event.data);
        this.ws.onclose = () => {
            this.handlers.close?.();
            setTimeout(() => this.connect(), RETRY_MS);
        };
    }

    send(data) {
        if (this.ws.readyState !== WebSocket.OPEN) {
            return false;
        }
        this.ws.send(data instanceof ArrayBuffer ? data : JSON.stringify(data));
        return true;
    }
}

/** After a restart of the server the login is not valid any more. */
export async function checkLogin() {
    const answer = await fetch("/auth", {cache: "no-store"}).catch(() => null);
    if (answer?.status === 401) {
        location.href = "/login";
    }
}
