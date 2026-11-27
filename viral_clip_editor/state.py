"""Observable editor state with undo / redo.

UI panels never own data: they read from `EditorState` and subscribe to events.

Events (callbacks receive the event name):
    layers         - layer list changed structurally (add/remove/reorder/undo/preset)
    selection      - selected layer changed
    layer_changed  - a value inside a layer changed (position, text, colour...)
    clip           - clip / subtitles loaded or removed
    frame          - a new preview frame was loaded
    playhead       - playhead moved
    reframe        - reframe mode changed
    view           - view option (safe zones / grid / snap) changed
"""

from __future__ import annotations

import copy
import time
from typing import Callable, Optional

from .core.ffmpeg_tools import VideoInfo
from .core.srt import Cue
from .logging_setup import get_logger
from .settings import Settings

log = get_logger("state")


class EditorState:
    MAX_HISTORY = 100

    def __init__(self, settings: Settings):
        self.settings = settings
        self.layers: list[dict] = []
        self.selected: Optional[int] = None
        self.video_path: Optional[str] = None
        self.info: Optional[VideoInfo] = None
        self.frame = None            # PIL image of the current preview frame
        self.cues: list[Cue] = []
        self.srt_path: Optional[str] = None
        self.playhead = 0.0
        self.reframe = "auto"
        self.view = {k: bool(settings.get(f"view.{k}", d))
                     for k, d in (("safe", False), ("grid", False), ("snap", True))}
        self._listeners: dict[str, list[Callable[[str], None]]] = {}
        self._undo: list[tuple] = []
        self._redo: list[tuple] = []
        self._last_tag: Optional[str] = None
        self._last_tag_time = 0.0

    # ------------------------------------------------------------ events
    def subscribe(self, event: str, fn: Callable[[str], None]) -> None:
        self._listeners.setdefault(event, []).append(fn)

    def emit(self, event: str) -> None:
        for fn in list(self._listeners.get(event, [])):
            try:
                fn(event)
            except Exception:
                log.exception("listener for '%s' failed", event)

    # ------------------------------------------------------- properties
    @property
    def has_clip(self) -> bool:
        return self.video_path is not None

    @property
    def duration(self) -> float:
        return self.info.duration if self.info else 0.0

    @property
    def current(self) -> Optional[dict]:
        if self.selected is not None and 0 <= self.selected < len(self.layers):
            return self.layers[self.selected]
        return None

    # ------------------------------------------------------------ history
    def _snapshot(self) -> tuple:
        return copy.deepcopy(self.layers), self.selected

    def checkpoint(self, tag: Optional[str] = None) -> None:
        """Save an undo step. Repeated changes with the same tag are merged (sliders, drags)."""
        now = time.monotonic()
        if tag and tag == self._last_tag and now - self._last_tag_time < 0.9:
            self._last_tag_time = now
            return
        self._undo.append(self._snapshot())
        if len(self._undo) > self.MAX_HISTORY:
            self._undo.pop(0)
        self._redo.clear()
        self._last_tag, self._last_tag_time = tag, now

    def _restore(self, snap: tuple) -> None:
        self.layers, self.selected = snap
        if self.selected is not None and self.selected >= len(self.layers):
            self.selected = None
        self._last_tag = None
        self.emit("layers")
        self.emit("selection")

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        return True

    # ------------------------------------------------------------- layers
    def select(self, idx: Optional[int]) -> None:
        if idx is not None and not (0 <= idx < len(self.layers)):
            idx = None
        if idx == self.selected:
            return
        self.selected = idx
        self.emit("selection")

    def add_layer(self, layer: dict) -> int:
        self.checkpoint("add")
        self.layers.append(layer)
        self.selected = len(self.layers) - 1
        self.emit("layers")
        self.emit("selection")
        return self.selected

    def remove_layer(self, idx: Optional[int] = None) -> None:
        idx = self.selected if idx is None else idx
        if idx is None or not (0 <= idx < len(self.layers)):
            return
        self.checkpoint("remove")
        self.layers.pop(idx)
        self.selected = None
        self.emit("layers")
        self.emit("selection")

    def duplicate_layer(self, idx: Optional[int] = None) -> None:
        idx = self.selected if idx is None else idx
        if idx is None or not (0 <= idx < len(self.layers)):
            return
        L = self.layers[idx]
        if L.get("type") in ("hook", "subtitle"):
            return  # only one hook / subtitle layer allowed
        self.checkpoint("duplicate")
        copy_ = copy.deepcopy(L)
        copy_["x"], copy_["y"] = int(L.get("x", 0)) + 8, int(L.get("y", 0)) + 8
        self.layers.insert(idx + 1, copy_)
        self.selected = idx + 1
        self.emit("layers")
        self.emit("selection")

    def reorder(self, idx: int, new_idx: int) -> None:
        n = len(self.layers)
        if not (0 <= idx < n):
            return
        new_idx = max(0, min(n - 1, new_idx))
        if new_idx == idx:
            return
        self.checkpoint("reorder")
        selected_obj = self.current
        layer = self.layers.pop(idx)
        self.layers.insert(new_idx, layer)
        self.selected = next((i for i, l in enumerate(self.layers) if l is selected_obj), None)
        self.emit("layers")
        self.emit("selection")

    def update(self, idx: Optional[int], tag: Optional[str] = None, **changes) -> None:
        if idx is None or not (0 <= idx < len(self.layers)):
            return
        L = self.layers[idx]
        if all(L.get(k) == v for k, v in changes.items()):
            return
        self.checkpoint(tag or "+".join(sorted(changes)))
        L.update(changes)
        self.emit("layer_changed")

    def replace_layers(self, layers: list[dict], reframe: Optional[str] = None) -> None:
        self.checkpoint("preset")
        self.layers = layers
        self.selected = None
        if reframe:
            self.reframe = reframe
            self.emit("reframe")
        self.emit("layers")
        self.emit("selection")

    def find_layer(self, kind: str) -> Optional[int]:
        return next((i for i, l in enumerate(self.layers) if l.get("type") == kind), None)

    # ---------------------------------------------------------- clip / srt
    def set_clip(self, path: str, info: VideoInfo, frame, cues: list[Cue],
                 srt_path: Optional[str]) -> None:
        self.video_path, self.info, self.frame = path, info, frame
        self.cues, self.srt_path = cues, srt_path
        self.playhead = 0.0
        self.emit("clip")

    def clear_clip(self) -> None:
        self.video_path = self.info = self.frame = None
        self.cues, self.srt_path = [], None
        self.playhead = 0.0
        self.emit("clip")

    def set_cues(self, cues: list[Cue], srt_path: Optional[str]) -> None:
        self.cues, self.srt_path = cues, srt_path
        self.emit("clip")

    def set_frame(self, frame) -> None:
        self.frame = frame
        self.emit("frame")

    def set_playhead(self, t: float) -> None:
        self.playhead = max(0.0, min(float(t), self.duration or float(t)))
        self.emit("playhead")

    def set_reframe(self, mode: str) -> None:
        if mode != self.reframe:
            self.reframe = mode
            self.emit("reframe")

    def set_view(self, key: str, value: bool) -> None:
        self.view[key] = bool(value)
        self.settings.set(f"view.{key}", bool(value))
        self.settings.save()
        self.emit("view")
