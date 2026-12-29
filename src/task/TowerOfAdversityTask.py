"""Assisted single-floor Tower combat, result recognition and bounded retries."""

import re
import time
import unicodedata
from enum import Enum

from src.task.BaseCombatTask import BaseCombatTask, CharDeadException, NotInCombatException
from src.task.BaseWWTask import binarize_for_matching, convert_bw
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.task_icons import task_icon
from src.task.toa_manual_defense import MANUAL_DEFENSE_SETTING, ManualDefenseMonitor
from src.task.toa_echo_policy import (HERON_SETTING, HERON_OFF, HERON_OPTIONS, HERON_DESCRIPTION,
                                      HeronHandoff, configured_heron_policy)
from src.task.toa_team_rotation import (AugustaTeamRotation, OPENER_SETTING, PROFILE_SETTING, RotationIncomplete, matching_team)
from src.task.toa_guided_rotation import (ROTATION_SETTING, PROFILE_OPTIONS, LEGACY_PROFILE, GENERIC_PROFILE,
                                          AUGUSTA_PROFILE, LINGYANG_PROFILE, GUIDED_ORDERS, OPTIONAL_SUPPORT_CORES,
                                          RECOVERY_SETTING, CARTETHYIA_PROFILE,
                                          GuidedTeamRotation, guided_team_matches, guided_order, guided_opener)
from src.task.toa_adaptive_rotation import (MODE_SETTING, MODE_OPTIONS, GUIDED_MODE, ADAPTIVE_MODE,
                                            AdaptiveTeamRotation, resolve_profile)
from src.task.toa_character_profiles import UNIVERSAL_PROFILE, plan_party
from src.task.toa_universal_rotation import UniversalTeamRotation
from src.task.toa_results import (CONFIRM_SCORE_TEXT, CONFIRM_TEXT, FAILURE_TEXT, OVERWRITE_TEXT,
                                  RECHALLENGE_TEXT, RETURN_TEXT, SAME_TEAM_TEXT, SUCCESS_TEXT,
                                  TIMEOUT_TEXT, ToAOutcome, ToAResult, decide_retry, normalize,
                                  parse_crest_count, result_text_candidates)


# The start labels and button region are shared with the existing Abyss
# restart helper. Neither the label nor the team-screen template is ToA-specific.
_TOWER_TITLE = re.compile(r'(?:Tower\s+of\s+Adversity|逆境深塔|Hazard\s+Zone\s*:\s*(?:Resonant|Echoing|Hazard)\s+Tower)', re.I)
_START_CHALLENGE = re.compile(
    r'(?:挑战开始|挑戰開始|开始挑战|開始挑戰|开启挑战|開啟挑戰|Start\s*Challenge)', re.I)


# English standard-client arena HUD observed on Resonant and Echoing Tower
# at 1920x1080. Also allow the named middle tower (Hazard), pending its own
# calibration. Keep the full floor heading anchored, not a generic Tower word.
_ARENA_FLOOR = re.compile(r'(?:Resonant|Echoing|Hazard)\s+Tower\s*[-‐‑‒–—−]\s*Floor\s*[1-9]\d?', re.I)
_ARENA_CLEAR = re.compile(r'(?:Complete|Clear\s+the)\s+Challeng[eè]', re.I)
_ARENA_TIMED_GOAL = re.compile(
    r'Clear\s*the\s+challenge\s+with\s+at\s+least\s+(\d{1,3})\s*s\s+left', re.I)
_RETURN_TO_TOWER = re.compile(r'Return\s+to\s+Tower', re.I)
_ARENA_FLOOR_BOX = (0.024, 0.235, 0.36, 0.284)
_ARENA_GOALS_BOX = (0.024, 0.278, 0.40, 0.376)
_ARENA_START_TEXT_BOX = (0.684, 0.486, 0.87, 0.55)
_ARENA_F_KEY_BOX = (0.622, 0.485, 0.657, 0.55)


class ToAScreen(str, Enum):
    UNKNOWN = 'unknown'
    TOWER_TITLE_VISIBLE = 'tower title visible'
    TOWER_FLOOR_READY = 'tower floor ready'
    TOWER_TEAM_READY = 'tower team ready'
    TOWER_ARENA_MARKER_VISIBLE = 'tower arena marker visible'
    TOWER_ARENA_READY = 'tower arena ready'
    TEAM_SCREEN_UNVERIFIED = 'team screen (mode unverified)'
    CHALLENGE_SELECTION_UNVERIFIED = 'challenge selection (mode unverified)'
    TIMED_CHALLENGE_UNVERIFIED = 'timed challenge (mode unverified)'


