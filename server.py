#!/usr/bin/env python3
"""Web interface to drive a YARP robot. The options are described in README.md"""
import asyncio
import os
import signal
import sys

from tornado.httpserver import HTTPServer
from tornado.ioloop import PeriodicCallback
from tornado.web import Application

from python_code.accounts import AccountError, DataFolder, UserStore, defaultDataPath
from python_code.control import ControlHub
from python_code.simulation import Options, SimulatedBridge
from python_code.videoRelay import PictureRelay, VideoRelay
from python_code.internal_handlers.credential_handlers.AccountHandlers import (
    AuthHandler, LoginHandler, LogoutHandler, RegisterHandler)
from python_code.internal_handlers.generic_handlers.ControlHandler import ControlHandler
from python_code.internal_handlers.generic_handlers.IndexHandler import IndexHandler
from python_code.internal_handlers.media_handlers.AudioInHandler import AudioInHandler
from python_code.internal_handlers.media_handlers.AudioOutHandler import AudioBroadcaster, AudioOutHandler
from python_code.internal_handlers.media_handlers.VideoHandler import VideoHandler

ABSPATH = os.path.dirname(os.path.realpath(__file__))
CONTROL_PERIOD_MS = 50
AUDIO_PERIOD_MS = 10


def readOptions(argv):
    if "--no_yarp" in argv:
        return Options(argv)
    try:
        import yarp
    except ImportError as e:
        sys.exit("Error! Cannot import the YARP python bindings: {0}\n"
                 "Use --no_yarp to try the interface without a robot".format(e))
    finder = yarp.ResourceFinder()
    finder.configure(argv)
    return finder


def findString(options, key, default=None):
    return options.find(key).toString() if options.check(key) else default


def findInt(options, key, default):
    return options.find(key).asInt32() if options.check(key) else default


def findStreams(options):
    """The addresses given in the options win over the names of the ports."""
    from python_code.yarpBridge import StreamSource
    cameraHost = findString(options, "camera_host")
    streams = {}
    for name in ("camera", "map"):
        portName = findString(options, name + "_name")
        port = findString(options, name + "_port")
        host = findString(options, name + "_host")
        if portName is None:
            host = host or cameraHost
            if port is None or host is None:
                sys.exit("Error! Use --{0}_name, or --{0}_port together with --{0}_host".format(name))
        streams[name] = StreamSource(portName, host, port)
    return streams


def makeRelays(options):
    if options.check("no_yarp") or options.check("simulate"):
        return {name: PictureRelay(os.path.join(ABSPATH, "static/images", name + ".png"))
                for name in ("camera", "map")}
    return {name: VideoRelay(source) for name, source in findStreams(options).items()}


def makeBridge(options):
    if options.check("no_yarp"):
        return SimulatedBridge()
    from python_code.yarpBridge import BridgeError, YarpBridge
    try:
        return YarpBridge(navName=findString(options, "nav_click_port", "/webview/navClick:o"),
                          headName=findString(options, "head_click_port", "/webview/headClick:o"),
                          mapName=findString(options, "map_click_port", "/webview/mapClick:o"),
                          micName=findString(options, "mic_port", "/webview/microphone:o"),
                          audioSource=findString(options, "audio_name"))
    except BridgeError as e:
        sys.exit("Error! {0}".format(e))


def makeApplication(relays, bridge, hub, broadcaster, users, adminKey, cookieSecret,
                    audioBufferLen=640, recordPath=None):
    return Application(
        [(r"/", IndexHandler, {"audioBufferLen": audioBufferLen}),
         (r"/control", ControlHandler, {"hub": hub}),
         (r"/video/(\w+)", VideoHandler, {"relays": relays}),
         (r"/wsa", AudioInHandler, {"hub": hub, "bridge": bridge, "recordPath": recordPath}),
         (r"/wsc", AudioOutHandler, {"hub": hub, "bridge": bridge, "broadcaster": broadcaster}),
         (r"/auth", AuthHandler),
         (r"/login", LoginHandler),
         (r"/logout", LogoutHandler),
         (r"/register", RegisterHandler, {"adminKey": adminKey})],
        users=users,
        cookie_secret=cookieSecret,
        template_path=os.path.join(ABSPATH, "templates"),
        static_path=os.path.join(ABSPATH, "static"),
        # Drop the dead connections quickly, so that they do not keep the control of the robot
        websocket_ping_interval=5,
        websocket_ping_timeout=10)


async def serve(options):
    recordPath = findString(options, "record_mic")
    if recordPath is not None and not os.path.isdir(recordPath):
        sys.exit("Error! The folder for --record_mic does not exist: {0}".format(recordPath))
    traefik = options.check("traefik")      # a proxy, that takes care of HTTPS
    port = findInt(options, "server_port", 16001)
    relays = makeRelays(options)

    data = DataFolder(findString(options, "data_path", defaultDataPath()))
    ssl = None
    if not (traefik or options.check("no_ssl")):
        if options.check("certificates_path"):
            folder, name = findString(options, "certificates_path"), "host"
        else:
            folder, name = data.certificate()
        name = os.path.join(folder, findString(options, "certificates_name", name))
        ssl = {"certfile": name + ".crt", "keyfile": name + ".key"}
    users = UserStore(data.usersFile())
    adminKey, cookieSecret = data.secret("admin_key", 12), data.secret("cookie_secret")

    bridge = makeBridge(options)
    hub = ControlHub(bridge)
    try:
        broadcaster = AudioBroadcaster(bridge)
        application = makeApplication(relays, bridge, hub, broadcaster, users, adminKey, cookieSecret,
                                      findInt(options, "audioBufLen", 640), recordPath)
        server = HTTPServer(application, ssl_options=ssl, xheaders=traefik)
        server.listen(port)

        PeriodicCallback(hub.checkTimeout, CONTROL_PERIOD_MS).start()
        PeriodicCallback(broadcaster.poll, AUDIO_PERIOD_MS).start()

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(number, stop.set)
        print("Open {0}://localhost:{1}".format("https" if ssl else "http", port))
        print("The admin key to register the users is in {0}".format(os.path.join(data.path, "admin_key")))
        print("Press Ctrl+C to stop", flush=True)
        await stop.wait()
        server.stop()
    finally:
        hub.shutdown()
        bridge.close()
        users.close()


if __name__ == "__main__":
    try:
        asyncio.run(serve(readOptions(sys.argv)))
    except (AccountError, OSError) as e:
        sys.exit("Error! {0}".format(e))
