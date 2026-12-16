let positionY = -1
let positionX = -1
let drag = false;
let pressed = false;
let resized = false;
let righty = false;
let velMsgTimeRes = 100;
let control = null;
let driving = false;
let driveTimer = null;
let driveSource = null;
const LEFT_BTN = 0;
const RIGHT_BTN = 2;
const ROBOT = "camera_img";
const MAP = "map_img";
const LIGHTCOL = "#b7d5e1";
const DARKCOL = "#3b7991";

function convertMousePos(x,y,elem){
    var conversionX = elem.prop("naturalWidth")/elem.width();
    var conversionY = elem.prop("naturalHeight")/elem.height();
    return {"x": Math.round(x*conversionX),
            "y": Math.round(y*conversionY)};
}

function updateMousePos(isRobot,btnPressed) {
    pressed = false;
    drag = false;
    $(".stream-img").css("cursor","auto");

    if (!isRobot && btnPressed===2){
        //resizeMap();
        return;
    }

    sendPointer(isRobot, btnPressed, {"x":positionX, "y":positionY});
}

function manageDrag(e,elem) {
    pressed = false;
    drag = false;
    $(".stream-img").css("cursor","auto");
    var posX = elem.offset().left
    var posY = elem.offset().top;
    var cursorX = e.pageX - posX;
    var cursorY = e.pageY - posY;
    var cursors = convertMousePos(cursorX,cursorY,elem);
    var diffX = Math.abs(positionX - cursors.x);
    var diffY = Math.abs(positionY - cursors.y);
    if (diffX < 5 && diffY < 5)
    {
        updateMousePos(elem.prop("id")===ROBOT,e.button);
    }
    else
    {
        sendPointer(elem.prop("id")===ROBOT, e.button,
                    {"x":positionX, "y":positionY, "x_end":cursors.x, "y_end":cursors.y});
    }
}

function simpleDown(e,elem) {
    drag = false;
    pressed = true;
    if (e.button===2) {
        if (elem.prop("id")==="camera_img") {
            elem.css("cursor", "url(static/images/eye_pointer_36_green.png) 18 18,auto");
            righty = true;
        }
    }
    else{
        $(".stream-img").css("cursor","url(static/images/click_pointer_36_green.png) 18 0,auto");
        righty = false;
    }
    console.log("simpleDown "+e.button+" called from: "+elem.prop("id"));
    var posX = elem.offset().left
    var posY = elem.offset().top;
    var fakeX = e.pageX - posX;
    var fakeY = e.pageY - posY;
    var position = convertMousePos(fakeX,fakeY,elem);
    positionX = position.x;
    positionY = position.y;
}

function init() {

    resizeMap(false);
    $(".stream-img").on("load", () => resizeMap(false));
    updateStreams();
    connectControl();
    initDriving();
    var camera = $("#camera_img");
    var map = $("#map_img");
    camera.on("dragstart",function() { return false; });
    camera.on("contextmenu",function() { return false; });
    map.on("dragstart",function() { return false; });
    map.on("contextmenu",function() { return false; });

    camera.mousedown((e) => simpleDown(e,camera));
    camera.mousemove((e) => manageDragging(e, true));
    camera.mouseup((e) => pointerUp(e,camera,true));

    map.mousedown((e) => simpleDown(e,map));
    map.mousemove((e) => manageDragging(e, false));
    map.mouseup((e) => pointerUp(e,map,false));
    // Released outside the images: forget the click
    $(document).mouseup(() => { pressed = false; drag = false; });
}

function pointerUp(e,elem,isRobot) {
    if (!pressed) {
        return;
    }
    if (drag) {
        manageDrag(e,elem);
    }
    else {
        updateMousePos(isRobot,e.button);
    }
}

function sendPointer(isRobot,btnPressed,points) {
    if (btnPressed !== LEFT_BTN && !(isRobot && btnPressed === RIGHT_BTN)) {
        return;
    }
    sendControl(Object.assign({"type": "pointer",
                               "target": isRobot ? "camera" : "map",
                               "button": btnPressed === RIGHT_BTN ? "right" : "left"}, points));
}

/* VIDEO STREAMS */

function updateStreams() {
    fetch("/streams").then((r) => r.ok ? r.json() : {}).catch(() => ({})).then((urls) => {
        let missing = false;
        for (const [name, id] of [["camera", ROBOT], ["map", MAP]]) {
            const img = document.getElementById(id);
            if (urls[name] && img.getAttribute("src") !== urls[name]) {
                img.src = urls[name];
            }
            missing = missing || !urls[name];
        }
        if (missing) {
            setTimeout(updateStreams, 3000);
        }
    });
}

