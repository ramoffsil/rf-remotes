# rtl_433 goes here

RF Studio for Windows uses [rtl_433](https://github.com/merbanan/rtl_433) to
record the remote with the RTL-SDR dongle.

1. Download the Windows build from the
   [rtl_433 releases](https://github.com/merbanan/rtl_433/releases)
   (file `rtl_433-win-x64-*.zip`, not the "static" one).
2. Unzip its content into this folder, so that you get `pc\rtl_433\rtl_433.exe`
   next to its `.dll` files.

The ready-to-use ZIP in the repository **Releases** already contains it.

The dongle needs the WinUSB driver once: plug it in, run
[Zadig](https://zadig.akeo.ie/), Options > List all devices, choose
"Bulk-In, Interface (Interface 0)", WinUSB, Replace driver.
