"""Mac host for Desk Buddy V8. Handles USB audio, app moods, speech and music."""

import argparse
import ast
import json
import math
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from array import array
from contextlib import contextmanager
from pathlib import Path

import serial
from spotipy import Spotify
from spotipy.cache_handler import CacheHandler
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyOauthError, SpotifyPKCE

PORT = "/dev/cu.usbserial-0001"
BAUD = 460800

APP_SCRIPT = """
tell application "System Events"
    get name of first application process whose frontmost is true
end tell
"""


def get_active_app():
    try:
        return (
            subprocess.check_output(
                ["osascript", "-e", APP_SCRIPT],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            or None
        )
    except (subprocess.SubprocessError, OSError):
        return None


def get_emotion(app):
    name = app.casefold()
    if name in {
        "code",
        "visual studio code",
        "arduino ide",
        "arduino",
        "xcode",
        "terminal",
        "iterm2",
    }:
        return "CURIOUS"
    if name in {"preview", "books", "pages", "microsoft word", "notion"}:
        return "HAPPY"
    return "NEUTRAL"


ROOT = Path.home() / "desk buddy"
WHISPER_MODEL = ROOT / "models" / "ggml-base.en.bin"
history = []

mood = "NEUTRAL"
app_changed = threading.Event()
allowed = "NEUTRAL HAPPY SAD ANGRY CONFUSED CURIOUS SLEEPY SCARED".split()

# Spotify authorization is shared across project folders, outside the source tree.

APP_DIR = Path.home() / "Library" / "Application Support" / "DeskBuddy"
CALLBACK = "http://127.0.0.1:8888/callback"
CONNECT = "Run the setup command again with --connect-spotify."


class LoginNeeded(RuntimeError):
    pass


class BuddyCache(CacheHandler):
    """Store only this app's Spotify session in an owner-only local file."""

    def __init__(self):
        APP_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
        APP_DIR.chmod(0o700)
        self.path = APP_DIR / "spotify-session.json"

    def get_cached_token(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("refresh_token"), str):
            return None
        if not data["refresh_token"].strip():
            return None
        # Recover an incomplete local session through the existing refresh flow.
        expiry = data.get("expires_at")
        access = data.get("access_token")
        if (
            type(expiry) not in (int, float)
            or (isinstance(expiry, float) and not math.isfinite(expiry))
            or not isinstance(access, str)
            or not access.strip()
        ):
            data["expires_at"] = 0
        return data

    def save_token_to_cache(self, token_info):
        info = dict(token_info)
        info.setdefault("scope", "")
        if not info.get("refresh_token") or not info.get("access_token"):
            raise LoginNeeded("Incomplete Spotify authorization. " + CONNECT)
        # NamedTemporaryFile is created with 0600 permissions. Replace atomically.
        with tempfile.NamedTemporaryFile(dir=APP_DIR, mode="w", delete=False) as tmp:
            temp_path = Path(tmp.name)
            try:
                json.dump(info, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(temp_path, self.path)
            finally:
                temp_path.unlink(missing_ok=True)


def get_id():
    # Read a literal CLIENT_ID without running the old interactive helper.
    try:
        tree = ast.parse((ROOT / "spotify_search.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "CLIENT_ID"
                and isinstance(node.value, ast.Constant)
            ):
                value = str(node.value.value).strip()
                if re.fullmatch(r"[a-fA-F0-9]{32}", value):
                    return value
    except (OSError, SyntaxError, UnicodeError):
        pass
    value = input("Paste the Spotify app Client ID (never the secret): ").strip()
    if not re.fullmatch(r"[a-fA-F0-9]{32}", value):
        raise ValueError("Expected a 32-character Spotify Client ID.")
    return value


def spotify_client(connect=False):
    cache = BuddyCache()
    id_path = APP_DIR / "client-id.txt"
    if connect:
        client_id = get_id()
    elif id_path.exists():
        client_id = id_path.read_text().strip()
    else:
        raise LoginNeeded("Spotify is not linked. " + CONNECT)
    manager = SpotifyPKCE(
        client_id=client_id,
        redirect_uri=CALLBACK,
        cache_handler=cache,
        state=secrets.token_urlsafe(24),
        requests_timeout=15,
    )
    if connect:
        print("Approve Desk Buddy in your browser once. No password goes into this terminal.")
        manager.get_access_token(check_cache=False)
        id_path.write_text(client_id)
    cached = cache.get_cached_token()
    if not cached:
        raise LoginNeeded("No saved Spotify authorization. " + CONNECT)
    try:
        if manager.is_token_expired(cached):
            cached = manager.refresh_access_token(cached["refresh_token"])
    except SpotifyOauthError as exc:
        if getattr(exc, "error", None) == "invalid_grant" or "invalid_grant" in str(exc):
            cache.path.unlink(missing_ok=True)
            raise LoginNeeded("Spotify authorization expired or was revoked. " + CONNECT) from None
        raise RuntimeError(
            "Spotify refresh failed. Check your connection and app settings."
        ) from None
    # Pass a token directly. Voice interaction can never launch a sign-in prompt.
    return Spotify(auth=cached["access_token"], requests_timeout=12, retries=1)


def lookup(query, connect=False):
    client = spotify_client(connect)
    try:
        return client.search(q=query, type="track", limit=5)["tracks"]["items"]
    except SpotifyException as exc:
        if exc.http_status == 401:
            raise LoginNeeded("Spotify rejected the session. " + CONNECT) from None
        raise RuntimeError(
            f"Spotify search returned HTTP {exc.http_status}. Check app access or try later."
        ) from None


def play_song(song):
    query = re.sub(r"\s+by\s+", " ", song, count=1, flags=re.I)
    tracks = lookup(query)
    for track in tracks:
        uri = (track or {}).get("uri", "")
        if re.fullmatch(r"spotify:track:[A-Za-z0-9]{22}", uri):
            print(
                "Spotify match:",
                track.get("name"),
                "-",
                ", ".join(a["name"] for a in track["artists"]),
            )
            subprocess.run(
                ["osascript", "-e", f'tell application "Spotify" to play track "{uri}"'],
                check=True,
                timeout=15,
            )
            return
    raise RuntimeError("No matching Spotify track found.")


def spotify_setup():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--connect-spotify", action="store_true")
    group.add_argument("--check-spotify", action="store_true")
    parser.add_argument("--demo", action="store_true", help="Short idle timings for this run")
    parser.add_argument("--port", default=PORT, help="USB serial port (default: %(default)s)")
    parser.add_argument(
        "--whisper-model",
        type=Path,
        default=WHISPER_MODEL,
        help="Path to a local whisper.cpp model file",
    )
    args = parser.parse_args()
    if args.connect_spotify or args.check_spotify:
        try:
            lookup("Starboy The Weeknd", connect=args.connect_spotify)
        except (LoginNeeded, OSError, ValueError, RuntimeError) as exc:
            raise SystemExit(str(exc)) from None
        except Exception as exc:
            raise SystemExit(
                f"Spotify setup failed ({type(exc).__name__}). Check connection, Client ID and redirect URI."
            ) from None
        print(
            "Spotify connected and saved."
            if args.connect_spotify
            else "Saved Spotify login works."
        )
        raise SystemExit(0)
    return args


def send(face):
    board.write(("EMOTION:" + face + "\n").encode())


def apps():
    global mood
    previous = None
    while True:
        app = get_active_app()
        if app:
            mood = get_emotion(app)
            if previous and app != previous:
                app_changed.set()
            previous = app
        time.sleep(3)


def transcribe(audio):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "speech.wav"
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            # Pad short button presses with silence; keep the original PCM samples.
            w.writeframes(bytes(3200) + audio + bytes(max(4800, 32000 - len(audio))))
        return subprocess.check_output(
            ["whisper-cli", "-m", str(WHISPER_MODEL), "-f", str(path), "-nt", "-np"],
            text=True,
            timeout=60,
        ).strip()


def command_text(question):
    """Normalize spoken requests only for routing. Ollama still gets the full question."""
    text = " ".join(question.lower().split()).strip(" .!?")
    text = re.sub(r"^(?:hey[ ,]+)?buddy[ ,.!]+", "", text)
    text = re.sub(
        r"^(?:please[ ,]+)?(?:(?:can|could|would|will) you[ ,]+)?"
        r"(?:please[ ,]+)?(?=(?:play|pause|stop|resume|skip|next|previous|set volume)\b)",
        "",
        text,
    )
    text = re.sub(r"[, ]+please$", "", text)
    text = re.sub(r"[, ]+(?:on|from|using) spotify$", "", text)
    if text.startswith("play "):
        # Whisper commonly writes this artist name as two ordinary words.
        text = re.sub(r" by the weekend$", " by the weeknd", text)
    return text.strip(" ,.!?")


def playback_action(text):
    # Match the entire command. "Play Next To Me" is a song search.
    words = re.sub(r"[,!?.]+", " ", text.lower())
    words = " ".join(words.split())
    words = re.sub(r"^(?:hey )?buddy ", "", words)
    words = re.sub(r"^(?:please )?(?:(?:can|could|would|will) you )?(?:please )?", "", words)
    words = re.sub(r" please$", "", words)
    words = re.sub(r" (?:on|from) spotify$", "", words)
    obj = r"(?:(?:the |this |my |current |the current )?(?:song|track|music|playback|audio)|spotify|it|that|this)"
    if re.fullmatch(r"(?:pause|stop|pause playing)(?: " + obj + r")?", words):
        return "pause"
    if re.fullmatch(r"(?:play|resume|unpause|continue)(?: " + obj + r")?", words):
        return "play"
    if re.fullmatch(r"skip(?: " + obj + r"| this one| that one)?", words):
        return "next track"
    direction = re.fullmatch(
        r"(?:(?:play|go to|switch to|skip to|move to|put on) )?(?:the )?"
        r"(next|previous)(?: song| track| one)?",
        words,
    )
    if direction:
        return direction[1] + " track"
    if re.fullmatch(r"(?:change|switch) (?:the |this )?(?:song|track)", words):
        return "next track"
    return None


voice_percent = 100


def wait_for(expected, seconds=6):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        line = board.read_until(b"\n", 128).decode(errors="replace").strip()
        if line == expected:
            return
        if line.startswith(("ERR:", "OLED ", "MIC_ERROR")):
            raise RuntimeError(line)
        if line and not line.startswith("ACK:"):
            print("Board:", line)
    raise RuntimeError(f"No {expected} response. Check the V8 upload and USB connection.")


def connect():
    time.sleep(2)
    for attempt in range(4):
        board.write(b"PING\n")
        try:
            wait_for("V8_READY", 1)
            return
        except RuntimeError as exc:
            if not str(exc).startswith("No "):
                raise
    raise RuntimeError(
        "V8 did not respond. Close Serial Monitor, check port and upload DeskBuddy_V8."
    )


def spotify_script(command):
    return subprocess.check_output(
        [
            "osascript",
            "-e",
            'if application "Spotify" is running then\n'
            'tell application "Spotify"\n' + command + "\nend tell\nend if",
        ],
        text=True,
        timeout=4,
        stderr=subprocess.DEVNULL,
    ).strip()


@contextmanager
def quieter_music():
    previous = lowered = None
    try:
        try:
            v = spotify_script("if player state is playing then return sound volume")
            if v.isdigit() and int(v) > 8:
                previous = int(v)
                lowered = max(5, previous // 4)
                spotify_script(f"set sound volume to {lowered}")
        except (OSError, subprocess.SubprocessError):
            print("Spotify volume control unavailable. Continuing speech.")
        yield
    finally:
        if previous is not None:
            try:
                spotify_script(f"if sound volume is {lowered} then set sound volume to {previous}")
            except (OSError, subprocess.SubprocessError):
                print("Check Spotify volume. Previous level was", previous)


def synthesize(text, greeting=False):
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "buddy.aiff"
        dest = Path(folder) / "buddy.wav"
        subprocess.run(
            ["say", "-v", "Samantha", "-r", "175", "-o", str(source)],
            input=text,
            text=True,
            check=True,
            timeout=35,
        )
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(source), str(dest)],
            check=True,
            timeout=20,
        )
        with wave.open(str(dest), "rb") as f:
            if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, 16000):
                raise ValueError("Unexpected speech format")
            samples = array("h", f.readframes(f.getnframes()))
    peak = max(map(abs, samples), default=0)
    if not peak:
        raise ValueError("Samantha produced silence. Check Mac voices.")
    limit = 160 * voice_percent
    out = array("h")
    if greeting:
        for freq in (523, 659, 784):
            out.extend(
                round(
                    voice_percent
                    * 100
                    * 0.35
                    * math.sin(math.pi * i / 1600) ** 2
                    * math.sin(2 * math.pi * freq * i / 16000)
                )
                for i in range(1600)
            )
        out.extend([0] * 1600)
    out.extend(round(s * limit / peak) for s in samples)
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def stream_audio(data):
    if not 0 < len(data) <= 1920000 or len(data) % 2:
        raise ValueError("Speech must be 60 seconds or less.")
    board.write(f"VOICE:{len(data)}\n".encode())
    for i in range(0, len(data), 4096):
        wait_for("MORE")
        block = data[i : i + 4096]
        if board.write(block) != len(block):
            raise RuntimeError("USB write incomplete")
    wait_for("DONE")


def speak(text, greeting=False):
    sound = synthesize(text, greeting)
    with quieter_music():
        stream_audio(sound)


def volume_control(text):
    global voice_percent
    words = re.sub(r"[,!?%.]", "", text).strip()
    words = re.sub(r"^(?:(?:can|could|would) you )?(?:please )?", "", words)
    words = re.sub(r" (?:please|percent)$", "", words)
    match = re.fullmatch(
        r"(?:set )?(your|voice|buddy|speaker|spotify|music) volume(?: to)? (\d+)", words
    )
    delta = re.fullmatch(
        r"(increase|raise|decrease|lower|turn up|turn down) (?:the )?(your|voice|buddy|speaker|spotify|music) volume",
        words,
    )
    if words in (
        "speak louder",
        "talk louder",
        "speak softer",
        "speak softly",
        "speak quieter",
        "talk quieter",
    ):
        value = voice_percent + (10 if "louder" in words else -10)
    elif match or delta:
        music = (match[1] if match else delta[2]) in ("music", "spotify")
        if match:
            value = int(match[2])
            if value > 100:
                raise ValueError("Use 0 to 100 percent")
        else:
            current = int(spotify_script("return sound volume")) if music else voice_percent
            value = current + (10 if delta[1] in ("increase", "raise", "turn up") else -10)
        if music:
            value = max(0, min(100, value))
            spotify_script(f"set sound volume to {value}")
            print("Spotify volume", value)
            return True
    else:
        return False
    voice_percent = max(0, min(100, value))
    print("Buddy volume", voice_percent)
    if voice_percent:
        speak(f"Voice at {voice_percent} percent.")
    return True


def chat(question):
    print("Chat request sent to Ollama...", flush=True)
    prompt = (
        "You are Buddy, CJ's friendly desk companion. "
        "Be warm, a little playful, and direct. When CJ asks about electronics, "
        "use beginner-friendly examples. When CJ is frustrated, acknowledge it "
        "and offer one useful next step. Never claim you can see CJ. "
        "Respond naturally to "
        "greetings and questions in one or two short spoken sentences in English. "
        "Use plain text, no Markdown or JSON. You may begin with a single "
        "emotion in square brackets, such as [HAPPY]. Available emotions: " + ", ".join(allowed)
    )
    user = dict(role="user", content=question)
    data = dict(
        model="llama3.2:3b",
        stream=False,
        messages=[dict(role="system", content=prompt), *history, user],
    )
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Ollama HTTP {exc.code}: {exc.read(400).decode(errors='replace')}"
        ) from exc
    except (TimeoutError, urllib.error.URLError) as exc:
        raise RuntimeError(
            f"Ollama connection failed: {exc}. Check ollama list in a second terminal."
        ) from exc
    if payload.get("error"):
        raise RuntimeError("Ollama: " + str(payload["error"]))
    answer = (payload.get("message", {}).get("content") or "").strip()
    face = "NEUTRAL"
    tag = re.match(r"^\[(" + "|".join(allowed) + r")\]\s*", answer, re.I)
    if tag:
        face = tag[1].upper()
        answer = answer[tag.end() :].strip()
    if answer.startswith("{"):
        try:
            obj = json.loads(answer)
        except ValueError:
            obj = {}
        for key in ("answer", "response", "reply", "message"):
            if isinstance(obj.get(key), str) and obj[key].strip():
                answer = obj[key].strip()
                face = str(obj.get("emotion", face)).upper()
                break
    if not answer:
        raise RuntimeError("Ollama returned an empty answer. Try again.")
    print("Buddy:", answer, flush=True)
    history.extend([user, dict(role="assistant", content=answer)])
    del history[:-12]
    send(face if face in allowed else "NEUTRAL")
    speak(answer)


