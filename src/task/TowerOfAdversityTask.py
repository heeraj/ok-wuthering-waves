"""Assisted Tower of Adversity with single-attempt combat integration."""

import re
import time
import unicodedata
from enum import Enum

from src.task.BaseCombatTask import BaseCombatTask, CharDeadException, NotInCombatException
from src.task.BaseWWTask import binarize_for_matching, convert_bw
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.task_icons import task_icon


# The start labels and button region are shared with the existing Abyss
# restart helper. Neither the label nor the team-screen template is ToA-specific.
_TOWER_TITLE = re.compile(r'(?:Tower\s+of\s+Adversity|逆境深塔)', re.I)
_START_CHALLENGE = re.compile(
    r'(?:挑战开始|挑戰開始|开始挑战|開始挑戰|开启挑战|開啟挑戰|Start\s*Challenge)', re.I)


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "Tower of Adversity (Assisted)"
        self.description = "Select the floor and team manually, enter the Tower arena and run this task near the start prompt. Results and retries are not automated yet."
        self.icon = task_icon('combat')
        self.group_name = 'Endgame Activities'
        self.group_icon = task_icon('combat')
        self.support_schedule_task = False
        self._toa_combat_active = False
        self._toa_deadline = 0
        self._toa_last_timer_seen = 0
        self.default_config.update({
            'Target Stars': 3,
            'Maximum Retries': 3,
            'Automatically Start Challenge': True,
            'Use Liberation': True,
            'Auto Target': True,
            'Retry Failed Challenges': True,
            'Stop When Target Stars Are Achieved': True,
            'Retry Successful Clears Below Target Stars': False,
        })
        self.config_description.update({
            'Target Stars': 'Desired stars (0 means any clear; 1 to 3 for a specific target).',
            'Maximum Retries': 'Additional attempts after the first attempt (0 to 10).',
            'Automatically Start Challenge': 'Start the selected floor after recognizing the challenge screen.',
            'Use Liberation': 'Use Resonance Liberation during the challenge.',
            'Auto Target': 'Automatically target enemies during the challenge.',
            'Retry Failed Challenges': 'Retry defeats and challenge timeouts within the retry limit.',
            'Stop When Target Stars Are Achieved': 'Stop after achieving the selected star target.',
            'Retry Successful Clears Below Target Stars': 'Retry a successful clear below the target; otherwise stop and report it.',
        })

    def validate_config(self, key, value):
        if key == 'Target Stars':
            if type(value) is not int or not 0 <= value <= 3:
                return self.tr('Target Stars must be an integer from 0 to 3.')
        elif key == 'Maximum Retries':
            if type(value) is not int or not 0 <= value <= 10:
                return self.tr('Maximum Retries must be an integer from 0 to 10.')
        return super().validate_config(key, value)

    def _has_screen_text(self, box, pattern):
        return any(pattern.fullmatch(unicodedata.normalize('NFKC', item.name).strip())
                   for item in self.ocr(box=box))

    def recognize_challenge_screen(self) -> ToAScreen:
        """Classify the current frame without clicking, moving or starting combat.

        A generic team screen, Start Challenge button or countdown cannot
        establish which game mode is open. Keep those observations unverified.
        The caller is responsible for capturing a fresh frame; this method
        does not wait or advance the frame, and does not retain a mode latch.
        """
        # Use the existing arena region and tower-only marker, not the generic
        # Abyss marker (also used by other challenge modes).
        marker = self.find_one('abyss_tower_start_marker',
                               box=self.box_of_screen(0.15, 0.15, 0.85, 0.85),
                               threshold=0.75, frame_processor=binarize_for_matching)

        # Mirror in_team's HUD evidence without setting the global login flag.
        party_hud = sum(bool(self.find_one(f'char_{i}_text', threshold=0.8))
                        for i in (1, 2, 3)) in (1, 2)
        if party_hud:
            # The overworld also has a party HUD and interaction prompts.
            if self.find_one('world_earth_icon', threshold=0.55, frame_processor=convert_bw):
                return ToAScreen.UNKNOWN
            if marker:
                # With no target text this helper only matches the F prompt.
                # A distant marker is not proof that the challenge can start.
                if self.find_f_with_text():
                    return ToAScreen.TOWER_ARENA_READY
                return ToAScreen.TOWER_ARENA_MARKER_VISIBLE
            # Force a fresh read: cached timers from a previous screen must
            # not be interpreted as evidence on this frame.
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

    def _read_active_timer(self, force=False):
        if self._world_visible() or not self.in_team()[0]:
            return None
        return self.get_abyss_remaining_time(force=force)

    def do_check_in_combat(self, target):
        """Guard the shared rotation engine with evidence from this attempt."""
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
                return self.reset_to_false(reason='Tower timer expired')
            self._toa_last_timer_seen = now
            return self.scene.set_in_combat()
        grace = self.LIBERATION_GRACE if self.in_liberation else self.TIMER_MISS_GRACE
        if now - self._toa_last_timer_seen <= grace:
            return self.scene.set_in_combat()
        return self.reset_to_false(reason='Tower challenge HUD lost')

    def _rotation_ready(self):
        """Require fresh positive timer and party HUD before every new rotation."""
        self.next_frame()
        if not self._toa_combat_active or not self._in_combat or time.monotonic() >= self._toa_deadline:
            return False
        if self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8):
            return False
        remaining = self._read_active_timer(force=True)
        if remaining is None or remaining <= 0:
            return False
        self._toa_last_timer_seen = time.monotonic()
        return True

    def _run_tower_combat(self):
        # Reuse the same character perform()/switch logic as AutoCombatTask.
        # Avoid combat_once's generic post-combat healer switch, revive and
        # world wait. Task 5 will interpret the result screen separately.
        while self._rotation_ready():
            if self.config.get('Auto Target', True):
                self.target_enemy(time_out=1)
                if not self._rotation_ready():
                    break
            current = self.get_current_char()
            if current is None:
                self.log_info('Tower combat stopped: active character unavailable.', notify=True)
                break
            current.perform()

    def run(self):
        self.next_frame()
        screen = self.recognize_challenge_screen()
        if screen != ToAScreen.TOWER_ARENA_READY:
            self.log_info(f'Tower of Adversity: {screen.value}. Enter the selected arena and approach '
                          'the start prompt, then run the task again. No game actions were taken.', notify=True)
            return

        previous_liberation = self.use_liberation
        try:
            # Only activate the normal one-time lifecycle after verifying ToA.
            WWOneTimeTask.run(self)
            self.use_liberation = bool(self.config.get('Use Liberation', True))
            self.next_frame()
            if self.recognize_challenge_screen() != ToAScreen.TOWER_ARENA_READY:
                self.log_info('Tower arena changed before start; stopped.', notify=True)
                return
            if not self.load_chars() or self.get_current_char() is None:
                self.log_info('Tower team could not be loaded; stopped before starting.', notify=True)
                return
            self.next_frame()
            if self.recognize_challenge_screen() != ToAScreen.TOWER_ARENA_READY:
                self.log_info('Tower start prompt no longer verified; stopped.', notify=True)
                return

            auto_start = bool(self.config.get('Automatically Start Challenge', True))
            if auto_start:
                self.send_key('f')
            else:
                self.log_info('Press F manually to start the Tower challenge (30-second wait).', notify=True)
            if not self._wait_for_challenge_start(auto_start):
                self.log_info('Tower challenge start was not confirmed; combat was not started.', notify=True)
                return

            # Confirm again before arming the engine; generic timers alone
            # are never accepted when entering run() on an arbitrary screen.
            self.next_frame()
            remaining = self._read_active_timer(force=True)
            if remaining is None or remaining <= 0:
                self.log_info('Tower countdown was lost before combat; stopped.', notify=True)
                return
            # The user may have switched the active character while starting
            # manually. Reload the real arena team before rotating.
            if not self.load_chars() or self.get_current_char() is None:
                self.log_info('Tower team unavailable after start; combat was not started.', notify=True)
                return
            now = time.monotonic()
            self._toa_last_timer_seen = now
            self._toa_deadline = now + self.MAX_COMBAT_SECONDS
            self._toa_combat_active = True
            self.force_abyss_combat()
            # Disable the generic has_target() Escape-key recovery branch:
            # opening a Tower pause menu is not a valid retarget action.
            self.esc_count = 1
            self.log_info('Tower challenge confirmed. Starting one combat attempt.', notify=True)
            self._run_tower_combat()
            self.log_info('Tower combat stopped. Result and stars have not been verified.', notify=True)
        except (CharDeadException, NotInCombatException):
            self.log_info('Tower combat interrupted. Check the current screen manually.', notify=True)
        finally:
            self._toa_combat_active = False
            self._toa_deadline = 0
            self._toa_last_timer_seen = 0
            self.use_liberation = previous_liberation
            self.reset_combat_state('Tower assisted attempt ended')
