import unittest
from itertools import permutations
from types import SimpleNamespace
from unittest.mock import Mock

from src.task.adaptive_combat import AdaptiveCombatSession, StageContinuity, SCOPE_ENDGAME
from src.task.toa_character_profiles import FACTORY_DEFAULTS, PHROLOVA_TRIO, plan_party
from src.task.toa_universal_rotation import UniversalTeamRotation
from src.task.toa_team_rotation import RotationIncomplete


def actor(name, index):
    return SimpleNamespace(name=name, index=index, char_type=FACTORY_DEFAULTS[name][0],
                           confidence=.9, last_liberation=-1, last_switch_in_time=-1,
                           time_elapsed_accounting_for_freeze=Mock(return_value=3),
                           has_intro=False, has_sub_dps_intro=False, is_current_char=index == 0,
                           get_switch_priority=Mock(return_value=100))


class TestPhrolovaMaestro(unittest.TestCase):
    def setUp(self):
        self.phro, self.roccia, self.canta = [actor(n, i) for i, n in enumerate(PHROLOVA_TRIO)]
        self.phro.last_liberation = 100
        self.stage = Mock(spec=StageContinuity)
        self.stage.can_bridge_active_field.return_value = True
        self.stage.ended = False
        self.task = SimpleNamespace(chars=[self.phro, self.roccia, self.canta], _in_combat=True,
                                    _adaptive_stage=self.stage, use_liberation=True, esc_count=0,
                                    log_info=Mock(), next_frame=Mock(), in_team=Mock(return_value=(True, 0, 3)),
                                    find_one=Mock(return_value=None), _generic_switch_next_char=Mock(),
                                    get_current_char=Mock(return_value=self.phro), in_combat=Mock(return_value=True))
        self.profile = UniversalTeamRotation(self.task)
        self.session = AdaptiveCombatSession(self.task, self.profile, SCOPE_ENDGAME)
        self.task._shared_rotation_session = self.session

    def test_fixed_order_all_slot_permutations(self):
        for names in permutations(PHROLOVA_TRIO):
            self.assertEqual(plan_party([actor(n, i) for i, n in enumerate(names)]).order, PHROLOVA_TRIO)

    def test_maestro_avoids_replaying_native_handler(self):
        self.profile._guard = Mock()
        self.profile._con = Mock(return_value=.89)
        self.profile._general_handoff = Mock(return_value=False)
        self.profile._basic = Mock()
        self.profile._native_pass = Mock()
        self.session.phrolova_maestro_handoff = Mock()
        import time
        self.assertTrue(self.profile._run_general(self.phro, 4, time.monotonic()+10))
        self.profile._basic.assert_not_called()
        self.profile._native_pass.assert_not_called()
        self.session.phrolova_maestro_handoff.assert_called_once_with(self.phro)

    def test_partial_tower_handoff_requests_no_attack(self):
        self.task._shared_rotation_session = None
        self.task._toa_team_rotation = self.profile
        self.profile.actor = self.phro
        self.profile._general_handoff = Mock(return_value=False)
        self.profile._basic = Mock()
        def swap(char, target):
            self.assertIs(char, self.phro)
            self.assertIs(target, self.roccia)
            self.assertIs(self.profile.next_target(char, False), target)
            self.assertIs(self.profile.next_target(char, True), target)
        self.task.phrolova_maestro_handoff = Mock(side_effect=swap)
        self.assertTrue(self.profile._maestro_handoff(self.phro))
        self.profile._basic.assert_not_called()
        self.task.phrolova_maestro_handoff.assert_called_once_with(self.phro, self.roccia)
        self.assertIsNone(self.profile._maestro_partial_target)

    def test_maestro_recovery_waits_without_attacking(self):
        self.profile._general_actor = self.phro
        self.profile._guard = Mock()
        self.profile._maestro_handoff = Mock(return_value=False)
        self.profile._basic = Mock()
        self.phro.sleep = Mock()
        self.profile.guarded_recovery_step(self.phro)
        self.profile._basic.assert_not_called()
        self.phro.sleep.assert_called_once_with(.15, check_combat=False)

    def test_full_concerto_no_degraded_swap(self):
        self.profile._general_handoff = Mock(return_value=True)
        self.profile._basic = Mock()
        self.session.phrolova_maestro_handoff = Mock()
        self.assertTrue(self.profile._maestro_handoff(self.phro))
        self.profile._basic.assert_not_called()
        self.session.phrolova_maestro_handoff.assert_not_called()

    def test_full_concerto_before_maestro_does_not_complete_opener(self):
        self.phro.last_liberation = -1
        self.profile._guard = Mock()
        self.profile._con = Mock(return_value=1)
        self.profile._protected_burst = Mock(return_value=False)
        self.profile._pick_target = Mock(return_value=self.roccia)
        self.phro.switch_next_char = Mock()
        self.assertFalse(self.profile._general_handoff(self.phro))
        self.phro.switch_next_char.assert_not_called()

    def test_cantarella_needs_drain_checkpoint_before_normal_handoff(self):
        self.profile._guard = Mock()
        self.profile._con = Mock(return_value=1)
        self.profile._protected_burst = Mock(return_value=False)
        self.profile._pick_target = Mock(return_value=self.phro)
        self.profile._general_markers = {'last_perception_drain': -1}
        self.profile._support_echo_attempted = True
        self.canta.last_perception_drain = -1
        self.canta.switch_next_char = Mock()
        self.assertFalse(self.profile._general_handoff(self.canta))
        self.canta.switch_next_char.assert_not_called()
        self.canta.last_perception_drain = 101
        self.assertTrue(self.profile._general_handoff(self.canta))
        self.canta.switch_next_char.assert_called_once()

    def test_maestro_not_assumed_after_return_or_expiration(self):
        self.assertTrue(self.profile.maestro_control(self.phro))
        self.phro.last_switch_in_time = 101
        self.assertFalse(self.profile.maestro_control(self.phro))
        self.phro.last_switch_in_time = 99
        self.phro.time_elapsed_accounting_for_freeze.return_value = 24
        self.assertFalse(self.profile.maestro_control(self.phro))
        self.phro.time_elapsed_accounting_for_freeze.return_value = 1
        self.phro.task = SimpleNamespace(combat_start=101)
        self.assertFalse(self.profile.maestro_control(self.phro))

    def test_planned_partial_swap_does_not_invent_intro(self):
        self.session.current = Mock(return_value=self.phro)
        def switch(char):
            self.assertIs(char, self.phro)
            self.assertIs(self.session.choose_target(char, False), self.roccia)
            self.task.get_current_char.return_value = self.roccia
        self.task._generic_switch_next_char.side_effect = switch
        self.session.phrolova_maestro_handoff(self.phro)
        self.assertFalse(self.roccia.has_intro)
        self.assertFalse(self.session.partial_maestro_handoff)
        self.assertIsNone(self.session.target)
        with self.assertRaises(RotationIncomplete):
            self.session.choose_target(self.phro, False)

    def test_manual_slot_keeps_character_objects_and_order(self):
        self.task.in_team.return_value = (True, 1, 3)
        self.assertTrue(self.session.adopt_maestro_manual_slot(self.phro, 1))
        self.assertIs(self.task.chars[0], self.phro)
        self.assertEqual(self.phro.last_liberation, 100)
        self.assertFalse(self.phro.is_current_char)
        self.assertTrue(self.roccia.is_current_char)
        self.assertFalse(self.roccia.has_intro)
        self.assertEqual(self.profile.order, PHROLOVA_TRIO)

    def test_unstable_slot_does_not_adopt(self):
        self.task.in_team.side_effect = [(True, 1, 3), (True, 2, 3)]
        self.assertFalse(self.session.adopt_maestro_manual_slot(self.phro, 1))
        self.assertTrue(self.phro.is_current_char)

if __name__ == '__main__':
    unittest.main()
