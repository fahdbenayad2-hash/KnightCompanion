# Knight Companion

A small animated knight that lives on your Windows 10/11 desktop, keeps files in order and takes commands in English or Arabic.

## Start

Double-click `Start Knight.bat`. The first run prepares a private Python environment in `.venv` and needs the internet once. Python 3.12 or newer must be installed.

By hand:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw run_knight.pyw
```

To try it on made-up files first: `.venv\Scripts\python tools\demo.py`. It uses the `.demo` folder and leaves your real folders alone.

## Summon the knight

The gate opens when the companion starts. Click the tray icon or run the launcher again to summon the same knight to the bottom right of the main screen. The entrance lasts 1.75 seconds. Clicking or dragging the knight interrupts it. While he is working, recall moves him without playing the effect.

## The spell

`KnightCompanion.exe --listen` waits for Ctrl+Alt+K (`spell_key` in `settings.json`; start it again after a change). The key opens a small gate. Write the spell and press Enter:

| Spell | Result |
|---|---|
| `arise` or `انهض يا فارس` | The knight comes |
| `begone` or `ارجع يا فارس` | The knight leaves |

Choose your own words in Settings, several separated by commas. Capitals, vowel marks and the forms of alef do not matter. After three wrong tries the gate shows the words. The gate closes with Escape or when you click elsewhere. `--spell` opens it without the key.

The listener is a separate small process without windows. It asks Windows for this one key and sees no other typing. `--stop-listening` ends it.

## Dismiss the knight

Right-click him or the tray icon and choose Exit, or run `KnightCompanion.exe --dismiss` (from source: `.venv\Scripts\pythonw run_knight.pyw --dismiss`). He walks back into the gate and the program closes. If files are being moved, the current one is finished first; the rest stay where they are and Undo still works after the next start.

The renderer in `knight/gate.py` uses the existing walk and idle sprites. Rebuild the transparent effect atlas only when changing its artwork with `python tools/make_gate.py` (NumPy and Pillow). The executable needs neither build dependency.

## Use

| Action | Result |
|---|---|
| Left click | Main menu: talk, organize, clean up, find, open an application, quick tasks, settings |
| Right click | Ask, organize, undo, take a break, change animation, settings, exit |
| Drag | Carry the knight elsewhere; the place is remembered |
| Tray icon | Left click brings the knight back to the corner, right click opens the menu |

Clicks beside the knight go to whatever is under it.

Things to say: "Organize my desktop", "Find my latest PDF file", "Open Chrome", "Move all screenshots into a Screenshots folder", "What files are taking up the most space?", "نظم سطح المكتب", "ابحث عن آخر ملف PDF", "افتح كروم", "أنشئ مجلدا باسم مشاريع", "تراجع".

## Assistant

Choose it in Settings.

- **Built-in commands (default).** Works offline without a key. It knows the command types above, not free conversation. English commands are understood by a small model, [Needle 3](https://cactuscompute.com/needle) (Apache 2.0), trained on the knight's commands. It runs on this computer and sends nothing anywhere. Arabic commands use fixed patterns.
  The model is not in this repository (65 MB). Without `knight.cact` and `libcactus.dll` in `knight/assets/needle`, English uses fixed patterns too.
- **Claude (Anthropic).** Sign in with `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`, or enter a key in Settings. Usage is billed by Anthropic. The default model, Claude Opus 5.6, requires 30-day data retention. If a safety check declines a request, another Claude model may answer it (`fallbacks` in `knight/ai/claude.py`).
- **OpenAI-compatible.** Any server with the chat-completions format and tool calls, such as OpenAI or a local Ollama (`http://localhost:11434/v1`, no key needed). Enter its address and a model name.

A key typed in Settings is encrypted by Windows for your account (DPAPI). Environment variables `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` take priority. With an online assistant, your messages, and the names, paths, sizes and dates of files it looks up, are sent to that provider. File contents are not.

## How your files are protected

- Every move is shown in a preview first. You can untick files, and Cancel is the default button.
- Nothing is overwritten: a taken name becomes `name (2).ext`.
- Every step is written to a journal before it happens. "Undo last change" puts files back, also after a crash.
- The knight works in Desktop, Downloads, Documents, Pictures, Music and Videos. Any other folder needs your permission once. Windows, Program Files, AppData and private folders such as `.ssh` are always refused.
- Clean Up only lists files. What you tick goes to the Recycle Bin after a second question. Emptying the Recycle Bin is the only permanent action, and it always asks.
- An assistant can only call the functions in `knight/tools.py`, whose arguments are checked. There is no function that runs commands. Opening a program file asks first.
- Folders, hidden files and unfinished downloads stay where they are when organizing. Files can only be moved within one drive.

Settings, keys, journal and log are in `%APPDATA%\KnightCompanion`. `config.example.json` shows every setting; copy it there as `settings.json` if you prefer editing by hand.

## Why Python and PySide6

Qt draws real per-pixel transparency on Windows, handles several screens with different scaling, and needs about 75 MB of memory here. Electron would carry a whole browser for one small character.

## Code

| File | Part |
|---|---|
| `knight/character.py` | Sprite frames and the brain (what the knight does next) |
| `knight/window.py` | Knight window, mouse, speech bubble, main menu |
| `knight/app.py` | Connects everything, worker thread |
| `knight/organizer.py` | Scan, plan, move, journal, undo, path rules |
| `knight/tools.py` | Allowed actions and their checks |
| `knight/ai/` | Offline parser, Needle for English, Claude, OpenAI-compatible |
| `knight/chat.py`, `dialogs.py`, `settings_dialog.py`, `theme.py` | Windows |
| `knight/personality.py` | All texts, English and Arabic |
| `knight/settings.py`, `winutil.py` | Settings, encrypted keys, Windows calls |
| `tools/make_sprites.py`, `art-src/` | Knight parts and the poses that move them. Edit a pose and run the script to change an animation. The first, drawn knight is in `art-src/classic` |

## Test and build

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest --basetemp=.testtmp
.\build.ps1
```

Keep `--basetemp`: the default temporary folder is inside AppData, which the knight refuses to touch. `build.ps1` makes `dist\KnightCompanion\KnightCompanion.exe` with PyInstaller. Copy the whole folder to another computer; Python is not needed there. The program is not signed, so Windows may warn on first start.

## Remove

Turn off "Start with Windows" in Settings, exit, then delete this folder and `%APPDATA%\KnightCompanion`.

