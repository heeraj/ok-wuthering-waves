"""Opt-in Tower handoff preview for Augusta / Iuno / Shorekeeper.

Uses the existing HUD readers and character actions, not a fixed-duration
macro or inferred weapon ownership. This is a first-stage profile, not a
verified frame-perfect implementation of the three-Forte/semi-DPS combos.
"""
import time

PROFILE_SETTING = 'Augusta Team Rotation Preview'
ORDER = ('ShoreKeeper', 'Iuno', 'Augusta')


class RotationIncomplete(RuntimeError):
    """The preview could not establish a buff-preserving handoff."""


def matching_team(chars):
    return (len(chars) == len(ORDER)
            and {getattr(char, 'name', None) for char in chars} == set(ORDER)
            and {getattr(char, 'index', None) for char in chars} == {0, 1, 2})


class AugustaTeamRotation:
    MAX_RECOVERY_STEPS = 6

    def __init__(self, task):
        self.task = task
        self.field_started = 0
        self.actor = None
        self.liberation_seen = False
        self.iuno_heavy_seen = False
        self.augusta_burst_seen = False
        self.echo_requested = False

    def next_target(self, current, has_intro):
        if not has_intro or not matching_team(self.task.chars):
            return current
        name = ORDER[(ORDER.index(current.name) + 1) % len(ORDER)]
        return next(char for char in self.task.chars if char.name == name)

    def _guard(self, char):
        if not self.task._rotation_ready():
            raise RotationIncomplete('challenge HUD unavailable')
        in_team, index, _ = self.task.in_team()
        if not in_team or index != char.index or self.task.get_current_char() is not char:
            raise RotationIncomplete('active character changed or uncertain')

    def _observe_con(self, char):
        # Read the task's live ring measurement, not BaseChar.current_con
        # (which short-circuits to a cached 1 once full).
        self._guard(char)
        first = self.task.get_current_con()
        if first != 1:
            char.current_con = first
            return first
        self._guard(char)
        second = self.task.get_current_con()
        char.current_con = second
        return second

    def _observe_actions(self, char):
        if char.last_liberation >= self.field_started:
            self.liberation_seen = True
        if char.name == 'Iuno' and char.last_heavy >= self.field_started:
            self.iuno_heavy_seen = True
        if char.name == 'Augusta' and getattr(char, 'last_majesty_hud_return', -1) >= self.field_started:
            self.augusta_burst_seen = True

    def perform(self, char):
        self._guard(char)
        self.actor = char
        self.field_started = time.time()
        self.liberation_seen = False
        self.iuno_heavy_seen = False
        self.augusta_burst_seen = False
        self.echo_requested = False
        self.task.log_info(f'Tower rotation preview: {char.name} field entry intro={char.has_intro}')
        if char.name == 'ShoreKeeper':
            # Variation R5 benefits from a skill cast, then Forte and
            # Liberation. Delay the Fallacy echo to the actual handoff.
            char.last_perform = self.field_started
            char.wait_intro()
            char.continues_normal_attack(1.0)
            self._shorekeeper_step(char)
            char.switch_next_char()
        elif char.name == 'Iuno':
            # Stonard R5: skill before Liberation when available. The
            # existing Iuno helper recognizes jump and final-heavy icons.
            char.last_perform = self.field_started
            char.wait_down()
            if char.resonance_available():
                char.click_resonance(time_out=0.8, send_click=False)
            char.do_everything(time_out=4, rotation_preview=True)
            char.switch_next_char()
        else:
            # Preserve Augusta's existing Prowess/Majesty handling for this
            # calibration until distinct chain/burst HUD stages are validated.
            char.perform()

    def _shorekeeper_step(self, char):
        self._guard(char)
        if char.resonance_available():
            char.click_resonance(time_out=0.8)
        if char.is_mouse_forte_full():
            char.heavy_click_forte(char.is_mouse_forte_full)
        if not self.liberation_seen and char.liberation_available():
            self.liberation_seen = bool(char.click_liberation(click_f=False))
        self._observe_actions(char)

    def _recover(self, char):
        self._guard(char)
        if char.name == 'ShoreKeeper':
            self._shorekeeper_step(char)
        elif char.name == 'Iuno':
            # Do not consume an unready Liberation or assume signature energy.
            if not self.iuno_heavy_seen:
                if not self.liberation_seen and char.resonance_available():
                    char.click_resonance(time_out=0.8, send_click=False)
                char.do_everything(time_out=2, rotation_preview=True)
            elif char.resonance_available():
                char.click_resonance(time_out=0.8)
        elif char.name == 'Augusta':
            if not self.augusta_burst_seen and char.check_majesty() and self.task.use_liberation:
                char.perform_majesty()
            elif char.check_prowess():
                char.perform_prowess()
            elif char.liberation_available() and self.task.use_liberation:
                if self.task.wait_until(lambda: not char.liberation_available(),
                                        post_action=char.send_liberation_key, time_out=1.5):
                    char.record_liberation_use()
            elif char.resonance_available():
                char.click_resonance(time_out=0.8)
        self._guard(char)
        char.continues_normal_attack(0.65, until_con_full=False)
        self._observe_actions(char)

    def prepare_handoff(self, char):
        if char is not self.actor:
            raise RotationIncomplete('switch request from unexpected character')
        self._observe_actions(char)
        for step in range(self.MAX_RECOVERY_STEPS + 1):
            con = self._observe_con(char)
            # Augusta's held Liberation consumes Majesty, NOT energy. A
            # regular Liberation is useful for damage/Ascendancy, but never
            # required for the held burst or its handoff.
            # Indicators are transitions, not proof of landed damage.
            if char.name == 'Augusta':
                actions_ready = self.augusta_burst_seen
            else:
                actions_ready = (self.liberation_seen and
                                 (char.name != 'Iuno' or self.iuno_heavy_seen))
            if con == 1 and actions_ready:
                # Never divert an Iuno Outro to the healer. Fallacy is a
                # summon and intended immediately before Shorekeeper Outro.
                if char.name == 'ShoreKeeper' and not self.echo_requested:
                    self.echo_requested = bool(char.click_echo(time_out=0))
                    self.task.log_info(f'Tower rotation preview: Fallacy input requested={self.echo_requested}')
                    if self._observe_con(char) != 1:
                        continue
                self.task.log_info(
                    f'Tower rotation preview: {char.name} handoff ready, concerto=100%, '
                    f'liberation_marker={self.liberation_seen}, '
                    f'iuno_heavy_marker={self.iuno_heavy_seen}, '
                    f'augusta_burst_hud={self.augusta_burst_seen}, '
                    f'next={self.next_target(char, True).name}')
                return
            if step == self.MAX_RECOVERY_STEPS:
                break
            self.task.log_info(
                f'Tower rotation preview: {char.name} recovery {step + 1}/{self.MAX_RECOVERY_STEPS}, '
                f'concerto={con:.0%}, liberation_marker={self.liberation_seen}, '
                f'iuno_heavy_marker={self.iuno_heavy_seen}, '
                f'augusta_burst_hud={self.augusta_burst_seen}')
            self._recover(char)
        raise RotationIncomplete(
            f'{char.name}: handoff requirements not observed after bounded recovery; '
            'no premature switch made')
