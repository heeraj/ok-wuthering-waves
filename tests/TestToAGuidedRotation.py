"""Offline policy tests for the guided rotation menu and team profiles."""
import time
import unittest
from unittest.mock import Mock, patch

from src.task.toa_guided_rotation import (
    AUGUSTA_PROFILE, CARLOTTA_PROFILE, GENERIC_PROFILE, GUIDED_ORDERS,
    LEGACY_PROFILE, LINGYANG_PROFILE, PROFILE_OPTIONS, ROTATION_SETTING,
    GuidedTeamRotation, guided_team_matches, guided_order, guided_opener, selected_profile,
    CARLOTTA_CORE_PROFILE, CARTETHYIA_PROFILE, XUANLING_PROFILE,
)
from src.task.toa_team_rotation import PROFILE_SETTING, RotationIncomplete


class TestToAGuidedRotation(unittest.TestCase):
    def setUp(self):
        self.task = Mock()
        self.task._rotation_ready.return_value = True
        self.task.get_current_con.return_value = .5
        self.task.get_cd.return_value = 0
        self.task.config = {'Auto Target': True}
        self.task.target_enemy.return_value = True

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

    def test_each_optional_support_is_detected_in_any_party_order(self):
        from itertools import permutations
        for support in ('Baizhi', 'Verina', 'ShoreKeeper', 'Douling'):
            for party in permutations(('Sanhua', 'Lingyang', support)):
                with self.subTest(party=party):
                    self.party(LINGYANG_PROFILE, party)
                    self.assertEqual(guided_order(LINGYANG_PROFILE, self.task.chars),
                                     (support, 'Sanhua', 'Lingyang'))
                    self.assertEqual(guided_opener(LINGYANG_PROFILE, self.task.chars), support)
                    for source, dest in ((support, 'Sanhua'), ('Sanhua', 'Lingyang'),
                                         ('Lingyang', support)):
                        current = self.select(source)
                        self.assertEqual(self.profile.next_target(current, True).name, dest)
                        self.assertIs(self.profile.next_target(current, False), current)

    def test_buling_requires_both_pairs_and_full_concerto(self):
        self.party(CARLOTTA_CORE_PROFILE, ('Douling', 'Zhezhi', 'Carlotta'))
        char = self.select('Douling')
        self.task.get_current_con.return_value = 1
        char.gua.side_effect = ['GZZZ', 'GZZZ', 'GZ', 'GZ']
        self.profile._buling_support_step(char)
        self.assertEqual(self.profile.buling_pairs, {'same'})
        char.click_liberation.assert_not_called()
        self.assertFalse(self.profile.ready)
        char.gua.side_effect = ['GZ', 'GZ', '', '']
        self.profile._buling_support_step(char)
        self.assertEqual(self.profile.buling_pairs, {'same', 'mixed'})
        self.profile._buling_support_step(char)
        char.click_liberation.assert_called_once()
        self.assertFalse(self.profile.ready)
        self.profile._buling_support_step(char)
        self.assertTrue(self.profile.ready)
        self.assertEqual(self.task.mouse_down.call_count, 2)
        self.assertEqual(self.task.mouse_up.call_count, 2)

    def test_buling_unknown_or_single_trigram_never_charges(self):
        self.party(LINGYANG_PROFILE, ('Douling', 'Sanhua', 'Lingyang'))
        char = self.select('Douling')
        for row in ('', 'G', '?Z'):
            char.gua.return_value = row
            self.profile._buling_support_step(char)
        self.task.mouse_down.assert_not_called()
        char.click_liberation.assert_not_called()
        self.assertFalse(self.profile.ready)

    def test_buling_changed_row_does_not_charge(self):
        self.party(LINGYANG_PROFILE, ('Douling', 'Sanhua', 'Lingyang'))
        char = self.select('Douling')
        char.gua.side_effect = ['GZZZ', 'Z']
        self.profile._buling_support_step(char)
        self.task.mouse_down.assert_not_called()

    def test_unsupported_third_or_missing_core_is_rejected(self):
        for names in (('Sanhua', 'Lingyang', 'Mornye'), ('Sanhua', 'Verina', 'Baizhi'),
                      ('Lingyang', 'Sanhua', 'Sanhua')):
            chars = [Mock(name=n) for n in names]
            for i, c in enumerate(chars):
                c.name, c.index = names[i], i
            self.assertFalse(guided_team_matches(LINGYANG_PROFILE, chars))
            self.assertIsNone(guided_opener(LINGYANG_PROFILE, chars))
        self.party(LINGYANG_PROFILE)
        self.assertEqual(guided_opener(LINGYANG_PROFILE, self.task.chars), 'Sanhua')

    def test_support_identity_cannot_change_mid_attempt(self):
        self.party(LINGYANG_PROFILE, ('Sanhua', 'Lingyang', 'Verina'))
        char = self.select('Sanhua')
        self.task.chars[2].name = 'Baizhi'
        self.assertIs(self.profile.next_target(char, True), char)
        with self.assertRaisesRegex(RotationIncomplete, 'team changed'):
            self.profile._guard(char)

    def test_support_three_member_hud_required(self):
        self.party(LINGYANG_PROFILE, ('Sanhua', 'Lingyang', 'Verina'))
        char = self.select('Verina')
        self.task.in_team.return_value = (True, char.index, 2)
        with self.assertRaisesRegex(RotationIncomplete, 'party slot'):
            self.profile._verina_support_step(char)
        char.click_resonance.assert_not_called()

    def test_shorekeeper_builds_before_late_liberation(self):
        self.party(LINGYANG_PROFILE, ('Sanhua','Lingyang','ShoreKeeper'))
        char = self.select('ShoreKeeper')
        self.task.get_current_con.return_value = .65
        self.profile._shorekeeper_support_step(char)
        char.click_liberation.assert_not_called()
        self.assertTrue(self.profile.support_forte_attempted)
        self.assertFalse(self.profile.ready)
        self.task.get_current_con.return_value = .85
        self.profile._shorekeeper_support_step(char)
        char.click_liberation.assert_called_once_with(click_f=False)
        self.assertTrue(self.profile.ready)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)
        self.task.get_current_con.return_value = 1
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile.next_target(char, True).name, 'Sanhua')

    def test_shorekeeper_never_turns_over_without_liberation(self):
        self.party(LINGYANG_PROFILE, ('Sanhua','ShoreKeeper','Lingyang'))
        char = self.select('ShoreKeeper')
        char.liberation_available.return_value = False
        self.task.get_current_con.return_value = 1
        self.profile._shorekeeper_support_step(char)
        self.assertFalse(self.profile.ready)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_verina_skill_liberation_and_plunge_to_fill_ring(self):
        self.party(LINGYANG_PROFILE, ('Verina','Sanhua','Lingyang'))
        char = self.select('Verina')
        self.task.get_current_con.return_value = .6
        self.profile._verina_support_step(char)
        char.click_resonance.assert_called()
        char.click_liberation.assert_called_once_with(click_f=False)
        self.task.jump.assert_called_once()
        self.assertTrue(self.profile.ready)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_verina_can_use_forte_instead_if_liberation_unavailable(self):
        self.party(LINGYANG_PROFILE, ('Verina','Sanhua','Lingyang'))
        char = self.select('Verina')
        char.liberation_available.return_value = False
        self.task.get_current_con.return_value = 1
        self.profile._verina_support_step(char)
        self.task.jump.assert_called_once()
        self.assertTrue(self.profile.support_forte_attempted)
        self.assertTrue(self.profile.ready)
        self.profile.prepare_handoff(char)

    def test_baizhi_uses_charged_skill_and_extra_heavy_only_if_needed(self):
        self.party(LINGYANG_PROFILE, ('Baizhi','Sanhua','Lingyang'))
        char = self.select('Baizhi')
        calls = []
        char.continues_normal_attack.side_effect = lambda *a, **k: calls.append('basic')
        char.click_liberation.side_effect = lambda **kw: calls.append('R') or True
        char.click_resonance.side_effect = lambda **kw: (calls.append('E') or True, .1, False)
        self.task.get_current_con.return_value = .55
        self.profile._baizhi_support_step(char)
        self.assertEqual(calls[:4], ['basic', 'R', 'basic', 'E'])
        self.task.mouse_down.assert_not_called()
        self.profile._baizhi_support_step(char)
        self.task.mouse_down.assert_called_once()
        self.assertTrue(self.profile.support_forte_attempted)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_baizhi_full_concerto_after_skill_does_not_add_heavy(self):
        self.party(LINGYANG_PROFILE, ('Baizhi','Sanhua','Lingyang'))
        char = self.select('Baizhi')
        self.task.get_current_con.return_value = 1
        self.profile._baizhi_support_step(char)
        self.assertTrue(self.profile.ready)
        self.task.mouse_down.assert_not_called()
        self.profile.prepare_handoff(char)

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

    def test_lingyang_failed_liberation_always_builds_basics_before_single_e(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.click_liberation.return_value = False
        calls = []
        char.continues_normal_attack.side_effect = lambda *a, **k: calls.append('basic')
        char.send_resonance_key.side_effect = lambda: calls.append('E')
        self.task.get_current_con.return_value = .5
        for _ in range(3):
            self.profile._lingyang_step(char)
        self.assertEqual(calls, ['basic', 'E'] * 3)
        char.click_liberation.assert_called_once_with(click_f=False)
        char.click_resonance.assert_not_called()
        self.assertEqual(self.task.target_enemy.call_count, 2)
        self.assertFalse(self.profile.ready)

    def test_lingyang_lost_lock_retries_target_and_does_not_spam_e(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.liberation_available.return_value = False
        self.task.target_enemy.side_effect = [False, False, True]
        for _ in range(2):
            self.profile._lingyang_step(char)
        char.send_resonance_key.assert_not_called()
        self.profile._lingyang_step(char)
        char.send_resonance_key.assert_called_once()
        self.assertEqual(char.continues_normal_attack.call_count, 3)

    def test_lingyang_manual_targeting_avoids_lock_inputs(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        self.task.config['Auto Target'] = False
        char.liberation_available.return_value = False
        self.profile._lingyang_step(char)
        self.task.target_enemy.assert_not_called()
        char.send_resonance_key.assert_called_once()

    def test_lingyang_failed_burst_uses_explicit_full_concerto_recovery_handoff(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.liberation_available.return_value = False
        self.task.get_current_con.return_value = 1
        for _ in range(5):
            self.profile._lingyang_step(char)
            self.assertFalse(self.profile.ready)
        self.profile._lingyang_step(char)
        self.assertTrue(self.profile.lingyang_recovery_handoff)
        self.assertTrue(self.profile.ready)
        self.assertFalse(self.profile.forte_seen)
        self.assertFalse(self.profile.followup)
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile.next_target(char, True).name, 'Sanhua')

    def test_lingyang_full_concerto_failed_r_log_replay_does_not_stall(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.liberation_available.return_value = True
        char.click_liberation.return_value = False
        self.task.get_current_con.return_value = 1
        self.profile.perform(char)
        self.assertTrue(self.profile.lingyang_recovery_handoff)
        self.assertEqual(char.continues_normal_attack.call_count, 6)
        self.assertEqual(char.send_resonance_key.call_count, 6)
        char.click_resonance.assert_not_called()
        char.switch_next_char.assert_called_once()

    def test_lingyang_recovery_cannot_handoff_without_full_concerto(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.liberation_available.return_value = False
        self.task.get_current_con.return_value = .95
        for _ in range(8):
            self.profile._lingyang_step(char)
        self.assertFalse(self.profile.ready)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_lingyang_uses_short_lion_when_forte_is_full_but_r_not_ready(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.liberation_available.return_value = False
        self.profile._forte = Mock(return_value=True)
        self.profile._lingyang_step(char)
        self.assertTrue(self.profile.forte_seen)
        self.assertEqual(self.profile.lion_duration, 4.5)
        self.assertFalse(self.profile.ready)
        self.profile.lion_started -= 5
        self.profile._lingyang_step(char)
        self.assertTrue(self.profile.ready)
        self.assertEqual(self.profile.lib_count, 0)
        self.assertEqual(char.send_resonance_key.call_count, 1)

    def test_lingyang_delayed_r_cooldown_is_not_missed_after_failed_animation(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Lingyang')
        char.click_liberation.return_value = False
        self.profile._lingyang_step(char)
        self.assertEqual(self.profile.lib_count, 0)
        self.task.get_cd.return_value = 16
        char.liberation_available.return_value = False
        self.profile._lingyang_step(char)
        self.assertEqual(self.profile.lib_count, 1)
        char.click_liberation.assert_called_once_with(click_f=False)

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

    def test_carlotta_uses_one_cinematic_then_follows_live_burst(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        self.profile.opener_pending = False
        self.profile.forte_seen = True
        self.task.get_current_con.return_value = 1
        # Reproduce the log: only the opening R can confirm a cinematic.
        char.click_liberation.side_effect = [True, False]
        self.profile._carlotta_step(char)
        self.assertEqual(self.profile.lib_count, 1)
        for _ in range(5):
            self.profile._carlotta_step(char)
            self.assertFalse(self.profile.ready)
        char.click_liberation.assert_called_once_with(click_f=False)
        self.assertEqual(char.send_liberation_key.call_count, 5)
        char.continues_normal_attack.assert_not_called()
        char.click_resonance.assert_not_called()
        # Full Concerto alone must not authorize a switch.
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)
        char.liberation_available.return_value = False
        self.task.get_cd.return_value = 20
        self.profile._carlotta_step(char)
        self.assertTrue(self.profile.carlotta_burst_finished)
        self.assertFalse(self.profile.ready)
        char.get_forte.return_value = 1
        char.has_cd.return_value = True
        self.profile._carlotta_step(char)
        self.assertTrue(self.profile.ready)
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile.next_target(char, True).name, 'Mornye')

    def test_carlotta_temporary_dark_or_short_cooldown_is_not_finisher(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        self.profile.forte_seen = True
        self.profile._carlotta_step(char)
        self.profile._carlotta_step(char)
        char.liberation_available.return_value = False
        self.task.get_cd.return_value = .5
        self.profile._carlotta_step(char)
        self.assertFalse(self.profile.carlotta_burst_finished)
        self.task.get_cd.side_effect = [20, 0]
        self.profile._carlotta_step(char)
        self.assertFalse(self.profile.carlotta_burst_finished)
        self.assertFalse(self.profile.ready)
        char.click_resonance.assert_not_called()
        char.continues_normal_attack.assert_not_called()

    def test_carlotta_burst_requests_without_cooldown_do_not_authorize_swap(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        self.profile.forte_seen = True
        self.profile._carlotta_step(char)
        self.profile.carlotta_burst_requests = 30
        with self.assertRaisesRegex(RotationIncomplete, 'cooldown not observed'):
            self.profile._carlotta_step(char)
        self.assertFalse(self.profile.ready)
        char.switch_next_char.assert_not_called()

    def test_carlotta_cooldown_before_any_followup_is_not_verified(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Carlotta')
        self.profile.forte_seen = True
        self.profile._carlotta_step(char)
        self.task.get_cd.return_value = 20
        char.liberation_available.return_value = False
        with self.assertRaisesRegex(RotationIncomplete, 'before follow-up'):
            self.profile._carlotta_step(char)
        self.assertFalse(self.profile.ready)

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

    def test_zhezhi_full_forte_with_skill_cooldown_keeps_attacking(self):
        self.party(CARLOTTA_PROFILE)
        char = self.select('Zhezhi')
        self.profile.lib_count = 1
        char.resonance_blue.return_value = False
        char.is_forte_full.return_value = True
        char.resonance_available.return_value = False
        self.profile._zhezhi_step(char)
        char.continues_normal_attack.assert_called_once_with(.75, until_con_full=False)
        char.switch_next_char.assert_not_called()

    def test_buling_strict_full_ring_can_use_available_lib_when_pair_read_missing(self):
        self.party(CARLOTTA_CORE_PROFILE, ('Douling', 'Zhezhi', 'Carlotta'))
        char = self.select('Douling')
        self.profile.strict_order = True
        self.profile.buling_build_rounds = 2
        self.task.get_current_con.return_value = 1
        char.gua.return_value = ''
        self.profile._buling_support_step(char)
        char.click_liberation.assert_called_once_with(click_f=False)
        self.assertTrue(self.profile.ready)
        self.assertEqual(self.profile.buling_pairs, set())
        self.task.mouse_down.assert_not_called()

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

    def test_new_cores_with_and_without_universal_supports(self):
        from itertools import permutations
        for profile in (CARLOTTA_CORE_PROFILE, CARTETHYIA_PROFILE, XUANLING_PROFILE):
            core = GUIDED_ORDERS[profile]
            self.assertIn(profile, PROFILE_OPTIONS)
            for support in (None, 'Baizhi', 'Verina', 'ShoreKeeper'):
                expected = (support, *core) if support else core
                for party in permutations(expected):
                    self.party(profile, party)
                    self.assertEqual(guided_order(profile, self.task.chars), expected)
                    self.assertEqual(guided_opener(profile, self.task.chars), expected[0])
                    for i, name in enumerate(expected):
                        char = self.select(name)
                        self.assertEqual(self.profile.next_target(char, True).name,
                                         expected[(i+1) % len(expected)])
                        self.assertIs(self.profile.next_target(char, False), char)

    def test_cartethyia_rejects_known_non_aero_rover_and_unverified_active_form(self):
        self.party(CARTETHYIA_PROFILE)
        rover = self.select('Rover')
        rover.display_name = 'Rover: Havoc'
        self.assertIsNone(guided_order(CARTETHYIA_PROFILE, self.task.chars))
        rover.display_name = 'Rover'
        self.assertIsNotNone(guided_order(CARTETHYIA_PROFILE, self.task.chars))
        with self.assertRaisesRegex(RotationIncomplete, 'elemental form'):
            self.profile._rover_step(rover)
        rover.click_liberation.assert_not_called()
        rover.click_resonance.assert_not_called()

    def test_rover_forte_and_liberation_required_before_handoff(self):
        self.party(CARTETHYIA_PROFILE)
        char = self.select('Rover')
        char.display_name = 'Rover: Aero'
        char.is_forte_full.side_effect = (True, False)
        self.profile._rover_step(char)
        self.assertTrue(self.profile.rover_forte_seen)
        self.assertTrue(self.profile.ready)
        char.send_resonance_key.assert_called_once()
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_cartethyia_finisher_requires_big_r_and_return_to_small(self):
        self.party(CARTETHYIA_PROFILE)
        char = self.select('Cartethyia')
        char.is_small.return_value = False
        char.is_lib_big_available.return_value = True
        self.profile._cartethyia_step(char)
        self.assertTrue(self.profile.cart_transformed)
        self.assertTrue(self.profile.cart_final_requested)
        self.assertFalse(self.profile.ready)
        char.is_small.return_value = True
        self.task.get_current_con.return_value = 1
        self.profile._cartethyia_step(char)
        self.assertTrue(self.profile.cart_final_seen)
        self.assertTrue(self.profile.ready)

    def test_chisa_needs_forte_and_liberation(self):
        self.party(XUANLING_PROFILE)
        char = self.select('Chisa')
        self.profile._chisa_step(char)
        self.assertTrue(self.profile.skill_requested)
        self.assertFalse(self.profile.ready)
        char.is_forte_full.side_effect = (True, False)
        char.perform_forte.return_value = True
        self.profile._chisa_step(char)
        self.assertTrue(self.profile.forte_seen)
        self.assertTrue(self.profile.ready)

    def test_xuanling_sequence_uses_two_skill_windows_then_final_heavy(self):
        self.party(XUANLING_PROFILE)
        char = self.select('YangYangSp')
        for _ in range(4):
            self.profile._xuanling_step(char)
            self.assertFalse(self.profile.ready)
        self.profile._xuanling_step(char)
        self.assertTrue(self.profile.ready)
        self.assertEqual(self.profile.xuanling_stance_steps, 2)
        self.assertEqual(self.profile.xuanling_heavy_steps, 2)
        char.click_liberation.assert_called_once()
        self.assertEqual(char.click_resonance.call_count, 2)
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_recovery_preserves_field_and_finishes_from_previous_marker(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.profile.skill_requested = True
        def finish(c):
            self.assertTrue(self.profile.skill_requested)
            self.profile.ready = True
            self.task.get_current_con.return_value = 1
        self.profile._sanhua_step = Mock(side_effect=finish)
        self.assertTrue(self.profile.recover(char))
        self.profile._sanhua_step.assert_called_once_with(char)
        char.switch_next_char.assert_called_once()
        self.assertFalse(self.profile.recovery_handoff)

    def test_recovery_degraded_handoff_requires_full_concerto(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.profile._sanhua_step = Mock()
        self.assertFalse(self.profile.recover(char))
        char.switch_next_char.assert_not_called()
        self.task.get_current_con.return_value = 1
        self.assertTrue(self.profile.recover(char))
        self.assertTrue(self.profile.recovery_handoff)
        char.switch_next_char.assert_called_once()

    def test_recovery_never_sends_input_when_hud_missing(self):
        self.party(LINGYANG_PROFILE)
        char = self.select('Sanhua')
        self.task._rotation_ready.return_value = False
        with self.assertRaises(RotationIncomplete):
            self.profile.recover(char)
        self.task.target_enemy.assert_not_called()
        char.switch_next_char.assert_not_called()
        char.click_resonance.assert_not_called()

    def test_recovery_does_not_degrade_during_known_carlotta_burst(self):
        self.party(CARLOTTA_CORE_PROFILE)
        char = self.select('Carlotta')
        self.profile.lib_count = 1
        self.profile.carlotta_burst_started = time.monotonic()
        self.task.get_current_con.return_value = 1
        self.profile._carlotta_step = Mock()
        self.assertFalse(self.profile.recover(char))
        char.switch_next_char.assert_not_called()
        self.assertFalse(self.profile.recovery_handoff)


if __name__ == '__main__':
    unittest.main()



