import importlib.util
import struct
import ctypes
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


class KeychainTests(unittest.TestCase):
    def test_load_missing_returns_none(self):
        with patch.object(keychain, "_find", return_value=None):
            self.assertIsNone(keychain.load())

    def test_load_denied_is_error(self):
        with patch.object(keychain, "_find", side_effect=keychain.KeychainError("keychain access was denied")):
            with self.assertRaises(keychain.KeychainError):
                keychain.load()

    def test_store_passes_secret_as_native_keychain_bytes(self):
        class FakeSecurity:
            def __init__(self):
                self.secret = None
            def SecKeychainAddGenericPassword(self, *args):
                self.secret = ctypes.string_at(args[6], args[5])
                return 0
        security = FakeSecurity()
        with patch.object(keychain, "_security", return_value=security), patch.object(keychain, "_find", return_value=None):
            keychain.store("1234")
        self.assertEqual(security.secret, b"1234")

    def test_store_rejects_unsafe_secret(self):
        for bad in ["", "12\n34", "1\0", "x" * 65, "12a"]:
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(keychain.KeychainError):
                    keychain.store(bad)

    def test_forget_when_absent(self):
        with patch.object(keychain, "_find", return_value=None):
            self.assertFalse(keychain.forget())


def layout(*nodes):
    return {"attributes": {}, "children": list(nodes)}


def key(digit, x, y, size=100):
    return {"attributes": {"text": str(digit), "bounds": "[%d,%d][%d,%d]" % (x, y, x + size, y + size)}}


class KeypadTests(unittest.TestCase):
    def test_layout_lock_state_markers(self):
        self.assertTrue(unlock.layout_is_locked('{"id":"BouncerView_Screen_Lock_Home"}'))
        self.assertTrue(unlock.layout_is_locked('{"id":"ScreenLockRootComponent"}'))
        self.assertFalse(unlock.layout_is_locked('{"id":"DesktopWindow"}'))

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

    def test_layout_ids_do_not_look_like_keypad_digits(self):
        clock = {"attributes": {"id": "Text_Digital_Text_0_0", "key": "session16",
                                 "type": "Text", "bounds": "[0,0][100,100]"}}
        with self.assertRaises(unlock.UnlockError):
            unlock.keypad_buttons(layout(clock))

    def test_maps_unlabelled_three_by_four_keypad(self):
        nodes = []
        for row in range(4):
            for column in range(3):
                x, y = 173 + column * 336, 1262 + row * 308
                nodes.append({"attributes": {"clickable": "true",
                    "bounds": "[%d,%d][%d,%d]" % (x, y, x + 238, y + 238)}})
        buttons = unlock.keypad_buttons(layout(*nodes))
        self.assertEqual(buttons[1], (292, 1381))
        self.assertEqual(buttons[0], (628, 2305))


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

    def test_reveal_keypad_swipes_from_layout_bottom(self):
        submitted = []
        sleeps = []
        unlock.reveal_keypad({"attributes": {"bounds": "[0,0][1256,2760]"}},
                             lambda op, body: submitted.append((op, struct.unpack("!III", body))),
                             sleep=sleeps.append)
        self.assertEqual(submitted, [(1, (1, 628, 2645)), (1, (2, 628, 1380)), (1, (3, 628, 1380))])
        self.assertEqual(sleeps, [0.06, 0.12, 0.35])


if __name__ == "__main__":
    unittest.main()