/* CONTROL CONNECTION */

function connectControl() {
    control = new WebSocket(wsType+window.location.host+"/control");
    control.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "state") {
            showDriver(msg.driving, msg.driver);
        }
        else {
            document.getElementById("driverStatus").textContent = msg.message;
        }
    };
    control.onclose = () => {
        showDriver(false, null);
        document.getElementById("driverStatus").textContent = "Connection lost. Reconnecting...";
        document.getElementById("takeControlBtn").hidden = true;
        setTimeout(connectControl, 2000);
    };
}

function sendControl(msg) {
    if (control && control.readyState === WebSocket.OPEN) {
        control.send(JSON.stringify(msg));
    }
}

function showDriver(isDriving,driver) {
    driving = isDriving;
    if (!driving) {
        stopDriving();
    }
    document.getElementById("driverStatus").textContent =
        driving ? "You are driving" : (driver ? driver + " is driving" : "Nobody is driving");
    document.getElementById("takeControlBtn").hidden = driving;
}

/* DRIVING: the command is repeated while the button or the key is held. The server stops
   the robot if the commands stop arriving. */

const KEYS = {"a": [100,0,0], "q": [50,0,0], "w": [0,0,50], "e": [0,50,0], "d": [0,100,0]};

function startDriving(source,velocity) {
    stopDriving();
    if (!driving) {
        return;
    }
    const send = () => sendControl({"type": "drive",
                                    "left": velocity[0],
                                    "right": velocity[1],
                                    "forward": velocity[2]});
    driveSource = source;
    send();
    driveTimer = setInterval(send, velMsgTimeRes);
}

function stopDriving(source) {
    if (driveTimer === null || (source !== undefined && source !== driveSource)) {
        return;
    }
    clearInterval(driveTimer);
    driveTimer = null;
    driveSource = null;
    sendControl({"type": "drive", "left": 0, "right": 0, "forward": 0});
}

function emergencyStop() {
    stopDriving();
    sendControl({"type": "stop"});
}

function initDriving() {
    for (const btn of document.querySelectorAll("[data-drive]")) {
        const velocity = btn.dataset.drive.split(",").map(Number);
        btn.addEventListener("pointerdown", (e) => {
            if (e.button !== 0) {
                return;
            }
            // The release arrives here even if it happens outside the button
            btn.setPointerCapture(e.pointerId);
            startDriving(btn.id, velocity);
        });
        for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) {
            btn.addEventListener(name, () => stopDriving(btn.id));
        }
        btn.addEventListener("contextmenu", (e) => e.preventDefault());
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            emergencyStop();
            return;
        }
        const key = e.key.toLowerCase();
        if (e.repeat || e.ctrlKey || e.altKey || e.metaKey || !(key in KEYS)
            || e.target.closest("input, textarea, select")) {
            return;
        }
        startDriving(key, KEYS[key]);
    });
    document.addEventListener("keyup", (e) => stopDriving(e.key.toLowerCase()));
    window.addEventListener("blur", () => stopDriving());
    document.addEventListener("visibilitychange", () => stopDriving());
}

function manageDragging(e,isRobot){
    if(pressed) {
        drag = true;
        if (righty) {
            if (isRobot)
                $(".stream-img").css("cursor", "url(static/images/eye_pointer_36_red.png) 18 18,auto");
        } else {
            if (isRobot) {
                $(".stream-img").css("cursor", "url(static/images/rotat_pointer_36_red.png) 18 18,auto");
            }
            else{
                $(".stream-img").css("cursor", "url(static/images/place_red_36dp.png) 18 18,auto");
            }
        }
    }
}

