"""Headless planner and native continuation tests; no Windows/game capture."""
import itertools
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.task.toa_character_profiles import (
    FACTORY_DEFAULTS, MAIN, SUB, character_profile, plan_party)
from src.task.toa_universal_rotation import UniversalTeamRotation
from src.task.toa_team_rotation import RotationIncomplete
from src.task.toa_adaptive_rotation import AdaptiveTeamRotation


def roster(*names):
    return [SimpleNamespace(name=name, index=i) for i, name in enumerate(names)]


class TestUniversalPlanner(unittest.TestCase):
    def test_every_registered_pair_supported(self):
        for a, b in itertools.combinations(FACTORY_DEFAULTS, 2):
            plan = plan_party(roster(a, b))
            self.assertEqual(set(plan.order), {a, b})

    def test_all_other_members_can_join_known_pair(self):
        for name in FACTORY_DEFAULTS:
            if name not in ('Sanhua', 'Verina'):
                self.assertEqual(set(plan_party(roster('Sanhua', name, 'Verina')).order),
                                 {'Sanhua', name, 'Verina'})

    def test_affinity_cycles_slot_independent(self):
        for order in (
            ('Verina', 'Mortefi', 'Jiyan'),
            ('ShoreKeeper', 'Sanhua', 'Encore'),
            ('Verina', 'Zhezhi', 'Jinhsi'),
            ('ShoreKeeper', 'Phoebe', 'Zani'),
            ('ShoreKeeper', 'Roccia', 'Camellya'),
            ('Verina', 'Yinlin', 'Xiangliyao'),
            ('ShoreKeeper', 'Ciaccona', 'Cartethyia'),
            ('Verina', 'Cantarella', 'Phrolova'),
            ('Douling', 'Zhezhi', 'Jinhsi'),
            ('Douling', 'Iuno', 'Augusta'),
        ):
            for perm in itertools.permutations(order):
                self.assertEqual(plan_party(roster(*perm)).order, order)

    def test_unknown_duplicate_bad_slot_and_low_confidence_refused(self):
        for names in (('BaseChar', 'Sanhua'), ('Sanhua', 'Sanhua'), ('Sanhua',)):
            self.assertIsNone(plan_party(roster(*names)))
        chars = roster('Jiyan', 'Mortefi')
        chars[1].index = 2
        self.assertIsNone(plan_party(chars))
        chars[1].index = 1
        chars[1].confidence = .59
        self.assertIsNone(plan_party(chars))
        chars[1].confidence = .9
        chars[1].char_type = 'Unknown'
        self.assertIsNone(plan_party(chars))

    def test_build_role_override_and_rover_form(self):
        chars = roster('Chisa', 'Rover')
        chars[0].char_type = MAIN
        chars[0].buff_time = 31
        self.assertEqual(character_profile(chars[0]).routine, 'native')
        self.assertEqual(character_profile(chars[0]).buff_seconds, 31)
        before = plan_party(chars)
        chars[1].char_type = SUB
        chars[1].display_name = 'Rover: Aero'
        self.assertEqual(plan_party(chars).signature, before.signature)


