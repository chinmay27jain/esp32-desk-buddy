# Desk Buddy demo checks

Use the working prototype with its matching Arduino sketch and Mac application. Run the checks before filming. These are expected behaviors, not recorded test results.

## A 45-second walkthrough

| Time | Action | What the viewer should see or hear |
| --- | --- | --- |
| 0–5 s | Frame the assembled board, screen and sensor together. | The idle face is visible and the touch pad is in reach. |
| 5–15 s | Tap once, twice, then three times, pausing between groups. | The face changes from scared to happy to angry. |
| 15–23 s | Hold the sensor for two seconds to start the stopwatch. | The screen switches to a stopwatch and the seconds advance. |
| 23–34 s | Wait for Ready. Switch ON, say “Pause Spotify”, then switch OFF. | The player on the Mac changes to paused. Keep the music muted in the recording. |
| 34–45 s | Wait for Ready. Switch ON, ask “What does I²C do?” and switch OFF. | A spoken reply comes from Desk Buddy. Keep the speaker in frame. |

Frame the display tightly enough to read it. Keep private notifications, terminal history, authorization pages and account details out of the shot.

## Reliability checks

| Check | Procedure | Pass condition |
| --- | --- | --- |
| Gesture recognition | Try five separate sets of double taps. | Each set produces one happy response without a stray single-tap response. |
| Stopwatch | Compare one minute of elapsed time with a second timer. | The display advances throughout. Record any difference in seconds. |
| Microphone switch | Say a command with the switch OFF. Repeat between ON and OFF. | The first command is ignored and the second works. This tests behavior only. |
| Command routing | Alternate a music command and a short question three times. | Each request goes to the right function and the device accepts the next one. |
| Spotify session | Restart the host and search for a specific track by title. Simple pause and resume commands bypass the Web API. | Playback changes without another sign-in while authorization remains valid. |

For any failure, record the input, expected response, observed response and whether a restart was needed. Keep raw audio and private logs local.
