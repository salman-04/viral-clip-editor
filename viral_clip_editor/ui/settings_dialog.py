"""Settings (AI provider / local models / API keys, export, appearance, system) + About."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from .. import __version__
from ..ai.factory import (ENDPOINT_PRESETS, PROVIDER_LABELS, SUGGESTED_MODELS, build_provider)
from ..ai.hooks import HOOK_STYLES
from ..ai.ollama_provider import OllamaProvider
from ..config import DATA_DIR, LOG_DIR, REPO_URL, SETTINGS_PATH
from ..core.ffmpeg_tools import available_encoders, ffmpeg_version, ffprobe_version
from ..settings import Settings, env_api_key
from ..utils import open_path
from .theme import C, font
from .widgets import LabeledSlider, muted_label, primary_button, secondary_button

PRESETS_X264 = ["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"]
PROVIDER_KEYS = ("ollama", "openai", "gemini", "anthropic")


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, master, settings: Settings, bridge, on_saved=None):
        super().__init__(master)
        self.settings, self.bridge, self.on_saved = settings, bridge, on_saved
        self.title("Settings")
        self.geometry("700x740")
        self.minsize(640, 560)
        self.configure(fg_color=C.BG)
        self.transient(master)
        self.vars: dict[str, dict[str, tk.StringVar]] = {k: {} for k in PROVIDER_KEYS}
        self.combos: dict[str, ctk.CTkComboBox] = {}
        self.key_entries: list[ctk.CTkEntry] = []

        self.tabs = ctk.CTkTabview(self, segmented_button_selected_color=C.ACCENT,
                                   segmented_button_selected_hover_color=C.ACCENT_HOVER)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        self._build_ai(self.tabs.add("AI & Hooks"))
        self._build_export(self.tabs.add("Export"))
        self._build_appearance(self.tabs.add("Appearance"))
        self._build_system(self.tabs.add("System"))

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=12, pady=(0, 12))
        primary_button(foot, "Save", self._save, width=110).pack(side="right", padx=4)
        secondary_button(foot, "Cancel", self.destroy, width=90).pack(side="right", padx=4)
        self.after(200, self._grab)

    def _grab(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass

    # ------------------------------------------------------------ helpers
    def _row(self, parent, label, widget_factory, label_width=130):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=3)
        ctk.CTkLabel(row, text=label, width=label_width, anchor="w", font=font(12),
                     text_color=C.MUTED).pack(side="left")
        w = widget_factory(row)
        w.pack(side="left", fill="x", expand=True)
        return w

    def _entry(self, parent, label, var, show=None):
        return self._row(parent, label, lambda r: ctk.CTkEntry(r, textvariable=var, show=show))

    def _combo(self, parent, key, label, var, values):
        combo = self._row(parent, label, lambda r: ctk.CTkComboBox(
            r, variable=var, values=values, button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER))
        self.combos[key] = combo
        return combo

    # ---------------------------------------------------------------- AI tab
    def _build_ai(self, tab):
        sc = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        ai = self.settings.section("ai")

        ctk.CTkLabel(sc, text="Hook generation provider", font=font(14, "bold")).pack(anchor="w")
        muted_label(sc, "Pick a local model (Ollama / LM Studio) or a cloud API. API keys are stored only "
                        "on this PC (never in the project folder) - or use environment variables.",
                    wraplength=600).pack(anchor="w", pady=(0, 6))
        current = ai.get("provider", "ollama")
        self.provider_var = tk.StringVar(value=PROVIDER_LABELS.get(current, PROVIDER_LABELS["ollama"]))
        ctk.CTkOptionMenu(sc, values=list(PROVIDER_LABELS.values()), variable=self.provider_var,
                          width=470, fg_color=C.GHOST, button_color=C.ACCENT,
                          button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT,
                          command=lambda _v: self._show_provider()).pack(anchor="w")

        self.holder = ctk.CTkFrame(sc, fg_color=C.CARD, corner_radius=10)
        self.holder.pack(fill="x", pady=8)
        self.frames: dict[str, ctk.CTkFrame] = {}
        for key in (*PROVIDER_KEYS, "none"):
            f = ctk.CTkFrame(self.holder, fg_color="transparent")
            self.frames[key] = f
        self._build_ollama(self.frames["ollama"], ai.get("ollama", {}))
        self._build_openai(self.frames["openai"], ai.get("openai", {}))
        self._build_keyed(self.frames["gemini"], "gemini", ai.get("gemini", {}))
        self._build_keyed(self.frames["anthropic"], "anthropic", ai.get("anthropic", {}))
        muted_label(self.frames["none"], "No AI is used. Hooks are built from the first words of the "
                                         "transcript. You can still type your own hook text.",
                    wraplength=560).pack(padx=12, pady=14)
        self._show_provider()

        trow = ctk.CTkFrame(sc, fg_color="transparent")
        trow.pack(fill="x")
        secondary_button(trow, "Test connection", self._test, width=140).pack(side="left")
        self.test_label = muted_label(trow, "", wraplength=420)
        self.test_label.pack(side="left", padx=10)

        ctk.CTkLabel(sc, text="Hook options", font=font(14, "bold")).pack(anchor="w", pady=(14, 2))
        hk = ai.get("hook", {})
        card = ctk.CTkFrame(sc, fg_color=C.CARD, corner_radius=10)
        card.pack(fill="x")
        self.style_var = tk.StringVar(value=hk.get("style", "Curiosity"))
        self._row(card, "Style", lambda r: ctk.CTkOptionMenu(
            r, values=HOOK_STYLES, variable=self.style_var, width=200, fg_color=C.GHOST,
            button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT))
        self.lang_var = tk.StringVar(value=hk.get("language", "English"))
        self._entry(card, "Language", self.lang_var)
        self.min_slider = LabeledSlider(card, "Min words", 2, 12, fmt="{:.0f}")
        self.min_slider.pack(fill="x", padx=12, pady=2)
        self.min_slider.set(hk.get("min_words", 4))
        self.max_slider = LabeledSlider(card, "Max words", 2, 14, fmt="{:.0f}")
        self.max_slider.pack(fill="x", padx=12, pady=2)
        self.max_slider.set(hk.get("max_words", 6))
        self.temp_slider = LabeledSlider(card, "Creativity", 0, 1.5, fmt="{:.1f}", steps=15)
        self.temp_slider.pack(fill="x", padx=12, pady=2)
        self.temp_slider.set(hk.get("temperature", 0.7))
        ctk.CTkLabel(card, text="Extra instructions (optional)", font=font(12), text_color=C.MUTED,
                     anchor="w").pack(fill="x", padx=12, pady=(6, 0))
        self.extra_box = ctk.CTkTextbox(card, height=60, wrap="word")
        self.extra_box.pack(fill="x", padx=12, pady=(2, 12))
        self.extra_box.insert("1.0", hk.get("extra", ""))

    def _build_ollama(self, f, cfg):
        self.vars["ollama"]["host"] = tk.StringVar(value=cfg.get("host", "http://localhost:11434"))
        self.vars["ollama"]["model"] = tk.StringVar(value=cfg.get("model", "llama3.2:3b"))
        ctk.CTkLabel(f, text="Ollama (local)", font=font(13, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self._entry(f, "Host", self.vars["ollama"]["host"])
        self._combo(f, "ollama", "Model", self.vars["ollama"]["model"], SUGGESTED_MODELS["ollama"])
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(2, 10))
        secondary_button(row, "Detect installed models", lambda: self._fetch_models("ollama"), width=180).pack(side="left")
        muted_label(row, "  Install more with:  ollama pull <name>").pack(side="left")

    def _build_openai(self, f, cfg):
        v = self.vars["openai"]
        v["base_url"] = tk.StringVar(value=cfg.get("base_url", "https://api.openai.com/v1"))
        v["api_key"] = tk.StringVar(value=cfg.get("api_key", ""))
        v["model"] = tk.StringVar(value=cfg.get("model", "gpt-4o-mini"))
        ctk.CTkLabel(f, text="OpenAI-compatible API", font=font(13, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self.endpoint_var = tk.StringVar(value=next(
            (n for n, u in ENDPOINT_PRESETS.items() if u == v["base_url"].get()), "Custom"))

        def pick(name):
            url = ENDPOINT_PRESETS.get(name, "")
            if url:
                v["base_url"].set(url)

        self._row(f, "Endpoint", lambda r: ctk.CTkOptionMenu(
            r, values=list(ENDPOINT_PRESETS), variable=self.endpoint_var, width=200, fg_color=C.GHOST,
            button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT, command=pick))
        self._entry(f, "Base URL", v["base_url"])
        self._key_row(f, v["api_key"], "openai")
        self._combo(f, "openai", "Model", v["model"], SUGGESTED_MODELS["openai"])
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(2, 10))
        secondary_button(row, "Fetch models", lambda: self._fetch_models("openai"), width=130).pack(side="left")
        muted_label(row, "  Local servers (LM Studio) need no key.").pack(side="left")

    def _build_keyed(self, f, key, cfg):
        v = self.vars[key]
        v["api_key"] = tk.StringVar(value=cfg.get("api_key", ""))
        v["model"] = tk.StringVar(value=cfg.get("model", SUGGESTED_MODELS[key][0]))
        title = "Google Gemini API" if key == "gemini" else "Anthropic Claude API"
        ctk.CTkLabel(f, text=title, font=font(13, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        self._key_row(f, v["api_key"], key)
        self._combo(f, key, "Model", v["model"], SUGGESTED_MODELS[key])
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(2, 10))
        secondary_button(row, "Fetch models", lambda k=key: self._fetch_models(k), width=130).pack(side="left")

    def _key_row(self, parent, var, provider):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=3)
        ctk.CTkLabel(row, text="API key", width=130, anchor="w", font=font(12), text_color=C.MUTED).pack(side="left")
        entry = ctk.CTkEntry(row, textvariable=var, show="•",
                             placeholder_text="(or set environment variable)" if env_api_key(provider) == "" else "using environment variable")
        entry.pack(side="left", fill="x", expand=True)
        self.key_entries.append(entry)
        hidden = [True]

        def toggle(e=entry, flag=hidden):
            flag[0] = not flag[0]
            e.configure(show="•" if flag[0] else "")

        show = ctk.CTkCheckBox(row, text="show", width=60, font=font(11), fg_color=C.ACCENT,
                               command=toggle)
        show.pack(side="left", padx=(8, 0))

    def _provider_key(self) -> str:
        label = self.provider_var.get()
        return next((k for k, l in PROVIDER_LABELS.items() if l == label), "ollama")

    def _show_provider(self):
        for f in self.frames.values():
            f.pack_forget()
        self.frames[self._provider_key()].pack(fill="x")

    def _make_provider(self, key):
        if key == "none":
            return None
        cfg = {name: var.get().strip() for name, var in self.vars[key].items()}
        if key != "ollama" and not cfg.get("api_key"):
            cfg["api_key"] = env_api_key(key)
        return build_provider(key, cfg, timeout=40, temperature=float(self.temp_slider.slider.get()))

    def _set_test(self, text: str, level: str = "muted"):
        color = {"ok": C.SUCCESS, "error": C.DANGER, "muted": C.MUTED}[level]
        try:
            self.test_label.configure(text=text, text_color=color)
        except tk.TclError:
            pass

    def _test(self):
        key = self._provider_key()
        prov = self._make_provider(key)
        if prov is None:
            self._set_test("AI is disabled - nothing to test.", "muted")
            return
        self._set_test("Testing…")
        self.bridge.run_bg(prov.test, lambda res, err: self._set_test(
            str(err) if err else str(res), "error" if err else "ok"), name="ai-test")

    def _fetch_models(self, key):
        prov = self._make_provider(key)
        if prov is None:
            return
        self._set_test("Fetching models…")

        def done(models, err):
            if err:
                self._set_test(f"Could not fetch models: {err}", "error")
                return
            if not models:
                self._set_test("No models returned.", "muted")
                return
            try:
                self.combos[key].configure(values=models)
            except tk.TclError:
                return
            self._set_test(f"{len(models)} model(s) found - choose one from the Model list.", "ok")

        self.bridge.run_bg(prov.list_models, done, name="ai-models")

    # ------------------------------------------------------------ export tab
    def _build_export(self, tab):
        ex = self.settings.section("export")
        sc = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        ctk.CTkLabel(sc, text="Export quality", font=font(14, "bold")).pack(anchor="w")
        muted_label(sc, "The exported video always keeps the exact duration of the source clip.",
                    wraplength=600).pack(anchor="w", pady=(0, 6))
        card = ctk.CTkFrame(sc, fg_color=C.CARD, corner_radius=10)
        card.pack(fill="x")
        encoders = available_encoders()
        self.enc_var = tk.StringVar(value=ex.get("encoder", "libx264") if ex.get("encoder") in encoders else "libx264")
        self._row(card, "Video encoder", lambda r: ctk.CTkOptionMenu(
            r, values=encoders, variable=self.enc_var, width=200, fg_color=C.GHOST,
            button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT))
        muted_label(card, "libx264 = CPU (best compatibility). h264_nvenc / qsv / amf = GPU, much faster.",
                    wraplength=580).pack(anchor="w", padx=12)
        self.crf_slider = LabeledSlider(card, "Quality (CRF)", 14, 32, fmt="{:.0f}")
        self.crf_slider.pack(fill="x", padx=12, pady=(6, 0))
        self.crf_slider.set(ex.get("crf", 23))
        muted_label(card, "Lower = better quality / bigger file. 18 = very high, 23 = balanced, 28 = small.",
                    wraplength=580).pack(anchor="w", padx=12)
        self.preset_var = tk.StringVar(value=ex.get("preset", "veryfast"))
        self._row(card, "Speed preset", lambda r: ctk.CTkOptionMenu(
            r, values=PRESETS_X264, variable=self.preset_var, width=200, fg_color=C.GHOST,
            button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT))
        self.abr_var = tk.StringVar(value=ex.get("audio_bitrate", "160k"))
        self._row(card, "Audio bitrate", lambda r: ctk.CTkOptionMenu(
            r, values=["96k", "128k", "160k", "192k", "256k"], variable=self.abr_var, width=200,
            fg_color=C.GHOST, button_color=C.ACCENT, button_hover_color=C.ACCENT_HOVER, text_color=C.TEXT))
        self.suffix_var = tk.StringVar(value=ex.get("suffix", "_styled"))
        self._entry(card, "File name suffix", self.suffix_var)
        self.outdir_var = tk.StringVar(value=ex.get("output_dir_name", "processed"))
        self._entry(card, "Output folder name", self.outdir_var)
        self.skip_var = tk.BooleanVar(value=bool(ex.get("skip_existing", False)))
        ctk.CTkCheckBox(card, text="Skip clips that already have an output (batch default)",
                        variable=self.skip_var, font=font(12), fg_color=C.ACCENT).pack(anchor="w", padx=12, pady=4)
        self.verify_var = tk.BooleanVar(value=bool(ex.get("verify_duration", True)))
        ctk.CTkCheckBox(card, text="Verify output duration after rendering",
                        variable=self.verify_var, font=font(12), fg_color=C.ACCENT).pack(anchor="w", padx=12, pady=(2, 12))

    # --------------------------------------------------------- appearance tab
    def _build_appearance(self, tab):
        ctk.CTkLabel(tab, text="Theme", font=font(14, "bold")).pack(anchor="w", padx=8, pady=(8, 4))
        self.appearance_var = tk.StringVar(value=str(self.settings.get("appearance", "dark")).capitalize())
        ctk.CTkSegmentedButton(tab, values=["Dark", "Light", "System"], variable=self.appearance_var,
                               selected_color=C.ACCENT, selected_hover_color=C.ACCENT_HOVER
                               ).pack(anchor="w", padx=8)
        muted_label(tab, "The preview canvas always stays dark so colours are judged correctly.",
                    wraplength=560).pack(anchor="w", padx=8, pady=8)

    # ------------------------------------------------------------ system tab
    def _build_system(self, tab):
        self.sys_box = ctk.CTkTextbox(tab, font=("Consolas", 12), wrap="word")
        self.sys_box.pack(fill="both", expand=True, padx=4, pady=4)
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x", pady=4)
        secondary_button(row, "Re-check", self._refresh_system, width=90).pack(side="left", padx=4)
        secondary_button(row, "Open logs folder", lambda: open_path(LOG_DIR), width=130).pack(side="left", padx=4)
        secondary_button(row, "Open settings folder", lambda: open_path(DATA_DIR), width=150).pack(side="left", padx=4)
        self._refresh_system()

    def _refresh_system(self):
        self._write_sys("Checking…")
        host = self.vars["ollama"]["host"].get().strip()
        model = self.vars["ollama"]["model"].get().strip()

        def work():
            lines = [f"FFmpeg  : {ffmpeg_version() or 'NOT FOUND - install it and add it to PATH'}",
                     f"FFprobe : {ffprobe_version() or 'NOT FOUND'}",
                     f"Encoders: {', '.join(available_encoders())}", ""]
            ol = OllamaProvider(host, model)
            if ol.is_alive():
                try:
                    models = ol.list_models()
                except Exception as exc:
                    models = []
                    lines.append(f"Ollama  : running, but listing models failed ({exc})")
                else:
                    lines.append(f"Ollama  : running at {ol.host} - {len(models)} model(s)")
                    lines += [f"   - {m}" for m in models]
            else:
                lines.append(f"Ollama  : not reachable at {ol.host} (it will be started automatically when needed)")
            lines += ["", f"Settings file: {SETTINGS_PATH}", f"Logs folder  : {LOG_DIR}"]
            return "\n".join(lines)

        self.bridge.run_bg(work, lambda res, err: self._write_sys(str(err) if err else res), name="syscheck")

    def _write_sys(self, text: str):
        try:
            self.sys_box.configure(state="normal")
            self.sys_box.delete("1.0", "end")
            self.sys_box.insert("1.0", text)
            self.sys_box.configure(state="disabled")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ save
    def _save(self):
        s = self.settings
        s.set("ai.provider", self._provider_key())
        for prov in PROVIDER_KEYS:
            for name, var in self.vars[prov].items():
                s.set(f"ai.{prov}.{name}", var.get().strip())
        mn, mx = int(self.min_slider.slider.get()), int(self.max_slider.slider.get())
        if mx < mn:
            mx = mn
        s.set("ai.hook.style", self.style_var.get())
        s.set("ai.hook.language", self.lang_var.get().strip() or "English")
        s.set("ai.hook.min_words", mn)
        s.set("ai.hook.max_words", mx)
        s.set("ai.hook.temperature", round(float(self.temp_slider.slider.get()), 1))
        s.set("ai.hook.extra", self.extra_box.get("1.0", "end-1c").strip())
        s.set("export.encoder", self.enc_var.get())
        s.set("export.crf", int(self.crf_slider.slider.get()))
        s.set("export.preset", self.preset_var.get())
        s.set("export.audio_bitrate", self.abr_var.get())
        s.set("export.suffix", self.suffix_var.get().strip() or "_styled")
        s.set("export.output_dir_name", self.outdir_var.get().strip() or "processed")
        s.set("export.skip_existing", bool(self.skip_var.get()))
        s.set("export.verify_duration", bool(self.verify_var.get()))
        mode = self.appearance_var.get().lower()
        s.set("appearance", mode)
        s.save()
        ctk.set_appearance_mode(mode)
        if self.on_saved:
            self.on_saved()
        self.destroy()


class AboutDialog(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("About")
        self.geometry("420x260")
        self.resizable(False, False)
        self.configure(fg_color=C.BG)
        self.transient(master)
        ctk.CTkLabel(self, text="Viral Clip Editor", font=font(22, "bold")).pack(pady=(26, 2))
        ctk.CTkLabel(self, text=f"Version {__version__}", text_color=C.MUTED).pack()
        ctk.CTkLabel(self, text="Batch styling for short-form vertical clips.\n"
                                "Logo · hook · subtitles · stickers - baked in with FFmpeg.",
                     justify="center", font=font(12)).pack(pady=14)
        secondary_button(self, "Open project page", lambda: self._open(), width=160).pack()
        primary_button(self, "Close", self.destroy, width=100).pack(pady=14)
        self.after(200, lambda: (self.lift(), self.focus_force()))

    def _open(self):
        import webbrowser
        webbrowser.open(REPO_URL)
