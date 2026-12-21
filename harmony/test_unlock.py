import importlib.util
import struct
from pathlib import Path
import unittest
from unittest.mock import patch


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keychain = load("keychain")
unlock = load("unlock")


class FakeCompleted:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class KeychainTests(unittest.TestCase):
    def test_load_missing_returns_none(self):
        with patch.object(keychain.subprocess, "run", return_value=FakeCompleted(44, "", "SecKeychainSearchCopyNext: The specified item could not be found in the keychain.")):
            self.assertIsNone(keychain.load())

    def test_load_denied_is_error(self):
        with patch.object(keychain.subprocess, "run", return_value=FakeCompleted(36, "", "User interaction is not allowed.")):
            with self.assertRaises(keychain.KeychainError):
                keychain.load()

    def test_store_passes_secret_on_stdin_not_argv(self):
        calls = []
        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs.get("input")))
            return FakeCompleted(0, "", "")
        with patch.object(keychain.subprocess, "run", side_effect=fake_run), patch.object(keychain, "exists", return_value=False):
            keychain.store("1234")
        argv, stdin = calls[-1]
        self.assertNotIn("1234", argv)
        self.assertEqual(stdin, b"1234\n")

    def test_store_rejects_unsafe_secret(self):
        for bad in ["", "12\n34", "1\0", "x" * 65, "12a"]:
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(keychain.KeychainError):
                    keychain.store(bad)

    def test_forget_when_absent(self):
        with patch.object(keychain, "exists", return_value=False):
            self.assertFalse(keychain.forget())


def layout(*nodes):
    return {"attributes": {}, "children": list(nodes)}


def key(digit, x, y, size=100):
    return {"attributes": {"text": str(digit), "bounds": "[%d,%d][%d,%d]" % (x, y, x + size, y + size)}}


class KeypadTests(unittest.TestCase):
    def test_parses_all_digits(self):
        nodes = [key(d, 100 + (d % 3) * 200, 800 + (d // 3) * 200) for d in range(10)]
        buttons = unlock.keypad_buttons(layout(*nodes))
        self.assertEqual(set(buttons), set(range(10)))
        self.assertEqual(buttons[5], (550, 1050))

    def test_missing_digit_is_error(self):
        nodes = [key(d, 100 + (d % 3) * 200, 800 + (d // 3) * 200) for d in range(9)]
        with self.assertRaises(unlock.UnlockError):
            unlock.keypad_buttons(layout(*nodes))

    def test_ambiguous_layout_is_error(self):
        nodes = [key(d, 0, 0) for d in range(10)] + [key(1, 500, 500)]
        with self.assertRaises(unlock.UnlockError):
            unlock.keypad_buttons(layout(*nodes))

    def test_accepts_raw_json_string(self):
        import json
        nodes = [key(d, 100 + (d % 3) * 200, 800 + (d // 3) * 200) for d in range(10)]
        self.assertEqual(len(unlock.keypad_buttons(json.dumps(layout(*nodes)))), 10)

    def test_invalid_json_is_error(self):
        with self.assertRaises(unlock.UnlockError):
            unlock.keypad_buttons("not json")


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.buttons = {d: (d * 10, d * 10 + 5) for d in range(10)}

    def test_plan_types_each_digit_then_enter(self):
        steps = unlock.plan("204", self.buttons)
        downs = [s for s in steps if s[0] == "down"]
        self.assertEqual([s[1:] for s in downs], [(20, 25), (0, 5), (40, 45)])
        self.assertEqual(steps[-1], ("key", unlock.KEYCODE_ENTER))

    def test_plan_with_enter_point(self):
        steps = unlock.plan("1", self.buttons, enter_point=(5, 600))
        self.assertEqual(steps[-2:], [("down", 5, 600), ("up", 5, 600)])

    def test_rejects_non_numeric(self):
        for bad in ["", "12a4", "12 4"]:
            with self.assertRaises(unlock.UnlockError):
                unlock.plan(bad, self.buttons)

    def test_run_plan_emits_touch_packets_in_order(self):
        submitted = []
        sleeps = []
        def record(op, body):
            submitted.append((op, struct.unpack("!III", body) if op == 1 else struct.unpack("!I", body)))
        unlock.run_plan(unlock.plan("7", self.buttons), record, sleep=sleeps.append)
        self.assertEqual(submitted, [(1, (1, 70, 75)), (1, (3, 70, 75)), (2, (unlock.KEYCODE_ENTER,))])
        self.assertEqual(sleeps, [0.09])

    def test_unlock_returns_only_length(self):
        layout_nodes = [key(d, 100 + (d % 3) * 200, 800 + (d // 3) * 200) for d in range(10)]
        submitted = []
        typed = unlock.unlock(lambda: "123", lambda: layout(*layout_nodes), lambda op, body: submitted.append(op), sleep=lambda _: None)
        self.assertEqual(typed, 3)
        self.assertNotIn("123", repr(submitted))

    def test_unlock_without_credential(self):
        with self.assertRaises(unlock.UnlockError):
            unlock.unlock(lambda: None, lambda: {}, lambda op, body: None)


if __name__ == "__main__":
    unittest.main()
