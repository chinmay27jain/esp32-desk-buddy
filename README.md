# ESP32 Desk Buddy · V8

Tap once and the face looks startled. Tap twice and it smiles. Hold for two seconds and the OLED turns into a study stopwatch.

<p align="center">
  <img src="media/desk-buddy-front.png" width="620" alt="Desk Buddy on a wooden desk. A blue OLED face looks out from under an arch of jumper wires, with the slide switch and speaker to its right.">
</p>

<p align="center"><em>V8 breadboard prototype</em> · <a href="hardware/pins.md#prototype-layout">See the full build from above</a></p>

I built Desk Buddy to track study sessions, control music and ask questions without switching windows on my Mac. The ESP32 handles timing, touch, animation and audio I/O. The Mac handles speech recognition, language processing and music controls.

[Build and run](docs/setup.md) · [Circuit diagram](#circuit-diagram) · [Pin assignments](hardware/pins.md) · [Demo checklist](docs/demo.md) · [Offline tests](tests/test_v8.py)

## Try it

| Input | Response |
| --- | --- |
| One, two or three quick taps | Scared, happy or angry for a few seconds |
| Hold for two seconds | Start or stop the stopwatch. A completed session stays on screen for five seconds. |
| Switch ON, speak, switch OFF | Record up to five seconds. Wait for “Ready” before asking again. |
| “Pause Spotify” or “Play Next To Me” | Control the Mac player or search for a track by title |
| “Set your volume to 40 percent” | Adjust the speaker volume independently of Spotify |
| “What does I²S do?” | Hear a short answer from the local model |
| “Forget our conversation” | Clear the in-memory conversation history |
| Leave Buddy idle | Eyes glance, wink, yawn and eventually close. The display dims. |

The OLED supports eight expressions. Opening a coding app or switching to a reading app changes the default expression. A tap can temporarily take over the screen while the stopwatch keeps running.

## How it works

```mermaid
flowchart TD
    T["Touch and slide switch"] --> E["ESP32 · Arduino C++"]
    M["INMP441 microphone"] -->|I²S| E
    E -->|I²C| D["OLED face and timer"]
    E <-->|USB serial| P["Python on macOS"]
    P -->|PCM audio| W["whisper.cpp"]
    W -->|Transcript| P
    P -->|Music commands| A["Spotify on the Mac"]
    P <-->|Conversation| L["Ollama"]
    P <-->|Text and audio| S["macOS speech"]
    E -->|I²S| B["Mono amplifier and speaker"]
```

- **Input timing.** The firmware debounces the sensor for 25 ms and groups taps within a 600 ms window. A continuous hold triggers once.
- **Audio.** The microphone sends mono 16 kHz, 16-bit PCM to the Mac in blocks of up to 512 bytes. The ESP32 requests each reply block with `MORE`, so it can play a reply without buffering the entire recording.
- **Responsiveness.** Commands such as “pause” and “next track” go directly to Spotify via AppleScript. A song title goes to Spotify search. Other questions go to the local model. The Mac retains the last six conversation turns in memory.
- **Privacy.** The slide switch gates recording in firmware. Audio files are temporary. The program prints transcripts in Terminal and reads the frontmost app name locally. Spotify searches and authorization use the network. Keep session files and terminal recordings private.

## Circuit diagram

The ESP32 uses separate I²S connections for recording and playback. Follow **GPIO 23** to see how microphone audio reaches the ESP32, then **GPIO 25** to see how a reply reaches the amplifier.

[![Desk Buddy V8 signal map with GPIO assignments, audio direction, amplifier supply and leads to check](hardware/desk-buddy-v8.svg)](hardware/desk-buddy-v8.svg)

[Full schematic](hardware/schematic.svg) · [Pin table and wiring checks](hardware/pins.md) · [Editable KiCad project](hardware/kicad/desk-buddy-v8.kicad_pro)

## Verification

The V8 sketch compiled for the generic **ESP32 Dev Module** with Arduino-ESP32 3.3.13. The Mac host passed 16 offline tests using Python 3.13.5 in a Linux environment. Tests use simulated board input and mocked services. The [demo checklist](docs/demo.md) covers the remaining physical and macOS checks.
