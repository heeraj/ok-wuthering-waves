import unittest
from unittest.mock import Mock, patch

from ok import TaskDisabledException
from src.char.BaseChar import BaseChar
from src.char.CharFactory import get_char_by_pos
from src.scene.WWScene import WWScene
from src.task.AutoCombatTask import AutoCombatTask
from src.task.adaptive_combat import (
    AdaptiveCombatSession, SCOPE_SETTING, SCOPE_OFF, SCOPE_BOSSES, SCOPE_ALL, SCOPE_ENDGAME, FARM_SETTING, StageContinuity)
from src.task.matrix_presets import MATRIX_SETTING, MATRIX_OFF, MATRIX_AUTO, MATRIX_OPTIONS, PRESETS
from src.task.toa_character_profiles import FACTORY_DEFAULTS
from src.task.toa_team_rotation import RotationIncomplete


class TestAutoCombatTask(unittest.TestCase):
    def setUp(self):
        self.scene = WWScene()
        self.executor = Mock(scene=self.scene, debug=False)
        self.task = AutoCombatTask(self.executor, None)
        self.task.tr = str
        self.task.scene = self.scene
        self.task.config = dict(self.task.default_config)
        self.task.char_config = {}
        self.task.warm_up_char_features = Mock()
        self.task.in_team_and_world = Mock(return_value=True)
        self.task.in_world = Mock(return_value=True)
        self.task.switch_healer = Mock()
        self.task.combat_end = Mock()

    def seed_combat(self):
        old_char = BaseChar(self.task, 0, char_name='old_team')
        old_char.is_current_char = True
        old_char.perform = Mock(side_effect=TaskDisabledException)
        self.task.chars = [old_char, None, None]
        self.task._in_combat = True
        self.task.in_liberation = True
        self.task.skip_combat_check = True
        self.task.cds = {'resonance': 12}
        self.task.freeze_durations = [(1, 2, 0.1)]
        self.scene.set_in_combat()
        return old_char

    def assert_combat_cleared(self):
        self.assertFalse(self.task._in_combat)
        self.assertFalse(self.task.in_liberation)
        self.assertFalse(self.task.skip_combat_check)
        self.assertFalse(self.task.in_sleep_check)
        self.assertEqual(self.task.chars, [None, None, None])
        self.assertEqual(self.task.cds, {})
        self.assertEqual(self.task.freeze_durations, [])
        self.assertFalse(self.scene.in_combat())

    def test_disable_during_rotation_cleans_up_and_propagates(self):
        old_char = self.seed_combat()

        with self.assertRaises(TaskDisabledException):
            self.task.run()

        old_char.perform.assert_called_once()
        self.assert_combat_cleared()
        self.task.combat_end.assert_not_called()
        self.task.switch_healer.assert_called_once()

    def test_disable_inside_combat_check_cleans_up_and_propagates(self):
        old_char = self.seed_combat()
        self.task.in_liberation = False
        self.scene.reset()
        self.task.check_f_break = Mock()
        self.task.on_combat_check = Mock(return_value=True)
        self.task.has_target = Mock(side_effect=TaskDisabledException)

        with self.assertRaises(TaskDisabledException):
            self.task.run()

        self.assert_combat_cleared()
        old_char.perform.assert_not_called()
        self.task.combat_end.assert_not_called()
        self.task.switch_healer.assert_not_called()

    def test_disable_between_runs_invalidates_chars_before_reentry(self):
        old_char = self.seed_combat()
        self.task._in_combat = False
        self.task.in_liberation = False
        self.task._enabled = True
        self.task.disable()
        self.task.enable()
        self.scene.reset()
        self.task.load_hotkey = Mock()
        self.task.in_team = Mock(return_value=(True, 0, 3))
        self.task.get_box_by_name = Mock()
        self.task.has_target = Mock(return_value=True)
        self.task.find_one = Mock(return_value=None)
        # Simulate an obscured portrait: no match must not revive an old char.
        self.task.find_best_match_in_box = Mock(return_value=None)
        recognized_chars = []

        def recognize(task, box, index, previous):
            self.assertIsNone(previous)
            char = get_char_by_pos(task, box, index, previous)
            char.perform = Mock(side_effect=TaskDisabledException)
            recognized_chars.append(char)
            return char

        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=recognize):
            with self.assertRaises(TaskDisabledException):
                self.task.run()

        self.assertEqual([char.char_name for char in recognized_chars], ['unknown'] * 3)
        old_char.perform.assert_not_called()
        recognized_chars[0].perform.assert_called_once()
        self.assert_combat_cleared()

    def test_leaving_world_invalidates_combat_and_chars(self):
        old_char = self.seed_combat()
        self.task.in_team_and_world.return_value = False

        self.assertFalse(self.task.run())

        self.assert_combat_cleared()
        old_char.perform.assert_not_called()
        self.task.switch_healer.assert_not_called()

    def test_normal_polling_preserves_character_cache(self):
        char = BaseChar(self.task, 0, char_name='same_team')
        self.task.chars = [char, None, None]
        self.task.in_combat = Mock(return_value=False)

        self.assertFalse(self.task.run())
        self.scene.reset()
        self.assertFalse(self.task.run())

        self.assertIs(self.task.chars[0], char)

    def seed_adaptive_party(self):
        self.task._in_combat = True
        self.task.chars = []
        for i, name in enumerate(('Jiyan', 'Mortefi', 'Verina')):
            char = Mock()
            char.name, char.index = name, i
            char.display_name = name
            char.char_type, _, char.buff_time = FACTORY_DEFAULTS[name]
            char.confidence = .95
            char.has_intro = False
            self.task.chars.append(char)
        self.task.in_team = Mock(return_value=(True, 1, 3))
        self.task.get_current_char = Mock(return_value=self.task.chars[1])
        self.task.in_combat = Mock(return_value=True)
        self.task.find_one = Mock(return_value=None)
        self.task.next_frame = Mock()
        self.task.is_boss = Mock(return_value=False)
        self.task.has_health_bar = Mock(return_value=False)
        self.task.get_abyss_remaining_time = Mock(return_value=None)
        self.task._read_only_enemy_evidence = Mock(return_value=True)
        self.task.log_info = Mock()

    def test_adaptive_dropdown_defaults_off_and_validates(self):
        self.assertEqual(self.task.config[SCOPE_SETTING], SCOPE_OFF)
        self.assertFalse(self.task.config[FARM_SETTING])
        for scope in (SCOPE_OFF, SCOPE_BOSSES, SCOPE_ALL, SCOPE_ENDGAME):
            self.assertIsNone(self.task.validate_config(SCOPE_SETTING, scope))
        self.assertTrue(self.task.validate_config(SCOPE_SETTING, 'unknown'))
        self.assertEqual(self.task.config[MATRIX_SETTING], MATRIX_OFF)
        for choice in MATRIX_OPTIONS:
            self.assertIsNone(self.task.validate_config(MATRIX_SETTING, choice))
        self.assertTrue(self.task.validate_config(MATRIX_SETTING, 'invalid preset'))

    def test_matrix_preset_applies_only_in_manual_endgame_scope(self):
        self.seed_adaptive_party()
        p = next(p for p in PRESETS if p.key == 'jiyan')
        char = self.task.chars[2]
        char.name = char.display_name = 'Baizhi'
        char.char_type, _, char.buff_time = FACTORY_DEFAULTS['Baizhi']
        self.task.info_set = Mock()
        self.task.config[MATRIX_SETTING] = MATRIX_AUTO
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        with patch.object(AdaptiveCombatSession, 'start_monitor'):
            self.assertTrue(self.task._begin_shared_rotation(self.task.config))
        self.task.info_set.assert_not_called()
        self.task._finish_shared_rotation()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        with patch.object(AdaptiveCombatSession, 'start_monitor'):
            self.assertTrue(self.task._begin_shared_rotation(self.task.config))
        self.assertEqual(self.task._shared_rotation_session.profile.order, p.order)
        self.task.info_set.assert_any_call('Matrix circuit', p.circuit)
        self.task._finish_shared_rotation()

    def test_boss_scope_does_not_arm_on_regular_world_enemy(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_BOSSES
        self.assertFalse(self.task._begin_shared_rotation(self.task.config))
        self.assertIsNone(self.task._shared_rotation_session)

    def test_world_boss_and_instance_scope_arms(self):
        for world, boss, boss_hp in ((True, True, False), (False, False, False),
                                     (True, False, True)):
            with self.subTest(world=world, boss=boss, boss_hp=boss_hp):
                self.seed_adaptive_party()
                self.task.in_world.return_value = world
                self.task.is_boss.return_value = boss
                self.task.has_health_bar.return_value = boss_hp
                self.task.boss_health_box = object() if boss_hp else None
                self.task.config[SCOPE_SETTING] = SCOPE_BOSSES
                self.task.use_liberation = False
                with patch.object(AdaptiveCombatSession, 'start_monitor'):
                    self.assertTrue(self.task._begin_shared_rotation(self.task.config))
                self.assertTrue(self.task.manual_defense_enabled())
                self.assertTrue(self.task.use_liberation)
                self.task._finish_shared_rotation()
                self.assertFalse(self.task.use_liberation)
                self.assertFalse(self.task.manual_defense_enabled())

    def test_all_combat_starts_without_forced_healer_then_cleans_up(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        def finish(session):
            self.assertIs(session.task, self.task)
            self.assertIs(self.task.get_current_char(), self.task.chars[1])
            self.task.in_combat.return_value = False
            self.task._in_combat = False
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', autospec=True, side_effect=finish):
            self.assertTrue(self.task.run())
        self.task.switch_healer.assert_called_once()  # existing post-combat behavior only
        self.task.combat_end.assert_called_once()
        self.assertIsNone(self.task._shared_rotation_session)

    def test_endgame_entry_retries_transient_missing_hud(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.in_team.side_effect = [(False, -1, 0), (True, 1, 3)]
        with patch.object(AdaptiveCombatSession, 'start_monitor'):
            self.assertTrue(self.task._begin_shared_rotation(self.task.config))
        self.assertEqual(self.task.next_frame.call_count, 2)
        self.task.switch_healer.assert_not_called()
        self.task._finish_shared_rotation()

    def test_endgame_unrecognized_roster_never_enters_native_loop(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.load_chars = Mock(return_value=True)
        with patch('src.task.BaseCombatTask.select_rotation', return_value=None), \
                patch.object(self.task, '_perform_combat_field') as perform:
            self.assertTrue(self.task.run())
        self.assertTrue(self.task._adaptive_suspended)
        self.task.switch_healer.assert_not_called()
        perform.assert_not_called()
        self.task.load_chars.assert_called_once()
        self.assertTrue(any('no generic swaps' in call.args[0]
                            for call in self.task.log_info.call_args_list))

    def test_off_scope_explicitly_logs_original_combat(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_OFF
        self.task.in_combat.side_effect = [True, False]
        with patch.object(self.task, '_perform_combat_field') as perform:
            self.assertTrue(self.task.run())
        perform.assert_called_once()
        self.task.log_info.assert_any_call('Original Auto Combat selected (adaptive scope=Off).')

    def test_native_switch_is_deferred_until_verified_handoff(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        with patch.object(AdaptiveCombatSession, 'start_monitor'):
            self.assertTrue(self.task._begin_shared_rotation(self.task.config))
        profile = self.task._shared_rotation_session.profile
        actor = self.task.chars[1]
        profile.actor = actor
        profile.native_running = True
        with patch.object(self.task, '_generic_switch_next_char') as switch:
            self.task.switch_next_char(actor, free_intro=True)
        switch.assert_not_called()
        self.assertTrue(profile.native_requested)
        profile.native_running = False
        self.task._finish_shared_rotation()

    def test_unsafe_adaptive_pause_does_not_restart_same_active_fight(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', side_effect=RotationIncomplete('protected')) as perform:
            self.assertTrue(self.task.run())
            self.assertFalse(self.task.run())
            perform.assert_called_once()
        self.assertTrue(self.task._adaptive_suspended)
        self.task.switch_healer.assert_not_called()
        self.task.combat_end.assert_not_called()
        self.task._read_only_enemy_evidence.return_value = False
        self.task._adaptive_suspended_at -= 10
        self.assertFalse(self.task.run())
        self.assertFalse(self.task._adaptive_suspended)
        self.task.combat_end.assert_called_once()

    def test_timed_stage_continues_across_two_enemy_waves(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        self.task.get_abyss_remaining_time.return_value = 150
        self.task.sleep = Mock()
        sessions = []
        def perform(session):
            sessions.append(session)
            self.task.in_combat.return_value = False
            self.task._in_combat = False
        def wait_next_wave(stage):
            if len(sessions) == 1:
                self.assertTrue(stage.can_wait())
                self.task._in_combat = True
                self.task.in_combat.return_value = True
                return True
            return False
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', autospec=True, side_effect=perform), \
                patch.object(self.task, '_wait_timed_stage', side_effect=wait_next_wave):
            self.assertTrue(self.task.run())
        self.assertEqual(len(sessions), 2)
        self.assertIsNot(sessions[0], sessions[1])
        self.task.combat_end.assert_called_once()
        self.task.switch_healer.assert_not_called()

    def test_manual_endgame_gap_with_no_timer_rechecks_new_enemy_without_actions(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.sleep = Mock()
        self.task._read_only_enemy_evidence.side_effect = [False, True]
        stage = StageContinuity(manual_entry=True)
        with patch.object(self.task, 'middle_click') as click, \
                patch.object(self.task, 'send_key') as key:
            self.assertTrue(self.task._wait_timed_stage(stage))
            click.assert_not_called()
            key.assert_not_called()
        self.assertIsNone(stage.first_seen)
        self.assertEqual(self.task._read_only_enemy_evidence.call_count, 2)

    def test_manual_endgame_scope_arms_with_world_hud_and_no_timer(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.in_world.return_value = True
        def finish(session):
            self.assertEqual(session.scope, SCOPE_ENDGAME)
            self.assertTrue(session.stage.manual_entry)
            self.task._in_combat = False
            self.task.in_combat.return_value = False
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', autospec=True, side_effect=finish) as perform, \
                patch.object(self.task, '_wait_timed_stage', return_value=False):
            self.assertTrue(self.task.run())
        perform.assert_called_once()
        self.task.switch_healer.assert_not_called()
        self.task.combat_end.assert_called_once()

    def test_manual_endgame_two_rooms_without_timer_reselects_party(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.sleep = Mock()
        sessions = []
        def perform(session):
            sessions.append(session)
            self.task._in_combat = False
            self.task.in_combat.return_value = False
        original_wait = self.task._wait_timed_stage
        def wait_for_room(stage):
            if len(sessions) == 2:
                return False
            self.assertIsNone(stage.first_seen)
            def new_enemy():
                # A new room can bring a new lineup, e.g. a Matrix team.
                self.task.chars[0].name = 'Augusta'
                self.task.chars[0].display_name = 'Augusta'
                self.task._in_combat = True
                self.task.in_combat.return_value = True
                return True
            self.task._read_only_enemy_evidence.side_effect = new_enemy
            return original_wait(stage)
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', autospec=True, side_effect=perform), \
                patch.object(self.task, '_wait_timed_stage', side_effect=wait_for_room):
            self.assertTrue(self.task.run())
        self.assertEqual(len(sessions), 2)
        self.assertNotEqual(sessions[0].signature, sessions[1].signature)
        self.task.switch_healer.assert_not_called()

    def test_manual_endgame_scope_does_not_affect_on_demand_tasks(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ENDGAME
        self.task.config[FARM_SETTING] = True
        self.task.get_task_by_class = Mock(return_value=self.task)
        self.assertIsNone(self.task._adaptive_on_demand_config())

    def test_disable_cleans_up_adaptive_session(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', side_effect=TaskDisabledException):
            with self.assertRaises(TaskDisabledException):
                self.task.run()
        self.assertIsNone(self.task._shared_rotation_session)
        self.assert_combat_cleared()
        self.task.switch_healer.assert_not_called()

    def test_on_demand_combat_requires_second_opt_in(self):
        self.seed_adaptive_party()
        self.task.config[SCOPE_SETTING] = SCOPE_ALL
        self.task.get_task_by_class = Mock(return_value=self.task)
        self.assertIsNone(self.task._adaptive_on_demand_config())
        self.task.config[FARM_SETTING] = True
        self.assertIs(self.task._adaptive_on_demand_config(), self.task.config)
        self.task.wait_combat = Mock(return_value=True)
        self.task.wait_in_team_and_world = Mock()
        def finish(session):
            self.task.in_combat.return_value = False
            self.task._in_combat = False
        with patch.object(AdaptiveCombatSession, 'start_monitor'), \
                patch.object(AdaptiveCombatSession, 'perform', autospec=True, side_effect=finish) as perform:
            self.assertTrue(self.task.combat_once())
            perform.assert_called_once()
        self.task.switch_healer.assert_called_once()
        self.assertIsNone(self.task._shared_rotation_session)

    def test_sleep_restores_skip_flag_after_disable(self):
        char = BaseChar(self.task, 0)
        for previous in (False, True):
            for check_combat in (False, True):
                with self.subTest(previous=previous, check_combat=check_combat):
                    self.task.skip_combat_check = previous

                    def interrupt_sleep(seconds):
                        self.assertEqual(self.task.skip_combat_check, previous or not check_combat)
                        raise TaskDisabledException()

                    self.task.sleep = interrupt_sleep
                    with self.assertRaises(TaskDisabledException):
                        char.sleep(0.1, check_combat=check_combat)
                    self.assertEqual(self.task.skip_combat_check, previous)

    def test_nested_sleep_keeps_outer_combat_check_suppressed(self):
        char = BaseChar(self.task, 0)
        flags = []

        def sleep(seconds):
            flags.append(self.task.skip_combat_check)
            if seconds == 1:
                char.sleep(0.1)
                flags.append(self.task.skip_combat_check)

        self.task.sleep = sleep
        char.sleep(1, check_combat=False)

        self.assertEqual(flags, [True, True, True])
        self.assertFalse(self.task.skip_combat_check)


if __name__ == '__main__':
    unittest.main()
