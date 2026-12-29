"""Explicit equipped-Heron handoff policy. No gear or hit detection is implied."""
import time

HERON_SETTING = 'Heron main Echo slots'
HERON_OFF = 'Off (unknown or no Heron)'
HERON_SLOTS = {
    HERON_OFF: (),
    'Slot 1': (0,), 'Slot 2': (1,), 'Slot 3': (2,),
    'Slots 1 + 2': (0, 1), 'Slots 1 + 3': (0, 2),
    'Slots 2 + 3': (1, 2), 'All three slots': (0, 1, 2),
}
HERON_OPTIONS = tuple(HERON_SLOTS)
HERON_DESCRIPTION = (
    'Optional: specify only party slots actually equipped with regular/Phantom '
    'Impermanence Heron as main Echo (NOT Nightmare: Impermanence Heron). '
    'Reserve Q for the verified Outro handoff. '
    'Check this after gear or party changes. Off preserves original Echo timing. '
    'Echo hit/buff is not visually confirmed. Applies on next adaptive fight.')

class HeronHandoff:
    """Per-fight opt-in; bind to exact actor objects, never to a new party."""
    def __init__(self, task, selection):
        self.task = task
        slots = HERON_SLOTS.get(selection, ())
        self.wearers = tuple(c for c in task.chars if c is not None and c.index in slots)
        self.permitting = None
        self.requests = {}
        if self.wearers:
            task.log_info('Heron handoff: manually selected ' + ', '.join(c.name for c in self.wearers)
                          + '; equipment and hit not detected')

    def is_wearer(self, char):
        return any(c is char for c in self.wearers) and any(c is char for c in self.task.chars)

    def deferred(self, char):
        return self.is_wearer(char) and self.permitting is not char

    def prepare(self, char, target, guard):
        if not self.is_wearer(char):
            return
        guard()
        now = time.monotonic()
        old = self.requests.get(id(char))
        if old is not None and now - old < 15:
            return
        self.permitting = char
        try:
            if not char.echo_available():
                self.task.log_info(f'Heron handoff: {char.name} Q not ready; do not delay Outro')
                return
            requested = char.click_echo(time_out=0)
            if requested:
                self.requests[id(char)] = time.monotonic()
                self.task.log_info(f'Heron handoff: {char.name} Q requested for {target.name}; hit unverified')
                # Short landing allowance, not a claimed animation/hit detector.
                char.sleep(.65)
                guard()
        finally:
            self.permitting = None

    def finish(self, char, target):
        if not self.is_wearer(char):
            return
        requested_at = self.requests.pop(id(char), None)
        if requested_at is not None:
            age = time.monotonic() - requested_at
            self.task.log_info(f'Heron handoff: {char.name} -> {target.name}, Q age={age:.1f}s; '
                               f'within 15s={age <= 15}; hit and actual buff unverified')


def configured_heron_policy(profile):
    """Return only a real, explicitly installed per-fight policy.

    A generic profile (including legacy profiles and mock objects used by
    the preview tests) must not implicitly opt in through dynamic attributes.
    An actual selected HeronHandoff still enforces all its guards.
    """
    policy = getattr(profile, 'heron_policy', None)
    return policy if isinstance(policy, HeronHandoff) else None


def active_heron_policy(task):
    session = getattr(task, '_shared_rotation_session', None)
    profile = session.active_profile if session is not None else getattr(task, '_toa_team_rotation', None)
    return configured_heron_policy(profile)
