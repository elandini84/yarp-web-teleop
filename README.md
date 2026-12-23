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

### With a dummy robot

`dummyRobot.py` opens the ports of `freeFloorViewer`, `navigationGUI` and the audio devices, so nothing else is needed. It does not simulate a robot:

- It prints every command it receives, and reports those that the robot would not understand.
- It sends two grids as the camera and the map, with the last click drawn on them: green for the base, light blue for the head, red for the map.
- It prints when the voice starts and how long it lasted, and sends a short beep every two seconds as the sound of the robot.

The conda environment contains YARP and everything else:

```bash
conda env create -f environment.yml
conda activate yarp-web-teleop
export WEB_TELEOP_SOURCE_DIR=$PWD
yarpserver
```

In another terminal, with the same environment and the same variable, start `yarpmanager`. Open `app/webserver/scripts/webTeleopTest.xml`, run all the modules, refresh the status of the connections and connect them all. Then open <http://localhost:16001>. To see what the dummy robot prints, right click on its module and choose **Attach to stdout**.

It works also without conda, if YARP is installed. Some things to know:

- conda has YARP 4.0.2, not 4.1. It is fine for this test, but do not use this environment with a robot that runs 4.1.
- The dummy uses the port names of the real robot. It refuses to start if they exist already, but if it starts first the robot would take its place: use a name server of your own.
- In `yarpmanager-console`, `connect` without a number never connects, because of a bug in YARP. Use `connect 0` to `connect 4`.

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
| `web_teleop_test` | The server with the [dummy robot](#with-a-dummy-robot), on this computer |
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
| `dummyRobot.py` | Stands in for the robot, to test the interface |
| `python_code/control.py` | Who drives, which commands are valid, when to stop |
| `python_code/yarpBridge.py` | Everything that talks to YARP, except the video |
| `python_code/videoRelay.py` | From a YARP image port to the browsers |
| `python_code/accounts.py` | Users, keys and certificate |
| `python_code/internal_handlers/` | Pages and WebSockets |
| `templates/`, `static/` | The page: plain HTML, CSS and JavaScript, nothing to build |
