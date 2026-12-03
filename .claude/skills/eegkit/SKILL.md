---
name: eegkit
description: "Trigger: EEG, MindLink, NeuroSky, TGAM, ThinkGear, attention/concentration, brainwave sensor, EEG_PORT. Read and use the shared EEG kit from a game."
metadata:
  author: "hand-games-hub"
  version: "1.0"
---

# eegkit

Use when a game reads the EEG sensor or when changing EEG parsing, filtering or sources.

## Hardware facts

- MindLink (Macrotellect) uses the NeuroSky TGAM chip over classic Bluetooth (serial port profile). After pairing, the OS exposes a serial port (`COMx` on Windows, `/dev/rfcomm0` on Linux).
- Protocol: ThinkGear Serial Stream at 57600 baud. Attention and meditation (0-100) and poor_signal (0-255, `200` = sensor off the head) arrive about once per second; raw wave (`0x80`) arrives ~512 times per second.
- Attention is the device's own estimate: noisy, sensitive to blinks, and frozen while the signal is poor. Treat it as an experimental control signal.

## Modules

| Module | Contents |
| --- | --- |
| `eegkit/thinkgear.py` | Pure `ThinkGearParser.feed(bytes) -> list[Reading]` (incremental, checksum-verified, skips unknown and extended codes) and `build_packet(payload)` for tests. |
| `eegkit/signal.py` | Pure `calibrate(samples) -> (low, high)` (20th/80th percentile, min span 20) and `ConcentrationFilter` (normalize to [0, 1], EMA, holds through poor signal; `POOR_SIGNAL_LIMIT = 50`). |
| `eegkit/source.py` | `EEGState`; `SerialSource` (daemon thread, reconnects every 2 s, `latest()` never raises); `SimulatedSource` (1 value/s, automatic wave or `set_manual(value)`); `make_source()` reads `EEG_PORT` / `EEG_SIM`. |

## Rules

- Never read the serial port on the game loop: use `make_source()`, call `start()` once, `latest()` each frame, `stop()` in `finally`.
- Feed `ConcentrationFilter.update()` only when `EEGState.updated_at` changes. Calling it every frame collapses the smoothing.
- Show the source state to the player: simulated, connected, no signal (`poor_signal >= POOR_SIGNAL_LIMIT`) or disconnected.
- Offer a calibration step (`calibrate()` on ~15 s of samples, then `set_range`) and a simulated mode so the game is playable without the sensor.
- Do not add EEG code inside games; extend `eegkit/` with tests (see `hub-testing`).

## Reference

`games/escape-drive/main.py` is the working example (hand steering via `handkit`, EEG speed via `eegkit`).
