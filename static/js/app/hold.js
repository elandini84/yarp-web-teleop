/** Calls start when the button is pressed, with a pointer or the keyboard, and stop when it is
    released. The release is received even if it happens outside the button. */
export function hold(button, start, stop) {
    button.addEventListener("pointerdown", (e) => {
        if (e.button === 0 && !button.disabled) {
            button.setPointerCapture(e.pointerId);
            start();
        }
    });
    for (const name of ["pointerup", "pointercancel", "lostpointercapture", "blur"]) {
        button.addEventListener(name, stop);
    }
    button.addEventListener("keydown", (e) => {
        if ((e.key === " " || e.key === "Enter") && !e.repeat) {
            start();
        }
    });
    button.addEventListener("keyup", (e) => {
        if (e.key === " " || e.key === "Enter") {
            stop();
        }
    });
    button.addEventListener("contextmenu", (e) => e.preventDefault());
}
