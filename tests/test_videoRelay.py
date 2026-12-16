import asyncio
import unittest

import yarp

from python_code import videoRelay
from python_code.videoRelay import VideoRelay
from python_code.yarpBridge import StreamSource


class Viewer(object):
    def __init__(self):
        self.frames = []
        self.statuses = []

    def sendFrame(self, frame):
        self.frames.append(frame)

    def sendStatus(self, live):
        self.statuses.append(live)


async def until(condition, beat=lambda: None):
    for _ in range(200):
        if condition():
            return
        beat()
        await asyncio.sleep(0.02)
    raise AssertionError("Timeout")


class VideoRelayTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        period, videoRelay.RETRY_PERIOD = videoRelay.RETRY_PERIOD, 0.05
        self.addCleanup(setattr, videoRelay, "RETRY_PERIOD", period)

    async def test_one_connection_for_all_and_reconnection(self):
        connections = []

        async def serve(reader, writer):
            connections.append(await reader.readuntil(b"\r\n\r\n"))
            writer.write(b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace\r\n\r\n--b\r\n")
            # A frame can contain the separators
            for frame in (b"one\r\n\r\n--b\r\n", b"two"):
                writer.write(b"Content-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n--b\r\n" % (len(frame), frame))
            await writer.drain()
            if len(connections) == 1:
                writer.close()
            else:
                await reader.read()
                writer.close()
                connections.append("closed")

        fake = await asyncio.start_server(serve, "127.0.0.1", 0)
        relay = VideoRelay(StreamSource(None, "127.0.0.1", fake.sockets[0].getsockname()[1]))
        first, second = Viewer(), Viewer()
        relay.add(first)
        relay.add(second)
        await until(lambda: len(first.frames) == 4)
        self.assertEqual(first.frames, [b"one\r\n\r\n--b\r\n", b"two"] * 2)
        self.assertEqual(second.frames, first.frames)
        self.assertEqual(first.statuses, [False, True, False, True])
        self.assertEqual(len(connections), 2)
        self.assertTrue(connections[0].startswith(b"GET /?ac"))
        relay.remove(first)
        relay.remove(second)
        await until(lambda: connections[-1] == "closed")
        fake.close()

    async def test_waits_for_a_yarp_port(self):
        yarp.Network.init()
        yarp.Network.setLocalMode(True)
        relay, viewer = VideoRelay(StreamSource("/t/camera:o")), Viewer()
        relay.add(viewer)
        await asyncio.sleep(0.2)
        self.assertEqual(viewer.statuses, [False])

        port = yarp.BufferedPortImageRgb()
        self.assertTrue(port.open("/t/camera:o"))

        def publish():
            image = port.prepare()
            image.resize(64, 48)
            image.zero()
            port.write()

        await until(lambda: len(viewer.frames) >= 3, publish)
        self.assertTrue(viewer.statuses[-1])
        for frame in viewer.frames:
            self.assertTrue(frame.startswith(b"\xff\xd8") and frame.endswith(b"\xff\xd9"), "not a JPEG")
        relay.remove(viewer)
        await asyncio.sleep(0.1)
        port.close()


if __name__ == "__main__":
    unittest.main()
