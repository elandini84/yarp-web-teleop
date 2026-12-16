import json
import sqlite3
import unittest
from urllib.parse import urlencode

from tornado.httpclient import HTTPClientError, HTTPRequest
from tornado.testing import AsyncHTTPTestCase, gen_test
from tornado.web import Application
from tornado.websocket import websocket_connect

import server
from python_code.control import ControlHub
from python_code.internal_handlers.media_handlers.AudioOutHandler import AudioBroadcaster
from tests.test_control import LEFT, Output


class Bridge(Output):
    def __init__(self):
        super().__init__()
        self.mic = []
        self.sounds = []
        self.source = None

    def send_microphone(self, data):
        self.mic.append(data)

    def audio_source(self):
        return self.source

    def connect_audio(self, source):
        self.source = source
        return True

    def read_audio(self):
        sounds, self.sounds = self.sounds, []
        return sounds


class Relay(object):
    def __init__(self):
        self.viewers = []

    def add(self, viewer):
        self.viewers.append(viewer)
        viewer.sendStatus(True)

    def remove(self, viewer):
        self.viewers.remove(viewer)


class ServerTest(AsyncHTTPTestCase):
    def get_app(self):
        db = sqlite3.connect(":memory:")
        server.createUsersTable(db)
        db.executemany("INSERT INTO users (name, password) VALUES (?, ?)", [("anna", "a"), ("bob", "b")])
        self.bridge = Bridge()
        self.hub = ControlHub(self.bridge)
        self.broadcaster = AudioBroadcaster(self.bridge)
        self.relays = {"camera": Relay(), "map": Relay()}
        return Application(server.makeHandlers(self.relays, self.bridge, self.hub, self.broadcaster,
                                               db, 640, None), cookie_secret="test")

    async def login(self, name, password):
        response = await self.http_client.fetch(self.get_url("/login"), method="POST", follow_redirects=False,
                                                body=urlencode({"name": name, "password": password}), raise_error=False)
        self.assertEqual(response.code, 302)
        return "; ".join(c.split(";")[0] for c in response.headers.get_list("Set-Cookie"))

    async def socket(self, path, cookie=None):
        url = self.get_url(path).replace("http", "ws", 1)
        return await websocket_connect(HTTPRequest(url, headers={"Cookie": cookie} if cookie else {}))

    @gen_test
    async def test_sockets_need_a_login(self):
        for path in ("/control", "/wsa", "/wsc", "/video/camera"):
            with self.assertRaises(HTTPClientError) as e:
                await self.socket(path)
            self.assertEqual(e.exception.code, 401)

    @gen_test
    async def test_users_database_cannot_be_downloaded(self):
        for path in ("/static/sql_db/users.db", "/static//sql_db/users.db", "/static/html/../sql_db/users.db",
                     "/static/%73ql_db/users.db", "/static/SQL_DB/users.db"):
            response = await self.http_client.fetch(self.get_url(path), raise_error=False)
            self.assertIn(response.code, (403, 404), path)
        response = await self.http_client.fetch(self.get_url("/static/images/map.png"))
        self.assertEqual(response.code, 200)

    @gen_test
    async def test_page(self):
        cookie = {"Cookie": await self.login("anna", "a")}
        page = await self.http_client.fetch(self.get_url("/"), headers=cookie)
        self.assertIn(b"Log out<span class=\"wide\">&nbsp;anna", page.body)

    @gen_test
    async def test_slow_viewer_skips_the_old_frames(self):
        viewer = await self.socket("/video/camera", await self.login("anna", "a"))
        self.assertEqual(json.loads(await viewer.read_message()), {"live": True})
        for i in range(5):
            self.relays["camera"].viewers[0].sendFrame(b"%d" % i)
        received = [await viewer.read_message(), await viewer.read_message()]
        await viewer.write_message("{}")
        received.append(await viewer.read_message())
        self.assertEqual(received, [b"0", b"1", b"4"])
        viewer.close()
        while self.relays["camera"].viewers:
            await self.asyncWait()
        with self.assertRaises(HTTPClientError) as e:
            await self.socket("/video/other", await self.login("bob", "b"))
        self.assertEqual(e.exception.code, 404)

    async def post(self, path, **data):
        return await self.http_client.fetch(self.get_url(path), method="POST", follow_redirects=False,
                                            body=urlencode(data), raise_error=False)

    @gen_test
    async def test_account_pages_explain_the_errors(self):
        key = server.ADMINKEY
        for path, data, text in (
                ("/login", {"name": "<b>", "password": "a"}, "no user with this name"),
                ("/login", {"name": "anna", "password": "x"}, "Wrong password"),
                ("/register", {"name": "carl", "password": "", "admin_key": key}, "Choose a user name"),
                ("/register", {"name": "carl", "password": "c", "admin_key": "x"}, "Wrong admin key"),
                ("/register", {"name": "anna", "password": "c", "admin_key": key}, "already taken")):
            response = await self.post(path, **data)
            self.assertIn(text, response.body.decode())
            self.assertNotIn("<b>\"", response.body.decode())
        response = await self.post("/register", name="carl", password="c", admin_key=key)
        self.assertEqual(response.headers["Location"], "/login?registered=1")
        cookie = await self.login("carl", "c")
        response = await self.post("/login", name="carl", password="c")
        self.assertIn("already logged in", response.body.decode())
        for method, body in (("GET", None), ("POST", "")):      # without a login
            response = await self.http_client.fetch(self.get_url("/logout"), method=method, body=body,
                                                    follow_redirects=False, raise_error=False)
            self.assertEqual(response.headers["Location"], "/login")
        response = await self.http_client.fetch(self.get_url("/logout"), headers={"Cookie": cookie})
        self.assertIn(b"carl", response.body)

    @gen_test
    async def test_driving(self):
        anna = await self.socket("/control", await self.login("anna", "a"))
        self.assertTrue(json.loads(await anna.read_message())["driving"])
        bob = await self.socket("/control", await self.login("bob", "b"))
        self.assertEqual(json.loads(await bob.read_message())["driver"], "anna")

        await bob.write_message(json.dumps(LEFT))
        self.assertEqual(json.loads(await bob.read_message())["type"], "error")
        # A malformed message must not block the following ones
        await anna.write_message("{")
        self.assertEqual(json.loads(await anna.read_message())["type"], "error")
        await anna.write_message(json.dumps(LEFT))
        anna.close()
        self.assertIsNone(json.loads(await bob.read_message())["driver"])
        self.assertEqual(self.bridge.sent, [("base", 50, 0, 0), ("base", 0, 0, 0)])

    @gen_test
    async def test_audio(self):
        annaCookie, bobCookie = await self.login("anna", "a"), await self.login("bob", "b")
        control = await self.socket("/control", annaCookie)
        await control.read_message()

        listener = await self.socket("/wsc", bobCookie)
        await listener.write_message(json.dumps({"play": True, "audioPort": "audio"}))
        self.assertEqual(json.loads(await listener.read_message())["type"], "error")
        await listener.write_message(json.dumps({"play": True, "audioPort": "/audio:o"}))
        while self.bridge.source is None:
            await self.asyncWait()
        self.bridge.sounds = [(2, 1, 16000, b"\1\0\2\0")]
        self.broadcaster.poll()
        self.assertEqual(json.loads(await listener.read_message()),
                         {"type": "format", "samples": 2, "channels": 1, "frequency": 16000})
        self.assertEqual(await listener.read_message(), b"\1\0\2\0")

        for cookie, data in ((bobCookie, b"\3\0"), (annaCookie, b"\4\0")):
            mic = await self.socket("/wsa", cookie)
            await mic.write_message(data, binary=True)
            await self.asyncWait()
            mic.close()
        self.assertEqual(self.bridge.mic, [b"\4\0"])

    async def asyncWait(self):
        import asyncio
        await asyncio.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
