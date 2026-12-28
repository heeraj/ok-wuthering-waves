"""Opt-in Tower handoff preview for Augusta / Iuno / Shorekeeper.

Uses the existing HUD readers and character actions, not a fixed-duration
macro or inferred weapon ownership. This is a first-stage profile, not a
verified frame-perfect implementation of the three-Forte/semi-DPS combos.
"""
import time

PROFILE_SETTING = 'Augusta Team Rotation Preview'
OPENER_SETTING = 'Augusta First Opener'
ORDER = ('ShoreKeeper', 'Iuno', 'Augusta')


class RotationIncomplete(RuntimeError):
    """The preview could not establish a buff-preserving handoff."""


def matching_team(chars):
    return (len(chars) == len(ORDER)
            and {getattr(char, 'name', None) for char in chars} == set(ORDER)
            and {getattr(char, 'index', None) for char in chars} == {0, 1, 2})


class AugustaTeamRotation:
    MAX_RECOVERY_STEPS = 6
    # S0 / Variation R5 preview. These are calibration bounds, not
    # assumptions about the game's exact Concerto gain per hit.
    SK_LIBERATION_CON = 0.80
    SK_MAX_RECOVERY_STEPS = 18
    SK_MAX_STALLED_STEPS = 6
    SK_MAX_FIELD_SECONDS = 25
    SK_PROGRESS = 0.02
    # Two live runs reached the six-round limit during Augusta's second
    # field entry, one at full Concerto but without the held burst. Allow
    # a bounded, progress-aware recovery instead of swapping early.
    AUGUSTA_MAX_RECOVERY_STEPS = 18
    AUGUSTA_MAX_STALLED_STEPS = 10
    AUGUSTA_MAX_FIELD_SECONDS = 42

    def __init__(self, task, augusta_first=False):
        self.task = task
        self.opener_pending = bool(augusta_first)
        self.opener_in_progress = False
        self.field_started = 0
        self.field_started_monotonic = time.monotonic()
        self.actor = None
        self.liberation_seen = False
        self.iuno_heavy_seen = False
        self.augusta_burst_seen = False
        self.augusta_recovery_progress = 0
        self.echo_requested = False
        self.sk_forte_attempted = False
        self.sk_basic_since_forte = 0.0
        self.sk_liberation_at = None

    def next_target(self, current, has_intro):
        if not matching_team(self.task.chars):
            return current
        if self.opener_in_progress and current.name == 'Augusta':
            return next(char for char in self.task.chars if char.name == 'ShoreKeeper')
        if not has_intro:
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

    def _perform_opener(self, char):
        # One short skill setup before the regular support cycle. This is
        # intentionally not a full DPS turn, nor a guaranteed Outro.
        if char.name != 'Augusta' or not matching_team(self.task.chars):
            raise RotationIncomplete('Augusta-first opener requires Augusta active and the preview team')
        self.opener_in_progress = True
        try:
            if char.resonance_available():
                char.click_resonance(time_out=0.8, send_click=False)
                self.task.log_info('Tower Augusta opener: skill requested (passive and hit not verified)')
            else:
                self.task.log_info('Tower Augusta opener: skill unavailable; entering support setup')
            con = self._observe_con(char)
            self.task.log_info(f'Tower Augusta opener: switching to Shorekeeper, Concerto={con:.0%}')
            self.task.switch_next_char(char)
            self.opener_pending = False
        finally:
            self.opener_in_progress = False

    def perform(self, char):
        self._guard(char)
        if self.opener_pending:
            self._perform_opener(char)
            return
        self.actor = char
        self.field_started = time.time()
        self.field_started_monotonic = time.monotonic()
        self.liberation_seen = False
        self.iuno_heavy_seen = False
        self.augusta_burst_seen = False
        self.augusta_recovery_progress = 0
        self.echo_requested = False
        self.sk_forte_attempted = False
        self.sk_basic_since_forte = 0.0
        self.task.log_info(f'Tower rotation preview: {char.name} field entry intro={char.has_intro}')
        if char.name == 'ShoreKeeper':
            # Build Data/Concerto before summoning the 30s S0 Stellarealm.
            # A return Intro is not proof of Discernment; log the timing
            # separately without claiming the field is still present.
            if self.sk_liberation_at is not None:
                elapsed = time.monotonic() - self.sk_liberation_at
                self.task.log_info(
                    f'Tower rotation preview: Shorekeeper return intro={char.has_intro}, '
                    f'{elapsed:.1f}s wall time since previous Liberation input '
                    '(Discernment not visually verified)')
            self.sk_liberation_at = None
            char.last_perform = self.field_started
            char.wait_intro(click=False)
            self._shorekeeper_basics(char, 1.2 if char.has_intro else 1.8)
            self._guard(char)
            if char.resonance_available():
                char.click_resonance(time_out=0.8, send_click=False)
            self._shorekeeper_basics(char, 0.9)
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

    def _shorekeeper_basics(self, char, duration):
        self._guard(char)
        char.continues_normal_attack(duration, until_con_full=False)
        self.sk_basic_since_forte += duration

    def _shorekeeper_forte(self, char):
        """Use a short held attack on a full marker, or a bounded plunge.

        The generic white-gauge reader is an additional hint, not a
        calibrated Shorekeeper Data counter. Never hold indefinitely when
        Data is unknown (that could enter Unbound Form).
        """
        self._guard(char)
        mouse_full = bool(char.is_mouse_forte_full())
        gauge_full = bool(char.is_forte_full()) if not mouse_full else False
        if mouse_full or gauge_full:
            check = char.is_mouse_forte_full if mouse_full else char.is_forte_full
            self.task.mouse_down()
            try:
                char.sleep(0.45)
            finally:
                self.task.mouse_up()
            char.sleep(0.15)
            self._guard(char)
            self.task.log_info(
                'Tower rotation preview: Shorekeeper Forte heavy requested, '
                f'marker={"mouse" if mouse_full else "gauge"}, '
                f'marker_cleared={not bool(check())} (hit not verified)')
        elif self.sk_basic_since_forte >= 2.0:
            # A mid-air attack can consume full Data too; when not full
            # it helps build Data without risking a long Unbound hold.
            self.task.jump(after_sleep=0.2)
            char.click()
            char.sleep(0.35)
            self.task.log_info(
                'Tower rotation preview: Shorekeeper Forte marker unavailable; '
                'jump/plunge requested (consumption not verified)')
        else:
            return
        self.sk_forte_attempted = True
        self.sk_basic_since_forte = 0.0

    def _shorekeeper_step(self, char):
        self._guard(char)
        # After Liberation, avoid padding the field with unnecessary hits.
        if self.liberation_seen and self._observe_con(char) == 1:
            return
        if char.resonance_available():
            char.click_resonance(time_out=0.8, send_click=False)
        self._shorekeeper_forte(char)
        con = self._observe_con(char)
        # R can itself generate Concerto, so don't require 100% before R.
        # Reserve it until near handoff, after a Forte attempt.
        if (not self.liberation_seen and self.sk_forte_attempted
                and con >= self.SK_LIBERATION_CON and char.liberation_available()):
            self.task.log_info(
                f'Tower rotation preview: Shorekeeper late Liberation requested at concerto={con:.0%}')
            started = time.monotonic()
            self.liberation_seen = bool(char.click_liberation(click_f=False))
            if self.liberation_seen:
                self.sk_liberation_at = started
        self._observe_actions(char)

    def _recover_augusta(self, char):
        """Resume from visible kit states, not an assumed combo position.

        Concerto alone does not make the held Liberation ready. Use the
        existing Majesty/Prowess icons, skill cooldown and airborne reader.
        A marker transition is not proof of a landed hit. No blind parry
        or dodge spam; the known Shorekeeper recovery only runs in air.
        """
        self._guard(char)
        if not self.augusta_burst_seen and char.check_majesty() and self.task.use_liberation:
            self.task.log_info('Tower rotation preview: Augusta recovery requests held Majesty')
            char.perform_majesty()
            self._guard(char)
            self._observe_actions(char)
            # Re-check the handoff immediately after the burst, rather than
            # spending another basic-attack window or consuming an ability.
            return

        # Strike/Leap/Plunge themselves can be airborne, so a flying
        # indicator alone is NOT evidence of knockback. If a skill is
        # available, preserve the opportunity to finish the aerial chain.
        flying = bool(char.flying())
        aerial_skill = flying and char.resonance_available()
        if flying and not aerial_skill:
            requested = bool(char.shorekeeper_auto_dodge())
            self._guard(char)
            if char.flying():
                char.wait_down(click=False)
                self._guard(char)
            airborne = bool(char.flying())
            self.task.log_info(
                f'Tower rotation preview: Augusta airborne recovery, '
                f'Shorekeeper dodge requested={requested}, still_airborne={airborne}')
            if airborne:
                return  # no attack guesses before landing; next step is bounded

        if aerial_skill:
            self.task.log_info('Tower rotation preview: Augusta airborne skill available; continue skill chain')
            char.click_resonance(time_out=0.8)
            self._guard(char)
            cooldown_seen = not char.resonance_available()
            if cooldown_seen:
                self.augusta_recovery_progress += 1
            self.task.log_info(
                f'Tower rotation preview: Augusta recovery aerial skill cooldown observed={cooldown_seen}')
        elif char.check_prowess():
            cleared = bool(char.perform_prowess())
            self._guard(char)
            if cleared:
                self.augusta_recovery_progress += 1
            self.task.log_info(f'Tower rotation preview: Augusta recovery Prowess marker cleared={cleared}')
        elif (not self.augusta_burst_seen and char.liberation_available()
              and self.task.use_liberation):
            # R1 generates resources toward R2; the two abilities are not
            # interchangeable. Do not count an input as a finished R2.
            if self.task.wait_until(lambda: not char.liberation_available(),
                                    post_action=char.send_liberation_key, time_out=1.5):
                char.record_liberation_use()
                self.task.log_info('Tower rotation preview: Augusta recovery regular Liberation marker changed')
        elif char.resonance_available():
            char.click_resonance(time_out=0.8)
            self._guard(char)
            cooldown_seen = not char.resonance_available()
            if cooldown_seen:
                self.augusta_recovery_progress += 1
            self.task.log_info(
                f'Tower rotation preview: Augusta recovery skill cooldown observed={cooldown_seen}')

        self._guard(char)
        self._observe_actions(char)
        # If the prerequisite icon appeared (e.g., after R1 or Prowess),
        # re-read it before adding filler. This also prevents losing a
        # brief actionable R2 window to an unnecessary attack.
        if not self.augusta_burst_seen and self.task.use_liberation and char.check_majesty():
            return
        char.continues_normal_attack(0.65, until_con_full=False)
        self._observe_actions(char)

    def _recover(self, char):
        self._guard(char)
        if char.name == 'ShoreKeeper':
            self._shorekeeper_basics(char, 0.85)
            self._shorekeeper_step(char)
            return
        elif char.name == 'Iuno':
            # Do not consume an unready Liberation or assume signature energy.
            if not self.iuno_heavy_seen:
                if not self.liberation_seen and char.resonance_available():
                    char.click_resonance(time_out=0.8, send_click=False)
                char.do_everything(time_out=2, rotation_preview=True)
            elif char.resonance_available():
                char.click_resonance(time_out=0.8)
        elif char.name == 'Augusta':
            self._recover_augusta(char)
            return
        self._guard(char)
        char.continues_normal_attack(0.65, until_con_full=False)
        self._observe_actions(char)

    def prepare_handoff(self, char):
        if char is not self.actor:
            raise RotationIncomplete('switch request from unexpected character')
        self._observe_actions(char)
        shorekeeper = char.name == 'ShoreKeeper'
        augusta = char.name == 'Augusta'
        max_steps = (self.SK_MAX_RECOVERY_STEPS if shorekeeper else
                     self.AUGUSTA_MAX_RECOVERY_STEPS if augusta else self.MAX_RECOVERY_STEPS)
        best_con = -1.0
        stalled = 0
        progress_marker = (self.liberation_seen, self.augusta_burst_seen,
                           self.augusta_recovery_progress)
        stop_reason = 'bounded recovery exhausted'
        for step in range(max_steps + 1):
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
            if step == max_steps:
                break
            if shorekeeper or augusta:
                # A progressing ring should not be stopped just because
                # six recovery rounds elapsed. Still fail safely on a
                # genuinely stalled gauge or a hard time/step limit.
                # At full Concerto Augusta may still be building Majesty:
                # verified prerequisite transitions count as progress too.
                observed = (self.liberation_seen, self.augusta_burst_seen,
                            self.augusta_recovery_progress)
                if con - best_con >= self.SK_PROGRESS or observed != progress_marker:
                    stalled = 0
                    best_con = max(best_con, con)
                else:
                    stalled += 1
                progress_marker = observed
                stall_limit = self.SK_MAX_STALLED_STEPS if shorekeeper else self.AUGUSTA_MAX_STALLED_STEPS
                field_limit = self.SK_MAX_FIELD_SECONDS if shorekeeper else self.AUGUSTA_MAX_FIELD_SECONDS
                if stalled >= stall_limit:
                    stop_reason = (f'Concerto/Liberation stalled at {con:.0%}' if shorekeeper else
                                   f'Augusta prerequisites stalled at {con:.0%} Concerto')
                    break
                if time.monotonic() - self.field_started_monotonic >= field_limit:
                    stop_reason = f'field-time limit reached at {con:.0%} Concerto'
                    break
            self.task.log_info(
                f'Tower rotation preview: {char.name} recovery {step + 1}/{max_steps}, '
                f'concerto={con:.0%}, liberation_marker={self.liberation_seen}, '
                f'iuno_heavy_marker={self.iuno_heavy_seen}, '
                f'augusta_burst_hud={self.augusta_burst_seen}')
            self._recover(char)
        raise RotationIncomplete(
            f'{char.name}: handoff requirements not observed ({stop_reason}); '
            'no premature switch made')

