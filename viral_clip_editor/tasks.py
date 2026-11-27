"""Thread -> Tk main-thread bridge.

Tkinter widgets may only be touched from the main thread. Worker threads call
`bridge.call(fn, *args)` and the function is executed on the main thread.
"""

from __future__ import annotations

import queue
import threading
from typing import Any, Callable, Optional

from .logging_setup import get_logger

log = get_logger("tasks")


class UiBridge:
    def __init__(self, root, interval_ms: int = 40):
        self.root = root
        self.interval = interval_ms
        self._q: "queue.Queue[tuple]" = queue.Queue()
        self._alive = True
        root.after(interval_ms, self._poll)

    def stop(self) -> None:
        self._alive = False

    def call(self, fn: Callable, *args: Any, **kwargs: Any) -> None:
        self._q.put((fn, args, kwargs))

    def _poll(self) -> None:
        if not self._alive:
            return
        try:
            while True:
                fn, args, kwargs = self._q.get_nowait()
                try:
                    fn(*args, **kwargs)
                except Exception:
                    log.exception("UI callback failed")
        except queue.Empty:
            pass
        try:
            self.root.after(self.interval, self._poll)
        except Exception:
            pass

    def run_bg(self, func: Callable[[], Any],
               on_done: Optional[Callable[[Any, Optional[BaseException]], None]] = None,
               name: str = "task") -> None:
        """Run func() in a thread; on_done(result, error) is called on the main thread."""
        def worker() -> None:
            try:
                result, error = func(), None
            except BaseException as exc:  # noqa: BLE001 - reported to the UI
                log.exception("background task '%s' failed", name)
                result, error = None, exc
            if on_done:
                self.call(on_done, result, error)

        threading.Thread(target=worker, daemon=True, name=name).start()
