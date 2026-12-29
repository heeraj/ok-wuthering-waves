import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.task.toa_echo_policy import HERON_OFF, HeronHandoff, active_heron_policy, configured_heron_policy

class TestHeronHandoff(unittest.TestCase):
    def setUp(self):
        self.a = Mock(name='source')
        self.a.name, self.a.index = 'Yinlin', 1
        self.a.echo_available.return_value = True
        self.a.click_echo.return_value = True
        self.b = SimpleNamespace(name='Jinhsi', index=0)
        self.task = SimpleNamespace(chars=[self.b, self.a], log_info=Mock())
        self.guard = Mock()

    def test_off_preserves_behavior(self):
        h = HeronHandoff(self.task, HERON_OFF)
        self.assertFalse(h.deferred(self.a))
        h.prepare(self.a, self.b, self.guard)
        self.a.click_echo.assert_not_called()

    def test_late_cast_only_once_and_permission_restored(self):
        h = HeronHandoff(self.task, 'Slot 2')
        self.assertTrue(h.deferred(self.a))
        self.assertFalse(h.deferred(self.b))
        self.a.click_echo.side_effect = lambda **kw: not h.deferred(self.a)
        h.prepare(self.a, self.b, self.guard)
        self.assertTrue(h.deferred(self.a))
        h.prepare(self.a, self.b, self.guard)
        self.a.click_echo.assert_called_once_with(time_out=0)
        h.finish(self.a, self.b)
        self.assertFalse(h.requests)

    def test_unavailable_does_not_wait_or_attack(self):
        h = HeronHandoff(self.task, 'Slot 2')
        self.a.echo_available.return_value = False
        h.prepare(self.a, self.b, self.guard)
        self.a.sleep.assert_not_called()
        self.a.click_echo.assert_not_called()

    def test_guard_abort_and_restore(self):
        h = HeronHandoff(self.task, 'Slot 2')
        self.guard.side_effect = [None, RuntimeError('slot changed')]
        with self.assertRaises(RuntimeError):
            h.prepare(self.a, self.b, self.guard)
        self.assertTrue(h.deferred(self.a))

    def test_roster_change_does_not_assign_gear_to_new_actor(self):
        h = HeronHandoff(self.task, 'Slot 2')
        replacement = SimpleNamespace(index=1, name='Buling')
        self.task.chars[1] = replacement
        self.assertFalse(h.deferred(replacement))
        self.assertFalse(h.deferred(self.a))

    def test_unconfigured_dynamic_profile_is_not_a_heron_policy(self):
        profile = Mock()
        self.assertIsNone(configured_heron_policy(profile))
        self.task._toa_team_rotation = profile
        self.assertIsNone(active_heron_policy(self.task))

    def test_only_explicit_policy_is_resolved(self):
        h = HeronHandoff(self.task, 'Slot 2')
        profile = SimpleNamespace(heron_policy=h)
        self.assertIs(configured_heron_policy(profile), h)
        self.task._toa_team_rotation = profile
        self.assertIs(active_heron_policy(self.task), h)
        self.task._shared_rotation_session = SimpleNamespace(active_profile=profile)
        self.assertIs(active_heron_policy(self.task), h)

    def test_degraded_session_disables_policy(self):
        h = HeronHandoff(self.task, 'Slot 2')
        self.task._toa_team_rotation = SimpleNamespace(heron_policy=h)
        self.task._shared_rotation_session = SimpleNamespace(active_profile=None)
        self.assertIsNone(active_heron_policy(self.task))

if __name__ == '__main__':
    unittest.main()
