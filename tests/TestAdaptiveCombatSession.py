"""Headless tests for shared, already-entered combat sessions."""
import time
import unittest
from unittest.mock import Mock, patch

from src.task.adaptive_combat import (
    AdaptiveCombatSession, SCOPE_OFF, SCOPE_BOSSES, SCOPE_ALL, SCOPE_ENDGAME,
    scope_applies, select_rotation, StageContinuity,
)
from src.task.toa_adaptive_rotation import AdaptiveTeamRotation
from src.task.toa_character_profiles import FACTORY_DEFAULTS
from src.task.toa_guided_rotation import CARLOTTA_PROFILE, CARTETHYIA_PROFILE
from src.task.toa_team_rotation import AugustaTeamRotation, RotationIncomplete
from src.task.toa_manual_defense import DefenseInputs
from src.task.toa_universal_rotation import UniversalTeamRotation


def task_with(*names, active=0):
    task = Mock()
    task._in_combat = True
    task.in_combat.return_value = True
    task.in_team.return_value = (True, active, len(names))
    task.find_one.return_value = None
    task.find_feature.return_value = None
    task.use_liberation = False
    task.esc_count = 0
    task.info = {}
    task.key_config = {}
    task.config = {'Auto Target': False}
    task.get_current_con.return_value = 1
    task.chars = []
    for i, name in enumerate(names):
        c = Mock()
        c.name, c.index = name, i
        c.display_name = name
        c.char_type, _, c.buff_time = FACTORY_DEFAULTS.get(name, ('MainDps', None, 14))
        c.confidence = .95
        c.has_intro = False
        c.get_switch_priority.return_value = 200
        c.healer_full_con_switch_locked.return_value = False
        c.click_echo.return_value = True
        c.last_res = c.last_liberation = c.last_echo = -1
        task.chars.append(c)
    task.get_current_char.return_value = task.chars[active]
    task._rotation_ready.return_value = True
    return task


class TestAdaptiveCombatScope(unittest.TestCase):
    def test_off_defaults_and_unknown_setting(self):
        for world, boss in ((True, True), (False, True), (True, False), (False, False)):
            for scope in (SCOPE_OFF, None, 'invalid'):
                self.assertFalse(scope_applies(scope, in_world=world, boss=boss))
            self.assertTrue(scope_applies(SCOPE_ALL, in_world=world, boss=boss))

    def test_boss_scope_keeps_small_world_fights_fast(self):
        self.assertFalse(scope_applies(SCOPE_BOSSES, in_world=True, boss=False))
        self.assertTrue(scope_applies(SCOPE_BOSSES, in_world=True, boss=True))
        self.assertTrue(scope_applies(SCOPE_BOSSES, in_world=False, boss=False))

    def test_manual_endgame_does_not_depend_on_world_or_boss_hud(self):
        for world in (True, False):
            for boss in (True, False):
                self.assertTrue(scope_applies(SCOPE_ENDGAME, in_world=world, boss=boss))

    def test_dedicated_profiles_do_not_replay_tower_openers(self):
        task = task_with('Augusta', 'Iuno', 'ShoreKeeper', active=1)
        profile = select_rotation(task)
        self.assertIsInstance(profile, AugustaTeamRotation)
        self.assertFalse(profile.opener_pending)
        task = task_with('Carlotta', 'Mornye', 'Zhezhi', active=1)
        profile = select_rotation(task)
        self.assertIsInstance(profile, AdaptiveTeamRotation)
        self.assertEqual(profile.profile, CARLOTTA_PROFILE)
        self.assertFalse(profile.opener_pending)

    def test_rover_specific_profile_only_when_element_known(self):
        task = task_with('Cartethyia', 'Rover')
        self.assertIsInstance(select_rotation(task), UniversalTeamRotation)
        task.chars[1].display_name = 'Rover: Havoc'
        self.assertIsInstance(select_rotation(task), UniversalTeamRotation)
        task.chars[1].display_name = 'Rover: Aero'
        self.assertEqual(select_rotation(task).profile, CARTETHYIA_PROFILE)

    def test_unknown_or_duplicate_party_never_arms_adaptive(self):
        for names in (('BaseChar', 'Verina'), ('Verina', 'Verina')):
            self.assertIsNone(select_rotation(task_with(*names)))
        self.assertIsInstance(select_rotation(task_with('Jiyan', 'Mortefi', 'Verina')),
                              UniversalTeamRotation)


