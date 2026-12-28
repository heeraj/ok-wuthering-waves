"""Optional, foreground-only input telemetry for an active Tower attempt.

This module never sends inputs, hooks keyboard events, records text, or
infers a successful dodge/parry from a press. PostMessage input goes
directly to a window rather than changing the async physical button state.
Other interaction backends are intentionally not supported.
"""
import sys
import threading
from dataclasses import dataclass


MANUAL_DEFENSE_SETTING = 'Manual Defense Assist'

# VK codes read with GetAsyncKeyState's high bit only. The low bit is not
# reliable across processes. Only the two relevant mouse buttons and the
# configured dodge binding are sampled, and only in the game's foreground.
VK_LBUTTON, VK_RBUTTON = 0x01, 0x02
_DODGE_KEYS = {
    'shift': 0x10, 'lshift': 0xA0, 'rshift': 0xA1,
    'leftshift': 0xA0, 'rightshift': 0xA1,
    'ctrl': 0x11, 'lctrl': 0xA2, 'rctrl': 0xA3,
    'alt': 0x12, 'lalt': 0xA4, 'ralt': 0xA5,
    'space': 0x20, 'tab': 0x09,
    'mouse4': 0x05, 'xbutton1': 0x05,
    'mouse5': 0x06, 'xbutton2': 0x06,
    'right': VK_RBUTTON, 'mouse2': VK_RBUTTON,
}


def dodge_keys(binding):
    """Always include the standard right-mouse dodge plus a known hotkey."""
    name = str(binding or '').strip().casefold().replace(' ', '').replace('_', '')
    vk = _DODGE_KEYS.get(name)
    if vk is None and len(name) == 1 and name.isascii() and name.isalnum():
        vk = ord(name.upper())
    return frozenset({VK_RBUTTON} | ({vk} if vk is not None else set()))


@dataclass(frozen=True)
class DefenseInputs:
    dodge: int = 0
    attack: int = 0


class DefenseEdges:
    """Count observed rising edges; focus changes establish a new baseline."""

    def __init__(self, binding):
        self.dodge = dodge_keys(binding)
        self.attack = frozenset({VK_LBUTTON}) - self.dodge
        self.keys = self.dodge | self.attack
        self.previous = None

    def feed(self, pressed):
        # None means the game is not foreground (or no valid sample).
        if pressed is None:
            self.previous = None
            return DefenseInputs()
        pressed = frozenset(pressed) & self.keys
        previous, self.previous = self.previous, pressed
        if previous is None:
            # Don't count an already-held button when starting/refocusing.
            return DefenseInputs()
        rising = pressed - previous
        return DefenseInputs(int(bool(rising & self.dodge)),
                             int(bool(rising & self.attack)))


class ManualDefenseMonitor:
    """A short-lived, non-injecting sampler with aggregate counters only."""

    POLL_SECONDS = 0.01

    def __init__(self, binding, sample):
        self.edges = DefenseEdges(binding)
        self.sample = sample
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._pending = DefenseInputs()
        self._failed = False
        self._thread = threading.Thread(target=self._run, name='TowerDefenseMonitor', daemon=True)

    @classmethod
    def for_interaction(cls, interaction, binding, *, active=lambda: True):
        # Exact backend class, not a Pynput/SendInput subclass: an injected
        # real desktop click could otherwise be mislabelled as the player's.
        if sys.platform != 'win32':
            return None, 'Windows desktop required'
        if type(interaction).__name__ != 'PostMessageInteraction':
            return None, 'PostMessage interaction required'
        try:
            import ctypes
            from ctypes import wintypes

            hwnd = int(interaction.hwnd_window.hwnd)
            if not hwnd:
                return None, 'game window not available'
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.GetForegroundWindow.argtypes = []
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            user32.GetAncestor.restype = wintypes.HWND
            user32.IsWindow.argtypes = [wintypes.HWND]
            user32.IsWindow.restype = wintypes.BOOL
            user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
            user32.GetAsyncKeyState.restype = ctypes.c_short
            root = user32.GetAncestor(hwnd, 2)  # GA_ROOT
            if not root or not user32.IsWindow(hwnd):
                return None, 'game window not available'

            def foreground():
                return (active() and bool(user32.IsWindow(hwnd))
                        and user32.GetAncestor(hwnd, 2) == root
                        and user32.GetForegroundWindow() == root)

            def sample(keys):
                if not foreground():
                    return None
                pressed = {vk for vk in keys if user32.GetAsyncKeyState(vk) & 0x8000}
                # Discard a sample spanning a focus transition.
                return pressed if foreground() else None

            return cls(binding, sample), ''
        except (AttributeError, OSError, TypeError, ValueError):
            return None, 'Windows input sampler unavailable'

    def start(self):
        self._thread.start()

    def _run(self):
        try:
            while not self._stop.is_set():
                event = self.edges.feed(self.sample(self.edges.keys))
                if event.dodge or event.attack:
                    with self._lock:
                        self._pending = DefenseInputs(self._pending.dodge + event.dodge,
                                                      self._pending.attack + event.attack)
                self._stop.wait(self.POLL_SECONDS)
        except Exception:
            # Telemetry failure must never stop combat or send inputs.
            with self._lock:
                self._failed = True

    def drain(self):
        with self._lock:
            pending, self._pending = self._pending, DefenseInputs()
            failed, self._failed = self._failed, False
        return pending, failed

    def stop(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=0.25)
