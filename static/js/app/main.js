import {Microphone, Speaker} from "./audio.js";
import {Drive} from "./drive.js";
import {Socket, checkLogin} from "./socket.js";
import {View} from "./view.js";

const $ = (id) => document.getElementById(id);
const audioBuffer = Number(document.querySelector("[data-audio-buffer]").dataset.audioBuffer);

let driving = false;
let toastTimer = null;

function toast(text) {
    clearTimeout(toastTimer);
    $("toast").textContent = text;
    $("toast").hidden = false;
    toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4000);
}

function canDrive() {
    if (!driving) {
        toast("You are only watching. Take control to drive.");
    }
    return driving;
}

/* ---- control ---- */

const control = new Socket("/control", {
    message: (message) => {
        if (message.type === "state") {
            showDriver(message.driving, message.driver);
        } else {
            toast(message.message);
        }
    },
    close: () => {
        showDriver(false, null);
        $("driverStatus").textContent = "Disconnected. Reconnecting…";
        $("takeControl").hidden = true;
        checkLogin();
    },
});

function showDriver(isDriving, driver) {
    driving = isDriving;
    if (!driving) {
        drive.releaseAll();
        microphone.stop();
    }
    document.body.classList.toggle("driving", driving);
    $("driverStatus").textContent = driving ? "You are driving"
        : driver ? `${driver} is driving` : "Nobody is driving";
    $("driverDot").className = "dot " + (driving ? "ok" : driver ? "warn" : "");
    $("takeControl").hidden = driving;
    $("releaseControl").hidden = !driving;
}

$("takeControl").addEventListener("click", () => control.send({type: "take_control"}));
$("releaseControl").addEventListener("click", () => control.send({type: "release_control"}));

const drive = new Drive((message) => control.send(message), canDrive);

function stop() {
    drive.releaseAll();
    toast(control.send({type: "stop"}) ? "STOP sent" : "Not connected: STOP was not sent");
}

// On press, not on release: it must be as fast as possible
$("stop").addEventListener("pointerdown", stop);
$("stop").addEventListener("click", (e) => { if (e.detail === 0) { stop(); } });
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !e.repeat) {
        stop();
    }
});

/* ---- camera and map ---- */

const views = $("views").querySelector(".views-grid");

function cameraButton(e) {
    if (e.button === 2) {
        return "right";
    }
    return e.button === 0 ? document.querySelector("[name=cameraMode]:checked").value : null;
}

const common = {canDrive, onPointer: (message) => control.send(message), onSize: () => arrange()};
const camera = new View("camera", "Camera", {...common, getButton: cameraButton});
const map = new View("map", "Map", {...common, getButton: (e) => e.button === 0 ? "left" : null});
let main = camera;

function arrange() {
    const side = main === camera ? map : camera;
    main.root.classList.add("main");
    side.root.classList.remove("main");
    views.style.setProperty("--main-ratio", main.ratio);
    views.style.setProperty("--side-ratio", side.ratio);
}

for (const view of [camera, map]) {
    view.root.querySelector(".swap").addEventListener("click", () => {
        main = view;
        arrange();
    });
}
arrange();

/* ---- audio, help and settings ---- */

const microphone = new Microphone(audioBuffer, canDrive, toast);
new Speaker(toast);

// Not modal, so that STOP can still be pressed
$("openHelp").addEventListener("click", () => $("help").open ? $("help").close() : $("help").show());
$("theme").value = localStorage.getItem("theme") || "auto";
$("theme").addEventListener("change", (e) => window.setTheme(e.target.value));