function resizeMap(onResize){
    var height = (window.innerHeight > 0) ? window.innerHeight : screen.height;
    var map = $("#map_img");
    var tall = map.prop("naturalWidth") < map.prop("naturalHeight");
    var wider = map.prop("naturalHeight") < map.prop("naturalWidth");
    var widerer = (map.prop("naturalWidth")/map.prop("naturalHeight")) > 1.3;
    console.log("On resize " + onResize + " wider: " + wider + " widerer: " + widerer);

    var width = (window.innerWidth > 0) ? window.innerWidth : screen.width;
    var map_card = $("#map_card");
    var spacer = $("#main-spacer");
    var camera = $("#camera_img");
    var camera_card = $("#camera_card");
    var user_card = $("#user-controls-gridLO");
    var padding = $("#mainGrid").css("padding");
    if (width > 1000 && !(wider && widerer)) {
        /* MANAGING MAP SIZE */
        map_card.css("height",(height - $("#main_header").height()*3));
        map.height(map_card.height() - $("#map_card_title").height());
        map_card.width(map.height() * (map.prop("naturalWidth") / map.prop("naturalHeight")));
        map.width(map_card.width());

        /*console.log("Checking screen height: " + screen.width);
        console.log("Checking height: " + height);
        console.log("Checking width: " + width);
        console.log("Checking header: " + $("#main_header").height());
        console.log("Checking height map_card: " + map_card.height());
        console.log("Checking height map: " + map.height());*/

        /* ADAPTING CAMERA COLUMN TO MAP SIZE */
        user_card.css("height",100);
        user_card.css("max-height",100);
        camera_card.height(map_card.height() - user_card.height() - padding);
        camera.height(camera.width() * (camera.prop("naturalHeight") / camera.prop("naturalWidth")));
        if (camera.height() !== (camera_card.height()-$("#camera_card_title").height())){
            camera.height(camera_card.height()-$("#camera_card_title").height()-20);
        }
        camera_card.width(camera.height() * (camera.prop("naturalWidth") / camera.prop("naturalHeight")));
        camera.width(camera_card.width());
        /*console.log("Checking max width camera: " + camera.css("max-width"));
        console.log("Checking height camera_card: " + camera_card.height());
        console.log("Checking height camera: " + camera.height());
        console.log("Checking width camera_card: " + camera_card.width());
        console.log("Checking width camera: " + camera.width());
        console.log("Checking height user_card: " + user_card.height());*/
        user_card.width(camera.width()-20);

        spacer.width(width - camera_card.width() - map_card.width() - padding*2);
    }
    else{
        map_card.width('auto');
        map_card.height('auto')
        map.width('auto');
        map.height('auto');
        camera_card.css("width",'auto');
        camera_card.height('auto')
        camera.css("width",'auto');
        camera.height('auto');
        user_card.width('auto');
        user_card.height('auto');
    }
}

function clickedAudio(){
    var instructionBtn = $("#instructionBtn");
    var audioBtn = $("#audioBtn");
    var rotateBtn = $("#rotateBtn");

    instructionBtn.css("color",DARKCOL);
    audioBtn.css("color",LIGHTCOL);
    rotateBtn.css("color",DARKCOL);
    instructionBtn.css("background-color",LIGHTCOL);
    audioBtn.css("background-color",DARKCOL);
    rotateBtn.css("background-color",LIGHTCOL);

    $("#audio_card").css("visibility","visible");
    $("#instructionCard").css("visibility","hidden");
    $("#rotate_card").css("visibility","hidden");

    console.log("Audio tab opened");
    openMicrophone();
    console.log("Microphone opened");
}

function clickedRotate(){
    closeMicrophone();

    var instructionBtn = $("#instructionBtn");
    var audioBtn = $("#audioBtn");
    var rotateBtn = $("#rotateBtn");

    instructionBtn.css("color",DARKCOL);
    audioBtn.css("color",DARKCOL);
    rotateBtn.css("color",LIGHTCOL);
    instructionBtn.css("background-color",LIGHTCOL);
    audioBtn.css("background-color",LIGHTCOL);
    rotateBtn.css("background-color",DARKCOL);

    $("#audio_card").css("visibility","hidden");
    $("#instructionCard").css("visibility","hidden");
    $("#rotate_card").css("visibility","visible");
}

function clickedInstruction(){
    closeMicrophone();

    var instructionBtn = $("#instructionBtn");
    var audioBtn = $("#audioBtn");
    var rotateBtn = $("#rotateBtn");

    instructionBtn.css("color",LIGHTCOL);
    audioBtn.css("color",DARKCOL);
    rotateBtn.css("color",DARKCOL);
    instructionBtn.css("background-color",DARKCOL);
    audioBtn.css("background-color",LIGHTCOL);
    rotateBtn.css("background-color",LIGHTCOL);

    $("#audio_card").css("visibility","hidden");
    $("#instructionCard").css("visibility","visible");
    $("#rotate_card").css("visibility","hidden");
}

function windowResized(){
    location.reload();
    resizeMap(true);
}
