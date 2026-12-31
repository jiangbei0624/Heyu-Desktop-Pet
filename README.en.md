<p align="center">
  <img src="docs/media/heyu.jpg" width="100%" alt="Heyu waving in a snowy valley">
</p>

<h1 align="center">Heyu Desktop Pet</h1>
<p align="center">A quiet Windows companion with 15 animations and on-device Mandarin voice reminders.</p>
<p align="center">
  <strong><a href="https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/download/v3.1.10/Heyu-v3.1.10-Windows-x64.zip">Download for Windows x64 · 98.26 MiB</a></strong> · <a href="https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/latest">Release notes</a> · <a href="README.md">简体中文</a>
</p>
<p align="center">
  <img src="docs/media/sneak.webp" alt="Sneaking sideways" width="32%">
  <img src="docs/media/tea.webp" alt="Sipping tea on a tall chair" width="32%">
  <img src="docs/media/dream.webp" alt="Falling asleep and rolling over" width="32%">
</p>

## Meet Heyu

Unzip the [Windows build](https://github.com/jiangbei0624/Heyu-Desktop-Pet/releases/tag/v3.1.10) on Windows 10 or 11 x64 and launch `鹤玉桌宠V3.1.10.exe`. Python, Blender and a separate speech pack are unnecessary for this build. The interface and voice commands are in **Simplified Chinese and Mandarin**. The executable is unsigned. Check the ZIP against `SHA256SUMS.txt` on the release page.

- **Click** for a random animation. **Right-click** for the action gallery, weather, notes and settings. Scroll over Heyu to resize her.
- **Drag and release** to make her bounce off the screen edges. After five minutes without interaction she settles onto a pillow. Click once to wake her up.
- **Press mouse button 5** once. Wait for the listening card, then try “十分钟后提醒我喝水” (“Remind me to drink water in ten minutes”). Check the recognized time and task. You can switch to button 4 or turn off the shortcut in the menu.
- **Keep the app running** for timely reminders. Missed reminders appear on the next start. Right-click and select 退出 to quit.

## Local data

Speech recognition runs locally after explicit activation. Audio stays in memory. Notes and preferences are stored in `%LOCALAPPDATA%\HeyuSnowCourt`. Notes are not separately encrypted. Weather requests send the selected area's approximate coordinates to [Open-Meteo](https://open-meteo.com/). Place names that cannot be matched locally are sent to its geocoding service.

## From source

Use 64-bit CPython 3.12 on Windows. From the project root in PowerShell, run the following commands.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe tools/setup_speech.py
.\.venv\Scripts\python.exe src/desktop_pet.py
```

The setup script verifies the pinned speech archive and all five files. For an offline install, pass `--archive path\to\SourceDeps-Speech-v3.1.10.zip`. See the [build and extension guide](docs/development.md) for packaging and custom actions.

## Credits

An unofficial fan project inspired by 鹤玉 from 《星布谷地》. The character and original work belong to their respective rightsholders. The [upstream MIT license](src/LICENSE) for the window and input code does not cover character artwork. See [credits and third-party notices](src/NOTICE.txt).
