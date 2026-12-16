import json
from tornado.ioloop import IOLoop
from tornado.websocket import WebSocketClosedError

from python_code.internal_handlers.credential_handlers.AuthenticatedSocket import AuthenticatedSocket


class AudioBroadcaster(object):
    """Sends the robot audio to all the listeners, reading it from one shared port."""

    def __init__(self, bridge):
        self._bridge = bridge
        self._listeners = set()

    def add(self, listener):
        self._listeners.add(listener)

    def remove(self, listener):
        self._listeners.discard(listener)

    def poll(self):
        # Always read, otherwise the sounds pile up while nobody is listening
        for sound in self._bridge.read_audio():
            for listener in list(self._listeners):
                listener.sendSound(*sound)


class AudioOutHandler(AuthenticatedSocket):
    """From the robot to the browser."""

    def initialize(self, hub, bridge, broadcaster):
        self._hub = hub
        self._bridge = bridge
        self._broadcaster = broadcaster
        self._format = None

    async def on_message(self, message):
        try:
            args = json.loads(message)
            play, source = bool(args["play"]), args.get("audioPort")
        except (ValueError, KeyError, TypeError, AttributeError):
            return
        if not play:
            self._broadcaster.remove(self)
            return

        # The source is shared, so only who drives can change it
        current = self._bridge.audio_source()
        if not isinstance(source, str) or not source.startswith("/"):
            source = current
        if current and source != current and not self._hub.isDriverUser(self.user):
            source = current
        self._format = None
        self._broadcaster.add(self)
        if source and not await IOLoop.current().run_in_executor(None, self._bridge.connect_audio, source):
            print("Cannot connect to the audio port {0}".format(source))

    def on_close(self):
        self._broadcaster.remove(self)

    def sendSound(self, samples, channels, frequency, data):
        try:
            if self._format != (samples, channels, frequency):
                self._format = (samples, channels, frequency)
                self.write_message(json.dumps({"numSamples": samples,
                                               "numChannels": channels,
                                               "frequency": frequency}))
            self.write_message(data, binary=True)
        except WebSocketClosedError:
            self._broadcaster.remove(self)
