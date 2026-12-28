# V8 pin assignments

These GPIO numbers come from [DeskBuddy_V8.ino](../firmware/DeskBuddy_V8/DeskBuddy_V8.ino). Check them against the pin labels on your own board. The [overhead photo](#prototype-layout) shows where the parts sit.

| Function | ESP32 GPIO | Detail |
| --- | --- | --- |
| OLED SDA / SCL | 21 / 22 | SSD1306, 128 × 64, address `0x3C` |
| Touch output | 27 | Active high, internal pull-down |
| Slide switch | 32 | Active low, internal pull-up. Released state arms the next recording. |
| Microphone BCLK / WS / data in | 18 / 19 / 23 | INMP441. Firmware reads the first of two 32-bit slots at 16 kHz. |
| Amplifier BCLK / WS / data out | 26 / 33 / 25 | Digital I²S, 16 kHz, 16 bits. The ESP32 sends the same mono reply in both slots. |
| Mac connection | USB serial | 460800 baud. Use a data cable. |

## Prototype layout

<p align="center">
  <a href="../media/desk-buddy-overhead.png"><img src="../media/desk-buddy-overhead.png" width="420" alt="Overhead view of the ESP32 at upper left, the breadboard on the right with its OLED, slide switch and speaker, and the purple amplifier at lower left."></a>
</p>

The USB cable at the upper left leads to the **ESP32 DevKit V1**. On the breadboard, the OLED sits above the slide switch and the 8 Ω, 0.5 W speaker. The black and white speaker leads run to the purple **I²S mono amplifier** at the lower left.

The development board is marked `ESP32 DEVKITV1`. The amplifier is marked `I2S Mono Amp`, with part of the model number obscured. Some connections overlap in the photo. Use the table above for signal assignments. Supply connections and the complete wiring diagram still need verification on the physical build.

## Board and audio limits

- The ESP32-C3 exposes GPIO 0 through 21. This pin map uses several higher numbers and cannot run unchanged on a C3.
- The firmware limits digital sample peaks and RMS. Speaker power also depends on amplifier gain and supply. A software volume setting alone cannot guarantee a particular wattage.

## Reference documents

[Espressif GPIO range for ESP32-C3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html) · [Arduino-ESP32 I²S pin order](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/i2s.html)
