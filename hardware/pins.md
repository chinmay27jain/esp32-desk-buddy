# V8 pin assignments

Read from [DeskBuddy_V8.ino](../firmware/DeskBuddy_V8/DeskBuddy_V8.ino). These are GPIO numbers for the firmware. Confirm the physical pin labels on your module before connecting a second build.

| Function | ESP32 GPIO | Detail |
| --- | --- | --- |
| OLED SDA / SCL | 21 / 22 | SSD1306, 128 × 64, address `0x3C` |
| Touch output | 27 | Active high, internal pull-down |
| Slide switch | 32 | Active low, internal pull-up. Released state arms the next recording. |
| Microphone BCLK / WS / data in | 18 / 19 / 23 | INMP441. Firmware reads the first of two 32-bit slots at 16 kHz. |
| Speaker path BCLK / WS / data out | 26 / 33 / 25 | Digital I²S, 16 kHz, 16 bits. Mono reply duplicated into both slots. |
| Mac connection | USB serial | 460800 baud. Use a data cable. |

## Board and audio limits

- The existing build uses an ESP32 and an 8 Ω, 0.5 W speaker. The exact ESP32 variant and the output module part number remain unconfirmed.
- The ESP32-C3 exposes GPIO 0 through 21. This pin map uses several higher numbers and cannot run unchanged on a C3.
- This sketch sends digital I²S audio. The output stage must accept I²S and drive the speaker, or include a DAC feeding an analog amplifier. A bare PAM8403 takes analog input. Verify the actual module before documenting a wiring diagram.
- The firmware limits digital sample peaks and RMS. Speaker power also depends on amplifier gain and supply. A software volume setting alone cannot guarantee a particular wattage.

## Reference documents

[Espressif GPIO range for ESP32-C3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/gpio.html) · [Arduino-ESP32 I²S pin order](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/i2s.html) · [PAM8403 datasheet](https://www.diodes.com/datasheet/download/PAM8403.pdf)
