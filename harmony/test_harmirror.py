import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("harmirror", Path(__file__).with_name("harmirror.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Tests(unittest.TestCase):
    def test_prefers_native_usb(self):
        devices = "100.99.1.1:9711 TCP Connected althdc hdc\nSERIAL USB Connected localhost hdc\n"
        self.assertEqual(module.choose_hdc(devices), "SERIAL")

    def test_requires_explicit_ambiguous_device(self):
        devices = "ONE USB Connected localhost hdc\nTWO USB Connected localhost hdc\n"
        with self.assertRaises(module.Failure):
            module.choose_hdc(devices)
        self.assertEqual(module.choose_hdc(devices, "TWO"), "TWO")

    def test_rejects_offline_device(self):
        with self.assertRaises(module.Failure):
            module.choose_hdc("SERIAL USB Offline localhost hdc", "SERIAL")

    def test_requires_android_framework(self):
        self.assertEqual(module.android_release("16\n"), "16")
        for value in ["", "getprop: inaccessible or not found", "HarmonyOS localhost kernel"]:
            with self.assertRaises(module.Failure):
                module.android_release(value)

    def test_outer_requires_explicit_play_or_record(self):
        with self.assertRaises(module.Failure):
            module.main(["outer"])

    def test_view_window_does_not_accept_input_commands(self):
        with self.assertRaises(module.Failure):
            module.main(["outer", "--play", "--tap", "10", "20"])

    def test_ports_are_bounded(self):
        for value in [0, 80, 65536]:
            with self.assertRaises(module.Failure):
                module.port(value)
        self.assertEqual(module.port(5041), 5041)

    def test_config_no_unknown_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"password": "do not store secrets here"}')
            with self.assertRaises(module.Failure):
                module.load_config(path)


if __name__ == "__main__":
    unittest.main()
