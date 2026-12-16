import asyncio
import os
import ssl
import stat
import subprocess
import sys
import tempfile
import unittest

from python_code.accounts import AccountError, DataFolder, UserStore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


async def run(function, *args):
    return function(*args)


class AccountsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "data")
        self.data = DataFolder(self.path)

    def mode(self, *names):
        return stat.S_IMODE(os.stat(os.path.join(self.path, *names)).st_mode)

    def test_passwords_are_not_stored(self):
        users = UserStore(self.data.usersFile())
        asyncio.run(users.add("anna", "my password", run))
        self.assertTrue(asyncio.run(users.check("anna", "my password", run)))
        for name, password in (("anna", "my passwore"), ("anna", ""), ("bob", "my password")):
            self.assertFalse(asyncio.run(users.check(name, password, run)))
        with self.assertRaises(AccountError):
            asyncio.run(users.add("anna", "other password", run))
        users.close()
        with open(self.data.usersFile(), "rb") as f:
            self.assertNotIn(b"my password", f.read())
        self.assertEqual((self.mode(), self.mode("users.db")), (0o700, 0o600))

    def test_secrets_are_created_once(self):
        key = self.data.secret("admin_key")
        self.assertGreater(len(key), 30)
        self.assertEqual(self.data.secret("admin_key"), key)
        self.assertEqual(self.mode("admin_key"), 0o600)
        self.assertNotEqual(self.data.secret("cookie_secret"), key)
        open(os.path.join(self.path, "admin_key"), "w").close()
        with self.assertRaises(AccountError):
            self.data.secret("admin_key")

    def test_certificate(self):
        folder, name = self.data.certificate()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(os.path.join(folder, name + ".crt"), os.path.join(folder, name + ".key"))
        self.assertEqual(self.mode("certificates", "host.key"), 0o600)
        before = os.stat(os.path.join(folder, "host.crt")).st_mtime_ns
        self.data.certificate()
        self.assertEqual(os.stat(os.path.join(folder, "host.crt")).st_mtime_ns, before)

    def test_simulated_mode_does_not_need_yarp(self):
        code = ("import sys; sys.modules['yarp'] = None; sys.argv = ['server.py', '--no_yarp', '--server_port', '1'];"
                "import server; o = server.readOptions(sys.argv); server.makeBridge(o); server.makeRelays(o);"
                "assert server.findInt(o, 'server_port', 0) == 1")
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


if __name__ == "__main__":
    unittest.main()
