from tornado.ioloop import IOLoop
from tornado.web import HTTPError, RequestHandler


class StreamsHandler(RequestHandler):
    """Tells the page where the video streams are, or null if they are not up yet."""

    def initialize(self, streams):
        self._streams = streams

    def get_current_user(self):
        return self.get_secure_cookie("user")

    async def get(self):
        if not self.current_user:
            raise HTTPError(401)
        urls = {}
        for name, source in self._streams.items():
            if isinstance(source, str):
                urls[name] = source
            else:
                address = await IOLoop.current().run_in_executor(None, source.resolve)
                urls[name] = "http://{0}:{1}/?action".format(*address) if address else None
        self.set_header("Cache-Control", "no-store")
        self.write(urls)
