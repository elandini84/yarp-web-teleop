# yarp-web-teleop

Drive a YARP robot from a web browser, on a computer or a phone. The page shows the camera and the navigation map, sends the robot where you click, moves the base and the head, and carries the voice in both directions.

## Requirements

- YARP 4.1 with the Python bindings. All the YARP programs connected to it must be 4.1 too.
- Python 3.9 or later with `tornado` (6.2 or later) and `numpy`
- `openssl`, to create the HTTPS certificate
- On the robot side: `freeFloorViewer` and `navigationGUI` from the [navigation](https://github.com/robotology/navigation) repository, and the YARP audio devices for the voice

## Try it without a robot

There are two ways: only the page, or the page with all its YARP connections.

### Only the page

YARP is not needed:

```bash
python3 server.py --no_yarp --no_ssl
```

Open <http://localhost:16001>. The images are fixed, and the commands are printed in the terminal. [Register](#first-user) the first time.

### With a fake robot

`app/fakeRobot` contains a robot made of YARP fake devices. On top of it run the same programs as on R1, so the page talks to `freeFloorViewer` and `navigationGUI` as it does on the robot, and the robot answers:

- The map is a small flat with two rooms. A click on the map plans a path and the robot follows it, through the door if needed.
- The camera is a fixed color gradient. The green band is the floor that `freeFloorViewer` sees as free: a click on it sends the robot there.
- The drive buttons move the robot, and the map shows it moving.
- The microphone of the robot sends a quiet 440 Hz tone. The speaker accepts the voice of the driver and discards it.

| Program | Role |
|---|---|
| `yarprobotinterface --config fakeRobot.xml` | The hardware: depth camera, head, wheels, laser, speaker, microphone, frame server. All fake devices |
| `baseControl2` | Turns the velocity commands into wheel commands |
| `fakeRobotState.py` | Odometry from the wheels, and the frames of the robot and of the camera |
| `yarprobotinterface --config navigation.xml` | The map, and `odomLocalizer`, which follows the odometry |
| `yarpdev ... robotPathPlannerDev` | Plans the paths and drives the robot along them, with `robotGotoDev` |
| `freeFloorViewer`, `navigationGUI` | The camera and map images for the page |

Needed besides the [requirements](#requirements): YARP 4.1 with its Python bindings, and the [navigation](https://github.com/robotology/navigation) repository built against it, with its `share/navigation` folder in `YARP_DATA_DIRS`. It provides `baseControl2`, `freeFloorViewer`, `navigationGUI` and the plugins `odomLocalizer`, `robotPathPlannerDev`, `robotGotoDev` and `joy2vel`.

```bash
export WEB_TELEOP_SOURCE_DIR=$PWD
yarpserver
```

In another terminal, with the same variable, start `yarpmanager`. Open `app/webserver/scripts/webTeleopTest.xml` and run all the modules: each one waits for the ports it needs. Then refresh the status of the connections, connect them all, and open <http://localhost:16001>. The configuration of each program is in `app/fakeRobot`, with comments.

Some things to know:

- The fake robot uses the port names of the real one. Use a name server of your own, or the real robot and the fake one could take each other's ports.
- The head does not move: `fakeMotionControl` never reports a movement as finished, so `freeFloorViewer` stops the head instead of moving it.
- The robot starts at the origin of the map every time `fakeRobotState.py` and the localization restart.
- In `yarpmanager-console`, `connect` without a number never connects, because of a bug in YARP. Use `connect 0` to `connect 6`.

## Run it with a robot

```bash
python3 server.py --camera_name /freeFloorViewer/floorEnhanced:o --map_name /navigationGui/map:o
```

Open `https://<server>:16001`. The browser warns about the certificate, because it is self-signed: accept it, or use [your own](#https). Then connect the ports listed [below](#yarp-ports), or use the yarpmanager applications, which do everything.

### First user

1. On the first start the server creates an admin key. Its location is printed at startup; by default it is `~/.local/share/yarp-web-teleop/admin_key`.
2. Open the page, choose **Register**, and give a user name, a password of at least 8 characters and the admin key.

To change the admin key, write a new one in the file and restart the server.

### yarpmanager

Set `WEB_TELEOP_SOURCE_DIR` to the folder of this repository before starting yarpmanager, then install the applications:

```bash
cmake -S . -B build && cmake --build build
```

Add `build/share/yarp-web-teleop` to `YARP_DATA_DIRS`, or run `cmake --install build`.

| Application | What it starts |
|---|---|
| `web_teleop_server` | The server and its connections |
| `web_teleop_server_DISTRIBUTED` | The same on the node `console1`, without audio |
| `traefik_for_webgui_teleop` | The server behind a traefik proxy |
| `web_teleop_test` | The server with the [fake robot](#with-a-fake-robot), on this computer |
| `web_teleop_complete_*` | The server together with the robot or simulator applications |

`web_teleop_server` has these parameters, which another application can set with `<app-param>`:

| Parameter | Default |
|---|---|
| `workdir` | `$ENV{WEB_TELEOP_SOURCE_DIR}` |
| `node` | `console` |
| `camera` | `/freeFloorViewer/floorEnhanced:o` |
| `map` | `/navigationGui/map:o` |
| `options` | `--server_port 16001` |
| `speaker` | `/audioPlayerWrapper/audio:i` |
| `recorder` | `/audioRecorder_nws/audio:o` |

`$ENV{}` is read on the machine where yarpmanager runs. If the server runs on another machine with a different path, set `workdir`:

```xml
<application>
   <name>web_teleop_server</name>
   <prefix></prefix>
   <app-param name="workdir">/home/user1/yarp-web-teleop</app-param>
</application>
```

## Using it

**Help and settings** in the page explains the controls. The main rules:

- One person drives, the others watch. Control can be taken when nobody has it, or when the driver has done nothing for 60 seconds.
- Everybody can press **STOP** (or `Esc`). It cancels the navigation and stops the base.
- The base stops when the button is released, when the page loses the focus or the connection, and after 300 ms without commands.

STOP travels over the network like any other command. **It does not replace the emergency button of the robot.**

## Options

| Option | Meaning | Default |
|---|---|---|
| `--camera_name`, `--map_name` | YARP ports with the images | |
| `--camera_host`, `--camera_port`, `--map_host`, `--map_port` | Address of the images, instead of the name. `--map_host` defaults to the camera host | |
| `--server_port` | Port of the web page | 16001 |
| `--data_path` | Folder with users, keys and certificate | `~/.local/share/yarp-web-teleop` |
| `--no_ssl` | HTTP instead of HTTPS | |
| `--certificates_path`, `--certificates_name` | Your own certificate: `<path>/<name>.crt` and `.key` | created in the data folder |
| `--traefik` | Behind a proxy that takes care of HTTPS | |
| `--audio_name` | Port with the robot audio | chosen in the page |
| `--audioBufLen` | Samples in each microphone message | 640 |
| `--record_mic` | Folder where the microphone is recorded | not recorded |
| `--nav_click_port`, `--head_click_port`, `--map_click_port`, `--mic_port` | Names of the ports opened by the server | see below |
| `--simulate` | Fixed images, but the YARP ports are opened | |
| `--no_yarp` | Fixed images and no YARP at all | |

### HTTPS

Browsers allow the microphone only over HTTPS, or on `localhost`. With `--no_ssl` the passwords also travel in clear, so use it only for tests.

With `--traefik` the server trusts the proxy headers. Make sure that only the proxy can reach its port.

## YARP ports

| Port | Content | Connect to |
|---|---|---|
| `/webview/navClick:o` | Camera clicks (`x y`), turns (`x1 y1 x2 y2`), velocity (`base left right forward 0`, percent) | `/freeFloorViewer/clicked_pos:i` |
| `/webview/headClick:o` | Head: center (`x y`) or move (`x1 y1 x2 y2`) | `/freeFloorViewer/clicked_head:i` |
| `/webview/mapClick:o` | Map: destination (`x y`), or destination and direction (`x1 y1 x2 y2`) | `/navigationGui/yarpviewTarget:i` |
| `/webview/microphone:o` | Voice of the driver, 16 kHz mono | `/audioPlayerWrapper/audio:i` |
| `/webAudio:i` | Sounds from the robot | `/audioRecorder_nws/audio:o` |

The images are read directly from the camera and map ports, with the `mjpeg` carrier.

## Users

Users, keys and certificate are in the data folder, readable only by the account that runs the server. The passwords are stored as salted scrypt hashes, so a forgotten one cannot be recovered. Delete the user, who can then register again:

```bash
sqlite3 ~/.local/share/yarp-web-teleop/users.db "DELETE FROM users WHERE name='anna'"
```

A deleted user cannot open the page any more. Connections that are already open stay open until the page is closed or the server restarts. To log everybody out, delete `cookie_secret` and restart the server.

## Development

```bash
python3 -m unittest discover -s tests -t .
```

The tests use real YARP ports in local mode: no `yarpserver` is needed.

| File | Content |
|---|---|
| `server.py` | Options and startup |
| `python_code/control.py` | Who drives, which commands are valid, when to stop |
| `python_code/yarpBridge.py` | Everything that talks to YARP, except the video |
| `python_code/videoRelay.py` | From a YARP image port to the browsers |
| `python_code/accounts.py` | Users, keys and certificate |
| `python_code/internal_handlers/` | Pages and WebSockets |
| `templates/`, `static/` | The page: plain HTML, CSS and JavaScript, nothing to build |
| `app/fakeRobot/` | A robot made of fake devices, to test the interface |
