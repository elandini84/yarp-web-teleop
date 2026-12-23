import time
import unittest

import numpy as np
import yarp

from python_code.yarpBridge import AUDIO_IN_PORT, StreamSource, YarpBridge


class YarpBridgeTest(unittest.TestCase):
    """Uses real ports, but in local mode: no name server is needed."""

    @classmethod
    def setUpClass(cls):
        yarp.Network.init()
        yarp.Network.setLocalMode(True)
        cls.bridge = YarpBridge("/t/nav:o", "/t/head:o", "/t/map:o", "/t/mic:o")

    @classmethod
    def tearDownClass(cls):
        cls.bridge.close()

    def receive(self, port):
        for _ in range(100):
            data = port.read(False)
            if data is not None:
                return data
            time.sleep(0.02)
        self.fail("Nothing received")

    def test_commands(self):
        for name, send, args, expected in (
                ("/t/nav:o", self.bridge.send_base, (50, 0, 10), "base 50 0 10 0"),
                ("/t/nav:o", self.bridge.send_camera, ([1, 2],), "1 2"),
                ("/t/map:o", self.bridge.send_map, ([1, 2, 3, 4],), "1 2 3 4"),
                ("/t/head:o", self.bridge.send_head, ([5, 6],), "5 6")):
            port = yarp.BufferedPortBottle()
            self.assertTrue(port.open("/t/in"))
            self.assertTrue(yarp.Network.connect(name, "/t/in"))
            send(*args)
            self.assertEqual(self.receive(port).toString(), expected)
            port.close()

    def test_microphone(self):
        port = yarp.BufferedPortSound()
        port.open("/t/speaker:i")
        yarp.Network.connect("/t/mic:o", "/t/speaker:i")
        self.bridge.send_microphone(np.array([1, -2, 32767, -32768], dtype=np.int16).tobytes(), 16000)
        sound = self.receive(port)
        self.assertEqual([sound.get(i) for i in range(sound.getSamples())], [1, -2, 32767, -32768])
        self.assertEqual((sound.getChannels(), sound.getFrequency()), (1, 16000))
        port.close()

    def test_robot_audio(self):
        self.assertEqual(self.bridge.read_audio(), [])      # must not wait
        port = yarp.BufferedPortSound()
        port.open("/t/recorder:o")
        self.assertTrue(self.bridge.connect_audio("/t/recorder:o"))
        sound = port.prepare()
        sound.resize(3, 2)
        sound.setFrequency(44100)
        for channel in range(2):
            for i in range(3):
                sound.set(10 * channel + i - 1, i, channel)
        port.write(True)
        received = []
        for _ in range(100):
            received += self.bridge.read_audio()
            if received:
                break
            time.sleep(0.02)
        samples, channels, frequency, data = received[0]
        self.assertEqual((samples, channels, frequency), (3, 2, 44100))
        self.assertEqual(np.frombuffer(data, np.int16).tolist(), [-1, 0, 1, 9, 10, 11])
        port.close()

    def test_keeps_the_audio_connection_of_the_manager(self):
        """Replacing it would lose the resampling carrier."""
        port = yarp.BufferedPortSound()
        port.open("/t/resampled:o")
        tcp = yarp.ContactStyle()
        fast = yarp.ContactStyle()
        fast.carrier = "fast_tcp"
        self.assertTrue(yarp.Network.connect("/t/resampled:o", AUDIO_IN_PORT, "fast_tcp"))
        self.assertTrue(self.bridge.connect_audio("/t/resampled:o"))
        self.assertTrue(yarp.Network.isConnected("/t/resampled:o", AUDIO_IN_PORT, fast))
        self.assertFalse(yarp.Network.isConnected("/t/resampled:o", AUDIO_IN_PORT, tcp))
        # Changing the source removes it
        other = yarp.BufferedPortSound()
        other.open("/t/other:o")
        self.assertTrue(self.bridge.connect_audio("/t/other:o"))
        self.assertIn("/t/other:o", self.bridge._audioInputs())
        self.assertNotIn("/t/resampled:o", self.bridge._audioInputs())
        self.assertFalse(self.bridge.connect_audio("/t/missing:o"))
        other.close()
        port.close()

    def test_streams(self):
        self.assertIsNone(StreamSource("/t/missing").resolve())
        contact = yarp.Network.queryName(AUDIO_IN_PORT)
        self.assertEqual(StreamSource(AUDIO_IN_PORT).resolve(), (contact.getHost(), contact.getPort()))
        self.assertEqual(StreamSource(AUDIO_IN_PORT, "proxy", "80").resolve(), ("proxy", "80"))


if __name__ == "__main__":
    unittest.main()
