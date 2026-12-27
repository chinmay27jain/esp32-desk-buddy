# ESP32 Desk Buddy

Tap once and the face looks startled. Tap twice and it smiles. Hold your finger down and the same little OLED becomes a study stopwatch.

I built Desk Buddy to let me start a study session, control music and ask a question without switching windows on my Mac. The ESP32 handles the physical interface. A Python program on the Mac handles speech recognition, local AI responses and Spotify controls.

**Project status** — Working hardware prototype. This first snapshot documents the design and [demo checks](docs/demo.md). The Arduino sketch and Python application are pending review, so this snapshot cannot run on its own.

## Controls

| Input | Response |
| --- | --- |
| One tap | Scared expression |
| Two taps | Happy expression |
| Three taps | Angry expression |
| Long press | Study mode with an elapsed-time stopwatch |
| Slide switch | Enable or disable microphone input |
| Voice command | Control Spotify playback on the Mac or ask a question and hear a spoken reply |

## How it works

```mermaid
flowchart TD
    T["Touch sensor"] --> E["ESP32 · Arduino C++"]
    S["Mic switch"] --> E
    M["INMP441 microphone"] -->|I²S| E
    E -->|I²C| D["OLED face and stopwatch"]
    E <-->|USB serial| P["Python on macOS"]
    P -->|Playback commands| A["Spotify on the Mac"]
    P <-->|Questions and replies| L["Local AI model"]
    E --> B["Amplifier and speaker"]
```

### Why split the work?

- **Timing.** A single tap could be the beginning of a double or triple tap. The firmware groups taps before choosing an expression and treats a sustained press as a separate action.
- **Memory.** The ESP32 handles audio in small buffers. The Mac has the memory and processing capacity for speech recognition and the language model.
- **Audio routing.** Music plays on the Mac. The small speaker on Desk Buddy plays spoken replies, so giving a command does not require moving music playback to the device.

## Hardware

| Part | Role |
| --- | --- |
| ESP32 development board | Reads inputs, drives the display and exchanges data with the Mac |
| 0.96-inch I²C OLED | Displays facial expressions and elapsed time |
| Capacitive touch module | Detects taps and holds |
| Slide switch | Controls microphone availability |
| INMP441 I²S microphone | Captures speech |
| PAM8403 amplifier and 8 Ω, 0.5 W speaker | Play spoken feedback |
| USB data cable | Connects the board to the Mac |

The exact board variant and GPIO assignments still need to be checked against the assembled prototype and the final sketch before a wiring guide can be published.

## Next checks

- Repeat several voice commands in one session and check whether the device stays responsive.
- Restart the Python app and check whether Spotify authorization persists.
- Add a visible microphone state indicator and timed Pomodoro intervals alongside the stopwatch.
