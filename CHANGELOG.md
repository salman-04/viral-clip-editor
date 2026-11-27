# Changelog

## 2.0.0

### Fixed
- **Output duration now always equals the source duration.** Video is normalised to constant frame rate with reset
  timestamps, audio is re-synchronised, a hard `-t <source duration>` cap is applied and the result is verified
  after rendering.
- Layers (and the loaded clip / SRT) can now be removed: delete button, Delete key, right-click menu, layer list.

### Added
- Modular package structure (`core`, `ai`, `ui`) instead of one file.
- **Export Full Clip** for a single video (plus the 10 s preview).
- Settings dialog: choose a **local model** (Ollama, auto-detected) or an **API** (OpenAI-compatible incl. Groq /
  OpenRouter / LM Studio, Google Gemini, Anthropic Claude); hook style, language, word count, creativity.
- Export settings: encoder (CPU / NVENC / QSV / AMF), quality, speed, audio bitrate, naming.
- Undo / redo, duplicate, lock, hide, reorder, snapping guides, safe-zone and grid overlays, arrow-key nudging.
- New layer type: free **Text**. New style options: shadow, background box, opacity, rotation, custom font file,
  line spacing, caps, quick style presets, timed visibility (show from / hide at).
- Subtitle option: words per line (split long cues into short chunks).
- Batch: file list with live status, ETA, skip-existing, custom output folder, per-clip log file.
- Unit tests and GitHub Actions CI.

## 1.0.0
- Initial single-file prototype.