class TestStageContinuity(unittest.TestCase):
    def test_timed_challenge_selects_adaptive_even_with_world_icon(self):
        self.assertTrue(scope_applies(SCOPE_BOSSES, in_world=True, boss=False, timed=True))

    def test_wave_gap_can_wait_without_inventing_a_timer(self):
        stage = StageContinuity()
        self.assertFalse(stage.can_wait(100))
        stage.observe(180, True, 100)
        self.assertTrue(stage.can_wait(103))
        stage.observe(None, False, 104)
        self.assertTrue(stage.can_wait(105))
        self.assertFalse(stage.can_wait(107))
        stage.observe(173, True, 108)
        self.assertTrue(stage.can_wait(109))

    def test_manual_endgame_gap_without_timer_is_bounded_and_not_extended(self):
        stage = StageContinuity(manual_entry=True)
        self.assertTrue(stage.can_bridge_active_field())
        self.assertFalse(stage.can_wait_for_enemy(100))
        stage.begin_gap(100)
        self.assertTrue(stage.can_wait_for_enemy(109))
        stage.begin_gap(109)
        self.assertFalse(stage.can_wait_for_enemy(112))
        stage.clear_gap()
        self.assertFalse(stage.can_wait_for_enemy(113))
        stage.begin_gap(114)
        self.assertTrue(stage.can_wait_for_enemy(115))
        self.assertIsNone(stage.first_seen)

    def test_manual_endgame_cannot_wait_after_verified_timer_expiry(self):
        stage = StageContinuity(manual_entry=True)
        stage.observe(9, True, 100)
        stage.begin_gap(101)
        stage.observe(0, True, 102)
        stage.observe(0, True, 103)
        self.assertTrue(stage.ended)
        self.assertFalse(stage.can_wait_for_enemy(104))
        self.assertFalse(stage.can_bridge_active_field())

    def test_normal_scope_never_waits_without_timer(self):
        stage = StageContinuity()
        stage.begin_gap(100)
        self.assertFalse(stage.can_wait_for_enemy(101))
        self.assertFalse(stage.can_bridge_active_field())

    def test_frozen_and_hidden_party_evidence_expires(self):
        stage = StageContinuity()
        stage.observe(150, True, 100)
        stage.observe(150, True, 119)
        self.assertFalse(stage.can_wait(121))
        stage.observe(149, False, 122)
        self.assertFalse(stage.can_wait(122))

    def test_two_zero_reads_required_and_normal_zero_ignored(self):
        stage = StageContinuity()
        stage.observe(0, True, 100)
        self.assertFalse(stage.ended)
        stage.observe(85, True, 101)
        stage.observe(0, True, 102)
        self.assertFalse(stage.ended)
        stage.observe(84, True, 103)
        stage.observe(0, True, 104)
        self.assertFalse(stage.ended)
        stage.observe(0, True, 104.5)
        self.assertTrue(stage.ended)
        self.assertFalse(stage.can_wait(105))


