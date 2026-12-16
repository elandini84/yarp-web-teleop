import os
import wave
from datetime import datetime

from python_code.internal_handlers.credential_handlers.AuthenticatedSocket import AuthenticatedSocket

MIC_RATE = 16000    # produced by static/js/downsampling-processor.js
MAX_FRAME = 64 * 1024


class AudioInHandler(AuthenticatedSocket):
    """From the browser microphone to the robot. Only who drives can speak."""

    def initialize(self, hub, bridge, recordPath=None):
        self._hub = hub
        self._bridge = bridge
        self._recordPath = recordPath
        self._recorded = []

    def on_message(self, message):
        if isinstance(message, str):
            # The page sends a text message when the user stops talking
            self._saveRecording()
            return
        if not message or len(message) % 2 or len(message) > MAX_FRAME:
            return
        if not self._hub.isDriverUser(self.user):
            return
        if self._recordPath:
            self._recorded.append(message)
        self._bridge.send_microphone(message, MIC_RATE)

    def on_close(self):
        self._saveRecording()

    def _saveRecording(self):
        if not self._recorded:
            return
        name = datetime.now().strftime("sound_%Y%m%d_%H%M%S_%f.wav")
        with wave.open(os.path.join(self._recordPath, name), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(MIC_RATE)
            output.writeframes(b"".join(self._recorded))
        self._recorded = []
