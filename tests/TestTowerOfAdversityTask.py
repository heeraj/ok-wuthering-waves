import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import config
from src.scene.WWScene import WWScene
from src.task.BaseCombatTask import BaseCombatTask
from src.task.BaseWWTask import binarize_for_matching, convert_bw
from src.task.TowerOfAdversityTask import ToAScreen, TowerOfAdversityTask
from src.task.WWOneTimeTask import WWOneTimeTask


class TestTowerOfAdversityTask(unittest.TestCase):
    def setUp(self):
        self.scene = WWScene()
        self.executor = Mock(scene=self.scene, debug=False)
        self.task = TowerOfAdversityTask(self.executor, None)
        self.task.tr = str
        self.task.config = dict(self.task.default_config)

    def test_saved_defaults(self):
        expected = {
            'Target Stars': 3,
            'Maximum Retries': 3,
            'Automatically Start Challenge': True,
            'Use Liberation': True,
            'Auto Target': True,
            'Retry Failed Challenges': True,
            'Stop When Target Stars Are Achieved': True,
            'Retry Successful Clears Below Target Stars': False,
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertIs(type(self.task.default_config[key]), type(value))
                self.assertEqual(value, self.task.default_config[key])
                self.assertIn(key, self.task.config_description)

    def test_registration_is_manual_one_time_task(self):
        registration = ['src.task.TowerOfAdversityTask', 'TowerOfAdversityTask']
        self.assertEqual(1, config['onetime_tasks'].count(registration))
        self.assertNotIn(registration, config['trigger_tasks'])
        self.assertIsInstance(self.task, WWOneTimeTask)
        self.assertIsInstance(self.task, BaseCombatTask)
        self.assertFalse(self.task.support_schedule_task)

    def test_config_bounds(self):
        for key, maximum in [('Target Stars', 3), ('Maximum Retries', 10)]:
            for value in (0, maximum):
                with self.subTest(key=key, value=value):
                    self.assertIsNone(self.task.validate_config(key, value))
            for value in (-1, maximum + 1, 2.5, '3', True):
                with self.subTest(key=key, value=value):
                    self.assertTrue(self.task.validate_config(key, value))

    def mock_screen(self, *, title=(), button=(), features=(), party=False,
                    prompt=False, timer=None):
        present = set(features)
        if party:
            present.update(('char_1_text', 'char_2_text'))
        self.task.find_one = Mock(side_effect=lambda name, **kwargs: object() if name in present else None)
        self.task.box_of_screen = Mock(side_effect=lambda *coords: coords)
        text_by_region = {
            (0, 0, 1, 0.23): title,
            (0.55, 0.75, 0.98, 0.98): button,
        }
        self.task.ocr = Mock(side_effect=lambda *, box: [
            SimpleNamespace(name=text) for text in text_by_region.get(box, ())])
        self.task.find_f_with_text = Mock(return_value=object() if prompt else None)
        self.task.get_abyss_remaining_time = Mock(return_value=timer)
        self.task.in_team = Mock(side_effect=AssertionError('Recognition must not change login state'))
        self.task.find_abyss_start_marker = Mock(side_effect=AssertionError('Generic Abyss marker is not ToA evidence'))

    def test_tower_floor_recognizes_english_and_chinese_start_labels(self):
        for title, button in [
            ('Tower of Adversity', 'Start Challenge'),
            ('  TOWER OF ADVERSITY  ', 'Ｓｔａｒｔ Ｃｈａｌｌｅｎｇｅ'),
            ('逆境深塔', '挑战开始'),
            ('逆境深塔', '開啟挑戰'),
        ]:
            with self.subTest(title=title, button=button):
                self.mock_screen(title=(title,), button=(button,))
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_FLOOR_READY)

    def test_tower_title_alone_is_not_ready_to_start(self):
        self.mock_screen(title=('Tower of Adversity',), button=('Rechallenge',))
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_TITLE_VISIBLE)

    def test_toolbar_description_and_generic_start_are_not_tower_evidence(self):
        for title in ('Guidebook', 'Complete Tower of Adversity', 'Tower of Adversity Rewards'):
            with self.subTest(title=title):
                self.mock_screen(title=(title,), button=('Start Challenge',))
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.CHALLENGE_SELECTION_UNVERIFIED)

    def test_start_in_explanatory_text_is_not_a_button(self):
        self.mock_screen(title=('Tower of Adversity',), button=('Select your team to Start Challenge',))
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_TITLE_VISIBLE)

    def test_team_screen_requires_tower_title_to_confirm_mode(self):
        for title, expected in [
            (('Tower of Adversity',), ToAScreen.TOWER_TEAM_READY),
            (('逆境深塔',), ToAScreen.TOWER_TEAM_READY),
            (('Simulation Challenge',), ToAScreen.TEAM_SCREEN_UNVERIFIED),
            ((), ToAScreen.TEAM_SCREEN_UNVERIFIED),
        ]:
            with self.subTest(title=title):
                self.mock_screen(title=title, features=('team_start_challenge', 'team_close'))
                self.assertIs(self.task.recognize_challenge_screen(), expected)
                self.task.get_abyss_remaining_time.assert_not_called()

    def test_team_close_by_itself_is_not_enough(self):
        self.mock_screen(features=('team_close',))
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)

    def test_precombat_marker_needs_prompt_for_ready_state(self):
        for prompt, expected in [
            (False, ToAScreen.TOWER_ARENA_MARKER_VISIBLE),
            (True, ToAScreen.TOWER_ARENA_READY),
        ]:
            with self.subTest(prompt=prompt):
                self.mock_screen(features=('abyss_tower_start_marker',), party=True, prompt=prompt)
                self.assertIs(self.task.recognize_challenge_screen(), expected)
                self.task.find_one.assert_any_call(
                    'abyss_tower_start_marker', box=(0.15, 0.15, 0.85, 0.85),
                    threshold=0.75, frame_processor=binarize_for_matching)
                self.task.find_f_with_text.assert_called_once_with()
                self.task.get_abyss_remaining_time.assert_not_called()

    def test_marker_without_party_hud_does_not_confirm_arena(self):
        self.mock_screen(features=('abyss_tower_start_marker',), prompt=True)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.task.find_f_with_text.assert_not_called()

    def test_generic_abyss_marker_and_f_are_not_tower_evidence(self):
        self.mock_screen(features=('abyss_start_marker',), party=True, prompt=True)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.task.find_f_with_text.assert_not_called()

    def test_overworld_is_excluded_even_with_other_positive_signals(self):
        self.mock_screen(features=('world_earth_icon', 'abyss_tower_start_marker'),
                         party=True, prompt=True, timer=180)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.task.find_one.assert_any_call('world_earth_icon', threshold=0.55, frame_processor=convert_bw)
        self.task.find_f_with_text.assert_not_called()
        self.task.get_abyss_remaining_time.assert_not_called()

    def test_timer_is_fresh_but_is_not_tower_specific(self):
        self.mock_screen(party=True, timer=173.42)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TIMED_CHALLENGE_UNVERIFIED)
        self.task.get_abyss_remaining_time.assert_called_once_with(force=True)
        for timer in (0, None):
            with self.subTest(timer=timer):
                self.task.get_abyss_remaining_time.return_value = timer
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)

    def test_countdown_without_party_hud_is_not_an_active_challenge(self):
        self.mock_screen(timer=180)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.task.get_abyss_remaining_time.assert_not_called()

    def test_tower_confirmation_is_not_carried_to_another_frame(self):
        self.mock_screen(features=('abyss_tower_start_marker',), party=True, prompt=True)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)
        self.mock_screen(party=True, timer=180)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TIMED_CHALLENGE_UNVERIFIED)
        self.mock_screen()
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)

    def test_preview_does_not_send_game_input(self):
        self.mock_screen(features=('abyss_tower_start_marker',), party=True, prompt=True)
        self.task.next_frame = Mock()
        self.task.restart_combat_in_abyss = Mock()
        self.task.combat_once = Mock()
        self.task.middle_click = Mock()
        self.task.send_key_down = Mock()
        self.task.send_key_up = Mock()
        self.task.log_info = Mock()
        self.task.click = Mock()
        self.task.send_key = Mock()
        with patch.object(WWOneTimeTask, 'run') as startup:
            self.task.run()
        startup.assert_not_called()
        self.task.next_frame.assert_called_once_with()
        for method in ('click', 'send_key', 'send_key_down', 'send_key_up',
                       'middle_click', 'restart_combat_in_abyss', 'combat_once'):
            getattr(self.task, method).assert_not_called()
        self.task.log_info.assert_called_once()
        self.assertIn('tower arena ready', self.task.log_info.call_args.args[0])
        self.assertIn('No game actions were taken', self.task.log_info.call_args.args[0])
        self.assertTrue(self.task.log_info.call_args.kwargs['notify'])


if __name__ == '__main__':
    unittest.main()
