# Contributing

1. Fork, create a branch, make your change.
2. Run the checks locally:
   ```bash
   pip install -r requirements-dev.txt
   python -m unittest discover -s tests -t . -v
   ruff check .
   ```
3. Open a pull request describing the change.

## Where things live

| Want to change...                         | Edit                                   |
|-------------------------------------------|----------------------------------------|
| How text / images are drawn               | `viral_clip_editor/core/render.py`     |
| The FFmpeg command / filter graph         | `viral_clip_editor/core/exporter.py`   |
| Add a new layer property                  | `core/layers.py` + `ui/properties_panel.py` + `core/render.py` |
| Add a new AI provider                     | new file in `ai/` (subclass `AIProvider`) + register in `ai/factory.py` and `ui/settings_dialog.py` |
| Hook prompt / cleaning                    | `viral_clip_editor/ai/hooks.py`        |
| Batch behaviour                           | `viral_clip_editor/core/batch.py`      |
| Colours / fonts of the UI                 | `viral_clip_editor/ui/theme.py`        |
| A button's behaviour                      | `viral_clip_editor/controller.py`      |

Rules of thumb: `core/` and `ai/` must never import `tkinter` / `customtkinter` (keeps them testable).
UI panels never hold data - they read `EditorState` and react to its events.
