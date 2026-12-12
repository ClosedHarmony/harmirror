import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("power", Path(__file__).with_name("display_power.py"))
power = importlib.util.module_from_spec(spec)
spec.loader.exec_module(power)


class Tests(unittest.TestCase):
    def test_idempotent(self):
        self.assertIsNone(power.desired_command(1, "Current State: AWAKE Reason: SHELL"))
        self.assertIsNone(power.desired_command(2, "Current State: INACTIVE"))

    def test_explicit_actions(self):
        self.assertEqual(power.desired_command(1, "unknown"), "power-shell wakeup")
        self.assertEqual(power.desired_command(2, "Current State: AWAKE"), "power-shell suspend")
        with self.assertRaises(ValueError):
            power.desired_command(3, "Current State: AWAKE")
