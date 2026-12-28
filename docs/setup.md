# Run Desk Buddy V8

Run these commands in the repository root. If the ESP32 is already running the working V8 sketch, leave it in place. The included sketch matches that file byte for byte.

## 1. Prepare the Mac

This host uses Python 3.13, macOS `say` with the Samantha voice, `afconvert`, `osascript` and the Spotify desktop app. Allow the terminal or editor to control Spotify and System Events when macOS asks, if you want music controls and app-based moods.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r software/requirements.txt
python -m unittest discover -s tests -v
python -m serial.tools.list_ports
```

The tests can also run on Linux. They require no access to Spotify, a microphone, a board or a model. In a new terminal, activate the virtual environment again.

Install [whisper.cpp](https://github.com/ggml-org/whisper.cpp) so `whisper-cli` is on your PATH. Keep the English base model outside Git. The default path is `~/desk buddy/models/ggml-base.en.bin`. If you already have that model, reuse it. Start [Ollama](https://ollama.com/) and download the [Llama 3.2 3B model](https://ollama.com/library/llama3.2:3b) once.

```bash
command -v whisper-cli
ollama pull llama3.2:3b
```

Ollama should answer locally at `http://127.0.0.1:11434/api/chat`. The script uses a local HTTP request and needs no Python Ollama package.

## 2. Prepare the ESP32

Review the [pin assignments](../hardware/pins.md). For a fresh installation, open [the sketch](../firmware/DeskBuddy_V8/DeskBuddy_V8.ino) in Arduino IDE, select the actual board and USB port, then verify and upload. Close Serial Monitor before starting Python.

| Build dependency | Version used in the compile check |
| --- | --- |
| ESP32 by Espressif Systems | 3.3.13, generic ESP32 Dev Module |
| Adafruit GFX Library | 2.0.1 |
| Adafruit SSD1306 | 2.5.18 |
| Adafruit BusIO | 1.17.4 |

`Wire` and `ESP_I2S` come with the ESP32 core. The compile check used the target `esp32:esp32:esp32`. With those versions installed, it can be repeated from the project root.

```bash
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/DeskBuddy_V8
```

## 3. Connect Spotify for track search

Basic playback uses AppleScript. Song search uses [Spotify authorization with PKCE](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow).

1. If you already linked this V8 app, try `python software/buddy_v8.py --check-spotify` first. This runs a live search.
2. For a new link, register the exact [redirect URI](https://developer.spotify.com/documentation/web-api/concepts/redirect_uri) `http://127.0.0.1:8888/callback` in your Spotify developer app.
3. Run `python software/buddy_v8.py --connect-spotify`. During setup the script can read a literal client ID from an existing local `~/desk buddy/spotify_search.py`. Otherwise paste only your app’s client ID when prompted. Approve access in your browser.
4. Run `python software/buddy_v8.py --check-spotify` to confirm the saved login works.

Keep the client ID file and authorization cache in `~/Library/Application Support/DeskBuddy/`. The local session file contains sensitive tokens. Do not copy that directory, the old helper script or a Spotify client secret into the repository. A revoked refresh token requires connecting again.

## 4. Start the host

Start with the microphone switch OFF. Replace the example port if your Mac lists a different one.

```bash
python software/buddy_v8.py --port /dev/cu.usbserial-0001
```

To use a different model location or show the idle animation sooner, use the optional arguments below. Replace the path with an existing model file.

```bash
python software/buddy_v8.py --port /dev/cu.usbserial-0001 --whisper-model "$HOME/desk buddy/models/ggml-base.en.bin" --demo
```

Wait for **Ready**. Switch ON, speak, then switch OFF. The firmware stops recording after five seconds even if the switch stays on. Leave it OFF until the next Ready message. Use Control+C to end the Python program. Saying “stop” pauses music.

## If a check fails

| Symptom | First check |
| --- | --- |
| No V8 response | Confirm the port, close Serial Monitor, and check that the board is running V8 at 460800 baud. |
| OLED error | Confirm the SSD1306 address and SDA/SCL assignments. The sketch stops during startup if the display is missing. |
| No transcript | Check the microphone slot, the local model path and `whisper-cli`. Very short clips under 120 ms are skipped. |
| Search fails but pause works | Run the Spotify check. Search uses the Web API and pause uses the desktop app. |
| No spoken response | Check the Samantha voice, Ollama model, volume and I²S output stage. |
| Incomplete USB audio | The current Python loop stops on malformed or truncated audio. Return the switch to OFF, verify the cable and port, then restart the host. |

See the [demo checklist](demo.md) for checks on real hardware.
