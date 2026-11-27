"""Centre column: the 270x480 canvas with direct manipulation + playhead."""

from __future__ import annotations

import tkinter as tk
from typing import Optional

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from ..config import CANVAS_H, CANVAS_W
from ..core.images import image_aspect
from ..core.layers import is_image
from ..core.render import Placement, compose_base, compose_preview, should_reframe
from ..utils import fmt_time
from .theme import C, font
from .widgets import Tooltip, danger_button, muted_label, secondary_button

HANDLE = 8


def _snap_axis(start: float, size: float, total: float, threshold: float = 5.0):
    """Snap a box (start,size) to the canvas edges / centre. Returns (adjust, guide)."""
    best, best_abs = (0.0, None), threshold + 0.001
    for adj, guide in ((-start, 0.0), (total / 2 - (start + size / 2), total / 2),
                       (total - (start + size), total)):
        if abs(adj) <= threshold and abs(adj) < best_abs:
            best, best_abs = (adj, guide), abs(adj)
    return best


class PreviewPanel(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=C.PANEL, corner_radius=12)
        self.app, self.state, self.ctrl = app, app.editor, app.controller
        self.base = self._placeholder()
        self.photo = None
        self.placements: list[Placement] = []
        self.guides: list[tuple[str, float]] = []
        self.drag: Optional[dict] = None
        self._switches: dict = {}
        self._build()
        for ev in ("layers", "selection", "layer_changed", "clip", "playhead", "frame", "reframe", "view"):
            self.state.subscribe(ev, self._on_state)
        self._sync_slider()
        self.redraw()

    # -------------------------------------------------------------- build
    def _build(self):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(10, 4))
        for key, text in (("safe", "Safe zones"), ("grid", "Grid"), ("snap", "Snap")):
            sw = ctk.CTkSwitch(top, text=text, width=40, font=font(11), progress_color=C.ACCENT,
                               command=lambda k=key: self.state.set_view(k, bool(self._switches[k].get())))
            if self.state.view.get(key):
                sw.select()
            sw.pack(side="left", padx=(0, 12))
            self._switches[key] = sw
        Tooltip(self._switches["safe"], "Areas covered by TikTok / Reels / Shorts interface")
        Tooltip(self._switches["snap"], "Snap to canvas centre / edges (hold Ctrl to disable)")

        holder = ctk.CTkFrame(self, fg_color="#000000", corner_radius=6)
        holder.pack(padx=14, pady=2)
        self.canvas = tk.Canvas(holder, width=CANVAS_W, height=CANVAS_H, bg="#14161c",
                                highlightthickness=0, cursor="fleur", takefocus=1)
        self.canvas.pack(padx=2, pady=2)
        c = self.canvas
        c.bind("<Button-1>", self._press)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Button-3>", self._context)
        c.bind("<MouseWheel>", self._wheel)
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            c.bind(f"<{key}>", lambda e, dx=dx, dy=dy: self._nudge(dx, dy, e))

        trow = ctk.CTkFrame(self, fg_color="transparent")
        trow.pack(fill="x", padx=14, pady=(8, 0))
        self.time_label = ctk.CTkLabel(trow, text="00:00.0 / 00:00.0", font=font(11), width=110, anchor="e")
        self.time_label.pack(side="right")
        self.seek = ctk.CTkSlider(trow, from_=0, to=1, number_of_steps=10, command=self._on_seek,
                                  state="disabled", progress_color=C.ACCENT, button_color=C.ACCENT,
                                  button_hover_color=C.ACCENT_HOVER)
        self.seek.set(0)
        self.seek.pack(side="left", fill="x", expand=True)

        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(pady=(6, 0))
        for text, cmd, tip in (("⏮ Cue", lambda: self.ctrl.jump_cue(-1), "Previous subtitle"),
                               ("−1 s", lambda: self.ctrl.step(-1), "Back one second"),
                               ("+1 s", lambda: self.ctrl.step(1), "Forward one second"),
                               ("Cue ⏭", lambda: self.ctrl.jump_cue(1), "Next subtitle")):
            b = secondary_button(nav, text, cmd, width=64, height=26)
            b.pack(side="left", padx=2)
            Tooltip(b, tip)

        muted_label(self, "Drag = move · Wheel = resize · Arrows = nudge (Shift ×5)\nRight-click = menu · Del = delete",
                    wraplength=290).pack(padx=14, pady=(8, 4))

        self.prog_frame = ctk.CTkFrame(self, fg_color=C.CARD, corner_radius=8)
        self.prog_label = ctk.CTkLabel(self.prog_frame, text="", font=font(11), anchor="w")
        self.prog_label.pack(fill="x", padx=10, pady=(6, 2))
        self.prog_bar = ctk.CTkProgressBar(self.prog_frame, progress_color=C.ACCENT)
        self.prog_bar.pack(fill="x", padx=10, pady=2)
        self.prog_bar.set(0)
        danger_button(self.prog_frame, "Cancel render", self.ctrl.cancel_render, height=26).pack(
            padx=10, pady=(4, 8), fill="x")

    # ------------------------------------------------------------ progress
    def show_render_progress(self, text: str):
        self.prog_bar.set(0)
        self.prog_label.configure(text=text)
        self.prog_frame.pack(fill="x", padx=14, pady=(2, 10))

    def update_render_progress(self, frac: float, text: str):
        self.prog_bar.set(max(0.0, min(1.0, frac)))
        self.prog_label.configure(text=text)

    def hide_render_progress(self):
        self.prog_frame.pack_forget()

    # ------------------------------------------------------------- state
    def _placeholder(self) -> Image.Image:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), (24, 26, 33))
        d = ImageDraw.Draw(img)
        for i, msg in enumerate(("Open a clip to start", "(Ctrl+O)")):
            w = d.textlength(msg)
            d.text(((CANVAS_W - w) / 2, CANVAS_H / 2 - 10 + i * 16), msg, fill=(130, 136, 150))
        return img

    def _rebuild_base(self):
        st = self.state
        if st.frame is None or not st.info:
            self.base = self._placeholder()
        else:
            self.base = compose_base(st.frame, should_reframe(st.reframe, st.info.width, st.info.height))

    def _sync_slider(self):
        st = self.state
        if st.video_path and st.duration > 0:
            self.seek.configure(state="normal", from_=0, to=max(0.2, st.duration),
                                number_of_steps=max(2, int(st.duration * 10)))
            self.seek.set(st.playhead)
        else:
            self.seek.configure(state="disabled")
            self.seek.set(0)
        self._update_time()

    def _update_time(self):
        self.time_label.configure(text=f"{fmt_time(self.state.playhead)} / {fmt_time(self.state.duration)}")

    def _on_state(self, name: str):
        if name in ("clip", "frame", "reframe"):
            self._rebuild_base()
        if name == "clip":
            self._sync_slider()
        if name == "playhead":
            self.seek.set(self.state.playhead)
            self._update_time()
        self.redraw()

    def _on_seek(self, v):
        self.ctrl.seek(float(v))

    # ------------------------------------------------------------- drawing
    def redraw(self):
        st = self.state
        img, self.placements = compose_preview(self.base, st.layers, st.cues, st.playhead, st.selected)
        self.photo = ImageTk.PhotoImage(img)
        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self.photo)
        if st.view.get("grid"):
            for f in (1 / 3, 2 / 3):
                c.create_line(CANVAS_W * f, 0, CANVAS_W * f, CANVAS_H, fill="#ffffff", dash=(2, 4))
                c.create_line(0, CANVAS_H * f, CANVAS_W, CANVAS_H * f, fill="#ffffff", dash=(2, 4))
            c.create_line(CANVAS_W / 2, 0, CANVAS_W / 2, CANVAS_H, fill="#00e5ff", dash=(1, 5))
            c.create_line(0, CANVAS_H / 2, CANVAS_W, CANVAS_H / 2, fill="#00e5ff", dash=(1, 5))
        if st.view.get("safe"):
            top, bottom, left, right = 62, 112, 15, 30   # canvas units (≈ 250/450/60/120 px at 1080p)
            opts = dict(fill="#ff3b3b", stipple="gray25", outline="")
            c.create_rectangle(0, 0, CANVAS_W, top, **opts)
            c.create_rectangle(0, CANVAS_H - bottom, CANVAS_W, CANVAS_H, **opts)
            c.create_rectangle(CANVAS_W - right, top, CANVAS_W, CANVAS_H - bottom, **opts)
            c.create_rectangle(0, top, left, CANVAS_H - bottom, **opts)
            c.create_text(CANVAS_W / 2, top / 2, text="platform UI", fill="#ffffff", font=("Segoe UI", 8))
            c.create_text(CANVAS_W / 2, CANVAS_H - bottom / 2, text="captions / buttons",
                          fill="#ffffff", font=("Segoe UI", 8))
        sel = self._placement(st.selected)
        if sel:
            r = sel.rendered
            x, y, w, h = r.x, r.y, r.img.width, r.img.height
            locked = bool(st.current and st.current.get("locked"))
            c.create_rectangle(x - 1, y - 1, x + w, y + h, outline="#ffb020" if locked else "#00e5ff", dash=(4, 3))
            if st.current and is_image(st.current) and not locked:
                c.create_rectangle(x + w - HANDLE // 2, y + h - HANDLE // 2, x + w + HANDLE // 2,
                                   y + h + HANDLE // 2, fill="#00e5ff", outline="#000000")
        for axis, pos in self.guides:
            if axis == "v":
                c.create_line(pos, 0, pos, CANVAS_H, fill="#ff2fd0")
            else:
                c.create_line(0, pos, CANVAS_W, pos, fill="#ff2fd0")

    # --------------------------------------------------------------- mouse
    def _placement(self, idx: Optional[int]) -> Optional[Placement]:
        if idx is None:
            return None
        return next((p for p in self.placements if p.index == idx), None)

    def _hit(self, x: int, y: int) -> Optional[Placement]:
        for p in reversed(self.placements):
            r = p.rendered
            if r.x <= x <= r.x + r.img.width and r.y <= y <= r.y + r.img.height:
                return p
        return None

    def _press(self, e):
        self.canvas.focus_set()
        st = self.state
        self.drag = None
        L = st.current
        sel = self._placement(st.selected)
        if sel and L and is_image(L) and not L.get("locked"):
            r = sel.rendered
            if abs(e.x - (r.x + r.img.width)) <= HANDLE and abs(e.y - (r.y + r.img.height)) <= HANDLE:
                self.drag = {"mode": "resize", "idx": st.selected, "sx": e.x, "w0": L["width"]}
                return
        hit = self._hit(e.x, e.y)
        if hit is None:
            st.select(None)
            return
        st.select(hit.index)
        L = st.layers[hit.index]
        if L.get("locked"):
            return
        self.drag = {"mode": "move", "idx": hit.index, "sx": e.x, "sy": e.y,
                     "x0": int(L.get("x", 0)), "y0": int(L.get("y", 0)), "box": hit.rendered.box}

    def _motion(self, e):
        d = self.drag
        if not d or d["idx"] >= len(self.state.layers):
            return
        if d["mode"] == "resize":
            L = self.state.layers[d["idx"]]
            nw = max(10, min(300, d["w0"] + (e.x - d["sx"])))
            h = max(1, int(round(nw * image_aspect(L.get("file_path", "")))))
            self.state.update(d["idx"], tag="resize", width=int(nw), height=h)
            return
        dx, dy = e.x - d["sx"], e.y - d["sy"]
        self.guides = []
        if self.state.view.get("snap") and not (e.state & 0x4):   # Ctrl = no snapping
            bx, by, bw, bh = d["box"]
            ax, gx = _snap_axis(bx + dx, bw, CANVAS_W)
            ay, gy = _snap_axis(by + dy, bh, CANVAS_H)
            dx, dy = dx + int(round(ax)), dy + int(round(ay))
            if gx is not None:
                self.guides.append(("v", gx))
            if gy is not None:
                self.guides.append(("h", gy))
        self.state.update(d["idx"], tag="drag", x=d["x0"] + dx, y=d["y0"] + dy)

    def _release(self, _e):
        self.drag = None
        if self.guides:
            self.guides = []
            self.redraw()

    def _wheel(self, e):
        L = self.state.current
        if L is None or L.get("locked"):
            return
        step = 1 if e.delta > 0 else -1
        idx = self.state.selected
        if is_image(L):
            nw = int(round(L["width"] * (1.06 ** step)))
            if nw == L["width"]:
                nw += step
            nw = max(10, min(300, nw))
            self.state.update(idx, tag="wheel", width=nw,
                              height=max(1, int(round(nw * image_aspect(L.get("file_path", ""))))))
        else:
            self.state.update(idx, tag="wheel", size=max(8, min(120, int(L.get("size", 30)) + step)))

    def _nudge(self, dx: int, dy: int, e):
        L = self.state.current
        if L is None or L.get("locked"):
            return "break"
        step = 5 if (e.state & 0x1) else 1
        self.state.update(self.state.selected, tag="nudge",
                          x=int(L.get("x", 0)) + dx * step, y=int(L.get("y", 0)) + dy * step)
        return "break"

    def _context(self, e):
        hit = self._hit(e.x, e.y)
        if hit is None:
            return
        st, i = self.state, hit.index
        st.select(i)
        L = st.layers[i]
        m = tk.Menu(self.canvas, tearoff=0)
        if L.get("type") not in ("hook", "subtitle"):
            m.add_command(label="Duplicate", command=lambda: st.duplicate_layer(i))
        m.add_command(label="Center horizontally", command=lambda: self.ctrl.center_layer("h"))
        m.add_command(label="Center vertically", command=lambda: self.ctrl.center_layer("v"))
        m.add_separator()
        m.add_command(label="Bring to front", command=lambda: st.reorder(i, len(st.layers) - 1))
        m.add_command(label="Send to back", command=lambda: st.reorder(i, 0))
        m.add_command(label="Hide", command=lambda: st.update(i, visible=False))
        m.add_command(label="Unlock" if L.get("locked") else "Lock",
                      command=lambda: st.update(i, locked=not L.get("locked", False)))
        m.add_separator()
        m.add_command(label="Delete", command=lambda: st.remove_layer(i))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()
