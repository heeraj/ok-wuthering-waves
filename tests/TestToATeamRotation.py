"""Headless tests for opt-in team handoff policy, no game/runtime required."""
import time
import unittest
from unittest.mock import Mock

from src.task.toa_team_rotation import AugustaTeamRotation, RotationIncomplete, matching_team


class TestToATeamRotation(unittest.TestCase):
    def setUp(self):
        self.chars = [Mock(name=name) for name in ('Augusta', 'Iuno', 'ShoreKeeper')]
        for i, (char, name) in enumerate(zip(self.chars, ('Augusta', 'Iuno', 'ShoreKeeper'))):
            char.name = name
            char.index = i
            char.last_liberation = -1
            char.last_heavy = -1
            char.last_majesty_hud_return = -1
            char.has_intro = True
        self.task = Mock()
        self.task.chars = self.chars
        self.task._rotation_ready.return_value = True
        self.task.use_liberation = True
        self.profile = AugustaTeamRotation(self.task)
        self.profile._recover = Mock()
        self.profile.field_started = time.time()
        self.task.get_current_con.return_value = 1

    def select(self, i):
        self.char = self.chars[i]
        self.task.in_team.return_value = True, i, 3
        self.task.get_current_char.return_value = self.char
        self.profile.actor = self.char
        return self.char

    def completed(self, i):
        char = self.select(i)
        char.last_liberation = time.time()
        char.last_heavy = time.time()
        char.last_majesty_hud_return = time.time()
        return char

    def test_matching_team_and_order(self):
        self.assertTrue(matching_team(self.chars))
        self.assertFalse(matching_team(self.chars[:2]))
        self.assertFalse(matching_team([*self.chars[:2], self.chars[0]]))
        for i, j in [(2, 1), (1, 0), (0, 2)]:
            self.assertIs(self.profile.next_target(self.chars[i], True), self.chars[j])
            self.assertIs(self.profile.next_target(self.chars[i], False), self.chars[i])

    def test_augusta_first_opener_skills_and_switches_once(self):
        self.profile = AugustaTeamRotation(self.task, augusta_first=True)
        char = self.select(0)
        char.resonance_available.return_value = True
        self.task.get_current_con.return_value = .24
        def switch(current):
            self.assertTrue(self.profile.opener_in_progress)
            self.assertIs(self.profile.next_target(current, False), self.chars[2])
            self.assertIs(self.profile.next_target(current, True), self.chars[2])
        self.task.switch_next_char.side_effect = switch
        self.profile.perform(char)
        char.click_resonance.assert_called_once_with(time_out=0.8, send_click=False)
        self.task.switch_next_char.assert_called_once_with(char)
        char.perform.assert_not_called()
        self.assertFalse(self.profile.opener_pending)
        self.assertFalse(self.profile.opener_in_progress)
        self.assertIs(self.profile.next_target(char, False), char)
        self.assertIs(self.profile.next_target(self.chars[2], True), self.chars[1])
        self.assertIs(self.profile.next_target(self.chars[1], True), char)
        self.profile.perform(char)
        char.perform.assert_called_once_with()

    def test_augusta_first_opener_unavailable_skill_does_not_spam(self):
        self.profile = AugustaTeamRotation(self.task, augusta_first=True)
        char = self.select(0)
        char.resonance_available.return_value = False
        self.task.get_current_con.return_value = 0
        self.profile.perform(char)
        char.click_resonance.assert_not_called()
        self.task.switch_next_char.assert_called_once_with(char)

    def test_augusta_first_opener_wrong_character_stops_without_actions(self):
        self.profile = AugustaTeamRotation(self.task, augusta_first=True)
        char = self.select(1)
        with self.assertRaises(RotationIncomplete):
            self.profile.perform(char)
        char.click_resonance.assert_not_called()
        self.task.switch_next_char.assert_not_called()

    def test_augusta_first_opener_failed_guard_does_not_switch(self):
        self.profile = AugustaTeamRotation(self.task, augusta_first=True)
        char = self.select(0)
        char.resonance_available.return_value = True
        self.task._rotation_ready.side_effect = [True, False]
        with self.assertRaises(RotationIncomplete):
            self.profile.perform(char)
        self.task.switch_next_char.assert_not_called()
        self.assertFalse(self.profile.opener_in_progress)

    def test_full_concerto_ready_without_recovery(self):
        char = self.completed(1)
        self.profile.prepare_handoff(char)
        self.profile._recover.assert_not_called()
        self.assertEqual(self.task.get_current_con.call_count, 2)

    def test_partial_concerto_recovery_and_fresh_full_reads(self):
        char = self.completed(1)
        char.current_con = 1  # stale cached value must not bypass the gate
        self.task.get_current_con.side_effect = [0.44, 0.53, 1, 0.98, 1, 1]
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, 3)
        self.assertEqual(char.current_con, 1)

    def test_never_switch_when_concerto_stays_partial(self):
        char = self.completed(1)
        self.task.get_current_con.return_value = 0.53
        with self.assertRaisesRegex(RotationIncomplete, 'no premature switch'):
            self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, self.profile.MAX_RECOVERY_STEPS)

    def test_support_needs_liberation_and_iuno_final_heavy(self):
        for index, missing in [(2, 'last_liberation'), (1, 'last_liberation'), (1, 'last_heavy'),
                               (0, 'last_majesty_hud_return')]:
            with self.subTest(index=index, missing=missing):
                self.profile = AugustaTeamRotation(self.task)
                self.profile.field_started = time.time()
                self.profile._recover = Mock()
                char = self.completed(index)
                setattr(char, missing, self.profile.field_started - 20)
                with self.assertRaises(RotationIncomplete):
                    self.profile.prepare_handoff(char)

    def test_augusta_held_burst_without_regular_liberation_can_handoff(self):
        char = self.completed(0)
        char.last_liberation = -1
        self.profile.prepare_handoff(char)
        self.profile._recover.assert_not_called()
        self.assertFalse(self.profile.liberation_seen)
        self.assertTrue(self.profile.augusta_burst_seen)

    def test_augusta_recovery_uses_majesty_even_without_regular_liberation(self):
        char = self.select(0)
        char.check_majesty.return_value = True
        char.liberation_available.return_value = False
        AugustaTeamRotation._recover(self.profile, char)
        char.perform_majesty.assert_called_once_with()
        char.send_liberation_key.assert_not_called()
        char.continues_normal_attack.assert_not_called()

    def test_augusta_replays_progressing_second_rotation_beyond_six_steps(self):
        char = self.select(0)
        readings = [.62, .68, .71, .72, .81, .94, .97, 1, 1]
        self.task.get_current_con.side_effect = readings

        def recovery(_):
            if self.profile._recover.call_count == 7:
                self.profile.augusta_burst_seen = True

        self.profile._recover.side_effect = recovery
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, 7)
        self.assertEqual(char.current_con, 1)

    def test_augusta_full_concerto_waits_for_recovered_majesty(self):
        char = self.select(0)
        # Reproduce the second run: full ring, R1 finally used, but R2
        # not ready before the former six-step cap.
        def concerto():
            step = self.profile._recover.call_count
            return [.79, .79, .89, 1][min(step, 3)]

        def recovery(_):
            step = self.profile._recover.call_count
            if step == 4:
                self.profile.liberation_seen = True
            if step == 7:
                self.profile.augusta_recovery_progress += 1
            if step == 9:
                self.profile.augusta_burst_seen = True

        self.task.get_current_con.side_effect = concerto
        self.profile._recover.side_effect = recovery
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, 9)
        self.assertTrue(self.profile.augusta_burst_seen)

    def test_augusta_full_concerto_without_burst_still_stops_bounded(self):
        char = self.select(0)
        self.task.get_current_con.return_value = 1
        with self.assertRaisesRegex(RotationIncomplete, 'prerequisites stalled at 100%'):
            self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, self.profile.AUGUSTA_MAX_STALLED_STEPS)

    def test_augusta_field_time_limit_even_if_ring_is_progressing(self):
        char = self.select(0)
        self.task.get_current_con.return_value = .94
        self.profile.field_started_monotonic -= self.profile.AUGUSTA_MAX_FIELD_SECONDS + 1
        with self.assertRaisesRegex(RotationIncomplete, 'field-time limit'):
            self.profile.prepare_handoff(char)
        self.profile._recover.assert_not_called()

    def test_augusta_recovery_no_attacks_while_still_airborne(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.return_value = True
        char.resonance_available.return_value = False
        char.shorekeeper_auto_dodge.return_value = False
        AugustaTeamRotation._recover(self.profile, char)
        char.shorekeeper_auto_dodge.assert_called_once_with()
        char.wait_down.assert_called_once_with(click=False)
        char.perform_prowess.assert_not_called()
        char.click_resonance.assert_not_called()
        char.continues_normal_attack.assert_not_called()

    def test_augusta_airborne_recovery_resumes_on_landing(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.side_effect = [True, False, False]
        char.resonance_available.return_value = False
        char.shorekeeper_auto_dodge.return_value = True
        char.check_prowess.return_value = True
        char.perform_prowess.return_value = True
        AugustaTeamRotation._recover(self.profile, char)
        char.shorekeeper_auto_dodge.assert_called_once_with()
        char.wait_down.assert_not_called()
        char.perform_prowess.assert_called_once_with()
        self.assertEqual(self.profile.augusta_recovery_progress, 1)

    def test_augusta_airborne_skill_chain_is_not_canceled_by_dodge(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.return_value = True
        char.resonance_available.side_effect = [True, False]
        AugustaTeamRotation._recover(self.profile, char)
        char.shorekeeper_auto_dodge.assert_not_called()
        char.wait_down.assert_not_called()
        char.click_resonance.assert_called_once_with(time_out=0.8)
        self.assertEqual(self.profile.augusta_recovery_progress, 1)

    def test_augusta_no_blind_dodge_or_progress_for_unconfirmed_skill(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.return_value = False
        char.check_prowess.return_value = False
        char.liberation_available.return_value = False
        char.resonance_available.return_value = True
        AugustaTeamRotation._recover(self.profile, char)
        char.shorekeeper_auto_dodge.assert_not_called()
        char.click_resonance.assert_called_once_with(time_out=0.8)
        self.assertEqual(self.profile.augusta_recovery_progress, 0)

    def test_augusta_skill_cooldown_transition_counts_as_progress(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.return_value = False
        char.check_prowess.return_value = False
        char.liberation_available.return_value = False
        char.resonance_available.side_effect = [True, False]
        AugustaTeamRotation._recover(self.profile, char)
        self.assertEqual(self.profile.augusta_recovery_progress, 1)

    def test_augusta_recovery_hud_loss_after_dodge_stops(self):
        char = self.select(0)
        char.check_majesty.return_value = False
        char.flying.return_value = True
        char.resonance_available.return_value = False
        # Fail when checking after the dodge helper.
        char.shorekeeper_auto_dodge.side_effect = lambda: setattr(
            self.task._rotation_ready, 'return_value', False)
        with self.assertRaisesRegex(RotationIncomplete, 'challenge HUD unavailable'):
            AugustaTeamRotation._recover(self.profile, char)
        char.wait_down.assert_not_called()
        char.continues_normal_attack.assert_not_called()

    def test_shorekeeper_echo_at_verified_handoff(self):
        char = self.completed(2)
        self.profile.prepare_handoff(char)
        char.click_echo.assert_called_once_with(time_out=0)
        self.profile._recover.assert_not_called()
        self.assertEqual(self.task.get_current_con.call_count, 4)

    def test_no_input_on_hud_loss_or_wrong_active_slot(self):
        char = self.completed(2)
        self.task._rotation_ready.return_value = False
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)
        self.profile._recover.assert_not_called()
        char.click_echo.assert_not_called()
        self.task._rotation_ready.return_value = True
        self.task.in_team.return_value = True, 0, 3
        with self.assertRaises(RotationIncomplete):
            self.profile.prepare_handoff(char)

    def test_iuno_prepares_skill_before_existing_combo(self):
        char = self.select(1)
        char.resonance_available.return_value = True
        self.profile.perform(char)
        calls = [c[0] for c in char.method_calls]
        self.assertLess(calls.index('click_resonance'), calls.index('do_everything'))
        char.do_everything.assert_called_once_with(time_out=4, rotation_preview=True)
        char.switch_next_char.assert_called_once()

    def test_shorekeeper_skill_and_forte_before_liberation(self):
        char = self.select(2)
        char.is_mouse_forte_full.side_effect = [True, False]
        char.liberation_available.return_value = True
        char.click_liberation.return_value = True
        self.task.get_current_con.return_value = 0.83
        self.profile.perform(char)
        calls = [c[0] for c in char.method_calls]
        self.assertLess(calls.index('click_resonance'), calls.index('is_mouse_forte_full'))
        self.assertLess(calls.index('is_mouse_forte_full'), calls.index('click_liberation'))
        self.task.mouse_down.assert_called_once()
        self.task.mouse_up.assert_called_once()
        char.click_echo.assert_not_called()

    def test_shorekeeper_defers_liberation_until_near_handoff(self):
        char = self.select(2)
        char.resonance_available.return_value = False
        char.is_mouse_forte_full.return_value = False
        char.is_forte_full.return_value = False
        char.liberation_available.return_value = True
        char.click_liberation.return_value = True
        self.profile.sk_forte_attempted = True
        self.task.get_current_con.return_value = 0.61
        self.profile._shorekeeper_step(char)
        char.click_liberation.assert_not_called()
        self.task.get_current_con.return_value = 0.86
        self.profile._shorekeeper_step(char)
        char.click_liberation.assert_called_once_with(click_f=False)
        self.assertTrue(self.profile.liberation_seen)
        self.assertIsNotNone(self.profile.sk_liberation_at)

    def test_shorekeeper_unknown_forte_falls_back_to_plunge(self):
        char = self.select(2)
        char.is_mouse_forte_full.return_value = False
        char.is_forte_full.return_value = False
        self.profile.sk_basic_since_forte = 2.2
        self.profile._shorekeeper_forte(char)
        self.task.jump.assert_called_once_with(after_sleep=0.2)
        char.click.assert_called_once()
        self.task.mouse_down.assert_not_called()
        self.assertTrue(self.profile.sk_forte_attempted)
        self.assertEqual(self.profile.sk_basic_since_forte, 0)

    def test_shorekeeper_heavy_releases_input_on_error(self):
        char = self.select(2)
        char.is_mouse_forte_full.return_value = True
        char.sleep.side_effect = RotationIncomplete('interrupted')
        with self.assertRaises(RotationIncomplete):
            self.profile._shorekeeper_forte(char)
        self.task.mouse_up.assert_called_once()

    def test_shorekeeper_continues_past_six_steps_while_progressing(self):
        char = self.completed(2)
        # Reproduce the run's six observed readings, followed by progress.
        self.task.get_current_con.side_effect = [
            .61, .65, .69, .79, .82, .86, .90, .94, .97, 1, 1, 1, 1]
        self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, 9)
        char.click_echo.assert_called_once_with(time_out=0)

    def test_shorekeeper_stalled_concerto_stops_without_outro(self):
        char = self.completed(2)
        self.task.get_current_con.return_value = .86
        with self.assertRaisesRegex(RotationIncomplete, 'stalled at 86%'):
            self.profile.prepare_handoff(char)
        self.assertEqual(self.profile._recover.call_count, self.profile.SK_MAX_STALLED_STEPS)
        char.click_echo.assert_not_called()

    def test_shorekeeper_hard_field_time_limit(self):
        char = self.completed(2)
        self.task.get_current_con.return_value = .86
        self.profile.field_started_monotonic -= self.profile.SK_MAX_FIELD_SECONDS + 1
        with self.assertRaisesRegex(RotationIncomplete, 'field-time limit'):
            self.profile.prepare_handoff(char)
        self.profile._recover.assert_not_called()


if __name__ == '__main__':
    unittest.main()

