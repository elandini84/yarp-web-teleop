"""Takes an MJPEG stream from a YARP port and shares it among the connected browsers."""
import asyncio
import re

RETRY_PERIOD = 2.0
CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 15.0
MAX_FRAME = 32 * 1024 * 1024
CONTENT_LENGTH = re.compile(rb"^content-length:\s*(\d+)\s*$", re.IGNORECASE | re.MULTILINE)


class VideoRelay(object):
    """Connected to the robot only while somebody is watching, and only once.

    A viewer is any object with sendFrame(bytes) and sendStatus(bool) methods.
    """

    def __init__(self, source):
        self._source = source
        self._viewers = set()
        self._task = None
        self._live = False

    def add(self, viewer):
        self._viewers.add(viewer)
        viewer.sendStatus(self._live)
        if self._task is None:
            self._task = asyncio.ensure_future(self._run())

    def remove(self, viewer):
        self._viewers.discard(viewer)
        if not self._viewers and self._task is not None:
            self._task.cancel()
            self._task = None
            self._live = False

    async def _run(self):
        while True:
            try:
                await self._relay()
            except (OSError, EOFError, ValueError, asyncio.TimeoutError, asyncio.LimitOverrunError) as e:
                print("Video stream lost: {0!r}".format(e))
            self._setLive(False)
            await asyncio.sleep(RETRY_PERIOD)

    async def _relay(self):
        address = await asyncio.get_running_loop().run_in_executor(None, self._source.resolve)
        if address is None:
            return
        host, port = address
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, int(port)), CONNECT_TIMEOUT)
        try:
            # YARP recognizes the MJPEG requests from the first 8 characters: "GET /?ac"
            writer.write("GET /?action=stream HTTP/1.0\r\nHost: {0}\r\n\r\n".format(host).encode())
            response = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), READ_TIMEOUT)
            if b" 200 " not in response.split(b"\r\n", 1)[0]:
                raise ValueError("unexpected answer from {0}:{1}".format(host, port))
            while True:
                frame = await asyncio.wait_for(self._readFrame(reader), READ_TIMEOUT)
                self._setLive(True)
                self._send(frame)
        finally:
            writer.close()

    @staticmethod
    async def _readFrame(reader):
        length = CONTENT_LENGTH.search((await reader.readuntil(b"\r\n\r\n")).replace(b"\r\n", b"\n"))
        if length is None or int(length.group(1)) > MAX_FRAME:
            raise ValueError("wrong frame header")
        return await reader.readexactly(int(length.group(1)))

    def _send(self, frame):
        for viewer in list(self._viewers):
            viewer.sendFrame(frame)

    def _setLive(self, live):
        if live != self._live:
            self._live = live
            for viewer in list(self._viewers):
                viewer.sendStatus(live)


class PictureRelay(VideoRelay):
    """Shows always the same picture, for the simulated mode."""

    def __init__(self, path):
        super().__init__(None)
        with open(path, "rb") as picture:
            self._picture = picture.read()

    async def _relay(self):
        self._setLive(True)
        while True:
            self._send(self._picture)
            await asyncio.sleep(1.0)
