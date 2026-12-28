"""Headless tests for opt-in foreground-only Tower input telemetry."""
import ctypes
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.task.toa_manual_defense import (DefenseEdges, DefenseInputs, ManualDefenseMonitor,
                                        VK_LBUTTON, VK_RBUTTON, dodge_keys)


class TestToAManualDefense(unittest.TestCase):
    def test_dodge_and_attack_edges_not_repeated_while_held(self):
        edges = DefenseEdges('lshift')
        self.assertEqual(edges.feed(set()), DefenseInputs())
        self.assertEqual(edges.feed({0xA0}), DefenseInputs(dodge=1))
        self.assertEqual(edges.feed({0xA0}), DefenseInputs())
        self.assertEqual(edges.feed({0xA0, VK_LBUTTON}), DefenseInputs(attack=1))
        self.assertEqual(edges.feed({VK_LBUTTON, VK_RBUTTON}), DefenseInputs(dodge=1))
        self.assertEqual(edges.feed(set()), DefenseInputs())
        self.assertEqual(edges.feed({VK_LBUTTON}), DefenseInputs(attack=1))

    def test_focus_loss_and_first_held_keys_are_not_counted(self):
        edges = DefenseEdges('lshift')
        self.assertEqual(edges.feed({VK_LBUTTON}), DefenseInputs())
        self.assertEqual(edges.feed(None), DefenseInputs())
        self.assertEqual(edges.feed({VK_RBUTTON}), DefenseInputs())
        self.assertEqual(edges.feed(set()), DefenseInputs())
        self.assertEqual(edges.feed({VK_RBUTTON}), DefenseInputs(dodge=1))

    def test_subset_and_custom_binding(self):
        self.assertEqual(dodge_keys('Mouse4'), {VK_RBUTTON, 0x05})
        self.assertEqual(dodge_keys('X'), {VK_RBUTTON, ord('X')})
        self.assertEqual(dodge_keys('unknown'), {VK_RBUTTON})
        edges = DefenseEdges('Mouse4')
        self.assertEqual(edges.keys, {VK_LBUTTON, VK_RBUTTON, 0x05})
        edges.feed(set())
        self.assertEqual(edges.feed({0x41}), DefenseInputs())
        self.assertEqual(edges.feed({0x05, VK_RBUTTON}), DefenseInputs(dodge=1))

    def test_non_postmessage_backend_does_not_sample(self):
        with patch('src.task.toa_manual_defense.sys.platform', 'win32'):
            monitor, reason = ManualDefenseMonitor.for_interaction(object(), 'lshift')
        self.assertIsNone(monitor)
        self.assertIn('PostMessage', reason)

    def test_non_windows_does_not_sample(self):
        with patch('src.task.toa_manual_defense.sys.platform', 'linux'):
            monitor, reason = ManualDefenseMonitor.for_interaction(object(), 'lshift')
        self.assertIsNone(monitor)
        self.assertIn('Windows', reason)

    def test_win32_sampler_only_queries_configured_keys_in_foreground(self):
        backend = type('PostMessageInteraction', (), {})()
        backend.hwnd_window = SimpleNamespace(hwnd=42)
        user32 = Mock()
        user32.GetAncestor.return_value = 42
        user32.IsWindow.return_value = 1
        user32.GetForegroundWindow.return_value = 99
        user32.GetAsyncKeyState.side_effect = lambda k: -32768 if k == VK_RBUTTON else 1
        active = Mock(return_value=True)
        with patch('src.task.toa_manual_defense.sys.platform', 'win32'), \
                patch.object(ctypes, 'WinDLL', return_value=user32, create=True):
            monitor, reason = ManualDefenseMonitor.for_interaction(backend, 'lshift', active=active)
        self.assertEqual(reason, '')
        self.assertIsNone(monitor.sample(monitor.edges.keys))
        user32.GetAsyncKeyState.assert_not_called()
        user32.GetForegroundWindow.return_value = 42
        active.return_value = False
        self.assertIsNone(monitor.sample(monitor.edges.keys))
        user32.GetAsyncKeyState.assert_not_called()
        active.return_value = True
        self.assertEqual(monitor.sample(monitor.edges.keys), {VK_RBUTTON})
        self.assertEqual({c.args[0] for c in user32.GetAsyncKeyState.call_args_list},
                         {VK_LBUTTON, VK_RBUTTON, 0xA0})
        # The low bit alone is ignored; a change mid-sample is discarded.
        user32.GetForegroundWindow.side_effect = [42, 99]
        self.assertIsNone(monitor.sample(monitor.edges.keys))

    def test_worker_aggregates_and_clears_counts_on_drain(self):
        samples = iter([set(), {0xA0}, set(), {VK_LBUTTON}, set()])
        complete = threading.Event()

        def sample(keys):
            try:
                return next(samples)
            except StopIteration:
                complete.set()
                return set()

        monitor = ManualDefenseMonitor('lshift', sample)
        monitor.POLL_SECONDS = .001
        monitor.start()
        try:
            self.assertTrue(complete.wait(1))
        finally:
            monitor.stop()
        self.assertEqual(monitor.drain(), (DefenseInputs(1, 1), False))
        self.assertEqual(monitor.drain(), (DefenseInputs(), False))
        self.assertFalse(monitor._thread.is_alive())

    def test_worker_failure_is_reported_once_and_nonfatal(self):
        failed = threading.Event()

        def sample(keys):
            failed.set()
            raise OSError('unavailable')

        monitor = ManualDefenseMonitor('lshift', sample)
        monitor.start()
        try:
            self.assertTrue(failed.wait(1))
        finally:
            monitor.stop()
        self.assertEqual(monitor.drain(), (DefenseInputs(), True))
        self.assertEqual(monitor.drain(), (DefenseInputs(), False))
