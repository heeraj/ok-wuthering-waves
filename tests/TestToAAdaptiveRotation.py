"""Offline tests of mode resolution, native deferral and HUD handoff policy."""
import time
import unittest
from unittest.mock import Mock, patch

from src.task.toa_adaptive_rotation import (
    ADAPTIVE_MODE, GENERIC_MODE, GUIDED_MODE, MODE_SETTING, AdaptiveTeamRotation,
    NativePassExpired, resolve_profile,
)
from src.task.toa_character_profiles import FACTORY_DEFAULTS, UNIVERSAL_PROFILE
from src.task.toa_team_rotation import PROFILE_SETTING, RotationIncomplete
from src.task.toa_guided_rotation import (
    AUGUSTA_PROFILE, CARLOTTA_PROFILE, CARLOTTA_CORE_PROFILE, CARTETHYIA_PROFILE,
    GENERIC_PROFILE, LINGYANG_PROFILE, ROTATION_SETTING, XUANLING_PROFILE,
    GuidedTeamRotation,
)


def party(*names):
    chars = []
    for i, name in enumerate(names):
        c = Mock()
        c.name, c.index, c.has_intro = name, i, True
        c.char_type, _, c.buff_time = FACTORY_DEFAULTS.get(name, ('MainDps', None, 14))
        c.display_name = 'Rover: Aero' if name == 'Rover' else name
        c.last_res = c.last_liberation = c.last_echo = -1
        c.last_blue_chain_return = c.last_forte_clear = c.last_final_liberation = c.last_forte_finish = -1
        c.is_forte_full.return_value = False
        c.resonance_blue.return_value = False
        c.liberation_available.return_value = False
        c.resonance_available.return_value = True
        c.is_small.return_value = True
        c.liberation_ready = False
        c.get_forte.return_value = 0
        c.has_cd.return_value = False
        c.click_echo.return_value = True
        c.click_resonance.return_value = (True, .1, False)
        c.is_dps_config.return_value = False
        chars.append(c)
    return chars


