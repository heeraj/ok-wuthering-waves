import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import config
from src.scene.WWScene import WWScene
from src.task.BaseCombatTask import BaseCombatTask, CharDeadException, NotInCombatException
from src.task.BaseWWTask import binarize_for_matching, convert_bw
from src.task.TowerOfAdversityTask import ToAScreen, TowerOfAdversityTask
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.toa_adaptive_rotation import (MODE_SETTING, MODE_OPTIONS, GUIDED_MODE, ADAPTIVE_MODE,
                                            GENERIC_MODE, AdaptiveTeamRotation)
from src.task.toa_character_profiles import FACTORY_DEFAULTS
from src.task.toa_universal_rotation import UniversalTeamRotation
from src.task.toa_results import ToAOutcome, ToAResult
from src.task.toa_manual_defense import MANUAL_DEFENSE_SETTING, DefenseInputs
from src.task.toa_echo_policy import HeronHandoff
from src.task.toa_team_rotation import OPENER_SETTING, PROFILE_SETTING, RotationIncomplete
from src.task.toa_guided_rotation import (ROTATION_SETTING, LEGACY_PROFILE, PROFILE_OPTIONS,
                                          AUGUSTA_PROFILE, GENERIC_PROFILE, LINGYANG_PROFILE,
                                          CARLOTTA_PROFILE, GUIDED_ORDERS, GuidedTeamRotation,
                                          RECOVERY_SETTING, XUANLING_PROFILE)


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
            PROFILE_SETTING: False,
            OPENER_SETTING: False,
            ROTATION_SETTING: LEGACY_PROFILE,
            MODE_SETTING: GUIDED_MODE,
            RECOVERY_SETTING: True,
            MANUAL_DEFENSE_SETTING: False,
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertIs(type(self.task.default_config[key]), type(value))
                self.assertEqual(value, self.task.default_config[key])
                self.assertIn(key, self.task.config_description)

    def test_manual_defense_requires_opt_in_and_active_attempt(self):
        self.task._toa_combat_active = True
        self.assertFalse(self.task.manual_defense_enabled())
        self.task.config[MANUAL_DEFENSE_SETTING] = True
        self.assertTrue(self.task.manual_defense_enabled())
        self.task._toa_combat_active = False
        self.assertFalse(self.task.manual_defense_enabled())

    def test_manual_defense_sampling_state(self):
        state = SimpleNamespace(_toa_combat_active=True, _in_combat=True,
                                _toa_deadline=float('inf'), paused=False, _enabled=True,
                                config={MANUAL_DEFENSE_SETTING: True})
        state.executor = SimpleNamespace(current_task=state, paused=False, exit_event=Mock())
        state.executor.exit_event.is_set.return_value = False
        active = lambda: TowerOfAdversityTask._manual_defense_sampling_active(state)
        self.assertTrue(active())
        state.config[MANUAL_DEFENSE_SETTING] = False
        self.assertFalse(active())
        state.config[MANUAL_DEFENSE_SETTING] = True
        state.executor.paused = True
        self.assertFalse(active())
        state.executor.paused = False
        state.paused = True
        self.assertFalse(active())
        state.paused = False
        state._toa_deadline = 0
        self.assertFalse(active())
        state._toa_deadline = float('inf')
        state.executor.current_task = None
        self.assertFalse(active())

    def test_manual_defense_counts_and_cleans_up_after_attempt(self):
        self.task.config[MANUAL_DEFENSE_SETTING] = True
        self.task._toa_combat_active = True
        monitor = Mock()
        monitor.drain.side_effect = [(DefenseInputs(2, 3), False),
                                     (DefenseInputs(1, 0), False)]
        self.task.log_info = Mock()
        self.task.key_config = {'Dodge Key': 'lshift'}
        with patch('src.task.TowerOfAdversityTask.ManualDefenseMonitor.for_interaction',
                   return_value=(monitor, '')) as create:
            self.task._start_manual_defense()
        create.assert_called_once_with(self.task.executor.interaction, 'lshift',
                                       active=self.task._manual_defense_sampling_active)
        monitor.start.assert_called_once_with()
        self.task._flush_manual_defense()
        self.assertEqual(self.task.info['Manual Dodge Inputs'], 2)
        self.assertEqual(self.task.info['Manual Attack / Parry Inputs'], 3)
        self.task._stop_manual_defense()
        monitor.stop.assert_called_once_with()
        self.assertEqual(self.task.info['Manual Dodge Inputs'], 3)
        self.assertIsNone(self.task._manual_defense_monitor)

    def test_manual_defense_unsupported_backend_does_not_stop_attempt(self):
        self.task.config[MANUAL_DEFENSE_SETTING] = True
        self.task._toa_combat_active = True
        self.task.log_info = Mock()
        self.task.key_config = {'Dodge Key': 'lshift'}
        with patch('src.task.TowerOfAdversityTask.ManualDefenseMonitor.for_interaction',
                   return_value=(None, 'PostMessage required')):
            self.task._start_manual_defense()
        self.assertTrue(self.task._toa_combat_active)
        self.assertIsNone(self.task._manual_defense_monitor)
        self.assertIn('tracking unavailable', self.task.log_info.call_args.args[0])

    def test_manual_defense_disables_only_explicit_shorekeeper_recovery(self):
        from src.char.ShoreKeeper import ShoreKeeper
        actor = SimpleNamespace(task=Mock(), dodge_count=5, outrotime=0,
                                time_elapsed_accounting_for_freeze=Mock(return_value=1),
                                continues_right_click=Mock(), sleep=Mock(), logger=Mock())
        actor.task.manual_defense_enabled.return_value = True
        condition = Mock(side_effect=[True, False])
        self.assertFalse(ShoreKeeper.auto_dodge(actor, condition))
        condition.assert_not_called()
        actor.continues_right_click.assert_not_called()
        self.assertEqual(actor.dodge_count, 5)
        actor.task.manual_defense_enabled.return_value = False
        self.assertTrue(ShoreKeeper.auto_dodge(actor, condition))
        actor.continues_right_click.assert_called_once_with(0.05)
        self.assertEqual(actor.dodge_count, 4)

    def test_rotation_dropdown_and_validation(self):
        self.assertEqual(self.task.config_type[ROTATION_SETTING],
                         {'type': 'drop_down', 'options': list(PROFILE_OPTIONS)})
        for choice in PROFILE_OPTIONS:
            self.assertIsNone(self.task.validate_config(ROTATION_SETTING, choice))
        self.assertTrue(self.task.validate_config(ROTATION_SETTING, 'Nonexistent team'))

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
                    prompt=False, timer=None, arena_floor=(), arena_goals=(),
                    arena_start=(), arena_f=()):
        present = set(features)
        if party:
            present.update(('char_1_text', 'char_2_text'))
        self.task.find_one = Mock(side_effect=lambda name, **kwargs: object() if name in present else None)
        self.task.box_of_screen = Mock(side_effect=lambda *coords: coords)
        text_by_region = {
            (0, 0, 1, 0.23): title,
            (0.55, 0.75, 0.98, 0.98): button,
            (0.024, 0.235, 0.36, 0.284): arena_floor,
            (0.024, 0.278, 0.40, 0.376): arena_goals,
            (0.684, 0.486, 0.87, 0.55): arena_start,
            (0.622, 0.485, 0.657, 0.55): arena_f,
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

    def mock_standard_arena(self, **overrides):
        # Text/regions transcribed from the live English 1920x1080 standard
        # client. No actual user screenshot or account information is stored.
        settings = dict(party=True, arena_floor=('Resonant Tower - Floor 1',),
                        arena_goals=('Complete Challenge',
                                     'Clear the challenge with at least 90s left',
                                     'Clear the challenge with at least 150s left'),
                        arena_start=('Start Challenge',), prompt=True)
        settings.update(overrides)
        self.mock_screen(**settings)

    def test_standard_client_ocr_fallback_without_tower_marker(self):
        self.mock_standard_arena()
        self.task.send_key = Mock()
        self.task.next_frame = Mock()
        self.task.click = Mock()
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)
        self.task.find_f_with_text.assert_called_once_with()
        self.task.send_key.assert_not_called()
        self.task.next_frame.assert_not_called()
        self.task.click.assert_not_called()

    def test_standard_client_named_tower_floor_fallback(self):
        for floor in ('Echoing Tower - Floor 4', 'Echoing Tower - Floor 2',
                      'Hazard Tower - Floor 1', 'Resonant Tower - Floor 1'):
            with self.subTest(floor=floor):
                self.mock_standard_arena(arena_floor=(floor,))
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)
        self.mock_standard_arena(arena_floor=('Echoing Tower - Floor 4',),
                                 arena_goals=('Complete Challengè', 'Clearthe challenge with at least 90s left'))
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)

    def test_hazard_tower_three_timed_goals_without_clear_label(self):
        goals = ('Clear the challenge with at least 90s left',
                 'Clear the challenge with at least 150s left',
                 'Clear the challenge with at least 180s left')
        self.mock_standard_arena(arena_floor=('Hazard Tower - Floor 1',), arena_goals=goals)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)
        for incomplete in (goals[:2], goals[:2] + goals[:1]):
            self.mock_standard_arena(arena_floor=('Hazard Tower - Floor 1',), arena_goals=incomplete)
            self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.mock_screen(title=('Hazard Zone: Hazard Tower',), button=('Start Challenge',))
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_FLOOR_READY)

    def test_standard_client_ocr_f_key_fallback(self):
        for marker in ((), ('abyss_tower_start_marker',)):
            with self.subTest(marker=marker):
                self.mock_standard_arena(features=marker, prompt=False, arena_f=('F',))
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TOWER_ARENA_READY)

    def test_standard_client_ocr_fallback_requires_all_evidence(self):
        for overrides in (
                {'arena_floor': ()},
                {'arena_floor': ('Simulation Challenge - Floor 1',)},
                {'arena_floor': ('Complete Resonant Tower - Floor 1',)},
                {'arena_goals': ('Complete Challenge',)},
                {'arena_goals': ('Clear the challenge with at least 90s left',)},
                {'arena_start': ()},
                {'arena_start': ('Press F to Start Challenge',)},
                {'arena_start': ('Pick Up',)},
                {'prompt': False, 'arena_f': ()},
                {'prompt': False, 'arena_f': ('G',)},
                {'party': False},
                {'features': ('world_earth_icon',)},
        ):
            with self.subTest(overrides=overrides):
                self.mock_standard_arena(**overrides)
                self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)

    def test_standard_client_running_timer_takes_precedence(self):
        self.mock_standard_arena(timer=173)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TIMED_CHALLENGE_UNVERIFIED)
        # The objectives remain visible in battle; without the start prompt
        # the timer must still be recognized, not a precombat screen.
        self.mock_standard_arena(timer=172, arena_start=(), prompt=False)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.TIMED_CHALLENGE_UNVERIFIED)

    def test_standard_client_diagnostics_identify_missing_prompt(self):
        self.mock_standard_arena(prompt=False)
        self.assertIs(self.task.recognize_challenge_screen(), ToAScreen.UNKNOWN)
        self.assertIn('Tower floor text=True', self.task._toa_screen_evidence)
        self.assertIn('F prompt=False', self.task._toa_screen_evidence)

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
        self.task._wait_for_result = Mock(return_value=ToAResult())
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
        self.assertIn('result unverified', self.task.log_info.call_args.args[0])

    def _mock_preview_opening(self, opener_index=0, augusta_first=True):
        self.mock_run()
        self.task.config[PROFILE_SETTING] = True
        self.task.config[OPENER_SETTING] = augusta_first
        self.task.chars = [SimpleNamespace(name=name, index=i) for i, name in
                           enumerate(('Augusta', 'Iuno', 'ShoreKeeper'))]
        self.task.get_current_char.return_value = self.task.chars[opener_index]
        self.task.in_team = Mock(return_value=(True, opener_index, 3))
        self.task.sleep = Mock()

    def test_augusta_first_waits_and_arms_one_time_opener(self):
        self._mock_preview_opening()
        def combat():
            self.assertTrue(self.task._toa_team_rotation.opener_pending)
            self.assertFalse(self.task._toa_team_rotation.opener_in_progress)
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.sleep.assert_called_once_with(self.task.AUGUSTA_OPENER_IDLE_SECONDS)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

    def test_augusta_first_wrong_or_changed_character_never_starts(self):
        for index, active in [(2, 2), (0, 2)]:
            with self.subTest(index=index, active=active):
                self._mock_preview_opening(index)
                self.task.in_team.return_value = True, active, 3
                self.task._run_attempt(True)
                self.task.send_key.assert_not_called()
                self.task._run_tower_combat.assert_not_called()

    def test_shorekeeper_default_opener_unchanged(self):
        self._mock_preview_opening(2, augusta_first=False)
        def combat():
            self.assertFalse(self.task._toa_team_rotation.opener_pending)
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.sleep.assert_not_called()
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

    def _mock_guided_party(self, choice, opener, party=None):
        self.mock_run()
        self.task.config[ROTATION_SETTING] = choice
        self.task.chars = [SimpleNamespace(name=name, index=i, has_intro=False)
                           for i, name in enumerate(party or GUIDED_ORDERS[choice])]
        char = next(c for c in self.task.chars if c.name == opener)
        self.task.get_current_char.return_value = char
        self.task.in_team = Mock(return_value=(True, char.index, len(self.task.chars)))

    def test_guided_selection_arms_exact_party_even_with_legacy_toggle_off(self):
        for choice, opener in [(LINGYANG_PROFILE, 'Sanhua'), (CARLOTTA_PROFILE, 'Carlotta')]:
            with self.subTest(choice=choice):
                self._mock_guided_party(choice, opener)
                self.task.config[PROFILE_SETTING] = False
                def combat():
                    self.assertIsInstance(self.task._toa_team_rotation, GuidedTeamRotation)
                    self.assertEqual(self.task._toa_team_rotation.profile, choice)
                self.task._run_tower_combat.side_effect = combat
                self.task._run_attempt(True)
                self.task.send_key.assert_called_once_with('f')
                self.task._run_tower_combat.assert_called_once()

    def test_adaptive_mode_dropdown_and_automatic_party_match(self):
        for mode in MODE_OPTIONS:
            self.assertIsNone(self.task.validate_config(MODE_SETTING, mode))
        self.assertTrue(self.task.validate_config(MODE_SETTING, 'invalid'))
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua')
        self.task.config.update({MODE_SETTING: ADAPTIVE_MODE, ROTATION_SETTING: LEGACY_PROFILE})
        self.task._start_manual_defense = Mock()
        def combat():
            self.assertIsInstance(self.task._toa_team_rotation, AdaptiveTeamRotation)
            self.assertEqual(self.task._toa_team_rotation.order, ('Sanhua', 'Lingyang'))
            self.assertTrue(self.task.manual_defense_enabled())
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

    def test_adaptive_unknown_party_stops_before_f(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua', ('Sanhua', 'Lingyang', 'BaseChar'))
        self.task.config.update({MODE_SETTING: ADAPTIVE_MODE, ROTATION_SETTING: LEGACY_PROFILE})
        self.task._run_attempt(True)
        self.task.send_key.assert_not_called()
        self.task._run_tower_combat.assert_not_called()

    def test_universal_catalog_matches_factory(self):
        from src.char.CharFactory import char_dict
        self.assertEqual(set(FACTORY_DEFAULTS), {v['cls'].__name__ for v in char_dict.values()})

    def test_adaptive_universal_party_arms_before_f(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Verina', ('Jiyan', 'Mortefi', 'Verina'))
        self.task.config.update({MODE_SETTING: ADAPTIVE_MODE, ROTATION_SETTING: LEGACY_PROFILE})
        self.task._start_manual_defense = Mock()
        def combat():
            self.assertIsInstance(self.task._toa_team_rotation, UniversalTeamRotation)
            self.assertEqual(self.task._toa_team_rotation.order, ('Verina', 'Mortefi', 'Jiyan'))
            self.assertTrue(self.task.manual_defense_enabled())
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

    def test_generic_mode_overrides_selected_team(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua')
        self.task.config[MODE_SETTING] = GENERIC_MODE
        self.task._run_tower_combat.side_effect = lambda: self.assertIsNone(self.task._toa_team_rotation)
        self.task._run_attempt(True)
        self.task._run_tower_combat.assert_called_once()

    def test_adaptive_native_switch_never_calls_shared_switch(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua')
        profile = AdaptiveTeamRotation(self.task, LINGYANG_PROFILE)
        profile.actor = self.task.get_current_char()
        profile.native_running = True
        self.task._toa_team_rotation = profile
        callback = Mock()
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            self.task.switch_next_char(profile.actor, callback, free_intro=True, target_low_con=True)
            switch.assert_not_called()
        callback.assert_not_called()
        self.assertTrue(profile.native_requested)

    def test_optional_support_is_the_starter_and_detected_cycle(self):
        for support in ('Baizhi', 'Verina', 'ShoreKeeper'):
            with self.subTest(support=support):
                self._mock_guided_party(LINGYANG_PROFILE, support, ('Lingyang', support, 'Sanhua'))
                def combat():
                    self.assertEqual(self.task._toa_team_rotation.order, (support, 'Sanhua', 'Lingyang'))
                self.task._run_tower_combat.side_effect = combat
                self.task._run_attempt(True)
                self.task.send_key.assert_called_once_with('f')
                self.task._run_tower_combat.assert_called_once()

    def test_duo_with_healer_auto_selects_baizhi_before_start(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua', ('Sanhua', 'Lingyang', 'Baizhi'))
        baizhi = self.task.chars[2]
        def on_key(key):
            if key == 3:
                self.task.in_team.return_value = (True, 2, 3)
                self.task.get_current_char.return_value = baizhi
        self.task.send_key.side_effect = on_key
        self.task.wait_until = Mock(side_effect=lambda observe, **kw: observe())
        def combat():
            self.assertEqual(self.task._toa_team_rotation.order, ('Baizhi', 'Sanhua', 'Lingyang'))
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.assertEqual([call.args for call in self.task.send_key.call_args_list], [(3,), ('f',)])
        self.task._run_tower_combat.assert_called_once()

    def test_duo_wrong_starter_does_not_start_if_slot_switch_unconfirmed(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua', ('Sanhua', 'Lingyang', 'Baizhi'))
        self.task.wait_until = Mock(side_effect=lambda observe, **kw: observe())
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with(3)
        self.task._run_tower_combat.assert_not_called()

    def test_duo_auto_open_stops_if_arena_changed_after_switch(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua', ('Sanhua', 'Lingyang', 'Baizhi'))
        baizhi = self.task.chars[2]
        ready = ToAScreen.TOWER_ARENA_READY
        self.task.recognize_challenge_screen.side_effect = (ready, ready, ToAScreen.UNKNOWN)
        def on_key(key):
            if key == 3:
                self.task.in_team.return_value = (True, 2, 3)
                self.task.get_current_char.return_value = baizhi
        self.task.send_key.side_effect = on_key
        self.task.wait_until = Mock(side_effect=lambda observe, **kw: observe())
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with(3)
        self.task._run_tower_combat.assert_not_called()

    def test_duo_with_healer_rejects_uncertain_party_count(self):
        for opener in ('Sanhua', 'Verina'):
            with self.subTest(opener=opener):
                self._mock_guided_party(LINGYANG_PROFILE, opener, ('Sanhua', 'Lingyang', 'Verina'))
                self.task.in_team.return_value = (True, self.task.get_current_char().index, 2)
                self.task._run_attempt(True)
                self.task.send_key.assert_not_called()

    def test_optional_support_changed_after_start_is_not_accepted(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Verina', ('Sanhua', 'Lingyang', 'Verina'))
        def changed():
            self.task.chars[2].name = 'Baizhi'
            return True
        self.task.load_chars.side_effect = [True, True]
        self.task._wait_for_challenge_start.side_effect = lambda *a: changed()
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_not_called()

    def test_guided_selection_mismatch_or_wrong_opener_never_starts(self):
        for party, opener in [(('Carlotta', 'Zhezhi', 'ShoreKeeper'), 'Carlotta'),
                              (('Carlotta', 'Zhezhi', 'Mornye'), 'Zhezhi')]:
            with self.subTest(party=party, opener=opener):
                self._mock_guided_party(CARLOTTA_PROFILE, opener, party)
                self.task._run_attempt(True)
                self.task.send_key.assert_not_called()

    def test_explicit_generic_profile_overrides_legacy_augusta_toggle(self):
        self.mock_run()
        self.task.config[ROTATION_SETTING] = GENERIC_PROFILE
        self.task.config[PROFILE_SETTING] = True
        def combat():
            self.assertIsNone(self.task._toa_team_rotation)
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

    def test_explicit_augusta_selection_without_legacy_toggle(self):
        self._mock_preview_opening(2, augusta_first=False)
        self.task.config[PROFILE_SETTING] = False
        self.task.config[ROTATION_SETTING] = AUGUSTA_PROFILE
        def combat():
            self.assertIsNotNone(self.task._toa_team_rotation)
            self.assertFalse(self.task._toa_team_rotation.opener_pending)
        self.task._run_tower_combat.side_effect = combat
        self.task._run_attempt(True)
        self.task.send_key.assert_called_once_with('f')
        self.task._run_tower_combat.assert_called_once()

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
        self.task._last_liberation = 0
        self.task.log_debug = Mock()
        self.task._world_visible = Mock(return_value=False)
        self.task.find_one = Mock(return_value=None)
        self.task.in_team = Mock(return_value=(True, 1, 3))
        self.task.get_abyss_remaining_time = Mock(return_value=remaining)
        self.task.reset_to_false = Mock(return_value=False)
        self.task.scene = self.scene

    def test_tower_timer_accepts_live_ocr_spacing_without_guessing_digits(self):
        self.task.box_of_screen_scaled = Mock(return_value='timer')
        self.task.ocr = Mock()
        for text, expected in [
            ('04: 55:13', 295.13),  # exact live OCR after Rover's Liberation
            ('4:59:17', 299.17), ('04:58:85', 298.85),
            (' 03 : 58 : 88 ', 238.88), ('04:05.25', 245.25),
            ('０４： ５５：１３', 295.13), ('00:00:00', 0), ('04:05', 245),
            ('04:65:00', None), ('04: 5 5:13', None), ('O4:55:13', None),
            ('Clear 04:55:13', None), ('04:55:123', None), ('', None),
        ]:
            with self.subTest(text=text):
                self.task.ocr.return_value = [SimpleNamespace(name=text)]
                actual = self.task.get_abyss_remaining_time(force=True)
                if expected is None:
                    self.assertIsNone(actual)
                else:
                    self.assertAlmostEqual(actual, expected)
        self.task.box_of_screen_scaled.assert_called_with(3840, 2160, 1820, 266, 2100, 340,
                                                         name='abyss_remaining_time', hcenter=True)

    def test_tower_timer_cache_respects_forced_fresh_read(self):
        self.task.box_of_screen_scaled = Mock(return_value='timer')
        self.task.ocr = Mock(side_effect=([SimpleNamespace(name='04: 55:13')], []))
        with patch('src.task.TowerOfAdversityTask.time.monotonic', side_effect=(100, 100.1, 100.2)):
            self.assertAlmostEqual(self.task.get_abyss_remaining_time(force=True), 295.13)
            self.assertAlmostEqual(self.task.get_abyss_remaining_time(), 295.13)
            self.assertIsNone(self.task.get_abyss_remaining_time(force=True))
        self.assertEqual(self.task.ocr.call_count, 2)

    def test_missing_timer_immediately_after_liberation_uses_bounded_grace(self):
        self.mock_active_combat(remaining=None)
        self.task.in_liberation = False
        self.task._last_liberation = 1000
        with patch('src.task.TowerOfAdversityTask.time.time', return_value=1000.2):
            with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=103.5):
                self.assertTrue(self.task.do_check_in_combat(False))
            with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=109):
                self.assertFalse(self.task.do_check_in_combat(False))
        self.task.reset_to_false.assert_called_once_with(reason='Tower challenge HUD lost')

    def test_post_liberation_grace_does_not_resume_without_fresh_timer(self):
        self.mock_active_combat(remaining=None)
        self.task._last_liberation = 1000
        self.task.next_frame = Mock()
        self.task.get_abyss_remaining_time.side_effect = (None, 295.13)
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=103.5), \
             patch('src.task.TowerOfAdversityTask.time.time', return_value=1000.2):
            self.assertTrue(self.task._rotation_ready())
        self.assertEqual(self.task.next_frame.call_count, 2)
        self.assertEqual(self.task.get_abyss_remaining_time.call_count, 2)
        self.assertEqual(self.task._toa_last_timer_seen, 103.5)

    def test_guided_hud_wait_reacquires_after_multiple_missing_frames(self):
        self.mock_active_combat(remaining=None)
        self.task.next_frame = Mock()
        self.task.get_abyss_remaining_time.side_effect = [None] * 5 + [258.15]
        self.task.log_info = Mock()
        with patch('src.task.TowerOfAdversityTask.time.monotonic', side_effect=[101, 102, 103, 104, 105, 105.2]):
            self.assertTrue(self.task._rotation_ready(guided_wait=True))
        self.assertEqual(self.task.next_frame.call_count, 6)
        self.assertEqual(self.task._toa_last_timer_seen, 105.2)
        self.assertTrue(all(call.kwargs == {'force': True} for call in self.task.get_abyss_remaining_time.call_args_list))

    def test_guided_hud_wait_does_not_attack_after_timeout_or_result(self):
        self.mock_active_combat(remaining=None)
        self.task.next_frame = Mock()
        self.task.log_info = Mock()
        self.task._toa_attempt_confirmed = True
        self.task.recognize_challenge_result = Mock(return_value=ToAResult())
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=109):
            self.assertFalse(self.task._rotation_ready(guided_wait=True))
        self.task.recognize_challenge_result.return_value = ToAResult(ToAOutcome.SUCCESS, 3)
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertFalse(self.task._rotation_ready(guided_wait=True))
        self.assertEqual(self.task.next_frame.call_count, 2)

    def test_rotation_timer_recheck_stops_for_confirmed_result_or_zero(self):
        for remaining, result in [(0, ToAResult()),
                                  (None, ToAResult(ToAOutcome.SUCCESS, 3))]:
            with self.subTest(remaining=remaining, result=result):
                self.mock_active_combat(remaining=remaining)
                self.task._toa_attempt_confirmed = True
                self.task.recognize_challenge_result = Mock(return_value=result)
                self.task.next_frame = Mock()
                with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
                    self.assertFalse(self.task._rotation_ready())
                self.task.next_frame.assert_called_once_with()
                self.task.get_abyss_remaining_time.assert_called_once_with(force=True)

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
        self.assertEqual(self.task.get_abyss_remaining_time.call_count, self.task.ROTATION_TIMER_READS)
        self.assertTrue(all(call.kwargs == {'force': True} for call in self.task.get_abyss_remaining_time.call_args_list))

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


    def test_preview_rotation_dispatch_and_switch_target(self):
        self.task._rotation_ready = Mock(side_effect=[True, False])
        self.task.config['Auto Target'] = False
        char, target = Mock(), Mock()
        self.task.get_current_char = Mock(return_value=char)
        self.task._toa_team_rotation = Mock()
        self.task._toa_team_rotation.next_target.return_value = target
        self.task._run_tower_combat()
        self.task._toa_team_rotation.perform.assert_called_once_with(char)
        char.perform.assert_not_called()
        self.assertIs(self.task._choose_switch_target(char, True), target)
        self.task._toa_team_rotation.next_target.assert_called_with(char, True)

    def _mock_stalled_field(self):
        self._mock_guided_party(XUANLING_PROFILE, 'Chisa')
        self.task._rotation_ready = Mock(return_value=True)
        self.task.config['Auto Target'] = False
        self.task._toa_timer_expired = False
        self.task._toa_attempt_confirmed = False
        self.task._toa_team_rotation = GuidedTeamRotation(self.task, XUANLING_PROFILE)
        profile = self.task._toa_team_rotation
        profile.recover = Mock(return_value=False)
        char = self.task.get_current_char()
        return profile, char, self.task._party_signature()

    def test_tower_recovery_retries_same_profile_before_generic(self):
        profile, char, signature = self._mock_stalled_field()
        profile.recover.return_value = True
        self.task._recover_tower_rotation(profile, char, signature, RotationIncomplete('stall'))
        profile.recover.assert_called_once_with(char)
        self.assertIs(self.task._toa_team_rotation, profile)

    def test_tower_recovery_uses_generic_only_after_guided_retry_exhausted(self):
        profile, char, signature = self._mock_stalled_field()
        self.task._recover_tower_rotation(profile, char, signature, RotationIncomplete('stall'))
        profile.recover.assert_called_once_with(char)
        self.assertIsNone(self.task._toa_team_rotation)

    def test_tower_recovery_stops_on_unverified_state_or_disabled_setting(self):
        for reason in ('timer', 'party', 'slot', 'result', 'disabled'):
            with self.subTest(reason=reason):
                profile, char, signature = self._mock_stalled_field()
                self.task.config[RECOVERY_SETTING] = reason != 'disabled'
                if reason == 'timer':
                    self.task._toa_timer_expired = True
                elif reason == 'party':
                    self.task.chars[1].name = 'Sanhua'
                elif reason == 'slot':
                    self.task.in_team.return_value = (True, 1, 2)
                elif reason == 'result':
                    self.task._toa_attempt_confirmed = True
                    self.task.recognize_challenge_result = Mock(return_value=ToAResult(ToAOutcome.SUCCESS))
                with self.assertRaises(RotationIncomplete):
                    self.task._recover_tower_rotation(profile, char, signature, RotationIncomplete('stall'))
                profile.recover.assert_not_called()
                self.assertIs(self.task._toa_team_rotation, profile)
        self.task.config[RECOVERY_SETTING] = True

    def test_tower_recovery_after_real_switch_keeps_profile(self):
        profile, char, signature = self._mock_stalled_field()
        target = self.task.chars[1]
        self.task.get_current_char.return_value = target
        self.task.in_team.return_value = (True, target.index, 2)
        self.task._recover_tower_rotation(profile, char, signature, RotationIncomplete('Intro not confirmed'))
        profile.recover.assert_not_called()
        self.assertIs(self.task._toa_team_rotation, profile)

    def test_tower_recovery_generic_continues_until_guard_ends_attempt(self):
        profile, char, signature = self._mock_stalled_field()
        profile.perform = Mock(side_effect=RotationIncomplete('stall'))
        char.perform = Mock(side_effect=lambda: setattr(self.task, '_toa_timer_expired', True))
        self.task._rotation_ready.side_effect = lambda **kw: not self.task._toa_timer_expired
        TowerOfAdversityTask._run_tower_combat(self.task)
        profile.perform.assert_called_once_with(char)
        profile.recover.assert_called_once_with(char)
        char.perform.assert_called_once_with()
        self.assertIsNone(self.task._toa_team_rotation)

    def test_preview_incomplete_handoff_never_sends_shared_switch(self):
        self.task._toa_team_rotation = Mock()
        self.task._toa_team_rotation.prepare_handoff.side_effect = RotationIncomplete('missing Concerto')
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            with self.assertRaises(RotationIncomplete):
                self.task.switch_next_char(Mock(), free_intro=True)
            switch.assert_not_called()

    def test_preview_does_not_fabricate_free_intro(self):
        self.task._toa_team_rotation = Mock()
        char, target = Mock(name='Augusta'), Mock(has_intro=True)
        char.name = 'Augusta'
        self.task._toa_team_rotation.next_target.return_value = target
        self.task.get_current_char = Mock(return_value=target)
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            self.task.switch_next_char(char, free_intro=True)
            switch.assert_called_once_with(char, None, False, False)

    def _mock_heron_preview_handoff(self, concerto):
        profile = Mock()
        char, target = Mock(), Mock(has_intro=True)
        char.name, char.index = 'Augusta', 0
        target.name, target.index = 'Iuno', 1
        char.echo_available.return_value = True
        char.click_echo.return_value = True
        self.task.chars = [char, target]
        self.task.log_info = Mock()
        profile.heron_policy = HeronHandoff(self.task, 'Slot 1')
        profile.next_target.return_value = target
        self.task._toa_team_rotation = profile
        self.task._rotation_ready = Mock(return_value=True)
        self.task.get_current_char = Mock(return_value=char)
        self.task.get_current_con = Mock(return_value=concerto)
        self.task.next_frame = Mock()
        return char, target

    def test_preview_explicit_heron_still_casts_before_verified_handoff(self):
        char, target = self._mock_heron_preview_handoff(1)
        def confirm_switch(*args):
            self.task.get_current_char.return_value = target
        with patch.object(BaseCombatTask, 'switch_next_char', side_effect=confirm_switch) as switch:
            self.task.switch_next_char(char, free_intro=True)
            switch.assert_called_once_with(char, None, False, False)
        char.click_echo.assert_called_once_with(time_out=0)
        self.task.next_frame.assert_called_once()

    def test_preview_explicit_heron_blocks_partial_concerto_handoff(self):
        char, _ = self._mock_heron_preview_handoff(.89)
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            with self.assertRaisesRegex(RotationIncomplete, 'Heron handoff'):
                self.task.switch_next_char(char, free_intro=True)
            switch.assert_not_called()
        char.click_echo.assert_not_called()

    def test_augusta_opener_uses_shared_switch_without_free_intro(self):
        self._mock_preview_opening()
        profile = Mock(opener_in_progress=True, opener_pending=True)
        self.task._toa_team_rotation = profile
        char, target = self.task.chars[0], self.task.chars[2]
        target.has_intro = False
        profile.next_target.return_value = target
        self.task.get_current_char.return_value = target
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            self.task.switch_next_char(char, free_intro=True)
            switch.assert_called_once_with(char, None, False, False)
        profile.prepare_handoff.assert_not_called()

    def test_augusta_opener_does_not_accept_failed_switch(self):
        self._mock_preview_opening()
        profile = Mock(opener_in_progress=True, opener_pending=True)
        self.task._toa_team_rotation = profile
        char, target = self.task.chars[0], self.task.chars[2]
        profile.next_target.return_value = target
        with patch.object(BaseCombatTask, 'switch_next_char'):
            with self.assertRaisesRegex(RotationIncomplete, 'switch not confirmed'):
                self.task.switch_next_char(char)

    def test_guided_carlotta_setup_switches_without_free_intro(self):
        self._mock_guided_party(CARLOTTA_PROFILE, 'Carlotta')
        profile = GuidedTeamRotation(self.task, CARLOTTA_PROFILE)
        profile.setup_in_progress = True
        self.task._toa_team_rotation = profile
        char = self.task.get_current_char()
        target = profile.next_target(char, False)
        self.task.get_current_char.return_value = target
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            self.task.switch_next_char(char, free_intro=True)
            switch.assert_called_once_with(char, None, False, False)
        self.assertEqual(target.name, 'Mornye')

    def test_guided_handoff_blocks_incomplete_combo(self):
        self._mock_guided_party(LINGYANG_PROFILE, 'Sanhua')
        profile = GuidedTeamRotation(self.task, LINGYANG_PROFILE)
        self.task._toa_team_rotation = profile
        profile.actor = self.task.get_current_char()
        profile.ready = False
        with patch.object(BaseCombatTask, 'switch_next_char') as switch:
            with self.assertRaises(RotationIncomplete):
                self.task.switch_next_char(profile.actor, free_intro=True)
            switch.assert_not_called()

    def test_guided_transition_gate_requires_party_hud_and_timer(self):
        self.mock_active_combat(remaining=234.2)
        self.task.chars = [SimpleNamespace(name=name, index=i)
                           for i, name in enumerate(GUIDED_ORDERS[LINGYANG_PROFILE])]
        self.task._toa_team_rotation = GuidedTeamRotation(self.task, LINGYANG_PROFILE)
        char, target = self.task.chars
        with patch('src.task.TowerOfAdversityTask.time.time', return_value=1006), \
             patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertFalse(self.task._switch_transition_ready(char, target, True, 1000, False))
            self.assertTrue(self.task._switch_transition_ready(char, target, True, 1000, True))

    def test_preview_shorekeeper_transition_waits_for_hud_past_old_deadline(self):
        self.mock_active_combat(remaining=234.2)
        self.task._toa_team_rotation = Mock()
        self.task._toa_attempt_confirmed = True
        char = Mock(name='Augusta', index=0, is_sub_dps=False, last_switch_time=1006.5)
        char.name = 'Augusta'
        char.get_current_con.return_value = 1
        target = Mock(name='ShoreKeeper', index=2, intro_motion_freeze_duration=0)
        target.name = 'ShoreKeeper'
        target.wait_switch.return_value = False
        self.task._toa_team_rotation.next_target.return_value = target
        self.task.update_lib_portrait_icon = Mock()
        self.task.check_combat = Mock()
        self.task.sleep = Mock()
        self.task._record_switch_chain = Mock()
        self.task.add_freeze_duration = Mock()
        state = {'now': 1000.0, 'phase': 'outgoing'}

        def party():
            if state['phase'] in ('break', 'intro'):
                return False, -1, 0
            return True, 2 if state['phase'] == 'target' else 0, 3

        def f_break(**kwargs):
            if char.f_break.call_count == 1:
                state['phase'] = 'break'

        def send_key(key):
            self.assertEqual(state['phase'], 'outgoing')
            self.assertGreater(state['now'] - 1000, 5)
            self.assertEqual(key, 3)
            state['phase'] = 'intro'

        def next_frame():
            if state['phase'] == 'break':
                if state['now'] == 1000:
                    state['now'] = 1005.2  # still hidden after the old timeout
                else:
                    state.update(now=1005.4, phase='outgoing')
            elif state['phase'] == 'intro':
                if state['now'] < 1006:
                    state['now'] = 1006.0
                else:
                    state.update(now=1006.5, phase='target')
            else:
                self.fail('unexpected extra wait')

        self.task.in_team.side_effect = party
        char.f_break.side_effect = f_break
        self.task.send_key = Mock(side_effect=send_key)
        self.task.click = Mock(side_effect=AssertionError('no blind click during animation'))
        self.task.next_frame = Mock(side_effect=next_frame)
        with patch('src.task.BaseCombatTask.time.time', side_effect=lambda: state['now']), \
             patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            BaseCombatTask.switch_next_char(self.task, char)
        self.task.send_key.assert_called_once_with(3)
        self.task.click.assert_not_called()
        char.switch_out.assert_called_once_with(con_full=True)
        self.assertTrue(target.has_intro)
        self.assertTrue(target.is_current_char)
        self.task._record_switch_chain.assert_called_once_with(char, target, True)

    def test_preview_shorekeeper_gate_requires_fresh_positive_timer_and_party(self):
        self.mock_active_combat(remaining=234)
        self.task._toa_team_rotation = Mock()
        char = SimpleNamespace(name='Augusta')
        target = SimpleNamespace(name='ShoreKeeper')
        with patch('src.task.TowerOfAdversityTask.time.time', return_value=1006), \
             patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertFalse(self.task._switch_transition_ready(char, target, True, 1000, False))
            self.task.get_abyss_remaining_time.return_value = None
            self.assertFalse(self.task._switch_transition_ready(char, target, True, 1000, True))
            self.task.get_abyss_remaining_time.return_value = 234
            self.assertTrue(self.task._switch_transition_ready(char, target, True, 1000, True))
        self.task.get_abyss_remaining_time.assert_called_with(force=True)

    def test_preview_shorekeeper_gate_remains_bounded(self):
        self.mock_active_combat()
        self.task._toa_team_rotation = Mock()
        char = SimpleNamespace(name='Augusta')
        target = SimpleNamespace(name='ShoreKeeper')
        with patch('src.task.TowerOfAdversityTask.time.time', return_value=1009), \
             patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            with self.assertRaisesRegex(RotationIncomplete, 'timed out'):
                self.task._switch_transition_ready(char, target, True, 1000, False)
            self.assertTrue(self.task._switch_transition_ready(char, SimpleNamespace(name='Iuno'), True, 1000, False))
            self.assertTrue(self.task._switch_transition_ready(char, target, False, 1000, False))
        self.task.get_abyss_remaining_time.assert_not_called()

    def test_preview_shorekeeper_gate_stops_for_terminal_evidence(self):
        char = SimpleNamespace(name='Augusta')
        target = SimpleNamespace(name='ShoreKeeper')
        for reason in ('world', 'revive', 'timer', 'result'):
            with self.subTest(reason=reason):
                self.mock_active_combat(remaining=0 if reason == 'timer' else None)
                self.task._toa_team_rotation = Mock()
                self.task._toa_attempt_confirmed = True
                self.task._world_visible.return_value = reason == 'world'
                self.task.find_one.return_value = object() if reason == 'revive' else None
                self.task.recognize_challenge_result = Mock(return_value=ToAResult(ToAOutcome.SUCCESS, 3))
                with patch('src.task.TowerOfAdversityTask.time.time', return_value=1006), \
                     patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
                    with self.assertRaises(RotationIncomplete):
                        self.task._switch_transition_ready(char, target, True, 1000, False)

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

    def mock_result_screen(self, header=(), body=(), controls=(), *, confirmed=True, party=False, world=False):
        self.task._toa_attempt_confirmed = confirmed
        self.task._toa_timer_expired = False
        self.task._world_visible = Mock(return_value=world)
        self.task.in_team = Mock(return_value=(party, 0, 3 if party else 0))
        self.task.click = Mock()
        self.task.send_key = Mock()
        regions = {
            (0.22, 0.12, 0.78, 0.44): header,
            (0.20, 0.35, 0.80, 0.76): body,
            (0.15, 0.55, 0.90, 0.98): controls,
        }
        self.task._result_text = Mock(side_effect=lambda *coords: [
            SimpleNamespace(name=text) for text in regions.get(coords, ())])

    def test_success_result_and_score_read_only(self):
        for header, body, confirm in [
            ('Challenge Complete', 'Crests Earned: 3/3', 'Confirm Score'),
            ('Challenge Successful', 'Stars: 2/3', 'Confirm Results'),
            ('挑战成功', '获得星数：１/３', '确认成绩'),
            ('挑戰成功', 'Crests: 0/3', '確認成績'),
        ]:
            with self.subTest(header=header, body=body):
                self.mock_result_screen((header,), (body,), (confirm,))
                result = self.task.recognize_challenge_result()
                self.assertIs(result.outcome, ToAOutcome.SUCCESS)
                self.assertEqual(result.stars, int(body.split('/')[-2][-1]))
                self.assertTrue(result.confirm_available)
                self.assertFalse(result.retry_available)
                self.task.click.assert_not_called()
                self.task.send_key.assert_not_called()

    def test_live_echoing_tower_clear_with_return_and_continue(self):
        body = ('A', 'Clear the challenge', 'A', 'Clear the challenge with at least 90s left',
                'A', 'Clear the challenge with at least 150s left')
        self.mock_result_screen(('Challenge Complete',), body,
                                ('Return to Tower', 'Continue Challenge', 'To Echoing Tower - Floor 2'))
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult(ToAOutcome.SUCCESS))
        self.task.click.assert_not_called()
        self.task.send_key.assert_not_called()

    def test_complete_tower_objectives_stop_combat_while_controls_animate(self):
        body = ('A', 'Clear the challenge', 'A', 'Clear the challenge with at least 90s left',
                'A', 'Clear the challenge with at least 150s left')
        self.mock_result_screen(('Challenge Complete',), body, ())
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult(ToAOutcome.SUCCESS))
        # The ambiguous crest glyph and incomplete/duplicate objective lists
        # cannot be used to infer a result or a numeric star count.
        for incomplete in (body[:-2], body[:4] + body[2:4], ('A', 'A', 'A')):
            self.mock_result_screen(('Challenge Complete',), incomplete, ('Continue Challenge',))
            self.assertEqual(self.task.recognize_challenge_result(), ToAResult())
        self.task.click.assert_not_called()
        self.task.send_key.assert_not_called()

    def test_hazard_clear_three_distinct_timed_goals_not_star_score(self):
        body = ('Clear the challenge with at least 90s left',
                'Clear the challenge with at least 150s left',
                'Clear the challenge with at least 180s left')
        self.mock_result_screen(('Challenge Complete',), body, ())
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult(ToAOutcome.SUCCESS))
        self.task.click.assert_not_called()
        self.task.send_key.assert_not_called()

    def test_return_to_tower_will_not_click_continue_or_assume_a_retry(self):
        for heading, expected in (('Challenge Complete', ToAOutcome.SUCCESS),
                                  ('Challenge Failed', ToAOutcome.DEFEAT)):
            self.mock_result_screen((heading,), (), ('Return to Tower', 'Continue Challenge'))
            result, button = self.task._read_result_screen()
            self.assertEqual(result, ToAResult(expected))
            self.assertIsNone(button)
            self.task.click.assert_not_called()
        self.mock_result_screen(('Pause',), (), ('Return to Tower', 'Continue Challenge'))
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult())

    def test_result_does_not_accept_generic_score_or_missing_context(self):
        for confirmed, party, world in [(False, False, False), (True, True, False), (True, False, True)]:
            with self.subTest(confirmed=confirmed, party=party, world=world):
                self.mock_result_screen(('Challenge Complete',), ('Crests: 3/3',), ('Confirm Score',),
                                        confirmed=confirmed, party=party, world=world)
                self.assertEqual(self.task.recognize_challenge_result(), ToAResult())
                self.task._result_text.assert_not_called()
        for headers, controls in [
            (('Challenge Complete',), ()),
            (('Challenge Complete', 'Challenge Failed'), ('Rechallenge',)),
            (('Complete Challenge to earn rewards',), ('Confirm Score',)),
            (('Challenge Complete',), ('Overwrite the existing score?', 'Confirm Score')),
        ]:
            with self.subTest(headers=headers, controls=controls):
                self.mock_result_screen(headers, ('Crests: 3/3',), controls)
                self.assertEqual(self.task.recognize_challenge_result(), ToAResult())

    def test_failure_and_timeout_are_not_inferred_from_missing_hud_alone(self):
        for header, body, expired, expected in [
            ('Challenge Failed', (), False, ToAOutcome.DEFEAT),
            ('挑战失败', (), False, ToAOutcome.DEFEAT),
            ("Time's Up", (), False, ToAOutcome.TIMEOUT),
            ('Challenge Failed', ('Time Limit Exceeded',), False, ToAOutcome.TIMEOUT),
            ('Challenge Failed', (), True, ToAOutcome.TIMEOUT),
        ]:
            with self.subTest(header=header, body=body, expired=expired):
                self.mock_result_screen((header,), body, ('Rechallenge',))
                self.task._toa_timer_expired = expired
                self.assertEqual(self.task.recognize_challenge_result(), ToAResult(expected, retry_available=True))
        self.mock_result_screen((), (), ('Rechallenge',))
        self.task._toa_timer_expired = True
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult())

    def test_duplicate_rechallenge_buttons_are_not_clickable(self):
        self.mock_result_screen(('Challenge Failed',), (), ('Rechallenge', 'Rechallenge', 'Return'))
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult(ToAOutcome.DEFEAT))

    def test_unknown_stars_are_not_zero_on_completed_screen(self):
        self.mock_result_screen(('Challenge Complete',), ('3/3', 'New Record 12/12'), ('Confirm Score',))
        self.assertEqual(self.task.recognize_challenge_result(), ToAResult(ToAOutcome.SUCCESS, confirm_available=True))

    def test_result_wait_requires_two_matching_fresh_frames(self):
        one = ToAResult(ToAOutcome.SUCCESS, 1, confirm_available=True)
        two = ToAResult(ToAOutcome.SUCCESS, 2, confirm_available=True)
        self.task.recognize_challenge_result = Mock(side_effect=(ToAResult(), one, two, two))
        self.task.next_frame = Mock()

        def wait(predicate, **kwargs):
            for _ in range(4):
                if predicate():
                    return True
            return False
        self.task.wait_until = Mock(side_effect=wait)
        self.assertEqual(self.task._wait_for_result(), two)
        self.assertEqual(self.task.next_frame.call_count, 4)

    def test_result_wait_does_not_keep_stale_result_when_screen_changes(self):
        unknown_stars = ToAResult(ToAOutcome.SUCCESS, confirm_available=True)
        for states, expected in [
            ((unknown_stars, unknown_stars, unknown_stars), unknown_stars),
            ((unknown_stars, unknown_stars, ToAResult()), ToAResult()),
        ]:
            with self.subTest(states=states):
                self.task.recognize_challenge_result = Mock(side_effect=states)
                self.task.next_frame = Mock()

                def wait(predicate, **kwargs):
                    for _ in states:
                        if predicate():
                            return True
                    return False
                self.task.wait_until = Mock(side_effect=wait)
                self.assertEqual(self.task._wait_for_result(), expected)

    def test_same_team_confirmation_requires_explicit_safe_prompt(self):
        for texts, expected in [
            (('Use the same team?', 'Confirm'), True),
            (('是否使用当前队伍重新挑战？', '确认'), True),
            (('Confirm',), False),
            (('Do not use the same team', 'Confirm'), False),
            (('Use the same team?', 'Overwrite existing score?', 'Confirm'), False),
            (('Use the same team?', 'Confirm Score'), False),
            (('Use the same team?', 'Confirm', 'Confirm'), False),
        ]:
            with self.subTest(texts=texts):
                self.task._result_text = Mock(return_value=[SimpleNamespace(name=t) for t in texts])
                self.assertEqual(bool(self.task._same_team_confirm_button()), expected)

    def test_rechallenge_rechecks_result_before_click(self):
        expected = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        self.task.next_frame = Mock()
        self.task.click = Mock()
        self.task.wait_until = Mock()
        self.task._read_result_screen = Mock(return_value=(ToAResult(ToAOutcome.SUCCESS, 3, True), object()))
        self.assertFalse(self.task._rechallenge(expected))
        self.task.click.assert_not_called()
        self.task.wait_until.assert_not_called()
        self.assertEqual(self.task.retries_used, 0)

    def test_rechallenge_clicks_retry_and_same_team_once_then_verifies_arena(self):
        expected = ToAResult(ToAOutcome.TIMEOUT, retry_available=True)
        retry_box, confirm_box = object(), object()
        self.task._read_result_screen = Mock(return_value=(expected, retry_box))
        self.task.next_frame = Mock()
        self.task.click = Mock()
        self.task._world_visible = Mock(return_value=False)
        self.task.recognize_challenge_screen = Mock(side_effect=(
            ToAScreen.UNKNOWN, ToAScreen.UNKNOWN, ToAScreen.TOWER_ARENA_READY))
        self.task._same_team_confirm_button = Mock(return_value=confirm_box)

        def wait(predicate, **kwargs):
            for _ in range(3):
                if predicate():
                    return True
            return False
        self.task.wait_until = Mock(side_effect=wait)
        self.assertTrue(self.task._rechallenge(expected))
        self.assertEqual([c.args[0] for c in self.task.click.call_args_list], [retry_box, confirm_box])
        self.assertEqual(self.task.retries_used, 1)
        self.assertFalse(self.task._toa_attempt_confirmed)
        self.task._same_team_confirm_button.assert_called_once()

    def test_retry_does_not_start_from_generic_team_menu(self):
        expected = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        self.task._read_result_screen = Mock(return_value=(expected, object()))
        self.task.next_frame = Mock()
        self.task.click = Mock()
        self.task._world_visible = Mock(return_value=False)
        self.task.recognize_challenge_screen = Mock(return_value=ToAScreen.TEAM_SCREEN_UNVERIFIED)
        self.task._same_team_confirm_button = Mock()
        self.task.wait_until = Mock(side_effect=lambda predicate, **kwargs: predicate())
        self.assertFalse(self.task._rechallenge(expected))
        self.task.click.assert_called_once()
        self.task._same_team_confirm_button.assert_not_called()

    def prepare_retry_run(self, results):
        # Real run/attempt/rechallenge control flow, mocked game evidence.
        self.mock_run(states=(ToAScreen.TOWER_ARENA_READY,) * 25)
        self.task.recognize_challenge_screen = Mock(return_value=ToAScreen.TOWER_ARENA_READY)
        self.task._wait_for_result = Mock(side_effect=results)
        self.task._read_result_screen = Mock(side_effect=lambda: (self.task.last_result, object()))
        self.task._world_visible = Mock(return_value=False)
        self.task.wait_until = Mock(side_effect=lambda predicate, **kwargs: predicate())

    def test_three_retries_means_four_attempts_and_no_fifth(self):
        defeat = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        self.prepare_retry_run([defeat] * 4)
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.assertEqual(self.task.attempts_started, 4)
        self.assertEqual(self.task.retries_used, 3)
        self.assertEqual(self.task.send_key.call_count, 4)
        self.assertEqual(self.task.click.call_count, 3)
        self.assertEqual(self.task.reset_combat_state.call_count, 4)
        self.assertEqual(self.task.last_result, defeat)
        self.assertIn('retry limit reached', self.task.log_info.call_args.args[0])
        self.assertFalse(self.task._toa_attempt_confirmed)

    def test_fail_then_three_stars_stops_and_preserves_score(self):
        failed = ToAResult(ToAOutcome.TIMEOUT, retry_available=True)
        clear = ToAResult(ToAOutcome.SUCCESS, 3, retry_available=True, confirm_available=True)
        self.prepare_retry_run([failed, clear])
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.assertEqual(self.task.attempts_started, 2)
        self.assertEqual(self.task.retries_used, 1)
        self.assertEqual(self.task.best_stars, 3)
        self.assertEqual(self.task.last_result, clear)
        self.task.click.assert_called_once()
        self.assertIn('target achieved', self.task.log_info.call_args.args[0])

    def test_default_stops_below_target_and_unknown_stars(self):
        for stars in (2, None):
            with self.subTest(stars=stars):
                self.task.config['Retry Successful Clears Below Target Stars'] = False
                clear = ToAResult(ToAOutcome.SUCCESS, stars, True, True)
                self.prepare_retry_run([clear])
                with patch.object(WWOneTimeTask, 'run'):
                    self.task.run()
                self.task.click.assert_not_called()
                self.assertEqual(self.task.retries_used, 0)
                self.assertEqual(self.task.attempts_started, 1)

    def test_manual_start_stays_manual_for_retry(self):
        self.task.config['Automatically Start Challenge'] = False
        failed = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        self.prepare_retry_run([failed, ToAResult(ToAOutcome.SUCCESS, 3)])
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.task.send_key.assert_not_called()
        self.assertEqual(self.task._wait_for_challenge_start.call_count, 2)
        self.assertTrue(all(call.args == (False,) for call in self.task._wait_for_challenge_start.call_args_list))

    def test_opt_in_below_target_retries_then_stops_on_target(self):
        self.task.config['Retry Successful Clears Below Target Stars'] = True
        self.prepare_retry_run([ToAResult(ToAOutcome.SUCCESS, 2, True, True),
                                ToAResult(ToAOutcome.SUCCESS, 3, True, True)])
        with patch.object(WWOneTimeTask, 'run'):
            self.task.run()
        self.assertEqual(self.task.attempts_started, 2)
        self.task.click.assert_called_once()
        self.assertEqual(self.task.best_stars, 3)

    def test_zero_retry_budget_and_disabled_failure_retries(self):
        failed = ToAResult(ToAOutcome.DEFEAT, retry_available=True)
        for maximum, enabled in [(0, True), (3, False)]:
            with self.subTest(maximum=maximum, enabled=enabled):
                self.task.config['Maximum Retries'] = maximum
                self.task.config['Retry Failed Challenges'] = enabled
                self.prepare_retry_run([failed])
                with patch.object(WWOneTimeTask, 'run'):
                    self.task.run()
                self.task.click.assert_not_called()
                self.assertEqual(self.task.attempts_started, 1)

    def test_invalid_persisted_retry_count_stops_before_startup(self):
        self.task.config['Maximum Retries'] = 1000
        self.mock_run()
        with patch.object(WWOneTimeTask, 'run') as startup:
            self.task.run()
        startup.assert_not_called()
        self.task.send_key.assert_not_called()

    def test_result_during_combat_grace_stops_instead_of_sending_more_actions(self):
        self.mock_active_combat(remaining=None)
        self.task._toa_attempt_confirmed = True
        self.task.recognize_challenge_result = Mock(return_value=ToAResult(ToAOutcome.SUCCESS, 3))
        with patch('src.task.TowerOfAdversityTask.time.monotonic', return_value=101):
            self.assertFalse(self.task.do_check_in_combat(False))
        self.task.reset_to_false.assert_called_once_with(reason='Tower result screen visible')


if __name__ == '__main__':
    unittest.main()




