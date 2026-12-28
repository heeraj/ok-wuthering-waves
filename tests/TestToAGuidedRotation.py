"""Offline policy tests for the guided rotation menu and team profiles."""
import time
import unittest
from unittest.mock import Mock, patch

from src.task.toa_guided_rotation import (
    AUGUSTA_PROFILE, CARLOTTA_PROFILE, GENERIC_PROFILE, GUIDED_ORDERS,
    LEGACY_PROFILE, LINGYANG_PROFILE, PROFILE_OPTIONS, ROTATION_SETTING,
    GuidedTeamRotation, guided_team_matches, selected_profile,
)
from src.task.toa_team_rotation import PROFILE_SETTING, RotationIncomplete


class TestToAGuidedRotation(unittest.TestCase):
    def setUp(self):
        self.task = Mock()
        self.task._rotation_ready.return_value = True
        self.task.get_current_con.return_value = .5

    def party(self, choice, order=None):
        names = order or GUIDED_ORDERS[choice]
        self.task.chars = [Mock(name=n) for n in names]
        for i, (c, n) in enumerate(zip(self.task.chars, names)):
            c.name, c.index, c.has_intro = n, i, True
            c.click_resonance.return_value = (True, .1, False)
            c.resonance_available.return_value = True
            c.liberation_available.return_value = True
            c.click_liberation.return_value = True
            c.is_mouse_forte_full.return_value = False
            c.is_forte_full.return_value = False
        self.profile = GuidedTeamRotation(self.task, choice)

    def select(self, name):
        char = next(c for c in self.task.chars if c.name == name)
        self.task.in_team.return_value = (True, char.index, len(self.task.chars))
        self.task.get_current_char.return_value = char
        self.profile._start_field(char)
        return char

    def test_dropdown_retains_legacy_behavior_and_explicit_selection(self):
        self.assertEqual(selected_profile({}, PROFILE_SETTING), GENERIC_PROFILE)
        self.assertEqual(selected_profile({PROFILE_SETTING: True}, PROFILE_SETTING), AUGUSTA_PROFILE)
        self.assertEqual(selected_profile({ROTATION_SETTING: GENERIC_PROFILE, PROFILE_SETTING: True}, PROFILE_SETTING), GENERIC_PROFILE)
        self.assertEqual(selected_profile({ROTATION_SETTING: CARLOTTA_PROFILE}, PROFILE_SETTING), CARLOTTA_PROFILE)
        self.assertIn(LEGACY_PROFILE, PROFILE_OPTIONS)

    def test_exact_party_and_roles_regardless_of_slot_order(self):
        self.party(CARLOTTA_PROFILE, ('Zhezhi', 'Carlotta', 'Mornye'))
        for src, dst in [('Mornye','Zhezhi'), ('Zhezhi','Carlotta'), ('Carlotta','Mornye')]:
            char = self.select(src)
            self.assertEqual(self.profile.next_target(char, True).name, dst)
            self.assertIs(self.profile.next_target(char, False), char)
        self.assertFalse(guided_team_matches(LINGYANG_PROFILE, self.task.chars))
        self.assertFalse(guided_team_matches(CARLOTTA_PROFILE, self.task.chars[:2]))
        self.task.chars[0].index = 1
        self.assertFalse(guided_team_matches(CARLOTTA_PROFILE, self.task.chars))

    def test_lingyang_sanhua_pair_requires_both(self):
        self.party(LINGYANG_PROFILE)
        self.assertTrue(guided_team_matches(LINGYANG_PROFILE, self.task.chars))
        sanhua = self.select('Sanhua')
        self.assertEqual(self.profile.next_target(sanhua, True).name, 'Lingyang')
        self.assertIs(self.profile.next_target(sanhua, False), sanhua)

    def test_sanhua_skill_lib_heavy_order(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        calls = []
        char.click_resonance.side_effect = lambda **kw: (calls.append('E') or True, .1, False)
        char.click_liberation.side_effect = lambda **kw: calls.append('R') or True
        self.task.mouse_down.side_effect = lambda: calls.append('hold')
        self.profile._sanhua_step(char)
        self.assertEqual(calls, ['E', 'R', 'hold'])
        self.assertTrue(self.profile.ready)
        char.continues_normal_attack.assert_called_once()
        with self.assertRaisesRegex(RotationIncomplete, 'gate failed'):
            self.profile.prepare_handoff(char)

    def test_full_concerto_does_not_skip_sanhua_lib(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.task.get_current_con.return_value = 1
        char.liberation_available.return_value = False
        self.profile._sanhua_step(char)
        self.assertFalse(self.profile.ready)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_handoff_double_checks_full_and_echo(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.profile.ready = True
        self.task.get_current_con.side_effect = [1, 1, 1, .98]
        with self.assertRaisesRegex(RotationIncomplete, 'lost'):
            self.profile.prepare_handoff(char)
        char.click_echo.assert_called_once_with(time_out=0)

    def test_forte_hold_released_on_failure(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.sleep.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.profile._hold(char, .5)
        self.task.mouse_up.assert_called_once()

    def test_no_action_if_party_hud_is_lost(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.task._rotation_ready.return_value = False
        with self.assertRaises(RotationIncomplete):
            self.profile._sanhua_step(char)
        char.click_resonance.assert_not_called()
        self.task.mouse_down.assert_not_called()

    def test_lingyang_full_concerto_does_not_cut_lion_window(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        self.profile.lib_count = 1
        self.profile.forte_seen = True
        self.profile.lion_started = time.monotonic()
        self.task.get_current_con.return_value = 1
        self.profile._lingyang_step(char)
        self.assertFalse(self.profile.ready)
        self.profile.lion_started -= 10
        self.profile.lion_steps = 4
        self.profile._lingyang_step(char)
        self.assertTrue(self.profile.ready)
        self.assertTrue(self.profile.followup)

    def test_carlotta_opening_one_early_swap_only_with_gauge_and_cd(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        char.get_forte.return_value = 1
        char.has_cd.return_value = True
        def switch(current):
            self.assertTrue(self.profile.setup_in_progress)
            self.assertEqual(self.profile.next_target(current, False).name, 'Mornye')
        self.task.switch_next_char.side_effect = switch
        self.profile._carlotta_setup(char)
        self.task.switch_next_char.assert_called_once_with(char)
        self.assertFalse(self.profile.setup_in_progress)
        self.assertFalse(self.profile.opener_pending)
        self.assertIs(self.profile.next_target(char, False), char)

    def test_carlotta_opener_does_not_switch_if_skill_failed(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        char.get_forte.return_value = 0
        char.has_cd.return_value = True
        with self.assertRaises(RotationIncomplete):
            self.profile._carlotta_setup(char)
        self.task.switch_next_char.assert_not_called()

    def test_carlotta_does_not_switch_after_one_liberation(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        self.profile.opener_pending = False
        self.profile.forte_seen = True
        self.task.get_current_con.return_value = 1
        for _ in range(5):
            self.profile._carlotta_step(char)
            self.assertFalse(self.profile.ready)
        self.profile._carlotta_step(char)
        self.assertEqual(self.profile.lib_count, 6)
        self.assertFalse(self.profile.ready)
        char.get_forte.return_value = 1
        char.has_cd.return_value = True
        self.profile._carlotta_step(char)
        self.assertTrue(self.profile.ready)

    def test_mornye_forte_before_liberation(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Mornye')
        char.on_air.return_value = True
        self.profile._forte = Mock(return_value=False)
        self.profile._mornye_step(char)
        char.click_liberation.assert_not_called()
        self.profile._forte.return_value = True
        self.task.get_current_con.return_value = 1
        self.profile._mornye_step(char)
        char.click_liberation.assert_called_once_with(click_f=False)
        self.assertTrue(self.profile.ready)

    def test_zhezhi_blue_chain_needs_three_requests_and_lib(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Zhezhi')
        self.profile.blue_seen = True
        self.profile.heavy_requested = True
        self.profile.blue_casts = 2
        self.profile.lib_count = 1
        char.resonance_blue.side_effect = [True, True, False]
        self.profile._zhezhi_step(char)
        self.assertTrue(self.profile.followup)
        self.assertFalse(self.profile.ready)
        char.resonance_blue.side_effect = None
        self.task.get_current_con.return_value = 1
        self.profile._zhezhi_step(char)
        self.assertTrue(self.profile.ready)

    def test_zhezhi_partial_blue_chain_not_ready(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Zhezhi')
        self.profile.blue_seen = True
        self.profile.blue_casts = 1
        self.profile.lib_count = 1
        char.resonance_blue.return_value = False
        self.profile._zhezhi_step(char)
        self.assertFalse(self.profile.followup)
        self.assertFalse(self.profile.ready)

    def test_bounded_stall_without_input_to_other_slot(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.profile._sanhua_step = Mock()
        with self.assertRaisesRegex(RotationIncomplete, 'stalled'):
            self.profile.perform(char)
        self.assertEqual(self.profile._sanhua_step.call_count, self.profile.MAX_STALLED_STEPS)
        char.switch_next_char.assert_not_called()

    def test_successful_field_only_requests_regular_switch_after_ready(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.task.get_current_con.return_value = 1
        self.profile._sanhua_step = Mock(side_effect=lambda c: setattr(self.profile, 'ready', True))
        self.profile.perform(char)
        self.profile._sanhua_step.assert_called_once_with(char)
        char.switch_next_char.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
