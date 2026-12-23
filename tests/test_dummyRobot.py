import asyncio
import time
import unittest

import numpy as np
import yarp

import dummyRobot
from dummyRobot import CAMERA_OUT, HEAD_IN, MAP_IN, MAP_OUT, NAV_IN, RECORDER_OUT, SPEAKER_IN, DummyRobot
from python_code.videoRelay import VideoRelay
from python_code.yarpBridge import StreamSource, YarpBridge
from tests.test_videoRelay import Viewer, until


class DummyRobotTest(unittest.TestCase):
    """Connects the dummy to the bridge of the web application, with real ports in local mode."""

    def setUp(self):
        yarp.Network.init()
        yarp.Network.setLocalMode(True)
        self.log = []
        self.robot = DummyRobot(self.log.append)
        self.addCleanup(self.robot.close)
        self.robot.open()
        self.bridge = YarpBridge("/d/nav:o", "/d/head:o", "/d/map:o", "/d/mic:o")
        self.addCleanup(self.bridge.close)
        for source, target in (("/d/nav:o", NAV_IN), ("/d/head:o", HEAD_IN),
                               ("/d/map:o", MAP_IN), ("/d/mic:o", SPEAKER_IN)):
            self.assertTrue(yarp.Network.connect(source, target))

    def waitFor(self, condition):
        for _ in range(200):
            self.robot.step()
            if condition():
                return
            time.sleep(0.02)
        self.fail("Timeout: {0}".format(self.log))

    def test_commands(self):
        for send, args, expected in (
                (self.bridge.send_base, (50, 0, 10), "Base: left 50% right 0% forward 10% backward 0%"),
                (self.bridge.send_base, (0, 0, 0), "Base: stop"),
                (self.bridge.send_camera, ([1, 2],), "Camera: go to (1, 2)"),
                (self.bridge.send_camera, ([1, 2, 3, 4],), "Camera: turn from (1, 2) to (3, 4)"),
                (self.bridge.send_head, ([639, 479],), "Head: look at (639, 479)"),
                (self.bridge.send_head, ([1, 2, 3, 4],), "Head: move from (1, 2) to (3, 4)"),
                (self.bridge.send_map, ([5000, 5000],), "Map: go to (5000, 5000)"),
                (self.bridge.send_map, ([1, 2, 3, 4],), "Map: go to (1, 2) looking at (3, 4)")):
            self.log.clear()
            send(*args)
            self.waitFor(lambda: self.log)
            self.assertEqual(self.log, [expected])

    def test_wrong_commands(self):
        for source, values in ((NAV_IN, ["base", 1, 2, 3]), (NAV_IN, ["base", 101, 0, 0, 0]),
                               (MAP_IN, ["base", 0, 0, 0, 0]), (HEAD_IN, [1, 2, 3]), (HEAD_IN, ["a", 2]), (NAV_IN, [])):
            self.assertIsNone(dummyRobot.describe(source, values))

    def test_audio(self):
        self.bridge.send_microphone(np.zeros(8000, dtype=np.int16).tobytes(), 16000)
        self.waitFor(lambda: len(self.log) == 2)
        self.assertEqual(self.log, ["Voice: started, 16000 Hz, 1 channel(s)", "Voice: finished, 0.5 s received"])
        self.assertTrue(self.bridge.connect_audio(RECORDER_OUT))
        sounds = []
        self.waitFor(lambda: sounds.extend(self.bridge.read_audio()) or len(sounds) > dummyRobot.BEEP_PERIOD)
        self.assertEqual(sounds[0][:3], (1600, 1, 16000))
        loud = [np.abs(np.frombuffer(sound[3], np.int16)).max() > 0 for sound in sounds]
        self.assertIn(True, loud)
        self.assertIn(False, loud)

    def test_images(self):
        async def watch(name, send, points):
            relay, viewer = VideoRelay(StreamSource(name)), Viewer()
            relay.add(viewer)
            await until(lambda: len(viewer.frames) >= 2, self.robot.step)
            before = viewer.frames[-1]
            send(points)
            await until(lambda: viewer.frames[-1] != before, self.robot.step)
            relay.remove(viewer)
            await asyncio.sleep(0.1)
        asyncio.run(watch(CAMERA_OUT, self.bridge.send_camera, [100, 100]))
        asyncio.run(watch(MAP_OUT, self.bridge.send_map, [100, 100, 200, 150]))

    def test_does_not_replace_the_robot(self):
        with self.assertRaises(RuntimeError):
            DummyRobot().open()


if __name__ == "__main__":
    unittest.main()
