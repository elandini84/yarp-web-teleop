import os
import secrets
import signal
import sqlite3 as sl
import sys

from tornado.ioloop import PeriodicCallback
from tornado.web import HTTPError, StaticFileHandler
import yarp

from python_code.control import ControlHub
from python_code.videoRelay import PictureRelay, VideoRelay
from python_code.yarpBridge import BridgeError, SimulatedBridge, StreamSource, YarpBridge
from python_code.internal_handlers.generic_handlers.ControlHandler import ControlHandler
from python_code.internal_handlers.generic_handlers.IndexHandler import IndexHandler
from python_code.internal_handlers.media_handlers.AudioInHandler import AudioInHandler
from python_code.internal_handlers.media_handlers.AudioOutHandler import AudioBroadcaster, AudioOutHandler
from python_code.internal_handlers.media_handlers.VideoHandler import VideoHandler
from python_code.internal_handlers.credential_handlers.LoginHandler import LoginHandler, ActiveUsersRegister
from python_code.internal_handlers.credential_handlers.RegisterHandler import RegisterHandler
from python_code.internal_handlers.credential_handlers.LogoutHandler import LogoutHandler
from python_code.internal_handlers.credential_handlers.AuthHandler import AuthHandler
from python_code.utils.cookieServer import CookieServer

## Execution example
# python3 server.py --camera_port 10009 --camera_host 192.168.92.109 --map_port 10014 --no_ssl
# python3 server.py --camera_name /freeFloorViewer/floorEnhanced:o --map_name /navigationGui/map:o --no_ssl
# python3 server.py --simulate --no_ssl        (fake images, the YARP ports are opened)
# python3 server.py --no_yarp --no_ssl         (fake images, the commands are only printed)
# --record_mic <folder> saves what is said in the microphone

ABSPATH = os.path.dirname(os.path.realpath(__file__))
ADMINKEY = "1234qwer"
CONTROL_PERIOD_MS = 50
AUDIO_PERIOD_MS = 10


def createUsersTable(inputDb):
    inputDb.execute(''' CREATE TABLE IF NOT EXISTS users (
                            id integer primary key,
                            name text not null,
                            password text not null) ''')


def findString(finder, key, default=None):
    return finder.find(key).toString() if finder.check(key) else default


def findStreams(finder):
    """The addresses given in the options win over the names of the ports."""
    cameraHost = findString(finder, "camera_host")
    streams = {}
    for name in ("camera", "map"):
        portName = findString(finder, name + "_name")
        port = findString(finder, name + "_port")
        host = findString(finder, name + "_host")
        if portName is None:
            host = host or cameraHost
            if port is None or host is None:
                sys.exit("Error! Use --{0}_name, or --{0}_port together with --{0}_host".format(name))
        streams[name] = StreamSource(portName, host, port)
    return streams


def makeBridge(finder):
    if finder.check("no_yarp"):
        return SimulatedBridge()
    try:
        return YarpBridge(navName=findString(finder, "nav_click_port", "/webview/navClick:o"),
                          headName=findString(finder, "head_click_port", "/webview/headClick:o"),
                          mapName=findString(finder, "map_click_port", "/webview/mapClick:o"),
                          micName=findString(finder, "mic_port", "/webview/microphone:o"),
                          audioSource=findString(finder, "audio_name"))
    except BridgeError as e:
        sys.exit("Error! {0}".format(e))


class PublicFileHandler(StaticFileHandler):
    """The static files, except the users database that is in the same folder."""

    def validate_absolute_path(self, root, absolute_path):
        private = os.path.join(os.path.realpath(root), "sql_db").lower()
        if os.path.realpath(absolute_path).lower().startswith(private):
            raise HTTPError(404)
        return super().validate_absolute_path(root, absolute_path)


def makeHandlers(relays, bridge, hub, broadcaster, loginDb, audioBufferLen, recordPath):
    logArgs = {"absPath": ABSPATH, "aur": ActiveUsersRegister(True, True), "my_db": loginDb}
    return [(r"/", IndexHandler, {"absPath": ABSPATH, "audioBufferLen": audioBufferLen}),
            (r"/video/(\w+)", VideoHandler, {"relays": relays}),
            (r"/control", ControlHandler, {"hub": hub}),
            (r"/wsa", AudioInHandler, {"hub": hub, "bridge": bridge, "recordPath": recordPath}),
            (r"/wsc", AudioOutHandler, {"hub": hub, "bridge": bridge, "broadcaster": broadcaster}),
            (r"/auth", AuthHandler),
            (r"/login", LoginHandler, logArgs),
            (r"/logout", LogoutHandler, logArgs),
            (r"/register", RegisterHandler, dict(logArgs, adminkey=ADMINKEY)),
            (r"/static/(.*)", PublicFileHandler, {"path": os.path.join(ABSPATH, "static")})]


def main():
    finder = yarp.ResourceFinder()
    finder.configure(sys.argv)
    simulate = finder.check("simulate") or finder.check("no_yarp")
    serverPort = finder.find("server_port").asInt32() if finder.check("server_port") else 16001
    audioBufferLen = finder.find("audioBufLen").asInt32() if finder.check("audioBufLen") else 640
    recordPath = findString(finder, "record_mic")
    if recordPath and not os.path.isdir(recordPath):
        sys.exit("Error! The folder {0} does not exist".format(recordPath))

    # With traefik the page is served over HTTPS, but the certificates are not ours
    certPath = certName = None
    if not (finder.check("no_ssl") or finder.check("traefik")):
        certPath = findString(finder, "certificates_path", os.path.join(ABSPATH, "resources/certificates"))
        certName = findString(finder, "certificates_name", "host")

    if simulate:
        relays = {name: PictureRelay(os.path.join(ABSPATH, "static/images", name + ".png"))
                  for name in ("camera", "map")}
    else:
        relays = {name: VideoRelay(source) for name, source in findStreams(finder).items()}

    loginDb = sl.connect(os.path.join(ABSPATH, "static/sql_db/users.db"))
    createUsersTable(loginDb)

    bridge = makeBridge(finder)
    hub = ControlHub(bridge)
    broadcaster = AudioBroadcaster(bridge)
    handlers = makeHandlers(relays, bridge, hub, broadcaster, loginDb, audioBufferLen, recordPath)
    server = CookieServer(handlers, serverPort, certPath, certName, False, secrets.token_urlsafe())

    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        signal.signal(getattr(signal, name), lambda *_: server.stopFromSignal())

    PeriodicCallback(hub.checkTimeout, CONTROL_PERIOD_MS).start()
    PeriodicCallback(broadcaster.poll, AUDIO_PERIOD_MS).start()

    print("Running on port {0}".format(serverPort))
    print("Press Ctrl+C to stop")
    try:
        server.start()
    finally:
        hub.shutdown()
        bridge.close()
        loginDb.close()


if __name__ == "__main__":
    main()
