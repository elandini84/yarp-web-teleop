#!/usr/bin/env python3
"""Stands in for everything that the web application talks to, to test it without a robot.

It opens the same ports as freeFloorViewer, navigationGUI and the audio devices. It prints
the commands it receives, and marks the clicks on the images that it sends back."""
import signal
import sys
import time

import numpy as np
import yarp

CAMERA_OUT = "/freeFloorViewer/floorEnhanced:o"
MAP_OUT = "/navigationGui/map:o"
NAV_IN = "/freeFloorViewer/clicked_pos:i"
HEAD_IN = "/freeFloorViewer/clicked_head:i"
MAP_IN = "/navigationGui/yarpviewTarget:i"
SPEAKER_IN = "/audioPlayerWrapper/audio:i"
RECORDER_OUT = "/audioRecorder_nws/audio:o"

POLL_PERIOD = 0.02
SEND_PERIOD = 0.1       # of the images and of the sounds
VOICE_GAP = 0.5         # seconds without sounds after which the voice is considered finished
AUDIO_RATE = 16000
BEEP_PERIOD = 20        # one sound out of 20 is a beep, the others are silent

RED, GREEN, CYAN = (230, 60, 60), (60, 210, 90), (60, 200, 230)


def describe(source, values):
    """Explain a command, given as the list of its values. None if the robot would not understand it."""
    if source == NAV_IN and len(values) == 5 and values[0] == "base":
        speeds = values[1:]
        if not all(isinstance(speed, int) and 0 <= speed <= 100 for speed in speeds):
            return None
        return "Base: left {0}% right {1}% forward {2}% backward {3}%".format(*speeds) if any(speeds) else "Base: stop"
    if len(values) not in (2, 4) or not all(isinstance(value, int) for value in values):
        return None
    one, two = {NAV_IN: ("Camera: go to ({0}, {1})", "Camera: turn from ({0}, {1}) to ({2}, {3})"),
                HEAD_IN: ("Head: look at ({0}, {1})", "Head: move from ({0}, {1}) to ({2}, {3})"),
                MAP_IN: ("Map: go to ({0}, {1})", "Map: go to ({0}, {1}) looking at ({2}, {3})")}[source]
    return (one if len(values) == 2 else two).format(*values)


class Screen(object):
    """A port that sends a grid, with the last click drawn on it."""

    def __init__(self, width, height, background, lines):
        self.port = yarp.BufferedPortImageRgb()
        self._grid = np.full((height, width, 3), background, dtype=np.uint8)
        self._grid[::40] = lines
        self._grid[:, ::40] = lines
        self._pixels = self._grid.copy()

    def mark(self, points, color):
        self._pixels = self._grid.copy()
        self._square(points[0], points[1], 6, color)
        if len(points) == 4:
            for x, y in np.linspace(points[:2], points[2:], 200).astype(int):
                self._square(x, y, 1, color)

    def _square(self, x, y, size, color):
        self._pixels[max(y - size, 0):max(y + size + 1, 0), max(x - size, 0):max(x + size + 1, 0)] = color

    def send(self):
        height, width, _ = self._pixels.shape
        picture = yarp.ImageRgb()
        picture.setExternal(self._pixels.data, width, height)
        self.port.prepare().copy(picture)
        self.port.write()


class DummyRobot(object):

    def __init__(self, log=print):
        self._log = log
        self._camera = Screen(640, 480, (45, 55, 70), (75, 88, 105))
        self._map = Screen(600, 600, (235, 235, 230), (205, 205, 200))
        self._commands = {name: yarp.BufferedPortBottle() for name in (NAV_IN, HEAD_IN, MAP_IN)}
        self._speaker = yarp.BufferedPortSound()
        self._recorder = yarp.BufferedPortSound()
        self._ports = {CAMERA_OUT: self._camera.port, MAP_OUT: self._map.port,
                       SPEAKER_IN: self._speaker, RECORDER_OUT: self._recorder}
        self._ports.update(self._commands)
        self._lastBase = None
        self._voice = 0.0           # seconds of voice received
        self._lastVoice = None      # when the last part of it arrived
        self._nextSend = time.monotonic()
        self._sent = 0
        count = int(AUDIO_RATE * SEND_PERIOD)
        self._beep = (3000 * np.sin(2 * np.pi * 440 * np.arange(count) / AUDIO_RATE)).astype(int).tolist()
        self._silence = [0] * count

    def open(self):
        """Raise RuntimeError if the ports cannot be opened."""
        for name in self._ports:
            # Opening a port takes its name away from who has it, for example the real robot
            if yarp.Network.exists(name):
                raise RuntimeError("{0} exists already. Is the robot, or another dummy, running?".format(name))
        for name, port in self._ports.items():
            if name in self._commands or name == SPEAKER_IN:
                port.setStrict(True)        # do not skip any command
            if not port.open(name):
                raise RuntimeError("Cannot open the port {0}".format(name))

    def close(self):
        for port in self._ports.values():
            port.close()

    def step(self):
        """To be called every POLL_PERIOD."""
        for name, port in self._commands.items():
            for _ in range(port.getPendingReads()):
                self._command(name, port.read(False))
        self._listen()
        now = time.monotonic()
        if now >= self._nextSend:
            self._nextSend = max(self._nextSend + SEND_PERIOD, now - SEND_PERIOD)
            self._camera.send()
            self._map.send()
            self._speak()

    def _command(self, name, bottle):
        items = [bottle.get(i) for i in range(bottle.size())]
        values = [item.asInt32() if item.isInt32() else item.toString() for item in items]
        text = describe(name, values)
        if text is None:
            self._log("WRONG COMMAND on {0}: {1}".format(name, bottle.toString()))
            return
        if values[0] == "base":
            # While a button is held the same command arrives continuously
            if values != self._lastBase or not any(values[1:]):
                self._log(text)
            self._lastBase = values
            return
        self._log(text)
        if name == MAP_IN:
            self._map.mark(values, RED)
        else:
            self._camera.mark(values, GREEN if name == NAV_IN else CYAN)

    def _listen(self):
        now = time.monotonic()
        for _ in range(self._speaker.getPendingReads()):
            sound = self._speaker.read(False)
            if self._lastVoice is None:
                self._log("Voice: started, {0} Hz, {1} channel(s)".format(sound.getFrequency(), sound.getChannels()))
            self._lastVoice = now
            self._voice += sound.getSamples() / max(sound.getFrequency(), 1)
        if self._lastVoice is not None and now - self._lastVoice > VOICE_GAP:
            self._log("Voice: finished, {0:.1f} s received".format(self._voice))
            self._lastVoice, self._voice = None, 0.0

    def _speak(self):
        samples = self._silence if self._sent % BEEP_PERIOD else self._beep
        self._sent += 1
        if self._recorder.getOutputCount() == 0:
            return
        sound = self._recorder.prepare()
        sound.resize(len(samples), 1)
        sound.setFrequency(AUDIO_RATE)
        for i, sample in enumerate(samples):
            sound.set(sample, i, 0)
        self._recorder.write()


def main():
    network = yarp.Network()    # must live as long as the ports
    if not network.checkNetwork():
        sys.exit("Error! YARP name server not found. Is yarpserver running?")
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(0))
    robot = DummyRobot(lambda text: print(text, flush=True))
    try:
        robot.open()
        print("The dummy robot is ready. Press Ctrl+C to stop", flush=True)
        while True:
            robot.step()
            time.sleep(POLL_PERIOD)
    except RuntimeError as e:
        sys.exit("Error! {0}".format(e))
    finally:
        robot.close()


if __name__ == "__main__":
    main()