class TestAdaptiveCombatSession(unittest.TestCase):
    def fixture(self):
        task = task_with('Jiyan', 'Mortefi', 'Verina', active=1)
        profile = select_rotation(task)
        session = AdaptiveCombatSession(task, profile, SCOPE_ALL)
        task._shared_rotation_session = session
        return task, profile, session

    def test_start_uses_current_actor_and_restores_liberation_setting(self):
        task, profile, session = self.fixture()
        with patch.object(session, 'start_monitor'), patch.object(profile, 'perform') as perform:
            session.start()
            self.assertTrue(task.use_liberation)
            self.assertEqual(task.esc_count, 1)
            session.perform()
            perform.assert_called_once_with(task.chars[1])
            task.send_key.assert_not_called()
        session.close()
        self.assertFalse(task.use_liberation)
        self.assertEqual(task.esc_count, 0)

    def test_no_timer_or_world_gate_required(self):
        task, _, session = self.fixture()
        self.assertTrue(session.ready())
        task.get_abyss_remaining_time.assert_not_called()
        task.in_world.assert_not_called()

    def test_end_roster_loss_and_revive_stop_actions(self):
        task, profile, session = self.fixture()
        with patch.object(profile, 'perform') as perform:
            task._in_combat = False
            with self.assertRaises(RotationIncomplete):
                session.perform()
            task._in_combat = True
            task.chars[2].name = 'Baizhi'
            with self.assertRaises(RotationIncomplete):
                session.perform()
            task.chars[2].name = 'Verina'
            task.find_one.return_value = True
            with self.assertRaises(RotationIncomplete):
                session.perform()
            perform.assert_not_called()

    def test_party_hud_flicker_reacquires_without_input(self):
        task, _, session = self.fixture()
        task.in_team.side_effect = [(False, -1, 0), (True, 1, 3)]
        self.assertTrue(session.ready(guided_wait=True))
        task.send_key.assert_not_called()
        task.click.assert_not_called()

    def test_actual_manual_slot_not_matching_cache_never_attacks(self):
        task, profile, session = self.fixture()
        task.in_team.return_value = True, 0, 3
        with patch.object(profile, 'perform') as perform:
            with self.assertRaises(RotationIncomplete):
                session.perform()
            perform.assert_not_called()

    def test_recovery_returns_to_same_field_without_reset(self):
        task, profile, session = self.fixture()
        with patch.object(profile, 'perform', side_effect=RotationIncomplete('missed skill')), \
                patch.object(profile, 'recover', return_value=True) as recover:
            session.perform()
        recover.assert_called_once_with(task.chars[1])
        self.assertFalse(session.degraded)

    def test_verified_safe_failure_falls_back_once_for_entire_fight(self):
        task, profile, session = self.fixture()
        with patch.object(profile, 'perform', side_effect=RotationIncomplete('stalled')), \
                patch.object(profile, 'recover', return_value=False), \
                patch.object(profile, 'protected_for_fallback', return_value=False):
            session.perform()
        self.assertTrue(session.degraded)
        self.assertIsNone(session.active_profile)
        session.perform()
        task.chars[1].perform.assert_called_once()
        task.chars[2].name = 'Baizhi'
        with self.assertRaises(RotationIncomplete):
            session.perform()
        task.chars[1].perform.assert_called_once()

    def test_manual_endgame_stall_keeps_profile_and_resumes_same_field(self):
        task = task_with('Carlotta', 'Zhezhi', 'Douling', active=1)
        profile = select_rotation(task)
        session = AdaptiveCombatSession(task, profile, SCOPE_ENDGAME)
        char = task.chars[1]
        profile.actor = char
        with patch.object(profile, 'perform', side_effect=RotationIncomplete('stalled')) as perform, \
                patch.object(profile, 'recover', return_value=False) as recover, \
                patch.object(profile, 'guarded_recovery_step') as guarded:
            session.perform()
            session.perform()
        self.assertEqual(perform.call_count, 1)
        self.assertEqual(recover.call_count, 2)
        self.assertEqual(guarded.call_count, 2)
        self.assertIs(session.active_profile, profile)
        self.assertFalse(session.degraded)
        char.perform.assert_not_called()

    def test_short_hud_gap_resumes_carlotta_burst_without_reset(self):
        task = task_with('Carlotta', 'Zhezhi', 'Douling')
        previous = AdaptiveCombatSession(task, select_rotation(task), SCOPE_ENDGAME)
        char = task.chars[0]
        previous.profile._start_field(char, wait_intro=False)
        previous.profile.lib_count = 1
        previous.profile.carlotta_burst_requests = 9
        previous.profile.carlotta_burst_started = time.monotonic()
        resumed = AdaptiveCombatSession(task, select_rotation(task), SCOPE_ENDGAME)
        self.assertTrue(resumed.resume_interrupted_field(previous))
        self.assertIs(resumed.profile, previous.profile)
        self.assertEqual(resumed.profile.carlotta_burst_requests, 9)
        self.assertEqual(resumed.profile.lib_count, 1)
        with patch.object(resumed.profile, 'recover', return_value=True) as recover, \
                patch.object(resumed.profile, 'perform') as perform:
            resumed.perform()
        recover.assert_called_once_with(char)
        perform.assert_not_called()

    def test_hud_gap_with_manual_swap_discards_old_field(self):
        task = task_with('Carlotta', 'Zhezhi', 'Douling')
        previous = AdaptiveCombatSession(task, select_rotation(task), SCOPE_ENDGAME)
        previous.profile._start_field(task.chars[0], wait_intro=False)
        task.in_team.return_value = True, 2, 3
        task.get_current_char.return_value = task.chars[2]
        resumed = AdaptiveCombatSession(task, select_rotation(task), SCOPE_ENDGAME)
        self.assertFalse(resumed.resume_interrupted_field(previous))
        self.assertIsNone(resumed.recovering_actor)

    def test_strict_universal_does_not_skip_planned_recipient(self):
        task = task_with('Jiyan', 'Mortefi', 'Verina')
        profile = select_rotation(task)
        session = AdaptiveCombatSession(task, profile, SCOPE_ENDGAME)
        current = task.chars[0]
        name = profile.order[(profile.order.index(current.name) + 1) % len(profile.order)]
        target = next(c for c in task.chars if c.name == name)
        target.get_switch_priority.return_value = 0
        self.assertIs(profile._pick_target(current), current)
        target.get_switch_priority.return_value = 200
        self.assertIs(profile._pick_target(current), target)

    def test_protected_phase_never_falls_back_blindly(self):
        task, profile, session = self.fixture()
        with patch.object(profile, 'perform', side_effect=RotationIncomplete('stalled')), \
                patch.object(profile, 'recover', return_value=False), \
                patch.object(profile, 'protected_for_fallback', return_value=True):
            with self.assertRaisesRegex(RotationIncomplete, 'protected phase'):
                session.perform()
        self.assertFalse(session.degraded)
        task.chars[1].perform.assert_not_called()

    def test_switch_does_not_force_intro_and_checks_full_ring_twice(self):
        task, profile, session = self.fixture()
        actor, recipient = task.chars[1], task.chars[0]
        with patch.object(profile, 'prepare_handoff'), patch.object(profile, 'next_target', return_value=recipient):
            task.get_current_con.side_effect = [1, .7]
            with self.assertRaisesRegex(RotationIncomplete, 'not confirmed'):
                session.prepare_switch(actor)
            self.assertIsNone(session.target)
            task.get_current_con.side_effect = None
            task.get_current_con.return_value = 1
            session.prepare_switch(actor)
        self.assertIs(session.choose_target(actor, True), recipient)
        with self.assertRaises(RotationIncomplete):
            session.choose_target(actor, False)
        with self.assertRaises(RotationIncomplete):
            session.finish_switch()
        task.get_current_char.return_value = recipient
        recipient.has_intro = True
        session.finish_switch()
        session.clear_switch()
        self.assertIsNone(session.target)

    def test_locked_recipient_and_switch_timeout(self):
        task, profile, session = self.fixture()
        actor, recipient = task.chars[1], task.chars[0]
        recipient.get_switch_priority.return_value = 0
        with patch.object(profile, 'prepare_handoff'), patch.object(profile, 'next_target', return_value=recipient):
            with self.assertRaisesRegex(RotationIncomplete, 'locked'):
                session.prepare_switch(actor)
        session.source, session.target = actor, recipient
        with self.assertRaises(RotationIncomplete):
            session.transition_ready(actor, recipient, True, time.time() - 20)

    def test_switch_hud_loss_wait_and_unexpected_slot_refused(self):
        task, _, session = self.fixture()
        actor, recipient = task.chars[1], task.chars[0]
        session.source, session.target = actor, recipient
        task.in_team.return_value = False, -1, 0
        self.assertFalse(session.transition_ready(actor, recipient, True, time.time()))
        task.in_team.return_value = True, 2, 3
        with self.assertRaisesRegex(RotationIncomplete, 'unexpected slot'):
            session.transition_ready(actor, recipient, True, time.time())

    def test_dodge_telemetry_is_only_input_counts(self):
        task, _, session = self.fixture()
        monitor = Mock()
        monitor.drain.return_value = (DefenseInputs(2, 3), False)
        with patch('src.task.adaptive_combat.ManualDefenseMonitor.for_interaction',
                   return_value=(monitor, '')):
            session.start()
        session.close()
        monitor.start.assert_called_once()
        monitor.stop.assert_called_once()
        self.assertEqual(task.info['Manual Dodge Inputs'], 2)
        self.assertEqual(task.info['Manual Attack / Parry Inputs'], 3)
        task.send_key.assert_not_called()
        task.click.assert_not_called()


