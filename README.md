# 🎬 Viral Clip Editor

A desktop batch-styling tool for short-form vertical clips (TikTok / Reels / Shorts).
Add a **logo**, an **AI-generated hook**, **subtitles from SRT**, **stickers** and **custom text** to one clip — then save the look as a **preset** and apply it to a whole folder of clips in one click.

Pure **Python 3.10+** · **customtkinter** UI · **FFmpeg** rendering · **local models (Ollama) or cloud APIs** for hooks. No JavaScript, no web server, no paid service required.

---

## ✨ Features

| Area | What you get |
|------|--------------|
| **Editing** | Drag layers on a 9:16 canvas, resize with the corner handle / mouse wheel, arrow-key nudging, snap guides, safe-zone & grid overlays, undo / redo, lock / hide / duplicate / reorder / delete |
| **Layers** | Logo, Sticker/Image, Hook text, free Text, Subtitles |
| **Text styling** | Font family or custom `.ttf/.otf`, size, bold / italic / CAPS, colour, outline, shadow, background box, alignment, line spacing, opacity, quick style presets |
| **Subtitles** | Follows the playhead, "words per line" chunking for punchy captions, full styling |
| **Timing** | Per-layer "show from" / "hide at" |
| **AI hooks** | Choose a **local model** (Ollama – installed models auto-detected) or an **API** (OpenAI-compatible: OpenAI, Groq, OpenRouter, LM Studio · Google Gemini · Anthropic Claude). Hook style, language, word count, creativity, extra instructions |
| **Output** | Preview (first 10 s), **Export Full Clip** (single video) and **Batch**. Output keeps the **exact source duration** |
| **Export settings** | CPU (x264) or GPU (NVENC / QSV / AMF) encoder, quality (CRF), speed, audio bitrate, file-name suffix |
| **Batch** | Per-clip status list, ETA, skip already-processed, custom output folder, errors never stop the batch, log file |
| **Presets** | Save / load layouts as JSON (`presets/`) |

---

## 📋 Requirements

* Windows 10/11 (also works on macOS/Linux with FFmpeg)
* **Python 3.10+** (developed on 3.12)
* **FFmpeg + ffprobe** on `PATH` → check with `ffmpeg -version`
* Optional, for local AI hooks: **[Ollama](https://ollama.com)** with a model, e.g. `ollama pull llama3.2:3b`

---

## 🚀 Install & run (Windows)

```powershell
cd ENTER_YOUR PROJECT PATH
ENTER_YOUR_PYTHON_PATH\Python312\python.exe -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

> PowerShell blocks activation? Run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
> (or use `venv\Scripts\activate.bat` in cmd).

Run the tests (optional): `python -m unittest discover -s tests -t . -v`

---

## 🧭 Quick start

1. **Open Clip** (Ctrl+O). A matching `clipname.srt` loads automatically.
2. **Add layer** → Logo, Hook text, Subtitles, Text or Sticker. Drag them on the canvas.
   * Wheel = resize · arrows = nudge · right-click = menu · **Del** = delete · Ctrl+Z / Ctrl+Y = undo / redo
3. Style them in the *Layer properties* panel (Quick style menu = one-click looks).
4. **Preview 10 s** (Ctrl+P) renders the first 10 seconds and opens your player.
5. **Export Full Clip** (Ctrl+E) renders this one clip — same duration as the source.
6. **Save Preset** (Ctrl+S) → `presets/preset.json`.
7. **Batch** tab → choose clips folder → choose preset (or use the current layers) → **Batch Process**.
   Results: `<folder>\processed\<name>_styled.mp4` + `batch_log.txt`.

### Removing things
* Layer: select → **Delete** button / **Del** key / right-click → Delete / ✕ in the Layers list.
* Clip: **Remove clip** · Subtitles: **Remove SRT** (layers are kept).

---

## 🤖 AI providers (Settings → AI & Hooks)

| Provider | Needs | Notes |
|----------|-------|-------|
| **Ollama (local)** | Ollama running | Click *Detect installed models* and pick any model you have. Started automatically if installed |
| **OpenAI-compatible** | Base URL (+ key for cloud) | Presets for OpenAI, Groq, OpenRouter, Together, **LM Studio (local, no key)** |
| **Google Gemini** | API key | `gemini-2.0-flash` etc. |
| **Anthropic Claude** | API key | `claude-3-5-haiku-latest` etc. |
| **No AI** | – | Simple built-in hooks |

*Test connection* and *Fetch models* buttons verify your setup.
API keys are stored in `%APPDATA%\ViralClipEditor\settings.json` — **outside** the project, so they can't be committed by accident.
You can also use environment variables: `OPENAI_API_KEY`, `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `ANTHROPIC_API_KEY`.

**Add your own provider:** subclass `AIProvider` in `viral_clip_editor/ai/`, register it in `ai/factory.py`.

---

## ⏱ About video duration

The exported video always has the same duration as the source (30 s in → 30 s out):

* video is converted to constant frame rate with reset timestamps (`fps=…,setpts=PTS-STARTPTS`) so variable-frame-rate clips can't drift,
* audio is re-synchronised (`aresample=async=1:first_pts=0`),
* a hard `-t <source duration>` cap is applied,
* after rendering the output is probed; if it differs from the source a warning is shown and logged.

---

## 🗂 Project structure

```
project_01/
├── main.py                      # entry point
├── requirements.txt / requirements-dev.txt / pyproject.toml
├── viral_clip_editor/
│   ├── app.py                   # main window (composes panels)
│   ├── controller.py            # user actions (dialogs, render, AI calls)
│   ├── state.py                 # observable editor state + undo/redo
│   ├── settings.py              # persistent settings (JSON, user data dir)
│   ├── tasks.py                 # background-thread → UI bridge
│   ├── config.py · utils.py · logging_setup.py
│   ├── core/                    # no GUI code – testable
│   │   ├── ffmpeg_tools.py      # probe, frame extract, run ffmpeg, cancel
│   │   ├── exporter.py          # filter graph + render (duration lock)
│   │   ├── render.py            # Pillow rendering (preview == export)
│   │   ├── layers.py · fonts.py · images.py · srt.py
│   │   ├── presets.py · batch.py
│   ├── ai/                      # providers: ollama, openai-compatible, gemini, anthropic
│   │   └── hooks.py             # prompt, cleaning, fallback
│   └── ui/                      # customtkinter panels, dialogs, theme
├── tests/                       # unittest suite
├── presets/                     # saved presets
└── .github/workflows/ci.yml     # tests on Windows + Linux
```

---

## 🛠 Troubleshooting

| Problem | Fix |
|---------|-----|
| "FFmpeg not found" | Open a **new** terminal, run `ffmpeg -version`. Restart VS Code after changing PATH |
| Preview / export fails | The error dialog shows FFmpeg's last lines; full logs: *Settings → System → Open logs folder* |
| Hook is always a simple fallback | *Settings → AI & Hooks → Test connection*. For Ollama run `ollama list`; first call can take ~20 s while the model loads |
| GPU encoder fails | Switch back to `libx264` in *Settings → Export* |
| Fonts missing | Only fonts installed on your PC are listed; use *Custom font → Browse* for any `.ttf/.otf` |

---


Then edit `REPO_URL` in `viral_clip_editor/config.py`. `.gitignore` already excludes `venv/`, videos, `processed/`, logs and settings.

---

## 📄 License

MIT – see [LICENSE](LICENSE). Contributions welcome – see [CONTRIBUTING.md](CONTRIBUTING.md).
