# V8 pin assignments

These GPIO numbers come from [DeskBuddy_V8.ino](../firmware/DeskBuddy_V8/DeskBuddy_V8.ino). Check them against the pin labels on your own board. The [overhead photo](#prototype-layout) shows where the parts sit. The [circuit diagram](desk-buddy-v8.svg) groups pins by function. Use the printed GPIO labels to locate them on the board.

| Function | Connection | Detail |
| --- | --- | --- |
| OLED SDA / SCL | 21 / 22 | SSD1306, 128 × 64, address `0x3C` |
| Touch output | 27 | Active high, internal pull-down |
| Slide switch | 32 | Active low, internal pull-up. Released state arms the next recording. |
| Microphone BCLK / WS / data in | 18 / 19 / 23 | INMP441. Firmware reads the first of two 32-bit slots at 16 kHz. |
| Amplifier BCLK / WS / data out | 26 / 33 / 25 | Digital I²S, 16 kHz, 16 bits. The ESP32 sends the same mono reply in both slots. |
| Amplifier VIN | 3V3 supply pin | Confirmed by the builder for this prototype. |
| Speaker leads | Amplifier OUT+ / OUT− | 8 Ω, 0.5 W speaker connected across the two amplifier outputs. |
| Mac connection | USB serial | 460800 baud. Use a data cable. |

## Schematic

[![Desk Buddy V8 module schematic with switch contacts, power connections, speaker outputs and untraced leads](schematic.svg)](schematic.svg)

[Open the full schematic](schematic.svg) · [See the simplified signal map](desk-buddy-v8.svg)

**How to read the drawing.** U1 is the ESP32. The two clock signals for each I²S connection come from U1. Microphone data enters on GPIO 23. Audio for the speaker leaves on GPIO 25. The amplifier calls its word select input LRC. The microphone calls the same signal type WS.

**What the checks cover.** The ten GPIO assignments match the V8 sketch. The KiCad 10 electrical rules check reported zero errors and zero warnings for the drawing. The remaining checks below involve the physical prototype.

### Connections to verify

| Label in KiCad | What to check on the prototype |
| --- | --- |
| `V_OLED`, `V_TOUCH`, `V_MIC` | Trace each module’s supply lead separately. Only the amplifier VIN has a confirmed supply in this drawing. |
| `MIC_LR` | Check how the microphone’s L/R pin is connected. The sketch reads the first audio slot. |
| `SW1` | The drawing assumes the common contact goes to GPIO 32, ON connects to GND, and OFF leaves the input open. Confirm the contact positions. |
| `GND` | The drawing assumes the ESP32, OLED, sensor, microphone and amplifier share ground. Check the return paths. |

The four pins on **X1** mark separate unknown connections. X1 exists only in the drawing. The four leads remain electrically separate.

### Editing the drawing

Open [desk-buddy-v8.kicad_pro](kicad/desk-buddy-v8.kicad_pro) in KiCad and select [desk-buddy-v8.kicad_sch](kicad/desk-buddy-v8.kicad_sch). Keep [DeskBuddy.kicad_sym](kicad/DeskBuddy.kicad_sym) and [sym-lib-table](kicad/sym-lib-table) in the same directory. The symbols show only the pins this project uses. They omit PCB footprints and physical header order.

## Prototype layout

<p align="center">
  <a href="../media/desk-buddy-overhead.png"><img src="../media/desk-buddy-overhead.png" width="420" alt="Overhead view of the ESP32 at upper left, the breadboard on the right with its OLED, slide switch and speaker, and the purple amplifier at lower left."></a>
</p>

The USB cable at the upper left leads to the **ESP32 DevKit V1**. On the breadboard, the OLED sits above the slide switch and the 8 Ω, 0.5 W speaker. The black and white speaker leads run to the purple **I²S mono amplifier** at the lower left.

The development board is marked `ESP32 DEVKITV1`. The amplifier is marked `I2S Mono Amp`, with part of the model number obscured. When wires overlap, use the [signal map](desk-buddy-v8.svg) to follow each connection by name.

## Board and audio limits

- The ESP32-C3 exposes GPIO 0 through 21. This pin map uses several higher numbers and cannot run unchanged on a C3.
- The firmware limits digital sample peaks and RMS. Speaker power also depends on amplifier gain and supply. A software volume setting alone cannot guarantee a particular wattage.

## Reference documents

[Espressif GPIO range for ESP32-C3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html) · [Arduino-ESP32 I²S pin order](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/i2s.html)