class TestMatrixPresets(unittest.TestCase):
    def test_main_plan_vigor_and_factory_coverage(self):
        from collections import Counter
        from src.task.matrix_presets import PRESETS, EXTRA_VIGOR, MATRIX_OPTIONS
        normal = [p for p in PRESETS if not p.alternate]
        counts = Counter(c for p in normal for c in p.order)
        self.assertEqual(len(normal), 12)
        self.assertEqual(sum(counts.values()), 36)
        self.assertEqual({c for c, n in counts.items() if n == 2}, EXTRA_VIGOR)
        self.assertTrue(all(n <= (2 if c in EXTRA_VIGOR else 1)
                            for c, n in counts.items()))
        self.assertTrue(set(counts) <= FACTORY_DEFAULTS.keys())
        self.assertEqual(len(MATRIX_OPTIONS), len(set(MATRIX_OPTIONS)))
        for p in PRESETS:
            self.assertEqual(len(set(p.order)), 3)
            self.assertTrue(set(p.order) <= FACTORY_DEFAULTS.keys())

    def test_all_matrix_presets_match_any_slot_order_and_preserve_order(self):
        from src.task.matrix_presets import PRESETS, MATRIX_AUTO
        for p in PRESETS:
            with self.subTest(preset=p.key):
                task = task_with(*reversed(p.order))
                for char in task.chars:
                    if char.name == 'Rover':
                        char.display_name = 'Rover: Aero'
                profile = select_rotation(task, matrix_choice=MATRIX_AUTO)
                self.assertIsNotNone(profile)
                self.assertEqual(getattr(profile, 'order', ('ShoreKeeper', 'Iuno', 'Augusta')), p.order)
                task.info_set.assert_any_call('Matrix circuit', p.circuit)
                task.info_set.assert_any_call('Matrix advice', p.note)
                if p.key == 'augusta':
                    self.assertIsInstance(profile, AugustaTeamRotation)
                elif p.key in ('cartethyia', 'carlotta'):
                    self.assertIsInstance(profile, AdaptiveTeamRotation)
                    self.assertNotIsInstance(profile, UniversalTeamRotation)
                else:
                    self.assertIsInstance(profile, UniversalTeamRotation)

    def test_named_mismatch_uses_equipped_team_not_requested_characters(self):
        from src.task.matrix_presets import PRESETS
        aemeath = next(p for p in PRESETS if p.key == 'aemeath')
        task = task_with('Jiyan', 'Mortefi', 'Baizhi')
        profile = select_rotation(task, matrix_choice=aemeath.label)
        self.assertEqual(profile.order, ('Baizhi', 'Mortefi', 'Jiyan'))
        self.assertIn('does not match', str(task.log_info.call_args_list))

    def test_unmatched_and_rover_wrong_form_use_original_matching(self):
        from src.task.matrix_presets import PRESETS, MATRIX_AUTO, MATRIX_OFF
        cart = next(p for p in PRESETS if p.key == 'cartethyia')
        task = task_with('Cartethyia', 'Rover', 'Baizhi')
        for form in ('Rover', 'Rover: Havoc'):
            task.chars[1].display_name = form
            actual = select_rotation(task, matrix_choice=cart.label)
            self.assertIsInstance(actual, UniversalTeamRotation)
        task = task_with('Xiangliyao', 'Yinlin', 'Verina')
        ordinary = select_rotation(task, matrix_choice=MATRIX_OFF)
        actual = select_rotation(task, matrix_choice=MATRIX_AUTO)
        self.assertEqual(actual.order, ordinary.order)
        self.assertIn('No Matrix preset matches', str(task.log_info.call_args_list))

    def test_universal_override_rejects_wrong_names(self):
        task = task_with('Jiyan', 'Mortefi', 'Baizhi')
        with self.assertRaises(RotationIncomplete):
            UniversalTeamRotation(task, order=('Jiyan', 'Mortefi', 'Verina'))


if __name__ == '__main__':
    unittest.main()
