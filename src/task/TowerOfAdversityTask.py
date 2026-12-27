"""Assisted Tower of Adversity task and read-only screen recognition."""

import re
import unicodedata
from enum import Enum

from src.task.BaseCombatTask import BaseCombatTask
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "Tower of Adversity (Assisted)"
        self.description = "Preview only: select the floor and team manually. Challenge automation is not implemented yet."
        self.icon = task_icon('combat')
        self.group_name = 'Endgame Activities'
        self.group_icon = task_icon('combat')
        self.support_schedule_task = False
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

    def run(self):
        # Recognition only. The one-time startup hook resets the mouse and
        # can activate input, so it remains deliberately unused for Task 3.
        self.next_frame()
        screen = self.recognize_challenge_screen()
        self.log_info(f'Tower of Adversity recognition: {screen.value}. No game actions were taken.',
                      notify=True)
