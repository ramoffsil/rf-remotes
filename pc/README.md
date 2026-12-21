# RF Studio for Windows

Finds the code of a LoraTap remote with an RTL-SDR dongle plugged into a PC,
to paste into Home Assistant (RF Studio page, or the RF Remotes integration).

![RF Studio for Windows](../docs/images/pc-app.png)

## Install

- Easiest: download `RF.Studio.for.Windows.zip` from the repository
  **Releases** (rtl_433 included) and unzip it anywhere.
- Or from this folder: copy it, then put rtl_433 in `rtl_433\`
  (see [rtl_433/README.md](rtl_433/README.md)).

Needs [Python 3](https://www.python.org/downloads/) (tick "Add python.exe to
PATH"). No other package. First time only: the dongle needs the WinUSB driver
(Zadig, see rtl_433/README.md).

## Use

Double-click **RF Studio.bat**, then:

1. Plug the RTL-SDR dongle in (close SDR++ or any program using it) and click
   **RECORD**.
2. Press **PAUSE** on the remote 3 times, 3 seconds apart: the window shows
   *PRESS PAUSE NOW (1/3)*, *(2/3)*, *(3/3)* at the right time.
3. The remote code appears in the big yellow box: click **Copy**.
4. In Home Assistant: **RF Studio** in the sidebar, paste into
   *2. Remote code* (Ctrl+V), give a name, tick the channels, then
   **Add to Home Assistant**. Click the picture in the window to see where.

No code found? Move the remote closer to the dongle antenna and record again.
Several remotes heard? Choose yours in the list under the code.

*Advanced* (bottom): frequency, gain, and *Open a recording…* to decode a
`.cu8` file recorded earlier (kept in `enregistrements\`).
