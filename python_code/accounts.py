"""Users and secrets. They are kept in a folder outside the repository."""
import hashlib
import hmac
import os
import secrets
import socket
import sqlite3
import subprocess

MIN_PASSWORD = 8
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


class AccountError(ValueError):
    """The message can be shown to the user."""


def defaultDataPath():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "yarp-web-teleop")


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)


class UserStore(object):

    def __init__(self, path):
        self._db = sqlite3.connect(path)
        self._db.execute("CREATE TABLE IF NOT EXISTS users"
                         " (name TEXT PRIMARY KEY, salt BLOB NOT NULL, hash BLOB NOT NULL)")

    def close(self):
        self._db.close()

    def exists(self, name):
        return self._db.execute("SELECT 1 FROM users WHERE name=?", (name,)).fetchone() is not None

    async def add(self, name, password, run):
        """`run` executes a slow function without blocking the server."""
        if not name or len(name) > 40 or not name.isprintable():
            raise AccountError("Choose a user name of at most 40 characters.")
        if len(password) < MIN_PASSWORD:
            raise AccountError("Choose a password of at least {0} characters.".format(MIN_PASSWORD))
        salt = secrets.token_bytes(16)
        digest = await run(_hash, password, salt)
        try:
            with self._db:
                self._db.execute("INSERT INTO users VALUES (?,?,?)", (name, salt, digest))
        except sqlite3.IntegrityError:
            raise AccountError("This user name is already taken. Choose another one.")

    async def check(self, name, password, run):
        row = self._db.execute("SELECT salt, hash FROM users WHERE name=?", (name,)).fetchone()
        # An unknown user takes the same time, so that the names cannot be guessed
        salt, expected = row or (b"0" * 16, b"")
        return hmac.compare_digest(await run(_hash, password, salt), expected)


class DataFolder(object):

    def __init__(self, path):
        self.path = path
        os.makedirs(path, mode=0o700, exist_ok=True)

    def usersFile(self):
        path = os.path.join(self.path, "users.db")
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        return path

    def secret(self, name, length=32):
        """The content of a file, created with a random value the first time."""
        path = os.path.join(self.path, name)
        try:
            with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as output:
                output.write(secrets.token_urlsafe(length) + "\n")
            print("Created {0}".format(path))
        except FileExistsError:
            pass
        with open(path) as source:
            value = source.read().strip()
        if not value:
            raise AccountError("The file {0} is empty. Write a value in it, or delete it.".format(path))
        return value

    def certificate(self):
        """Folder and name of the HTTPS certificate, self-signed if there is none."""
        folder = os.path.join(self.path, "certificates")
        crt, key = os.path.join(folder, "host.crt"), os.path.join(folder, "host.key")
        if not (os.path.exists(crt) and os.path.exists(key)):
            os.makedirs(folder, mode=0o700, exist_ok=True)
            host = socket.gethostname()
            try:
                subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825",
                                "-subj", "/CN=" + host[:64],
                                "-addext", "subjectAltName=DNS:{0},DNS:localhost,IP:127.0.0.1".format(host),
                                "-keyout", key, "-out", crt], check=True, capture_output=True, text=True)
            except (OSError, subprocess.CalledProcessError) as e:
                raise AccountError("Cannot create the HTTPS certificate: {0}. Put host.crt and host.key in {1}, "
                                   "or use --no_ssl.".format(getattr(e, "stderr", None) or e, folder))
            os.chmod(key, 0o600)
            print("Created a self-signed certificate in {0}".format(folder))
        return folder, "host"