class TowerOfAdversityTask(WWOneTimeTask, BaseCombatTask):
    """A manually started, single-floor task; team and floor are user-selected."""

    START_TIMEOUT = 15
    MANUAL_START_TIMEOUT = 30
    MAX_COMBAT_SECONDS = 420
    TIMER_MISS_GRACE = 1.5
    LIBERATION_GRACE = 8
    # Live logs: the first F-break/Discernment transition completed in
    # 5.116s, but the next hit the shared 5s missing-HUD deadline.
    PREVIEW_SHOREKEEPER_SWITCH_GRACE = 9
    AUGUSTA_OPENER_IDLE_SECONDS = 4.5
    ROTATION_TIMER_READS = 3
    GUIDED_HUD_WAIT = 6
    GUIDED_HUD_READS = 80
    RESULT_TIMEOUT = 15
    RECHALLENGE_TIMEOUT = 30

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "Tower of Adversity (Assisted)"
        self.description = "Select the floor and team manually, enter the Tower arena and run this task near the start prompt. Retries require a verified result; confirm scores manually."
        self.icon = task_icon('combat')
        self.group_name = 'Endgame Activities'
        self.group_icon = task_icon('combat')
        self.support_schedule_task = False
        self._toa_combat_active = False
        self._toa_team_rotation = None
        self._toa_deadline = 0
        self._toa_last_timer_seen = 0
        self._toa_attempt_confirmed = False
        self._toa_timer_expired = False
        self.last_result = ToAResult()
        self.attempts_started = 0
        self.retries_used = 0
        self.best_stars = None
        self._toa_screen_evidence = ""
        self._manual_defense_monitor = None
        self._manual_dodge_inputs = self._manual_attack_inputs = 0
        self.default_config.update({
            'Target Stars': 3,
            'Maximum Retries': 3,
            'Automatically Start Challenge': True,
            'Use Liberation': True,
            'Auto Target': True,
            'Retry Failed Challenges': True,
            'Stop When Target Stars Are Achieved': True,
            'Retry Successful Clears Below Target Stars': False,
            PROFILE_SETTING: False,
            OPENER_SETTING: False,
            ROTATION_SETTING: LEGACY_PROFILE,
            MODE_SETTING: GUIDED_MODE,
            RECOVERY_SETTING: True,
            MANUAL_DEFENSE_SETTING: False,
            HERON_SETTING: HERON_OFF,
        })
        self.config_type[MODE_SETTING] = {'type': 'drop_down', 'options': list(MODE_OPTIONS)}
        self.config_type[ROTATION_SETTING] = {'type': 'drop_down', 'options': list(PROFILE_OPTIONS)}
        self.config_type[HERON_SETTING] = {'type': 'drop_down', 'options': list(HERON_OPTIONS)}
        self.config_description.update({
            HERON_SETTING: HERON_DESCRIPTION,
            'Target Stars': 'Desired stars (0 means any clear; 1 to 3 for a specific target).',
            'Maximum Retries': 'Additional attempts after the first attempt (0 to 10).',
            'Automatically Start Challenge': 'Start the selected floor after recognizing the challenge screen.',
            'Use Liberation': 'Use Resonance Liberation during the challenge.',
            'Auto Target': 'Automatically target enemies during the challenge.',
            'Retry Failed Challenges': 'Retry defeats and challenge timeouts within the retry limit.',
            'Stop When Target Stars Are Achieved': 'Stop after achieving the selected star target. If disabled, verified target clears can be retried within the limit.',
            'Retry Successful Clears Below Target Stars': 'Retry a successful clear below the target; otherwise stop and report it.',
            MODE_SETTING: 'Generic uses native Auto Combat; Guided preserves the selected profile; Adaptive combines native handlers with guarded team handoffs. Adaptive auto-matches dedicated teams first, then composes a universal cycle for registered teams when profile is Existing settings or Generic Auto Combat.',
            ROTATION_SETTING: 'Choose a matching party rotation. Two-character cores accept Baizhi, Verina or Shorekeeper. Existing settings preserves the old Augusta toggle.',
            MANUAL_DEFENSE_SETTING: 'Optional manual dodge/parry assistance (always enabled in Adaptive): disable Shorekeeper automatic dodge recovery in Tower; count foreground-game manual dodge and left-click attack/parry inputs on Windows PostMessage only. Inputs do not prove successful dodges or parries. Existing character movement/cancels remain unchanged.',
            RECOVERY_SETTING: 'Resume a stalled guided combo using observed progress; if recovery cannot finish, continue with generic Auto Combat only while the same party and active challenge are verified. Degraded rotations are logged.',
            PROFILE_SETTING: 'Experimental full-Concerto handoff for Augusta / Iuno (Stonard) / Shorekeeper (Variation). Start with Shorekeeper unless Augusta First Opener is enabled. Stops if required HUD evidence is missing.',
            OPENER_SETTING: 'Optional Augusta-first skill setup for the team preview only. Select Augusta in the arena; waits before F, then uses one skill and switches to Shorekeeper. Passive not verified.',
        })

    def validate_config(self, key, value):
        if key == HERON_SETTING and value not in HERON_OPTIONS:
            return self.tr("Select valid Heron main Echo slots.")
        if key == MODE_SETTING:
            if value not in MODE_OPTIONS:
                return self.tr('Select a valid Tower combat mode.')
        elif key == ROTATION_SETTING:
            if value not in PROFILE_OPTIONS:
                return self.tr('Select a valid Tower rotation profile.')
        elif key == 'Target Stars':
            if type(value) is not int or not 0 <= value <= 3:
                return self.tr('Target Stars must be an integer from 0 to 3.')
        elif key == 'Maximum Retries':
            if type(value) is not int or not 0 <= value <= 10:
                return self.tr('Maximum Retries must be an integer from 0 to 10.')
        return super().validate_config(key, value)

    def _has_screen_text(self, box, pattern):
        return any(pattern.fullmatch(unicodedata.normalize('NFKC', item.name).strip())
                   for item in self.ocr(box=box))

    @staticmethod
    def _timed_goal_thresholds(texts):
        return {int(match[1]) for text in texts
                if (match := _ARENA_TIMED_GOAL.fullmatch(text)) and 0 < int(match[1]) <= 600}

    def recognize_challenge_screen(self) -> ToAScreen:
        """Classify the current frame without clicking, moving or starting combat.

        A generic team screen, Start Challenge button or countdown cannot
        establish which game mode is open. Keep those observations unverified.
        The caller is responsible for capturing a fresh frame; this method
        does not wait or advance the frame, and does not retain a mode latch.
        """
        # Use the existing arena region and tower-only marker, not the generic
        # Abyss marker (also used by other challenge modes).
        marker = bool(self.find_one('abyss_tower_start_marker',
                                    box=self.box_of_screen(0.15, 0.15, 0.85, 0.85),
                                    threshold=0.75, frame_processor=binarize_for_matching))

        # Mirror in_team's HUD evidence without setting the global login flag.
        party_count = sum(bool(self.find_one(f'char_{i}_text', threshold=0.8))
                          for i in (1, 2, 3))
        party_hud = party_count in (1, 2)
        evidence = [f'party buttons={party_count}/3', f'tower marker={marker}']
        self._toa_screen_evidence = '; '.join(evidence)
        if party_hud:
            # The overworld also has a party HUD and interaction prompts.
            world = self._world_visible()
            evidence.append(f'world icon={world}')
            self._toa_screen_evidence = '; '.join(evidence)
            if world:
                return ToAScreen.UNKNOWN
            f_prompt = bool(self.find_f_with_text()) if marker else False
            if marker and f_prompt:
                return ToAScreen.TOWER_ARENA_READY

            # The standard-client screenshot contains the floor name and
            # three challenge goals at the upper left; the start marker may
            # fail to match. Require exact contextual text, not a lower
            # visual-template threshold or a generic F prompt.
            floor = self._has_screen_text(self.box_of_screen(*_ARENA_FLOOR_BOX), _ARENA_FLOOR)
            evidence.append(f'Tower floor text={floor}')
            if floor:
                goals = [normalize(item.name) for item in self.ocr(box=self.box_of_screen(*_ARENA_GOALS_BOX))]
                timed_goals = self._timed_goal_thresholds(goals)
                # Hazard Tower's three objectives can all be time thresholds.
                # Do not require a separate Complete Challenge label there.
                goal_text = (any(_ARENA_CLEAR.fullmatch(g) for g in goals) and bool(timed_goals)
                             or len(timed_goals) == 3)
                evidence.append(f'Tower goals={goal_text}')
                if goal_text:
                    start_text = self._has_screen_text(self.box_of_screen(*_ARENA_START_TEXT_BOX), _START_CHALLENGE)
                    evidence.append(f'Start Challenge text={start_text}')
                    if start_text:
                        if not marker:
                            f_prompt = bool(self.find_f_with_text())
                        if not f_prompt:
                            # The F keycap may also differ between clients.
                            f_prompt = self._has_screen_text(self.box_of_screen(*_ARENA_F_KEY_BOX), re.compile(r'F', re.I))
                        evidence.append(f'F prompt={f_prompt}')
                        self._toa_screen_evidence = '; '.join(evidence)
                        if f_prompt:
                            # A visible running countdown is not a ready arena.
                            remaining = self.get_abyss_remaining_time(force=True)
                            if remaining is not None and remaining > 0:
                                return ToAScreen.TIMED_CHALLENGE_UNVERIFIED
                            return ToAScreen.TOWER_ARENA_READY
            self._toa_screen_evidence = '; '.join(evidence)
            if marker:
                return ToAScreen.TOWER_ARENA_MARKER_VISIBLE
            # Force a fresh read: cached timers from a previous screen must
            # not be interpreted as evidence on this frame. The floor name
            # may remain visible during combat; it alone is not a start cue.
            remaining = self.get_abyss_remaining_time(force=True)
            if remaining is not None and remaining > 0:
                return ToAScreen.TIMED_CHALLENGE_UNVERIFIED
            return ToAScreen.UNKNOWN

        # A title in the header, rather than a reference in a description,
        # supplies the mode evidence. These regions need live ToA calibration.
        title_visible = self._has_screen_text(self.box_of_screen(0, 0, 1, 0.23), _TOWER_TITLE)
        if self.find_one('team_start_challenge', threshold=0.8):
            return (ToAScreen.TOWER_TEAM_READY if title_visible
                    else ToAScreen.TEAM_SCREEN_UNVERIFIED)

        if self._has_screen_text(self.box_of_screen(0.55, 0.75, 0.98, 0.98), _START_CHALLENGE):
            return (ToAScreen.TOWER_FLOOR_READY if title_visible
                    else ToAScreen.CHALLENGE_SELECTION_UNVERIFIED)

        return ToAScreen.TOWER_TITLE_VISIBLE if title_visible else ToAScreen.UNKNOWN

    def _world_visible(self):
        return bool(self.find_one('world_earth_icon', threshold=0.55, frame_processor=convert_bw))

    def _wait_for_challenge_start(self, auto_start):
        """Accept a timer only within this just-verified arena transition."""
        started = False
        last_arena_seen = time.monotonic()

        def observe():
            nonlocal started, last_arena_seen
            if self._world_visible():
                return True  # leave this wait without accepting the timer
            screen = self.recognize_challenge_screen()
            if screen == ToAScreen.TIMED_CHALLENGE_UNVERIFIED:
                started = True
                return True
            if screen in (ToAScreen.TOWER_ARENA_READY, ToAScreen.TOWER_ARENA_MARKER_VISIBLE):
                last_arena_seen = time.monotonic()
                return False
            if screen != ToAScreen.UNKNOWN:
                return True  # another menu or selection screen
            # Brief loading/animation gaps are possible; don't retain mode
            # evidence after an extended disappearance of the arena.
            return time.monotonic() - last_arena_seen > 3

        self.wait_until(observe, time_out=self.START_TIMEOUT if auto_start else self.MANUAL_START_TIMEOUT,
                        raise_if_not_found=False)
        return started

    def should_check_monthly_card(self):
        # The generic monthly-card handler can click through menus. Nothing
        # unrelated to the selected Tower attempt should run in this task.
        return False

    def available(self, name, check_color=True, check_cd=True):
        if name == 'liberation' and not self.use_liberation:
            return False
        return super().available(name, check_color=check_color, check_cd=check_cd)

    def middle_click(self, *args, **kwargs):
        if self._toa_combat_active and not self.config.get('Auto Target', True):
            return False
        return super().middle_click(*args, **kwargs)

    def target_enemy(self, wait=True, time_out=None, check_health=False):
        if not self.config.get('Auto Target', True):
            return False
        return super().target_enemy(wait=wait, time_out=time_out, check_health=check_health)

    def raise_not_in_combat(self, message):
        # BaseCombatTask's generic exception path may revive and teleport
        # out of an instance. Leave the current screen for the user instead.
        dead = self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8)
        self.reset_to_false(reason=message)
        if dead:
            raise CharDeadException(message)
        raise NotInCombatException(message)

    def get_abyss_remaining_time(self, force=False):
        """Read the Tower timer using the shared ROI, with OCR separator spacing.

        The live standard client produced `04: 55:13` immediately after a
        Liberation. Normalize only whitespace around separators, never digits
        or unsupported characters. Keep the inherited cache/reset contract.
        """
        now = time.monotonic()
        if not force and now - getattr(self, '_abyss_timer_checked_at', 0) < 0.4:
            return getattr(self, '_abyss_timer_value', None)
        self._abyss_timer_checked_at = now
        box = self.box_of_screen_scaled(3840, 2160, 1820, 266, 2100, 340,
                                         name='abyss_remaining_time', hcenter=True)
        self._abyss_timer_value = None
        for item in self.ocr(box=box):
            text = unicodedata.normalize('NFKC', item.name).strip()
            if match := re.fullmatch(r'(\d{1,2})\s*:\s*([0-5]\d)(?:\s*[:.]\s*(\d{1,2}))?', text):
                fraction = int(match[3]) / 10 ** len(match[3]) if match[3] else 0
                self._abyss_timer_value = int(match[1]) * 60 + int(match[2]) + fraction
                break
        return self._abyss_timer_value

    def manual_defense_enabled(self):
        return self._toa_combat_active and (bool(self.config.get(MANUAL_DEFENSE_SETTING, False))
                                            or self.config.get(MODE_SETTING) == ADAPTIVE_MODE)

    def _manual_defense_sampling_active(self):
        # Read only executor state; never touch screenshots or send input
        # from the monitor thread. Stop sampling when paused or stopped.
        return (self._toa_combat_active and self._in_combat
                and (bool(self.config.get(MANUAL_DEFENSE_SETTING, False))
                     or self.config.get(MODE_SETTING) == ADAPTIVE_MODE)
                and time.monotonic() < self._toa_deadline
                and self.executor.current_task is self
                and not self.executor.paused and not self.paused
                and self._enabled and not self.executor.exit_event.is_set())

    def _start_manual_defense(self):
        if not self.manual_defense_enabled():
            return
        self._manual_dodge_inputs = self._manual_attack_inputs = 0
        self.info['Manual Dodge Inputs'] = 0
        self.info['Manual Attack / Parry Inputs'] = 0
        try:
            monitor, reason = ManualDefenseMonitor.for_interaction(
                self.executor.interaction, self.key_config.get('Dodge Key', 'lshift'),
                active=self._manual_defense_sampling_active)
            if monitor is None:
                self.log_info(f'Tower manual defense: tracking unavailable ({reason}); manual play continues.')
                return
            self._manual_defense_monitor = monitor
            monitor.start()
            self.log_info('Tower manual defense: input tracking active while game is foreground; '
                          'dodge and attack/parry inputs only, success unverified.')
        except Exception:
            self._stop_manual_defense()
            self.log_info('Tower manual defense: tracking could not start; manual play continues.')

    def _flush_manual_defense(self):
        monitor = self._manual_defense_monitor
        if monitor is None:
            return
        pending, failed = monitor.drain()
        if pending.dodge or pending.attack:
            self._manual_dodge_inputs += pending.dodge
            self._manual_attack_inputs += pending.attack
            self.info['Manual Dodge Inputs'] = self._manual_dodge_inputs
            self.info['Manual Attack / Parry Inputs'] = self._manual_attack_inputs
            self.log_info(f'Tower manual defense: dodge inputs +{pending.dodge}, '
                          f'attack/parry inputs +{pending.attack}; success unverified.')
        if failed:
            self.log_info('Tower manual defense: input tracking stopped; manual play continues.')

    def _stop_manual_defense(self):
        monitor = self._manual_defense_monitor
        if monitor is not None:
            try:
                monitor.stop()
                self._flush_manual_defense()
            finally:
                self._manual_defense_monitor = None

    def _timer_grace_seconds(self):
        # The shared character engine clears in_liberation immediately when
        # the party HUD returns. The last positive timer can still predate the
        # whole animation. Honor a short post-animation reacquisition window,
        # bounded by LIBERATION_GRACE since the actual last positive timer.
        elapsed = time.time() - getattr(self, '_last_liberation', 0)
        recent_animation = 0 <= elapsed <= self.TIMER_MISS_GRACE
        return self.LIBERATION_GRACE if self.in_liberation or recent_animation else self.TIMER_MISS_GRACE

    def _read_active_timer(self, force=False):
        if self._world_visible() or not self.in_team()[0]:
            return None
        return self.get_abyss_remaining_time(force=force)

    def do_check_in_combat(self, target):
        """Guard the shared rotation engine with evidence from this attempt."""
        self._flush_manual_defense()
        if not self._toa_combat_active or not self._in_combat:
            return False
        now = time.monotonic()
        if now >= self._toa_deadline:
            return self.reset_to_false(reason='Tower combat time limit')
        if self._world_visible() or self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8):
            return self.reset_to_false(reason='Tower arena left or party defeated')
        # Unlike the generic Abyss implementation, a forced combat flag or
        # an enemy lock alone cannot extend this run after the timer vanishes.
        remaining = self._read_active_timer()
        if remaining is not None:
            if remaining <= 0:
                self._toa_timer_expired = True
                return self.reset_to_false(reason='Tower timer expired')
            self._toa_last_timer_seen = now
            return self.scene.set_in_combat()
        if self._toa_attempt_confirmed and self.recognize_challenge_result().outcome != ToAOutcome.UNKNOWN:
            return self.reset_to_false(reason='Tower result screen visible')
        grace = self._timer_grace_seconds()
        if now - self._toa_last_timer_seen <= grace:
            return self.scene.set_in_combat()
        self.log_debug('Tower combat guard: challenge HUD lost beyond the timer grace window')
        return self.reset_to_false(reason='Tower challenge HUD lost')

    def _rotation_ready(self, guided_wait=False):
        """Require fresh positive timer and party HUD before a new rotation.

        Brief OCR flicker is not a new result. Try a bounded number of fresh
        frames without any input, and never reuse the stale timer to attack.
        World/revive/result/zero timer and the hard deadline remain terminal.
        """
        self._flush_manual_defense()
        reads = self.GUIDED_HUD_READS if guided_wait else self.ROTATION_TIMER_READS
        waited = False
        for _ in range(reads):
            self.next_frame()
            now = time.monotonic()
            if not self._toa_combat_active or not self._in_combat or now >= self._toa_deadline:
                return False
            if self._world_visible() or self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8):
                return False
            remaining = self._read_active_timer(force=True)
            if remaining is not None:
                if remaining <= 0:
                    self._toa_timer_expired = True
                    return False
                self._toa_last_timer_seen = now
                if waited:
                    self.log_info('Tower guided: challenge HUD reacquired; resuming with fresh timer')
                return True
            if self._toa_attempt_confirmed and self.recognize_challenge_result().outcome != ToAOutcome.UNKNOWN:
                return False
            # Guided field transitions may briefly hide the team and timer.
            # This is a read-only wait, never permission to act on stale data.
            grace = max(self.GUIDED_HUD_WAIT, self._timer_grace_seconds()) if guided_wait else self._timer_grace_seconds()
            if now - self._toa_last_timer_seen > grace:
                return False
            if guided_wait and not waited:
                self.log_info('Tower guided: challenge HUD briefly missing; waiting without inputs')
                waited = True
        return False

    def _party_signature(self):
        return tuple((getattr(char, 'index', None), getattr(char, 'name', None))
                     for char in self.chars)

    def _recovery_current(self, signature, profile):
        """Read-only gate; no attacks against stale timer or unknown party."""
        if self._toa_timer_expired or not self._rotation_ready(guided_wait=True):
            return None
        if self._toa_attempt_confirmed and self.recognize_challenge_result().outcome != ToAOutcome.UNKNOWN:
            return None
        if self._party_signature() != signature:
            return None
        if isinstance(profile, GuidedTeamRotation):
            order = (profile.current_order() if isinstance(profile, UniversalTeamRotation)
                     else guided_order(profile.profile, self.chars))
            if order != profile.order:
                return None
        elif isinstance(profile, AugustaTeamRotation) and not matching_team(self.chars):
            return None
        in_team, index, count = self.in_team()
        current = self.get_current_char()
        if (not in_team or current is None or count != len(signature)
                or index != current.index or not any(current is c for c in self.chars)):
            return None
        if isinstance(profile, GuidedTeamRotation) and profile.profile == CARTETHYIA_PROFILE and current.name == 'Rover':
            self.get_current_con()  # identifies the current elemental ring
            if current.display_name != 'Rover: Aero':
                return None
        return current

    def _recover_tower_rotation(self, profile, interrupted, signature, error):
        if not self.config.get(RECOVERY_SETTING, True):
            raise error
        current = self._recovery_current(signature, profile)
        if current is None:
            raise error
        self.log_info(f'Tower recovery: interrupted at {interrupted.name}: {error}; '
                      f'confirmed active={current.name}')
        # A failed verification after a real switch must not replay the old
        # actor. The actual active character starts its own field normally.
        if current is not interrupted and not getattr(profile, 'opener_pending', False):
            self.log_info('Tower recovery: actual switch observed; resume current field (Intro unverified)')
            return
        try:
            if isinstance(profile, GuidedTeamRotation):
                if profile.recover(current):
                    return
            elif isinstance(profile, AugustaTeamRotation) and profile.actor is current and not profile.opener_pending:
                # The original handoff uses its live Majesty, Forte and
                # Concerto recovery gates; do not reset the current field.
                self.log_info(f'Tower recovery: resume {current.name} existing handoff checks')
                if self.config.get('Auto Target', True):
                    self.target_enemy(time_out=1)
                if self._recovery_current(signature, profile) is not current:
                    raise error
                current.switch_next_char()
                return
        except RotationIncomplete as recovery_error:
            self.log_info(f'Tower recovery: guided retry incomplete: {recovery_error}')
        current = self._recovery_current(signature, profile)
        if current is None:
            raise error
        if isinstance(profile, AdaptiveTeamRotation) and profile.protected_for_fallback(current):
            self.log_info(f"Tower adaptive: {current.name} protected phase still active; no generic swap.", notify=True)
            raise error
        # Last resort: existing character routines, not a blind early Intro.
        # Once degraded, do not alternate between profiles or restart the
        # opener. Keep the original attempt timer and result handling.
        self._toa_team_rotation = None
        self.log_info('Tower recovery: using Generic Auto Combat for remainder of this attempt; '
                      'planned buff/rotation completion unverified.', notify=True)

    def _run_tower_combat(self):
        # A recovered guided fight retains its initial deadline. Read-only
        # HUD recovery is also available between field entries.
        fallback_profile = None
        fallback_signature = None
        while self._rotation_ready(guided_wait=self._toa_team_rotation is not None or fallback_profile is not None):
            if fallback_profile is not None and self._recovery_current(fallback_signature, fallback_profile) is None:
                break
            if self.config.get('Auto Target', True):
                self.target_enemy(time_out=1)
                if not self._rotation_ready(guided_wait=self._toa_team_rotation is not None or fallback_profile is not None):
                    break
            current = self.get_current_char()
            if current is None:
                self.log_info('Tower combat stopped: active character unavailable.', notify=True)
                break
            profile = self._toa_team_rotation
            if profile is not None:
                signature = self._party_signature()
                try:
                    profile.perform(current)
                except RotationIncomplete as exc:
                    self._recover_tower_rotation(profile, current, signature, exc)
                    if self._toa_team_rotation is None:
                        fallback_profile, fallback_signature = profile, signature
            else:
                if fallback_profile is not None:
                    if self._recovery_current(fallback_signature, fallback_profile) is not current:
                        break
                current.perform()

    def _choose_switch_target(self, current_char, has_intro, target_low_con=False):
        if self._toa_team_rotation is not None:
            return self._toa_team_rotation.next_target(current_char, has_intro)
        return super()._choose_switch_target(current_char, has_intro, target_low_con)

    def _switch_transition_ready(self, current_char, switch_to, has_intro, started_at, in_team=None):
        """Allow a bounded, read-only wait for guided switches and Augusta -> Shorekeeper.

        Keep the shared switch and its bookkeeping. Do not send extra keys
        or attacks during a missing party HUD, and do not resume inputs on
        stale timer evidence. Other switches retain the existing behavior.
        """
        opening = getattr(self._toa_team_rotation, 'opener_in_progress', False) is True
        guided = isinstance(self._toa_team_rotation, GuidedTeamRotation)
        augusta_transition = (self._toa_team_rotation is not None and (has_intro or opening)
                              and current_char.name == 'Augusta' and switch_to.name == 'ShoreKeeper')
        if not (guided or augusta_transition):
            return super()._switch_transition_ready(current_char, switch_to, has_intro, started_at, in_team)
        transition = f'{current_char.name} -> {switch_to.name}'
        now = time.monotonic()
        if (not self._toa_combat_active or not self._in_combat or now >= self._toa_deadline
                or time.time() - started_at >= self.PREVIEW_SHOREKEEPER_SWITCH_GRACE):
            raise RotationIncomplete(f'{transition} transition timed out or combat ended')
        if self._world_visible() or self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8):
            raise RotationIncomplete(f'{transition} transition: arena left or party defeated')
        if in_team is None:
            in_team = self.in_team()[0]
        # The timer can remain visible and frozen through a Tune Break
        # even when the party HUD is absent. It cannot authorize inputs
        # alone: require both the party HUD and a fresh, positive timer.
        remaining = self.get_abyss_remaining_time(force=bool(in_team))
        if remaining is not None and remaining <= 0:
            self._toa_timer_expired = True
            raise RotationIncomplete(f'{transition} transition: Tower timer expired')
        if remaining is None and self._toa_attempt_confirmed:
            if self.recognize_challenge_result().outcome != ToAOutcome.UNKNOWN:
                raise RotationIncomplete(f'{transition} transition: Tower result visible')
        if not in_team or remaining is None:
            return False
        self._toa_last_timer_seen = now
        return True

    def _adaptive_native(self):
        profile = getattr(self, '_toa_team_rotation', None)
        return profile if isinstance(profile, AdaptiveTeamRotation) and profile.native_running else None

    def check_combat(self):
        profile = self._adaptive_native()
        if profile is not None and not self.in_liberation:
            profile.check_native_deadline()
        return super().check_combat()

    def sleep_check(self):
        profile = self._adaptive_native()
        if profile is not None and not self.in_liberation:
            profile.check_native_deadline()
        return super().sleep_check()

    def mouse_down(self, *args, **kwargs):
        profile = self._adaptive_native()
        if profile is not None:
            # Native handlers in this profile hold the default attack button.
            profile.native_mouse = (args, kwargs)
        return super().mouse_down(*args, **kwargs)

    def mouse_up(self, *args, **kwargs):
        result = super().mouse_up(*args, **kwargs)
        profile = self._adaptive_native()
        if profile is not None:
            profile.native_mouse = None
        return result

    def send_key_down(self, key, *args, **kwargs):
        profile = self._adaptive_native()
        if profile is not None:
            profile.native_keys.add(key)
        return super().send_key_down(key, *args, **kwargs)

    def send_key_up(self, key, *args, **kwargs):
        result = super().send_key_up(key, *args, **kwargs)
        profile = self._adaptive_native()
        if profile is not None:
            profile.native_keys.discard(key)
        return result

    def _release_adaptive_native_inputs(self, profile):
        # Release only holds made by this native pass, never user input.
        try:
            if profile.native_mouse is not None:
                # Native holds use the default attack mouse button.
                super().mouse_up()
                profile.native_mouse = None
        finally:
            for key in tuple(profile.native_keys):
                super().send_key_up(key)
                profile.native_keys.discard(key)

    def phrolova_maestro_handoff(self, char, target):
        profile = self._toa_team_rotation
        if (not isinstance(profile, UniversalTeamRotation)
                or not profile.maestro_control(char)
                or profile.next_target(char, False) is not target
                or target.name != 'Roccia'
                or self.get_current_char() is not char):
            raise RotationIncomplete('Tower Maestro handoff: actor or recipient not verified')
        self.log_info('Tower Maestro recovery: -> Roccia; full Concerto not confirmed')
        self._generic_switch_next_char(char)
        if self.get_current_char() is not target:
            raise RotationIncomplete('Tower Maestro handoff: switch not confirmed')
        self.log_info(f'Tower Maestro recovery: confirmed Phrolova -> Roccia, intro={target.has_intro}')

    def switch_next_char(self, current_char, post_action=None, free_intro=False, target_low_con=False):
        if self._toa_team_rotation is None:
            return super().switch_next_char(current_char, post_action, free_intro, target_low_con)
        profile = self._toa_team_rotation
        if isinstance(profile, AdaptiveTeamRotation) and profile.native_running:
            profile.capture_native_switch(current_char)
            return
        if isinstance(profile, GuidedTeamRotation) and profile.setup_in_progress:
            if (current_char.name != 'Carlotta' or not profile.opener_pending
                    or not guided_team_matches(profile.profile, self.chars)):
                raise RotationIncomplete('invalid Carlotta setup handoff')
            target = profile.next_target(current_char, False)
            if target.name != 'Mornye':
                raise RotationIncomplete('Carlotta opener target not verified')
            super().switch_next_char(current_char, post_action, False, target_low_con)
            if self.get_current_char() is not target:
                raise RotationIncomplete('Carlotta opener switch not confirmed')
            self.log_info(f'Tower guided: confirmed Carlotta setup -> Mornye, intro={target.has_intro}')
            return
        if profile.opener_in_progress is True:
            if current_char.name != 'Augusta' or not profile.opener_pending or not matching_team(self.chars):
                raise RotationIncomplete('invalid Augusta-first opener handoff')
            target = profile.next_target(current_char, False)
            if target.name != 'ShoreKeeper':
                raise RotationIncomplete('Augusta-first opener target not verified')
            # No free Intro. The shared switch can register a real Outro if
            # Concerto became full, but only this one setup swap may be early.
            super().switch_next_char(current_char, post_action, False, target_low_con)
            if self.get_current_char() is not target:
                raise RotationIncomplete('Augusta-first opener switch not confirmed')
            self.log_info(f'Tower Augusta opener: confirmed Augusta -> Shorekeeper, intro={target.has_intro}')
            return
        profile.prepare_handoff(current_char)
        # Do not force an Intro: the preview just observed full Concerto,
        # and the inherited switch confirms the target's active party slot.
        target = self._toa_team_rotation.next_target(current_char, True)
        heron = configured_heron_policy(profile)
        if (heron is not None and heron.is_wearer(current_char)
                and not (isinstance(profile, UniversalTeamRotation) and profile.maestro_control(current_char))):
            def guard():
                if (not self._rotation_ready(guided_wait=True)
                        or self.get_current_char() is not current_char
                        or self.get_current_con() != 1
                        or target is current_char or profile.next_target(current_char, True) is not target):
                    raise RotationIncomplete('Heron handoff: Concerto or intended target changed')
            heron.prepare(current_char, target, guard)
            guard()
            self.next_frame()
            guard()
        super().switch_next_char(current_char, post_action, False, target_low_con)
        if self.get_current_char() is not target or not target.has_intro:
            raise RotationIncomplete('expected full-Concerto switch not confirmed')
        if current_char.name == 'ShoreKeeper':
            current_char.outrotime = current_char.last_outro_time
            current_char.dodge_count = 5
        if heron is not None:
            heron.finish(current_char, target)
        self.log_info(f'Tower rotation preview: confirmed {current_char.name} -> {target.name} Intro handoff')

    def _result_text(self, *coords):
        return self.ocr(box=self.box_of_screen(*coords))

    @staticmethod
    def _matches(items, pattern):
        return [item for item in items if pattern.fullmatch(normalize(item.name))]

    def _read_result_screen(self):
        """Return an observation plus a same-frame retry box, never an action."""
        unknown = ToAResult()
        if not self._toa_attempt_confirmed or self._world_visible() or self.in_team()[0]:
            return unknown, None
        # Header and confirm region are based on the shared Abyss helper.
        # Body/control regions and crest OCR require live calibration.
        header = self._result_text(0.22, 0.12, 0.78, 0.44)
        success = bool(self._matches(header, SUCCESS_TEXT))
        failure = bool(self._matches(header, FAILURE_TEXT))
        timed_out = bool(self._matches(header, TIMEOUT_TEXT))
        if not (success or failure or timed_out) or (success and (failure or timed_out)):
            return unknown, None

        body = self._result_text(0.20, 0.35, 0.80, 0.76)
        controls = self._result_text(0.15, 0.55, 0.90, 0.98)
        if any(OVERWRITE_TEXT.search(normalize(item.name)) for item in header + body + controls):
            return unknown, None
        retry_buttons = self._matches(controls, RECHALLENGE_TEXT)
        retry_box = retry_buttons[0] if len(retry_buttons) == 1 else None
        confirm = bool(self._matches(controls, CONFIRM_SCORE_TEXT))
        tower_return = bool(self._matches(controls, _RETURN_TO_TOWER))
        has_return = tower_return or bool(self._matches(controls, RETURN_TEXT))
        if success:
            if self._matches(body, FAILURE_TEXT) or self._matches(body, TIMEOUT_TEXT):
                return unknown, None
            candidates = result_text_candidates(body)
            # Live Tower clear screens show Return to Tower and Continue
            # Challenge, not Confirm Score. While buttons animate in, the
            # exact completion header plus the complete set of objective
            # labels (clear + two distinct timed goals, or three distinct timed
            # goals) is sufficient to stop
            # combat and observe a clear, but says nothing about earned stars.
            goals = [normalize(text) for text in candidates]
            timed_goals = self._timed_goal_thresholds(goals)
            all_objectives = (any(_ARENA_CLEAR.fullmatch(text) for text in goals) and len(timed_goals) == 2
                              or len(timed_goals) == 3)
            if not (confirm or retry_box or tower_return or all_objectives):
                return unknown, None
            stars = parse_crest_count(candidates)
            return ToAResult(ToAOutcome.SUCCESS, stars, bool(retry_box), confirm), retry_box

        if not (retry_box or has_return):
            return unknown, None
        if timed_out or (failure and (self._toa_timer_expired or self._matches(body, TIMEOUT_TEXT))):
            outcome = ToAOutcome.TIMEOUT
        else:
            outcome = ToAOutcome.DEFEAT
        return ToAResult(outcome, retry_available=bool(retry_box)), retry_box

    def recognize_challenge_result(self):
        return self._read_result_screen()[0]

    def _wait_for_result(self):
        """Require two consecutive matching fresh frames; allow crest animation."""
        last = ToAResult()
        stable = ToAResult()
        count = 0

        def observe():
            nonlocal last, stable, count
            self.next_frame()
            current = self.recognize_challenge_result()
            if current == last and current.outcome != ToAOutcome.UNKNOWN:
                count += 1
            else:
                count = 1
            last = current
            stable = current if count >= 2 and current.outcome != ToAOutcome.UNKNOWN else ToAResult()
            if stable.outcome == ToAOutcome.SUCCESS and stable.stars is None:
                # Wait for all three objective indicators to settle. If score
                # stays unreadable, return the stable clear as unknown stars.
                return False
            return stable.outcome != ToAOutcome.UNKNOWN

        self.wait_until(observe, time_out=self.RESULT_TIMEOUT, raise_if_not_found=False)
        return stable

    def _same_team_confirm_button(self):
        items = self._result_text(0.10, 0.18, 0.90, 0.90)
        dialog = ' '.join(normalize(item.name) for item in items)
        if OVERWRITE_TEXT.search(dialog) or not self._matches(items, SAME_TEAM_TEXT):
            return None
        buttons = self._matches(items, CONFIRM_TEXT)
        return buttons[0] if len(buttons) == 1 else None

    def _rechallenge(self, expected_result):
        """Click only the verified result's Rechallenge, once per retry.

        Do not use the generic restart helper: it may press Escape, select a
        floor, confirm/overwrite a score, or walk on stale marker evidence.
        """
        if expected_result.outcome == ToAOutcome.UNKNOWN or not expected_result.retry_available:
            return False
        self.next_frame()
        fresh, button = self._read_result_screen()
        if fresh != expected_result or not fresh.retry_available or button is None:
            return False
        self.click(button)
        self.retries_used += 1
        self._toa_attempt_confirmed = False
        reused = False
        ready = False

        def observe():
            nonlocal reused, ready
            self.next_frame()
            if self._world_visible():
                return True
            screen = self.recognize_challenge_screen()
            if screen == ToAScreen.TOWER_ARENA_READY:
                ready = True
                return True
            if screen not in (ToAScreen.UNKNOWN, ToAScreen.TOWER_ARENA_MARKER_VISIBLE):
                return True
            if screen == ToAScreen.UNKNOWN and not reused:
                confirm = self._same_team_confirm_button()
                if confirm is not None:
                    self.click(confirm)
                    reused = True
            # If the marker is distant, wait for the user to approach it.
            # No blind walking or repeated button clicks on a loading screen.
            return False

        self.wait_until(observe, time_out=self.RECHALLENGE_TIMEOUT, raise_if_not_found=False)
        return ready

    def _clear_attempt_state(self):
        self._stop_manual_defense()
        self._toa_team_rotation = None
        self._toa_combat_active = False
        self._toa_deadline = 0
        self._toa_last_timer_seen = 0
        self.reset_combat_state('Tower assisted attempt ended')

    def _select_guided_opener(self, order, opener_name, choice=LINGYANG_PROFILE):
        """Select the known team starter in a verified, pre-challenge arena.

        One party-slot key only. Re-detect the roster and confirm the arena
        before allowing F; no generic combat switch or attack here.
        """
        before_plan = plan_party(self.chars) if choice == UNIVERSAL_PROFILE else None
        if choice == UNIVERSAL_PROFILE and (before_plan is None or before_plan.order != order):
            return False
        current = self.get_current_char()
        target = next((char for char in self.chars if char.name == opener_name), None)
        if target is None or current is None:
            return False
        self.next_frame()
        if self.recognize_challenge_screen() != ToAScreen.TOWER_ARENA_READY:
            return False
        in_team, index, count = self.in_team()
        if not in_team or index != current.index or count != len(order):
            return False
        self.send_key(target.index + 1)

        def observe():
            self.next_frame()
            in_team, index, count = self.in_team()
            return in_team and count == len(order) and index == target.index

        if not self.wait_until(observe, time_out=3, raise_if_not_found=False):
            return False
        if not self.load_chars():
            return False
        if choice == UNIVERSAL_PROFILE:
            after_plan = plan_party(self.chars)
            if (after_plan is None or after_plan.signature != before_plan.signature
                    or after_plan.order != order):
                return False
        elif guided_order(choice, self.chars) != order:
            return False
        active = self.get_current_char()
        if active is None or active.name != opener_name or active.index != target.index:
            return False
        self.log_info(f'Tower guided: selected and confirmed opener {opener_name}')
        return True

    def _run_attempt(self, auto_start):
        """Run one attempt; return UNKNOWN if start was never confirmed."""
        self._toa_attempt_confirmed = False
        self._toa_timer_expired = False
        try:
            self.next_frame()
            if self.recognize_challenge_screen() != ToAScreen.TOWER_ARENA_READY:
                self.log_info('Tower arena changed before start; stopped.', notify=True)
                return ToAResult()
            if not self.load_chars() or self.get_current_char() is None:
                self.log_info('Tower team could not be loaded; stopped before starting.', notify=True)
                return ToAResult()
            adaptive = self.config.get(MODE_SETTING, GUIDED_MODE) == ADAPTIVE_MODE
            choice = resolve_profile(self.config, PROFILE_SETTING, self.chars)
            universal = adaptive and choice == UNIVERSAL_PROFILE
            if choice not in PROFILE_OPTIONS and not universal:
                self.log_info('Tower rotation mode/profile does not match the detected party; stopped before starting.', notify=True)
                return ToAResult()
            preview = choice == AUGUSTA_PROFILE
            guided = choice in GUIDED_ORDERS or universal
            augusta_first = preview and bool(self.config.get(OPENER_SETTING, False))
            initial_plan = plan_party(self.chars) if universal else None
            planned_order = (initial_plan.order if initial_plan else
                             guided_order(choice, self.chars) if guided else None)
            opener_name = (initial_plan.opener if initial_plan else
                           guided_opener(choice, self.chars) if guided else
                           ('Augusta' if augusta_first else 'ShoreKeeper'))
            if guided:
                if not planned_order or not self.use_liberation:
                    self.log_info(f'Tower rotation requires {choice} and Use Liberation; stopped before starting.', notify=True)
                    return ToAResult()
                if self.get_current_char().name != opener_name:
                    if ((choice not in OPTIONAL_SUPPORT_CORES and not universal)
                            or not self._select_guided_opener(planned_order, opener_name, choice)):
                        self.log_info(f'Tower guided: select {opener_name} as active before starting.', notify=True)
                        return ToAResult()
            if preview:
                if not matching_team(self.chars) or not self.use_liberation:
                    self.log_info('Tower rotation preview requires Augusta, Iuno, Shorekeeper and Use Liberation. Stopped before starting.', notify=True)
                    return ToAResult()
                if self.get_current_char().name != opener_name:
                    self.log_info(f'Tower rotation preview: select {opener_name} as active character before starting.', notify=True)
                    return ToAResult()
                if augusta_first:
                    self.log_info('Tower Augusta opener: waiting 4.5s before start for out-of-combat passive (not visually verified).')
                    self.sleep(self.AUGUSTA_OPENER_IDLE_SECONDS)
            self.next_frame()
            if self.recognize_challenge_screen() != ToAScreen.TOWER_ARENA_READY:
                self.log_info('Tower start prompt no longer verified; stopped.', notify=True)
                return ToAResult()

            if augusta_first or guided:
                in_team, index, count = self.in_team()
                if (not in_team or index != self.get_current_char().index
                        or (guided and count != len(planned_order))):
                    self.log_info('Tower opener: active character changed during preparation; stopped.', notify=True)
                    return ToAResult()

            if universal:
                current_plan = plan_party(self.chars)
                if (current_plan is None or current_plan.signature != initial_plan.signature
                        or current_plan.order != planned_order
                        or self.get_current_char().name != opener_name):
                    self.log_info('Tower universal: detected party or opener changed before F; stopped.', notify=True)
                    return ToAResult()

            if auto_start:
                self.send_key('f')
            else:
                self.log_info('Press F manually to start the Tower challenge (30-second wait).', notify=True)
            if not self._wait_for_challenge_start(auto_start):
                self.log_info('Tower challenge start was not confirmed; combat was not started.', notify=True)
                return ToAResult()

            self.next_frame()
            remaining = self._read_active_timer(force=True)
            if remaining is None or remaining <= 0:
                self.log_info('Tower countdown was lost before combat; stopped.', notify=True)
                return ToAResult()
            self._toa_attempt_confirmed = True
            self.attempts_started += 1
            if not self.load_chars() or self.get_current_char() is None:
                self.log_info('Tower team unavailable after start; combat was not started.', notify=True)
                return ToAResult()
            if preview:
                if not matching_team(self.chars) or self.get_current_char().name != opener_name:
                    self.log_info('Tower rotation preview: team or opener changed after challenge start; stopped.', notify=True)
                    return ToAResult()
                self._toa_team_rotation = AugustaTeamRotation(self, augusta_first=augusta_first)
                if adaptive:
                    self.log_info("Tower adaptive: using the established Augusta native/guided hybrid.")
                prefix = 'Augusta (one-time skill setup) -> ' if augusta_first else ''
                self.log_info(f'Tower rotation preview enabled: {prefix}Shorekeeper -> Iuno -> Augusta.', notify=True)
            elif universal:
                fresh_plan = plan_party(self.chars)
                if (fresh_plan is None or fresh_plan.signature != initial_plan.signature
                        or fresh_plan.order != planned_order or self.get_current_char().name != opener_name):
                    self.log_info('Tower universal: party or opener changed after challenge start; stopped.', notify=True)
                    return ToAResult()
                self._toa_team_rotation = UniversalTeamRotation(self)
                self.log_info(f'Tower universal enabled: {" -> ".join(planned_order)}; '
                              'role/affinity plan, exact rotations and buffs unverified.', notify=True)
                for p in fresh_plan.profiles:
                    self.log_info(f'Tower universal profile: {p.name} role={p.role} '
                                  f'routine={p.routine} configured_buff_window={p.buff_seconds:g}s')
            elif guided:
                if guided_order(choice, self.chars) != planned_order or self.get_current_char().name != opener_name:
                    self.log_info('Tower guided: party or opener changed after challenge start; stopped.', notify=True)
                    return ToAResult()
                rotation_class = AdaptiveTeamRotation if adaptive else GuidedTeamRotation
                self._toa_team_rotation = rotation_class(self, choice)
                mode_label = "adaptive" if adaptive else "guided"
                self.log_info(f'Tower {mode_label} enabled: {choice}; cycle: {" -> ".join(planned_order)}. Experimental HUD-based rotation.', notify=True)
            if self._toa_team_rotation is not None:
                self._toa_team_rotation.heron_policy = HeronHandoff(self, self.config.get(HERON_SETTING, HERON_OFF))
            now = time.monotonic()
            self._toa_last_timer_seen = now
            self._toa_deadline = now + self.MAX_COMBAT_SECONDS
            self._toa_combat_active = True
            self.force_abyss_combat()
            self.esc_count = 1  # disable generic Escape-key target recovery
            self.log_info(f'Tower challenge confirmed. Starting attempt {self.attempts_started}.', notify=True)
            self._start_manual_defense()
            self._run_tower_combat()
        except (CharDeadException, NotInCombatException, RotationIncomplete) as exc:
            self.log_info(f'Tower combat interrupted: {exc}; checking result without further combat input.', notify=True)
        finally:
            self._clear_attempt_state()

        return self._wait_for_result() if self._toa_attempt_confirmed else ToAResult()

    def _report_result(self, result):
        self.last_result = result
        if result.outcome == ToAOutcome.SUCCESS:
            if result.stars is not None:
                self.best_stars = result.stars if self.best_stars is None else max(self.best_stars, result.stars)
            stars = 'unverified' if result.stars is None else f'{result.stars}/3'
            self.log_info(f'Tower result: success; stars: {stars}. Score confirmation is manual.', notify=True)
        else:
            self.log_info(f'Tower result: {result.outcome.value}.', notify=True)

    def run(self):
        self.last_result = ToAResult()
        self.attempts_started = self.retries_used = 0
        self.best_stars = None
        self._toa_attempt_confirmed = False
        self.next_frame()
        self._toa_screen_evidence = ""
        screen = self.recognize_challenge_screen()
        if screen != ToAScreen.TOWER_ARENA_READY:
            evidence = f' Recognition: {self._toa_screen_evidence}.' if self._toa_screen_evidence else ''
            self.log_info(f'Tower of Adversity: {screen.value}. Enter the selected arena and approach '
                          f'the start prompt, then run the task again. No game actions were taken.{evidence}', notify=True)
            return

        target = self.config.get('Target Stars', 3)
        maximum = self.config.get('Maximum Retries', 3)
        if (self.validate_config('Target Stars', target) or self.validate_config('Maximum Retries', maximum)
                or self.validate_config(ROTATION_SETTING, self.config.get(ROTATION_SETTING, LEGACY_PROFILE))
                or self.validate_config(MODE_SETTING, self.config.get(MODE_SETTING, GUIDED_MODE))):
            self.log_info('Invalid Tower target or retry count; no game actions were taken.', notify=True)
            return

        previous_liberation = self.use_liberation
        try:
            WWOneTimeTask.run(self)
            self.use_liberation = bool(self.config.get('Use Liberation', True))
            auto_start = bool(self.config.get('Automatically Start Challenge', True))
            # Hard bound independent of game transitions: 1 initial attempt
            # plus at most Maximum Retries additional attempts.
            for _ in range(maximum + 1):
                result = self._run_attempt(auto_start)
                self._report_result(result)
                decision = decide_retry(
                    result, retries_used=self.retries_used, max_retries=maximum, target_stars=target,
                    retry_failed=bool(self.config.get('Retry Failed Challenges', True)),
                    stop_on_target=bool(self.config.get('Stop When Target Stars Are Achieved', True)),
                    retry_below_target=bool(self.config.get('Retry Successful Clears Below Target Stars', False)))
                if not decision.retry:
                    best = 'unverified' if self.best_stars is None else f'{self.best_stars}/3'
                    self.log_info(f'Tower stopped: {decision.reason}. Attempts: {self.attempts_started}; '
                                  f'retries: {self.retries_used}/{maximum}; best observed stars: {best}.', notify=True)
                    break
                self.log_info(f'Tower retry {self.retries_used + 1}/{maximum}: {decision.reason}.', notify=True)
                if not self._rechallenge(result):
                    self.log_info('Tower rechallenge could not be verified. Stopped; check the current screen.',
                                  notify=True)
                    break
        finally:
            self._toa_attempt_confirmed = False
            self._toa_timer_expired = False
            self.use_liberation = previous_liberation




