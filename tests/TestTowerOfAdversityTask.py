import unittest
from unittest.mock import Mock, patch

from config import config
from src.scene.WWScene import WWScene
from src.task.BaseCombatTask import BaseCombatTask
from src.task.TowerOfAdversityTask import TowerOfAdversityTask
from src.task.WWOneTimeTask import WWOneTimeTask


class TestTowerOfAdversityTask(unittest.TestCase):
    def setUp(self):
        self.scene = WWScene()
        self.executor = Mock(scene=self.scene, debug=False)
        self.task = TowerOfAdversityTask(self.executor, None)
        self.task.tr = str
        self.task.config = dict(self.task.default_config)

    def test_saved_defaults(self):
        expected = {
            'Target Stars': 3,
            'Maximum Retries': 3,
            'Automatically Start Challenge': True,
            'Use Liberation': True,
            'Auto Target': True,
            'Retry Failed Challenges': True,
            'Stop When Target Stars Are Achieved': True,
            'Retry Successful Clears Below Target Stars': False,
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertIs(type(self.task.default_config[key]), type(value))
                self.assertEqual(value, self.task.default_config[key])
                self.assertIn(key, self.task.config_description)

    def test_registration_is_manual_one_time_task(self):
        registration = ['src.task.TowerOfAdversityTask', 'TowerOfAdversityTask']
        self.assertEqual(1, config['onetime_tasks'].count(registration))
        self.assertNotIn(registration, config['trigger_tasks'])
        self.assertIsInstance(self.task, WWOneTimeTask)
        self.assertIsInstance(self.task, BaseCombatTask)
        self.assertFalse(self.task.support_schedule_task)

    def test_config_bounds(self):
        for key, maximum in [('Target Stars', 3), ('Maximum Retries', 10)]:
            for value in (0, maximum):
                with self.subTest(key=key, value=value):
                    self.assertIsNone(self.task.validate_config(key, value))
            for value in (-1, maximum + 1, 2.5, '3', True):
                with self.subTest(key=key, value=value):
                    self.assertTrue(self.task.validate_config(key, value))

    def test_preview_does_not_send_game_input(self):
        self.task.log_info = Mock()
        self.task.click = Mock()
        self.task.send_key = Mock()
        with patch.object(WWOneTimeTask, 'run') as startup:
            self.task.run()
        startup.assert_not_called()
        self.task.click.assert_not_called()
        self.task.send_key.assert_not_called()
        self.task.log_info.assert_called_once()
        self.assertIn('No game actions were taken', self.task.log_info.call_args.args[0])
        self.assertTrue(self.task.log_info.call_args.kwargs['notify'])


if __name__ == '__main__':
    unittest.main()
