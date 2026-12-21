# RF Studio

A page in the Home Assistant sidebar to add LoraTap RF remotes to the
**RF Remotes** integration.

## Requirements

- The **RF Remotes** integration installed (HACS, see the repository README).
- An ESPHome node with an RFM69 transmitter declaring the `rf_send` action
  (example in `esphome/rf-gateway.yaml` of the repository).
- Optional: an RTL-SDR dongle plugged into the Home Assistant machine, to
  record the remote directly from this page.

## Use

1. **Listen to the remote** (only with an RTL-SDR dongle on Home Assistant):
   click **Record** and press PAUSE on the remote 2 or 3 times. The remote
   code is found in a few seconds and filled in below.
2. **Remote code**: or paste / type the code given by the RF Studio PC
   software (`LT-xxxx-xxxx-xxxx-xxxx-xxxx-xxxx-xxxx`). A mistyped code is
   refused thanks to its check digits.
3. **Add to Home Assistant**: give a name, choose the ESPHome transmitter,
   tick the channels used on the remote, then click **Add to Home Assistant**.
   One shutter entity (Up / Stop / Down) is created per channel.

![Where to paste the code](https://raw.githubusercontent.com/ramoffsil/rf-remotes/main/docs/images/ha-where-to-paste.png)

## Notes

- If no dongle is found, click **Check again** after plugging it in. The same
  dongle cannot be used by another add-on or program at the same time.
- The add-on keeps nothing: recordings are deleted once decoded.
