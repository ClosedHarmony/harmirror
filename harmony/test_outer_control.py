import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
import shlex

spec = importlib.util.spec_from_file_location("control", Path(__file__).with_name("outer_control.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def args(**values):
    base = dict(tap=None, swipe=None, key=None, text=None, velocity=600)
    base.update(values)
    return SimpleNamespace(**base)


class Tests(unittest.TestCase):
    def test_key(self):
        self.assertEqual(module.control_command(args(key="Home")), "uitest uiInput keyEvent Home")

    def test_coordinates(self):
        self.assertEqual(module.control_command(args(tap=[10, 20])), "uitest uiInput click 10 20")
        with self.assertRaises(module.ControlError):
            module.control_command(args(tap=[-1, 20]))

    def test_one_operation(self):
        with self.assertRaises(module.ControlError):
            module.control_command(args(key="Home", tap=[0, 0]))
        with self.assertRaises(module.ControlError):
            module.control_command(args())

    def test_text_is_one_shell_argument(self):
        text = "hello'; touch /data/not-executed; '"
        self.assertEqual(shlex.split(module.control_command(args(text=text))), ["uitest", "uiInput", "text", text])
        with self.assertRaises(module.ControlError):
            module.control_command(args(text="two\nlines"))

    def test_velocity(self):
        with self.assertRaises(module.ControlError):
            module.control_command(args(swipe=[0, 0, 10, 10], velocity=100000))


if __name__ == "__main__":
    unittest.main()
