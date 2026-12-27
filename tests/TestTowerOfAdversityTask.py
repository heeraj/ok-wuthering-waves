import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import config
from src.scene.WWScene import WWScene
from src.task.BaseCombatTask import BaseCombatTask, CharDeadException, NotInCombatException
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

    def mock_run(self, states=(ToAScreen.TOWER_ARENA_READY,) * 3, started=True, timer=180):
        self.task.next_frame = Mock()
        self.task.recognize_challenge_screen = Mock(side_effect=states)
        self.task.log_info = Mock()
        self.task.click = Mock()
        self.task.send_key = Mock()
        self.task.load_chars = Mock(return_value=True)
        self.task.get_current_char = Mock(return_value=Mock())
        self.task._wait_for_challenge_start = Mock(return_value=started)
        self.task._read_active_timer = Mock(return_value=timer)
        self.task.force_abyss_combat = Mock()
        self.task._run_tower_combat = Mock()
        self.task.reset_combat_state = Mock()
        self.task.restart_combat_in_abyss = Mock()
        self.task.combat_once = Mock()
        self.task.revive_action = Mock()

    def test_unverified_screens_never_activate_or_start(self):
        for screen in ToAScreen:
            if screen == ToAScreen.TOWER_ARENA_READY:
                continue
            with self.subTest(screen=screen):
                self.mock_run(states=(screen,))
                with patch.object(WWOneTimeTask, 'run') as startup:
                    self.task.run()
                startup.assert_not_called()
                self.task.send_key.assert_not_called()
                self.task.click.assert_not_called()
                self.task._run_tower_combat.assert_not_called()
                self.task.reset_combat_state.assert_not_called()
                self.assertIn('No game actions were taken', self.task.log_info.call_args.args[0])

    def test_confirmed_arena_starts_once_and_uses_saved_options(self):
        self.mock_run()
        self.task.config['Use Liberation'] = False

        def combat():
            self.assertTrue(self.task._toa_combat_active)
            self.assertFalse(self.task.use_liberation)
            self.assertGreater(self.task._toa_deadline, 0)
        self.task._run_tower_combat.side_effect = combat
        with patch.object(WWOneTimeTask, 'run') as startup:
            self.task.run()
        startup.assert_called_once()
        self.task.send_key.assert_called_once_with('f')
        self.task._wait_for_challenge_start.assert_called_once_with(True)
        self.task.force_abyss_combat.assert_called_once_with()
        self.task._run_tower_combat.assert_called_once_with()
        self.assertEqual(self.task.load_chars.call_count, 2)
        self.task.restart_combat_in_abyss.assert_not_called()
        self.task.combat_once.assert_not_called()
        self.task.revive_action.assert_not_called()
        self.task.click.assert_not_called()
        self.assertFalse(self.task._toa_combat_active)
        self.assertTrue(self.task.use_liberation)
        self.task.reset_combat_state.assert_called_once_with('Tower assisted attempt ended')
        self.assertIn('not been verified', self.task.log_info.call_args.args[0])

    def test_manual_start_waits_without_pressing_f(self):
        self.mock_run()
        self.task.config['Automatically Start Challenge'] = False
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.task.send_key.assert_not_called()
        self.task._wait_for_challenge_start.assert_called_once_with(False)
        self.task._run_tower_combat.assert_called_once()

    def test_start_timeout_never_arms_combat_or_retries(self):
        for auto in (True, False):
            with self.subTest(auto=auto):
                self.mock_run(started=False)
                self.task.config['Automatically Start Challenge'] = auto
                with patch.object(WWOneTimeTask, 'run'):
                    self.task.run()
                self.assertEqual(self.task.send_key.call_count, int(auto))
                self.task.force_abyss_combat.assert_not_called()
                self.task._run_tower_combat.assert_not_called()
                self.task.restart_combat_in_abyss.assert_not_called()
                self.task.reset_combat_state.assert_called_once()

    def test_rechecks_arena_after_startup_and_team_load(self):
        ready = ToAScreen.TOWER_ARENA_READY
        for states in ((ready, ToAScreen.UNKNOWN), (ready, ready, ToAScreen.UNKNOWN)):
            with self.subTest(states=states):
                self.mock_run(states=states)
                with patch.object(WWOneTimeTask, 'run'):
                    self.task.run()
                self.task.send_key.assert_not_called()
                self.task._run_tower_combat.assert_not_called()

    def test_team_loading_failure_stops_before_f(self):
        self.mock_run()
        self.task.load_chars.return_value = False
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.task.send_key.assert_not_called()
        self.task.force_abyss_combat.assert_not_called()

    def test_missing_active_character_stops_before_f(self):
        self.mock_run()
        self.task.get_current_char.return_value = None
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.task.send_key.assert_not_called()

    def test_timer_lost_after_confirmation_does_not_arm_combat(self):
        self.mock_run(timer=None)
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.task.force_abyss_combat.assert_not_called()
        self.task._run_tower_combat.assert_not_called()

    def test_combat_interruption_cleans_state_and_does_not_retry(self):
        for error in (CharDeadException('dead'), NotInCombatException('lost'), RuntimeError('unexpected')):
            with self.subTest(error=error):
                self.mock_run()
                self.task._run_tower_combat.side_effect = error
                self.task.config['Use Liberation'] = False
                with patch.object(WWOneTimeTask, 'run'):
                    if isinstance(error, RuntimeError):
                        with self.assertRaises(RuntimeError):
                            self.task.run()
                    else:
                        self.task.run()
                self.assertFalse(self.task._toa_combat_active)
                self.assertEqual(self.task._toa_deadline, 0)
                self.assertTrue(self.task.use_liberation)
                self.task.reset_combat_state.assert_called_once()
                self.task.restart_combat_in_abyss.assert_not_called()
                self.task.revive_action.assert_not_called()

    def test_wait_for_start_accepts_timer_only_in_verified_transition(self):
        ready = ToAScreen.TOWER_ARENA_READY
        timer = ToAScreen.TIMED_CHALLENGE_UNVERIFIED
        for states, world, expected in [
            ((ready, timer), (False, False), True),
            ((ready, ToAScreen.TEAM_SCREEN_UNVERIFIED, timer), (False, False, False), False),
            ((ready, timer), (False, True), False),
            ((ready, ready), (False, False), False),
        ]:
            with self.subTest(states=states, world=world):
                self.task.recognize_challenge_screen = Mock(side_effect=states)
                self.task._world_visible = Mock(side_effect=world)

                def wait(predicate, **kwargs):
                    for _ in states:
                        if predicate():
                            return True
                    return False
                self.task.wait_until = Mock(side_effect=wait)
                self.assertEqual(self.task._wait_for_challenge_start(True), expected)
                self.assertEqual(self.task.wait_until.call_args.kwargs['time_out'], self.task.START_TIMEOUT)

    def test_wait_for_start_aborts_after_extended_unknown_gap(self):
        self.task.recognize_challenge_screen = Mock(return_value=ToAScreen.UNKNOWN)
        self.task._world_visible = Mock(return_value=False)
        self.task.wait_until = Mock(side_effect=lambda predicate, **kwargs: predicate())
        with patch('src.task.TowerOfAdversityTask.time.monotonic', side_effect=(100, 104)):
            self.assertFalse(self.task._wait_for_challenge_start(False))
        self.assertEqual(self.task.wait_until.call_args.kwargs['time_out'], self.task.MANUAL_START_TIMEOUT)

    def mock_active_combat(self, remaining=120):
        self.task._toa_combat_active = True
        self.task._in_combat = True
        self.task._toa_deadline = 500
        self.task._toa_last_timer_seen = 100
        self.task.in_liberation = False
        self.task._world_visible = Mock(return_value=False)
        self.task.find_one = Mock(return_value=None)
        self.task.in_team = Mock(return_value=(True, 1, 3))
        self.task.get_abyss_remaining_time = Mock(return_value=remaining)
        self.task.reset_to_false = Mock(return_value=False)
        self.task.scene = self.scene

    def test_timer_guard_uses_real_timer_not_forced_combat_flag(self):
        self.mock_active_combat(remaining=120)
        self.task._abyss_force_combat_until = 999
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertTrue(self.task.do_check_in_combat(False))
            self.task.get_abyss_remaining_time.return_value = 0
            self.assertFalse(self.task.do_check_in_combat(False))
        self.task.reset_to_false.assert_called_once_with(reason='Tower timer expired')

    def test_timer_grace_is_bounded_even_for_liberation(self):
        for liberation, now, expected in [(False, 101, True), (False, 102, False),
                                          (True, 107, True), (True, 109, False)]:
            with self.subTest(liberation=liberation, now=now):
                self.mock_active_combat(remaining=None)
                self.task.in_liberation = liberation
                with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=now):
                    self.assertEqual(self.task.do_check_in_combat(False), expected)

    def test_combat_stops_on_world_defeat_or_wall_clock_limit(self):
        for world, defeated, now in ((True, False, 101), (False, True, 101), (False, False, 500)):
            with self.subTest(world=world, defeated=defeated, now=now):
                self.mock_active_combat()
                self.task._world_visible.return_value = world
                self.task.find_one.return_value = object() if defeated else None
                with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=now):
                    self.assertFalse(self.task.do_check_in_combat(False))
                self.task.reset_to_false.assert_called_once()
                self.task.get_abyss_remaining_time.assert_not_called()

    def test_new_rotation_requires_fresh_timer_even_during_grace(self):
        self.mock_active_combat(remaining=None)
        self.task.next_frame = Mock()
        self.task.in_liberation = True
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertFalse(self.task._rotation_ready())
        self.task.get_abyss_remaining_time.assert_called_once_with(force=True)

    def test_rotation_reuses_current_char_and_rechecks_after_target(self):
        for auto_target in (True, False):
            with self.subTest(auto_target=auto_target):
                self.task.config['Auto Target'] = auto_target
                self.task._rotation_ready = Mock(side_effect=([True, True, False] if auto_target else [True, False]))
                self.task.target_enemy = Mock()
                char = Mock()
                self.task.get_current_char = Mock(return_value=char)
                self.task._run_tower_combat()
                char.perform.assert_called_once_with()
                self.assertEqual(self.task.target_enemy.call_count, int(auto_target))
        self.task.config['Auto Target'] = True
        self.task._rotation_ready = Mock(side_effect=[True, False])
        self.task.get_current_char.reset_mock()
        self.task._run_tower_combat()
        self.task.get_current_char.assert_not_called()

    def test_disabled_auto_target_blocks_targeting_calls(self):
        self.task.config['Auto Target'] = False
        self.task._toa_combat_active = True
        with patch.object(BaseCombatTask, 'target_enemy') as target, patch.object(BaseCombatTask, 'middle_click') as click:
            self.assertFalse(self.task.target_enemy())
            self.assertFalse(self.task.middle_click())
            target.assert_not_called()
            click.assert_not_called()

    def test_disabled_liberation_is_reported_unavailable(self):
        self.task.use_liberation = False
        with patch.object(BaseCombatTask, 'available') as available:
            self.assertFalse(self.task.available('liberation'))
            available.assert_not_called()
            self.task.available('resonance')
            available.assert_called_once_with('resonance', check_color=True, check_cd=True)

    def test_death_path_does_not_revive_or_teleport(self):
        for defeated, error in ((True, CharDeadException), (False, NotInCombatException)):
            with self.subTest(defeated=defeated):
                self.task.find_one = Mock(return_value=object() if defeated else None)
                self.task.reset_to_false = Mock()
                self.task.revive_action = Mock()
                with self.assertRaises(error):
                    self.task.raise_not_in_combat('test')
                self.task.revive_action.assert_not_called()
                self.task.reset_to_false.assert_called_once_with(reason='test')


if __name__ == '__main__':
    unittest.main()
