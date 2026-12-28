"""Offline checks for Desk Buddy. No physical board, active account or Mac required."""

import io
import json
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from software import buddy_v8 as buddy

REPO = Path(__file__).resolve().parents[1]


class FakeBoard:
    def __init__(self, data=b""):
        self.rx = io.BytesIO(data)
        self.writes = []

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def read_until(self, delimiter, limit):
        line = self.rx.readline(limit)
        if not line:
            raise EOFError("End of simulated board input")
        return line

    def read(self, size):
        return self.rx.read(size)


class SerialTests(unittest.TestCase):
    def test_firmware_contract(self):
        ino = (REPO / "firmware/DeskBuddy_V8/DeskBuddy_V8.ino").read_text()
        self.assertIn(f"Serial.begin({buddy.BAUD})", ino)
        for term in [
            "PING",
            "V8_READY",
            "IDLE",
            "WAIT",
            "DEMO",
            "NORMAL",
            "WAKE",
            "EMOTION:",
            "START",
            "STOP",
            "VOICE:",
            "MORE",
            "DONE",
            *buddy.allowed,
        ]:
            self.assertIn('"' + term + '"', ino)
        self.assertIn("PCM:%d", ino)
        self.assertIn("int16_t pcm[256]", ino)
        self.assertIn("remaining>4096", ino)

    def test_custom_port_and_whisper_path(self):
        with patch.object(
            sys,
            "argv",
            ["buddy_v8.py", "--port", "/dev/test", "--whisper-model", "audio model.bin"],
        ):
            args = buddy.spotify_setup()
        self.assertEqual(args.port, "/dev/test")
        self.assertEqual(args.whisper_model, Path("audio model.bin"))

    def test_startup_handshake(self):
        fake = FakeBoard(b"V8_READY\r\n")
        with patch.object(buddy, "board", fake, create=True), patch.object(buddy.time, "sleep"):
            buddy.connect()
        self.assertEqual(fake.writes, [b"PING\n"])

    def test_reply_crosses_packet_boundary(self):
        data = bytes(range(256)) * 16 + b"\x0a\x00"
        fake = FakeBoard(b"ACK:HAPPY\r\nMORE\r\nMORE\r\nDONE\r\n")
        with patch.object(buddy, "board", fake, create=True):
            buddy.stream_audio(data)
        self.assertEqual(fake.writes, [b"VOICE:4098\n", data[:4096], data[4096:]])

    def test_invalid_reply_sizes(self):
        for data in [b"", b"\x01", bytes(1920002)]:
            with self.assertRaises(ValueError):
                buddy.stream_audio(data)

    def test_board_refuses_speech(self):
        fake = FakeBoard(b"ERR:SPEAKER\r\n")
        with patch.object(buddy, "board", fake, create=True):
            with self.assertRaisesRegex(RuntimeError, "ERR:SPEAKER"):
                buddy.stream_audio(bytes(200))
        self.assertEqual(fake.writes, [b"VOICE:200\n"])

    def test_receive_pcm_and_return_to_idle(self):
        packet = bytes(range(256)) * 2
        fake = FakeBoard(b"START\r\n" + (b"PCM:512\n" + packet) * 8 + b"STOP\r\n")
        with (
            patch.object(buddy, "board", fake, create=True),
            patch.object(buddy, "connect"),
            patch.object(buddy.threading, "Thread"),
            patch.object(buddy, "speak"),
            patch.object(buddy, "transcribe", return_value="pause") as transcribe,
            patch.object(buddy, "respond") as respond,
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaises(EOFError):
                buddy.run(demo=True)
        transcribe.assert_called_once_with(packet * 8)
        respond.assert_called_once_with("pause")
        self.assertIn(b"DEMO\n", fake.writes)
        self.assertEqual(fake.writes[-2], b"IDLE\n")

    def test_transcription_audio_and_cleanup(self):
        seen = []

        def fake_whisper(cmd, **kwargs):
            self.assertEqual(cmd[0], "whisper-cli")
            path = Path(cmd[cmd.index("-f") + 1])
            seen.append(path)
            with wave.open(str(path)) as recording:
                self.assertEqual(recording.getparams()[:3], (1, 2, 16000))
                self.assertEqual(
                    recording.readframes(recording.getnframes())[3200:7200], b"\x07\x00" * 2000
                )
            return "hello\n"

        with patch.object(buddy.subprocess, "check_output", side_effect=fake_whisper):
            self.assertEqual(buddy.transcribe(b"\x07\x00" * 2000), "hello")
        self.assertFalse(seen[0].exists())


class RoutingTests(unittest.TestCase):
    def test_spotify_actions(self):
        for text, expected in [
            ("Buddy, pause Spotify.", "pause"),
            ("Please resume playback", "play"),
            ("play the next track", "next track"),
            ("Previous song", "previous track"),
            ("Play Next To Me", None),
            ("What is I2C?", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(buddy.playback_action(buddy.command_text(text)), expected)

    def test_song_name_is_preserved(self):
        with (
            patch.object(buddy, "play_song") as play,
            patch.object(buddy, "send"),
            patch.object(buddy.time, "sleep"),
            redirect_stdout(io.StringIO()),
        ):
            buddy.respond("Play Next To Me on Spotify.")
        play.assert_called_once_with("next to me")

    def test_chat_and_volume(self):
        with (
            patch.object(buddy, "chat") as chat,
            patch.object(buddy, "speak") as speak,
            patch.object(buddy, "voice_percent", 100),
            redirect_stdout(io.StringIO()),
        ):
            buddy.respond("What is I2S?")
            chat.assert_called_once_with("What is I2S?")
            buddy.respond("Set your volume to 45 percent.")
            self.assertEqual(buddy.voice_percent, 45)
            speak.assert_called_once()
            with self.assertRaises(ValueError):
                buddy.respond("Set voice volume to 125.")

    def test_app_moods(self):
        self.assertEqual(buddy.get_emotion("Visual Studio Code"), "CURIOUS")
        self.assertEqual(buddy.get_emotion("Preview"), "HAPPY")
        self.assertEqual(buddy.get_emotion("Finder"), "NEUTRAL")

    def test_ollama_reply_emotion_and_history_limit(self):
        with (
            patch.object(buddy, "history", []),
            patch.object(buddy, "send") as face,
            patch.object(buddy, "speak") as speak,
            redirect_stdout(io.StringIO()),
            patch.object(buddy.urllib.request, "urlopen") as post,
        ):
            for _ in range(7):
                post.return_value = io.BytesIO(b'{"message":{"content":"[HAPPY] Hello."}}')
                buddy.chat("Hi")
            self.assertEqual(len(buddy.history), 12)
        messages = json.loads(post.call_args.args[0].data)["messages"]
        self.assertEqual(len(messages), 14)  # System, twelve prior messages, new question.
        self.assertEqual(messages[-1]["content"], "Hi")
        face.assert_called_with("HAPPY")
        speak.assert_called_with("Hello.")


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        location = patch.object(buddy, "APP_DIR", Path(tmp.name) / "test-session")
        location.start()
        self.addCleanup(location.stop)
        self.cache = buddy.BuddyCache()

    def test_cache_file_permissions(self):
        self.cache.save_token_to_cache(
            dict(refresh_token="fake", access_token="dummy", expires_at=1)
        )
        self.assertEqual(self.cache.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.cache.get_cached_token()["expires_at"], 1)

    def test_incomplete_cache_reuses_refresh_flow(self):
        (buddy.APP_DIR / "client-id.txt").write_text("0" * 32)
        self.cache.path.write_text(json.dumps(dict(refresh_token="fake")))
        with (
            patch.object(
                buddy.SpotifyPKCE, "refresh_access_token", return_value={"access_token": "dummy"}
            ) as refresh,
            patch.object(buddy, "Spotify") as api,
        ):
            buddy.spotify_client()
        refresh.assert_called_once_with("fake")
        self.assertEqual(api.call_args.kwargs["auth"], "dummy")

    def test_missing_login_does_not_open_browser(self):
        with patch.object(buddy.SpotifyPKCE, "get_access_token") as login:
            with self.assertRaises(buddy.LoginNeeded):
                buddy.spotify_client()
        login.assert_not_called()


if __name__ == "__main__":
    unittest.main()