def respond(question):
    question = re.sub(r"^(?:\s*(?:\[[^\]]*\]|\([^)]*\))\s*)+", "", question).strip()
    text = command_text(question)
    if not text:
        print("No clear speech detected. Switch ON, speak, then switch OFF.")
        send("CONFUSED")
        time.sleep(2)
        return
    if volume_control(text):
        return
    action = playback_action(text)
    if text.startswith(("set volume", "volume ")):
        n = re.search(r"\d+", text)
        if not n or int(n[0]) > 100:
            raise ValueError("Use a volume from 0 to 100")
        action = "set sound volume to " + str(int(n[0]))
    if action:
        print("Spotify control:", action, flush=True)
        script = 'tell application "Spotify" to ' + action
        if action in ("next track", "previous track") and text.startswith("play "):
            script += '\ntell application "Spotify" to play'
        subprocess.run(["osascript", "-e", script], check=True, timeout=10)
    elif text.startswith("play "):
        song = text[5:].strip()
        print("Spotify search:", song)
        play_song(song)
    elif text == "forget our conversation":
        history.clear()
        print("Memory cleared")
    else:
        chat(question)
        return
    send("HAPPY")
    time.sleep(0.25)


def ready():
    board.write(b"IDLE\n")
    send(mood)
    print("Ready! Switch ON to speak and OFF to finish. Wait for Ready before the next turn.")


