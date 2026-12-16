"""Used with --no_yarp: no robot, and YARP does not need to be installed."""


class SimulatedBridge(object):
    """Prints the commands instead of sending them."""

    def send_base(self, left, right, forward):
        print("Simulated base: left {0} right {1} forward {2}".format(left, right, forward))

    def send_camera(self, points):
        print("Simulated camera click: {0}".format(points))

    def send_map(self, points):
        print("Simulated map click: {0}".format(points))

    def send_head(self, points):
        print("Simulated head click: {0}".format(points))

    def send_microphone(self, data, rate):
        pass

    def audio_source(self):
        return None

    def connect_audio(self, source):
        return False

    def read_audio(self):
        return []

    def close(self):
        pass


class _Value(object):
    def __init__(self, text):
        self._text = text

    def toString(self):
        return self._text

    def asInt32(self):
        return int(self._text)


class Options(object):
    """The few methods of yarp.ResourceFinder that the server needs."""

    def __init__(self, argv):
        self._values = {}
        name = None
        for arg in argv[1:]:
            if arg.startswith("--"):
                name = arg[2:]
                self._values[name] = ""
            elif name is not None:
                self._values[name] = arg

    def check(self, name):
        return name in self._values

    def find(self, name):
        return _Value(self._values.get(name, ""))
