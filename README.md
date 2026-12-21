# RF Remotes for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/ramoffsil/rf-remotes/actions/workflows/validate.yml/badge.svg)](https://github.com/ramoffsil/rf-remotes/actions/workflows/validate.yml)

*[Version française](README.fr.md)*

Control **LoraTap 868 MHz RF shutter modules** from Home Assistant, through an
ESPHome node with an RFM69HCW radio. No codes to copy into YAML: you give the
**remote code** (`LT-xxxx-…`), and each channel of the remote becomes a shutter
entity (Up / Stop / Down) in Home Assistant.

| Part | What it does | Folder |
|---|---|---|
| **RF Remotes** integration (HACS) | Creates the virtual remotes and shutter entities, sends the commands through ESPHome | [`custom_components/rf_remotes`](custom_components/rf_remotes) |
| **RF Studio** add-on | Sidebar page: record a remote with an RTL-SDR dongle, or paste its code, then add it | [`rf_studio`](rf_studio) |
| **rfm69_ook** ESPHome component | Drives the RFM69HCW (FSK/OOK, continuous mode, µs timing) | [`components/rfm69_ook`](components/rfm69_ook) |
| **RF Studio** for Windows | Finds the remote code with an RTL-SDR dongle on a PC | [`pc`](pc) |

![RF Studio page in Home Assistant](docs/images/ha-where-to-paste.png)

## What you need

- An **ESP32** (tested: ESP32-S3) and an **RFM69HCW 868 MHz** module, with a
  wire antenna (8.2 cm).
- To read the code of a remote once: an **RTL-SDR** dongle, on the Home
  Assistant machine or on a Windows PC.
- Home Assistant 2024.6 or newer, with ESPHome.

## Installation

### 1. The ESPHome node

Create a node from [`esphome/rf-gateway.yaml`](esphome/rf-gateway.yaml): it
pulls the `rfm69_ook` component from this repository and declares the
`rf_send` action that RF Remotes uses. Adapt the pins, install it, and adopt
it in Home Assistant (Settings > Devices & services > ESPHome).

Already have a node? Add these two blocks to it:

```yaml
external_components:
  - source: github://ramoffsil/rf-remotes
    components: [rfm69_ook]

api:
  actions:
    - action: rf_send
      variables:
        pulses: int[]
      then:
        - lambda: |-
            id(rfm69)->send_raw(pulses, 1, 0);
```

The option *Allow the device to perform Home Assistant actions* is **not**
needed: Home Assistant calls the node, not the reverse.

### 2. The RF Remotes integration (HACS)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ramoffsil&repository=rf-remotes&category=integration)

Or: HACS > ⋮ > Custom repositories > `https://github.com/ramoffsil/rf-remotes`,
type **Integration** > Add, then download **RF Remotes** and restart Home
Assistant.

<details><summary>Manual installation</summary>

Copy `custom_components/rf_remotes` into `/config/custom_components/` and
restart Home Assistant.
</details>

### 3. The RF Studio add-on (optional, recommended)

[![Add repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Framoffsil%2Frf-remotes)

Or: Settings > Add-ons > Add-on store > ⋮ > Repositories > add
`https://github.com/ramoffsil/rf-remotes`. Then install **RF Studio**, start it and
enable **Show in sidebar**. (Home Assistant OS or Supervised only.)

## Adding a remote

1. **Get its code** — one of:
   - **RF Studio page in Home Assistant**, RTL-SDR dongle plugged into the
     Home Assistant machine: click *Record*, press PAUSE on the remote 2–3 times.
   - **RF Studio for Windows** ([`pc`](pc)), dongle on the PC: click *RECORD*,
     press PAUSE 3 times when told, click *Copy*.

   ![RF Studio for Windows](docs/images/pc-app.png)

2. **Add it**: on the RF Studio page, paste the code in *2. Remote code*,
   give a name, choose the transmitter (`esphome.<node>_rf_send`), tick the
   channels used, then *Add to Home Assistant*.
   Without the add-on: Settings > Devices & services > Add integration >
   **RF Remotes**, same fields.

A device is created with one shutter per channel
(`cover.<name>_channel_1`…). Use them in dashboards, automations and scripts
(`cover.open_cover`, `cover.close_cover`, `cover.stop_cover`).

The remote code looks like `LT-A218-8432-21FC-3E56-7CCF-A20E-7EA0`: one code
covers all the channels of a remote. Dashes and case do not matter; a
mistyped code is refused thanks to its check digits.

## Notes

- The shutters give no feedback: the state shown is the last command sent.
- If a shutter sometimes misses a command: integration *Configure* > presses
  per command = 2.
- Protocol: LoraTap 868 MHz remotes, 2-FSK, 868.36 MHz, ±20 kHz,
  210.5 µs/bit, fixed code (no rolling code), 319-bit frame sent twice.
  Channel and command are bits of the frame; the rest identifies the remote.
- Other RF devices (Livolo 433 MHz, CC1101…) are not supported yet:
  contributions welcome.

## License

MIT — see [LICENSE](LICENSE). The Windows software uses
[rtl_433](https://github.com/merbanan/rtl_433) (GPL-2.0), downloaded separately.
