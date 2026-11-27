"""Right column - 'Layers' tab: list with visibility / lock / duplicate / delete."""

from __future__ import annotations

import customtkinter as ctk

from ..core.layers import layer_title
from .theme import C, font
from .widgets import Tooltip, muted_label, secondary_button, danger_button

BADGES = {"logo": "LOGO", "sticker": "IMG", "hook": "HOOK", "text": "TEXT", "subtitle": "SUB"}


class LayersPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.state = app.editor
        self._pending = None
        self._rows: list[dict] = []

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", pady=(2, 4))
        ctk.CTkLabel(head, text="Layers", font=font(14, "bold")).pack(side="left")
        self.count_label = muted_label(head, "")
        self.count_label.pack(side="right")
        muted_label(self, "Top of the list = drawn on top.").pack(fill="x")

        self.scroll = ctk.CTkScrollableFrame(self, fg_color=C.CARD, corner_radius=10, height=300)
        self.scroll.pack(fill="both", expand=True, pady=6)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x")
        bar.grid_columnconfigure((0, 1, 2, 3), weight=1)
        st = self.state
        secondary_button(bar, "Forward", lambda: self._move(1), width=70).grid(row=0, column=0, padx=2, sticky="ew")
        secondary_button(bar, "Back", lambda: self._move(-1), width=70).grid(row=0, column=1, padx=2, sticky="ew")
        secondary_button(bar, "Duplicate", st.duplicate_layer, width=70).grid(row=0, column=2, padx=2, sticky="ew")
        danger_button(bar, "Delete", st.remove_layer, width=70).grid(row=0, column=3, padx=2, sticky="ew")
        muted_label(self, "Shortcuts:  Del = delete  ·  Ctrl+D = duplicate\nCtrl+Z / Ctrl+Y = undo / redo",
                    ).pack(fill="x", pady=(6, 0))

        st.subscribe("layers", self._schedule_rebuild)
        st.subscribe("selection", self._update_state)
        st.subscribe("layer_changed", self._update_state)
        self._rebuild()

    # ------------------------------------------------------------------
    def _move(self, delta: int) -> None:
        if self.state.selected is not None:
            self.state.reorder(self.state.selected, self.state.selected + delta)

    def _schedule_rebuild(self, _evt=None):
        # Deferred so a clicked button is never destroyed inside its own callback.
        if self._pending is None:
            self._pending = self.after(140, self._rebuild)

    def _rebuild(self):
        self._pending = None
        for w in self.scroll.winfo_children():
            w.destroy()
        self._rows = []
        layers = self.state.layers
        self.count_label.configure(text=f"{len(layers)} layer(s)")
        if not layers:
            muted_label(self.scroll, "No layers yet.\nUse the 'Add layer' buttons on the left.",
                        wraplength=300).pack(padx=10, pady=20)
            return
        for idx in range(len(layers) - 1, -1, -1):
            self._rows.append(self._make_row(idx, layers[idx]))
        self._update_state()

    def _make_row(self, idx: int, L: dict) -> dict:
        row = ctk.CTkFrame(self.scroll, corner_radius=8, fg_color=C.GHOST)
        row.pack(fill="x", pady=2, padx=2)
        badge = ctk.CTkLabel(row, text=BADGES.get(L["type"], "?"), width=42, font=font(10, "bold"),
                             text_color=C.ACCENT)
        badge.pack(side="left", padx=(8, 0), pady=6)
        title = ctk.CTkLabel(row, text=layer_title(L), anchor="w", font=font(12))
        title.pack(side="left", fill="x", expand=True, padx=6)

        def mk(text, tip, cmd):
            b = ctk.CTkButton(row, text=text, width=28, height=26, fg_color="transparent",
                              hover_color=C.CARD_HOVER, text_color=C.TEXT, font=font(12),
                              command=cmd)
            b.pack(side="right", padx=1)
            Tooltip(b, tip)
            return b

        st = self.state
        delete = mk("✕", "Delete layer", lambda i=idx: st.remove_layer(i))
        dup = mk("❐", "Duplicate", lambda i=idx: st.duplicate_layer(i))
        lock = mk("🔒", "Lock / unlock position",
                  lambda i=idx: st.update(i, locked=not st.layers[i].get("locked", False)))
        eye = mk("👁", "Show / hide",
                 lambda i=idx: st.update(i, visible=not st.layers[i].get("visible", True)))
        if L["type"] in ("hook", "subtitle"):
            dup.configure(state="disabled")
        for w in (row, badge, title):
            w.bind("<Button-1>", lambda _e, i=idx: st.select(i))
        return {"idx": idx, "row": row, "title": title, "eye": eye, "lock": lock}

    def _update_state(self, _evt=None):
        layers = self.state.layers
        if len(self._rows) != len(layers):
            return
        for r in self._rows:
            i = r["idx"]
            if i >= len(layers):
                continue
            L = layers[i]
            r["title"].configure(text=layer_title(L),
                                 text_color=C.TEXT if L.get("visible", True) else C.MUTED)
            r["row"].configure(fg_color=C.SELECT if i == self.state.selected else C.GHOST)
            r["eye"].configure(text="👁" if L.get("visible", True) else "—",
                               text_color=C.TEXT if L.get("visible", True) else C.MUTED)
            r["lock"].configure(text="🔒" if L.get("locked") else "🔓",
                                text_color=C.WARN if L.get("locked") else C.MUTED)
