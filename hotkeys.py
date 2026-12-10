"""Global shortcuts are registered with Windows on one dedicated message thread."""

import ctypes as c
from ctypes import wintypes as w
from queue import Empty, Queue
from threading import Thread


KEYS = tuple("1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ")
WM_HOTKEY = 0x0312


class Hotkeys:
    def __init__(self, events):
        self.events = events
        self.commands = Queue()
        self.thread = Thread(target=self._run, daemon=True, name="cue-hotkeys")
        self.thread.start()

    def update(self, sounds, enabled):
        self.commands.put({s["key"]: s["id"] for s in sounds if s["key"] in KEYS}
                          if enabled else {})

    def close(self):
        self.commands.put(None)
        self.thread.join()

    def _run(self):
        user = c.windll.user32
        registered = {}
        msg = w.MSG()
        try:
            while True:
                try:
                    requested = self.commands.get(timeout=0.018)
                except Empty:
                    requested = False
                if requested is None:
                    return
                if isinstance(requested, dict):
                    for key in registered.keys() - requested.keys():
                        user.UnregisterHotKey(None, ord(key))
                        del registered[key]
                    failed = []
                    for key, ident in requested.items():
                        if key in registered or user.RegisterHotKey(None, ord(key), 0x4003, ord(key)):
                            registered[key] = ident  # MOD_NOREPEAT | MOD_ALT | MOD_CONTROL
                        else:
                            failed.append(key)
                    self.events.put(("keys", failed))
                while user.PeekMessageW(c.byref(msg), None, WM_HOTKEY, WM_HOTKEY, 1):
                    ident = registered.get(chr(msg.wParam))
                    if ident:
                        self.events.put(("trigger", ident))
        finally:
            for key in registered:
                user.UnregisterHotKey(None, ord(key))
