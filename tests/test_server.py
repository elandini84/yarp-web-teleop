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


class ServerTest(AsyncHTTPTestCase):
    def get_app(self):
        db = sqlite3.connect(":memory:")
        server.createUsersTable(db)
        db.executemany("INSERT INTO users (name, password) VALUES (?, ?)", [("anna", "a"), ("bob", "b")])
        self.bridge = Bridge()
        self.hub = ControlHub(self.bridge)
        self.broadcaster = AudioBroadcaster(self.bridge)
        streams = {"camera": server.StreamSource(None, "host", 1), "map": "/static/images/map.png"}
        return Application(server.makeHandlers(streams, self.bridge, self.hub, self.broadcaster,
                                               db, 640, False, None), cookie_secret="test")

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
        for path in ("/control", "/wsa", "/wsc"):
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
    async def test_page_and_streams(self):
        cookie = {"Cookie": await self.login("anna", "a")}
        page = await self.http_client.fetch(self.get_url("/"), headers=cookie)
        self.assertIn(b"stopBtn", page.body)
        streams = await self.http_client.fetch(self.get_url("/streams"), headers=cookie)
        self.assertEqual(json.loads(streams.body), {"camera": "http://host:1/?action", "map": "/static/images/map.png"})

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
        await listener.write_message(json.dumps({"play": True, "audioPort": "/audio:o"}))
        while self.bridge.source is None:
            await self.asyncWait()
        self.bridge.sounds = [(2, 1, 16000, b"\1\0\2\0")]
        self.broadcaster.poll()
        self.assertEqual(json.loads(await listener.read_message()),
                         {"numSamples": 2, "numChannels": 1, "frequency": 16000})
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
