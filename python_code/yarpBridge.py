"""The only module that talks to YARP."""
import numpy as np
import yarp

AUDIO_IN_PORT = "/webAudio:i"


class BridgeError(RuntimeError):
    pass


class StreamSource(object):
    """Address of an MJPEG stream. It is given directly or found from the name of a port."""

    def __init__(self, portName=None, host=None, port=None):
        self._portName = portName
        self._host = host
        self._port = port

    def resolve(self):
        """Return (host, port), or None if the port is not available yet. May block."""
        host, port = self._host, self._port
        if (host is None or port is None) and self._portName:
            contact = yarp.Network.queryName(self._portName)
            if contact.isValid():
                host = host or contact.getHost()
                port = port or contact.getPort()
        return (host, port) if host and port else None


class YarpBridge(object):

    def __init__(self, navName, headName, mapName, micName, audioSource=None):
        self._network = yarp.Network()
        if not yarp.Network.checkNetwork():
            raise BridgeError("YARP name server not found. Is yarpserver running?")
        self._audioSource = None
        self._initialAudioSource = audioSource
        self._nav = yarp.Port()
        self._head = yarp.Port()
        self._map = yarp.Port()
        self._mic = yarp.BufferedPortSound()
        self._audioIn = yarp.BufferedPortSound()
        self._audioIn.setStrict(True)
        self._ports = [(self._nav, navName), (self._head, headName), (self._map, mapName),
                       (self._mic, micName), (self._audioIn, AUDIO_IN_PORT)]
        for port, name in self._ports:
            if not port.open(name):
                self.close()
                raise BridgeError("Cannot open the port {0}".format(name))

    def close(self):
        for port, _ in self._ports:
            port.close()

    # ---- commands ----

    @staticmethod
    def _write(port, values):
        bottle = yarp.Bottle()
        for value in values:
            if isinstance(value, str):
                bottle.addString(value)
            else:
                bottle.addInt32(value)
        port.write(bottle)

    def send_base(self, left, right, forward):
        # The last value is the backward speed, not supported by freeFloorViewer yet
        self._write(self._nav, ["base", left, right, forward, 0])

    def send_camera(self, points):
        self._write(self._nav, points)

    def send_map(self, points):
        self._write(self._map, points)

    def send_head(self, points):
        self._write(self._head, points)

    # ---- audio ----

    def send_microphone(self, data, rate):
        samples = np.frombuffer(data, dtype=np.int16).tolist()
        sound = self._mic.prepare()
        sound.resize(len(samples), 1)
        sound.setFrequency(rate)
        for i, sample in enumerate(samples):
            sound.set(sample, i, 0)
        self._mic.write()

    def audio_source(self):
        return self._audioSource or self._initialAudioSource

    @staticmethod
    def _audioInputs():
        """The ports connected to AUDIO_IN_PORT. yarp.Network.isConnected() is not enough,
        because it finds only the connections that use the tcp carrier."""
        style = yarp.ContactStyle()
        style.admin = True
        style.quiet = True
        style.timeout = 2.0
        for command in ("listConnectionsIn", "[list] [in]"):    # YARP 4.1, YARP 4.0
            request, reply = yarp.Bottle(), yarp.Bottle()
            request.fromString(command)
            if not yarp.Network.write(yarp.Contact(AUDIO_IN_PORT), request, reply, style):
                continue
            answer = reply.get(1).asList() if reply.get(1).isList() else reply
            names = [answer.get(i).toString() for i in range(answer.size())]
            names = [name for name in names if name.startswith("/")]    # without this same request
            if names:
                return names
        return []

    def connect_audio(self, source):
        """Listen to the port `source`. May block."""
        if self._audioSource and self._audioSource != source:
            yarp.Network.disconnect(self._audioSource, AUDIO_IN_PORT)
            self._audioSource = None
        # Keep a connection made by yarpmanager: it may use a resampling carrier
        if source in self._audioInputs() or yarp.Network.connect(source, AUDIO_IN_PORT):
            self._audioSource = source
            return True
        return False

    def read_audio(self):
        """Return the sounds received since the last call, without waiting, as
        (samples, channels, frequency, 16 bit data with one channel after the other)."""
        sounds = []
        for _ in range(self._audioIn.getPendingReads()):
            sound = self._audioIn.read(False)
            if sound is None:
                break
            samples, channels = sound.getSamples(), sound.getChannels()
            if samples == 0 or channels == 0:
                continue
            data = np.array([sound.get(i, c) for c in range(channels) for i in range(samples)],
                            dtype=np.int16)
            sounds.append((samples, channels, sound.getFrequency(), data.tobytes()))
        return sounds