def run(demo=False):
    audio = None
    connect()
    board.write(b"DEMO\n" if demo else b"NORMAL\n")
    if demo:
        print("Idle preview enabled. Sleep after 13 seconds.")
    board.write(b"WAIT\n")
    threading.Thread(target=apps, daemon=True).start()
    try:
        send("HAPPY")
        speak("Hey CJ! Your Desk Buddy is online.", True)
    except Exception as exc:
        print("Greeting failed:", exc)
    ready()
    next_update = time.monotonic() + 3
    while True:
        line = board.read_until(b"\n", 128).decode(errors="replace").strip()
        if line == "START":
            audio = bytearray()
            print("Listening...")
        elif line.startswith("PCM:"):
            size = int(line[4:])
            if not 0 < size <= 512 or size % 2:
                raise ValueError("Invalid audio header")
            chunk = board.read(size)
            if len(chunk) != size:
                raise ValueError("Incomplete USB audio")
            if audio is not None:
                audio.extend(chunk)
        elif line == "STOP" and audio is not None:
            try:
                print("Transcribing...")
                question = transcribe(audio) if len(audio) >= 3840 else ""
                print("You said:", question)
                respond(question)
            except Exception as error:
                print("Error:", error)
                board.write(b"IDLE\n")
                send("CONFUSED")
                time.sleep(1.5)
            audio = None
            ready()
        elif line and not line.startswith("ACK:"):
            print(line)
        if audio is None and app_changed.is_set():
            app_changed.clear()
            board.write(b"WAKE\n")
            send(mood)
        if audio is None and time.monotonic() >= next_update:
            send(mood)
            next_update = time.monotonic() + 3


if __name__ == "__main__":
    options = spotify_setup()
    WHISPER_MODEL = options.whisper_model.expanduser()
    try:
        with serial.Serial(options.port, BAUD, timeout=0.35, write_timeout=3) as board:
            run(options.demo)
    except KeyboardInterrupt:
        print("Buddy offline")
    except Exception as exc:
        raise SystemExit(f"Buddy stopped: {exc}") from None