class TestUniversalNative(unittest.TestCase):
    def fixture(self, names=('Mortefi', 'Jiyan', 'Verina'), actor=None):
        task = Mock()
        task.config = {'Auto Target': False}
        task._rotation_ready.return_value = True
        task.get_current_con.return_value = .4
        task.find_feature.return_value = None
        task.find_one.return_value = None
        task.chars = []
        for i, name in enumerate(names):
            c = Mock()
            c.name, c.index, c.has_intro = name, i, True
            c.char_type, _, c.buff_time = FACTORY_DEFAULTS[name]
            c.confidence = .98
            c.display_name = name
            c.get_switch_priority.return_value = 200
            c.healer_full_con_switch_locked.return_value = False
            c.liberation_available.return_value = False
            c.click_echo.return_value = True
            c.time_elapsed_accounting_for_freeze.return_value = 15
            c.check_liber.return_value = False
            c.incarnation = False
            for attr in UniversalTeamRotation.CHECKPOINT_ATTRS:
                setattr(c, attr, -1)
            task.chars.append(c)
        char = next(c for c in task.chars if c.name == (actor or names[0]))
        task.in_team.return_value = True, char.index, len(names)
        task.get_current_char.return_value = char
        profile = UniversalTeamRotation(task)
        return task, profile, char

    def test_native_request_retries_until_full_concerto(self):
        task, profile, char = self.fixture()
        def native():
            profile.capture_native_switch(char)
            task.get_current_con.return_value = .65 if char.perform.call_count == 1 else 1
        char.perform.side_effect = native
        profile.perform(char)
        self.assertEqual(char.perform.call_count, 2)
        char.switch_next_char.assert_called_once_with()
        profile.prepare_handoff(char)
        self.assertEqual(profile.next_target(char, True).name, 'Jiyan')
        self.assertEqual(task._release_adaptive_native_inputs.call_count, 2)

    def test_partial_concerto_never_switches_even_in_recovery(self):
        task, profile, char = self.fixture()
        char.perform.side_effect = lambda: profile.capture_native_switch(char)
        with self.assertRaises(RotationIncomplete):
            profile.perform(char)
        self.assertFalse(profile.recover(char))
        self.assertEqual(char.perform.call_count, 6)
        char.continues_normal_attack.assert_called()
        char.switch_next_char.assert_not_called()

    def test_cached_full_concerto_rejected(self):
        task, profile, char = self.fixture()
        profile._start_field(char)
        profile.ready = True
        task.get_current_con.side_effect = [1, .5]
        with self.assertRaises(RotationIncomplete):
            profile.prepare_handoff(char)

    def test_target_lockout_and_frozen_recipient(self):
        task, profile, char = self.fixture()
        profile._start_field(char)
        jiyan, verina = task.chars[1:]
        jiyan.get_switch_priority.return_value = 0
        self.assertIs(profile.next_target(char, True), verina)
        profile.ready = True
        task.get_current_con.return_value = 1
        profile.prepare_handoff(char)
        jiyan.get_switch_priority.return_value = 200
        self.assertIs(profile.next_target(char, True), verina)
        self.assertIs(profile.next_target(char, False), char)

    def test_no_eligible_recipient_denied(self):
        task, profile, char = self.fixture()
        profile._start_field(char)
        for c in task.chars[1:]:
            c.get_switch_priority.return_value = 0
        profile.ready = True
        task.get_current_con.return_value = 1
        with self.assertRaisesRegex(RotationIncomplete, 'eligible'):
            profile.prepare_handoff(char)

    def test_known_burst_protected_even_when_concerto_full(self):
        task, profile, char = self.fixture(('Zani', 'Phoebe', 'Verina'))
        task.get_current_con.return_value = 1
        char.check_liber.return_value = True
        char.perform.side_effect = lambda: profile.capture_native_switch(char)
        with self.assertRaises(RotationIncomplete):
            profile.perform(char)
        self.assertTrue(profile.protected_for_fallback(char))
        self.assertFalse(profile.recover(char))
        char.switch_next_char.assert_not_called()
        char.check_liber.return_value = False
        self.assertTrue(profile.recover(char))
        char.switch_next_char.assert_called_once()

    def test_main_dps_ready_liberation_gets_one_more_native_pass(self):
        task, profile, char = self.fixture(('Hsin', 'Verina'))
        char.liberation_available.return_value = True
        task.get_current_con.return_value = 1
        char.perform.side_effect = lambda: profile.capture_native_switch(char)
        profile.perform(char)
        self.assertEqual(char.perform.call_count, 2)
        char.switch_next_char.assert_called_once()

    def test_native_watchdog_releases_inputs_and_rechecks(self):
        task, profile, char = self.fixture()
        def native():
            if char.perform.call_count == 1:
                profile.native_deadline = time.monotonic() - 1
                profile.check_native_deadline()
            else:
                task.get_current_con.return_value = 1
                profile.capture_native_switch(char)
        char.perform.side_effect = native
        profile.perform(char)
        self.assertEqual(task._release_adaptive_native_inputs.call_count, 2)
        self.assertFalse(profile.native_running)

    def test_roster_or_role_change_stops_before_actions(self):
        task, profile, char = self.fixture()
        task.chars[1].char_type = SUB
        with self.assertRaisesRegex(RotationIncomplete, 'team changed'):
            profile.perform(char)
        char.perform.assert_not_called()

    def test_known_calibrated_actor_reused(self):
        task, profile, char = self.fixture(('Lingyang', 'Mornye', 'Sanhua'))
        with patch.object(AdaptiveTeamRotation, 'perform') as run:
            profile.perform(char)
        run.assert_called_once_with(char)

    def test_unknown_rover_form_is_not_executed(self):
        task, profile, char = self.fixture(('Rover', 'Verina'))
        with self.assertRaisesRegex(RotationIncomplete, 'element'):
            profile.perform(char)
        char.perform.assert_not_called()
        self.assertTrue(profile.protected_for_fallback(char))


if __name__ == '__main__':
    unittest.main()
