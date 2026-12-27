"""Assisted Tower of Adversity task registration (Task 2)."""

from src.task.BaseCombatTask import BaseCombatTask
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.task_icons import task_icon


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

    def run(self):
        # Task 2 is deliberately non-operational. Do not call the one-time
        # startup hook yet: it can activate input and reset the mouse.
        # Later tasks will recognize the current screen before any input.
        self.log_info(self.tr('Tower of Adversity preview: automation is not implemented yet. No game actions were taken.'),
                      notify=True)