class TestToAAdaptiveRotation(unittest.TestCase):
    def fixture(self, choice, names, name):
        task = Mock()
        task.chars = party(*names)
        task.config = {'Auto Target': False}
        task._rotation_ready.return_value = True
        task.get_current_con.return_value = 1
        task.get_cd.return_value = 0
        char = next(c for c in task.chars if c.name == name)
        task.in_team.return_value = (True, char.index, len(names))
        task.get_current_char.return_value = char
        profile = AdaptiveTeamRotation(task, choice)
        profile.opener_pending = False
        return task, profile, char

    def test_existing_menu_and_automatic_matching(self):
        chars = party('Sanhua', 'Baizhi', 'Lingyang')
        self.assertEqual(resolve_profile({}, PROFILE_SETTING, chars), GENERIC_PROFILE)
        self.assertEqual(resolve_profile({MODE_SETTING: GENERIC_MODE, ROTATION_SETTING: LINGYANG_PROFILE},
                                         PROFILE_SETTING, chars), GENERIC_PROFILE)
        self.assertEqual(resolve_profile({MODE_SETTING: GUIDED_MODE, ROTATION_SETTING: LINGYANG_PROFILE},
                                         PROFILE_SETTING, chars), LINGYANG_PROFILE)
        for names, expected in [
            (('Iuno', 'ShoreKeeper', 'Augusta'), AUGUSTA_PROFILE),
            (('Sanhua', 'Baizhi', 'Lingyang'), LINGYANG_PROFILE),
            (('Carlotta', 'Mornye', 'Zhezhi'), CARLOTTA_PROFILE),
            (('Carlotta', 'ShoreKeeper', 'Zhezhi'), CARLOTTA_CORE_PROFILE),
            (('Verina', 'Rover', 'Cartethyia'), CARTETHYIA_PROFILE),
            (('Chisa', 'YangYangSp'), XUANLING_PROFILE),
            (('Sanhua', 'Lingyang', 'Mornye'), UNIVERSAL_PROFILE),
            (('Unknown', 'Lingyang'), None),
        ]:
            self.assertEqual(resolve_profile({MODE_SETTING: ADAPTIVE_MODE}, PROFILE_SETTING, party(*names)), expected)
        self.assertIsNone(resolve_profile({MODE_SETTING: ADAPTIVE_MODE, ROTATION_SETTING: CARLOTTA_PROFILE},
                                          PROFILE_SETTING, chars))

    def test_native_early_switch_is_advisory_and_low_concerto_topped_up(self):
        task, profile, sanhua = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        def native():
            sanhua.last_res = sanhua.last_liberation = sanhua.last_echo = time.time()
            profile.capture_native_switch(sanhua)
            sanhua.switch_next_char.assert_not_called()
        sanhua.perform.side_effect = native
        task.get_current_con.side_effect = [.44, .44, 1, 1, 1, 1, 1, 1]
        profile.perform(sanhua)
        sanhua.perform.assert_called_once()
        sanhua.continues_normal_attack.assert_called_once_with(.9, until_con_full=False)
        sanhua.switch_next_char.assert_called_once_with()
        self.assertEqual(profile.next_target(sanhua, True).name, 'Lingyang')
        task._release_adaptive_native_inputs.assert_called_once_with(profile)
        self.assertFalse(profile.native_running)

    def test_no_full_concerto_no_handoff_after_stall(self):
        task, profile, sanhua = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        task.get_current_con.return_value = .53
        sanhua.perform.side_effect = lambda: profile.capture_native_switch(sanhua)
        with self.assertRaises(RotationIncomplete):
            profile.perform(sanhua)
        self.assertFalse(profile.recover(sanhua))
        sanhua.switch_next_char.assert_not_called()
        sanhua.perform.assert_called_once()

    def test_cached_full_ring_does_not_pass_handoff(self):
        task, profile, char = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        profile._start_field(char)
        profile.ready = True
        char.current_con = 1
        task.get_current_con.side_effect = [1, .52]
        with self.assertRaises(RotationIncomplete):
            profile.prepare_handoff(char)

    def test_carlotta_burst_prevents_fallback_even_after_old_window(self):
        task, profile, char = self.fixture(CARLOTTA_CORE_PROFILE, ('Carlotta', 'Zhezhi'), 'Carlotta')
        profile._start_field(char)
        profile.lib_count = 1
        profile.carlotta_burst_started = time.monotonic() - 30
        profile.ready = True
        self.assertTrue(profile.protected_for_fallback(char))
        with self.assertRaises(RotationIncomplete):
            profile.prepare_handoff(char)
        profile.carlotta_burst_finished = True
        self.assertFalse(profile.protected_for_fallback(char))

    def test_transformation_and_blue_chain_are_protected(self):
        for choice, names, actor, marker, value in (
            (CARTETHYIA_PROFILE, ('Cartethyia', 'Rover'), 'Cartethyia', 'is_small', False),
            (CARLOTTA_CORE_PROFILE, ('Carlotta', 'Zhezhi'), 'Zhezhi', 'resonance_blue', True),
        ):
            task, profile, char = self.fixture(choice, names, actor)
            profile._start_field(char)
            profile.ready = True
            getattr(char, marker).return_value = value
            self.assertTrue(profile.protected_for_fallback(char))
            with self.assertRaises(RotationIncomplete):
                profile.prepare_handoff(char)

    def test_manual_actor_change_is_not_ignored(self):
        task, profile, char = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        def native():
            task.get_current_char.return_value = task.chars[1]
            task.in_team.return_value = (True, 1, 2)
        char.perform.side_effect = native
        with self.assertRaisesRegex(RotationIncomplete, 'slot'):
            profile.perform(char)
        char.switch_next_char.assert_not_called()

    def test_lingyang_keeps_calibrated_guided_path(self):
        task, profile, char = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Lingyang')
        with patch.object(GuidedTeamRotation, 'perform') as guided:
            profile.perform(char)
        guided.assert_called_once_with(char)
        char.perform.assert_not_called()

    def test_watchdog_releases_native_holds_and_resumes(self):
        task, profile, char = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        def native():
            profile.native_deadline = time.monotonic() - 1
            profile.check_native_deadline()
        char.perform.side_effect = native
        with patch.object(profile, '_continue', return_value=True):
            profile.perform(char)
        task._release_adaptive_native_inputs.assert_called_once_with(profile)
        self.assertFalse(profile.native_running)
        profile.check_native_deadline()

    def test_unknown_hud_blocks_native_start(self):
        task, profile, char = self.fixture(LINGYANG_PROFILE, ('Sanhua', 'Lingyang'), 'Sanhua')
        task._rotation_ready.return_value = False
        with self.assertRaises(RotationIncomplete):
            profile.perform(char)
        char.perform.assert_not_called()

    def test_native_completion_requires_current_field_evidence(self):
        task, profile, char = self.fixture(CARTETHYIA_PROFILE, ('Cartethyia', 'Rover'), 'Cartethyia')
        char.last_final_liberation = 123
        with patch.object(profile, '_continue', return_value=True):
            profile.perform(char)
        profile._native_observe(char)
        self.assertFalse(profile.ready)
        self.assertFalse(profile.cart_final_seen)


if __name__ == '__main__':
    unittest.main()
