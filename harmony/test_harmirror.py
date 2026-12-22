import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("harmirror", Path(__file__).with_name("harmirror.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Tests(unittest.TestCase):
    def test_reconnect_only_requested_endpoint(self):
        offline="100.99.1.2:9711 TCP Offline althdc hdc\n"
        connected="100.99.1.2:9711 TCP Connected althdc hdc\n"
        with patch.object(module,"run",side_effect=[offline,"Connect OK",connected]) as run:
            self.assertEqual(module.resolve_hdc("hdc","100.99.1.2:9711"),"100.99.1.2:9711")
            self.assertEqual(run.call_args_list[1].args[0],["hdc","tconn","100.99.1.2:9711"])

    def test_reconnects_requested_lan_endpoint(self):
        offline="192.168.1.20:9711 TCP Offline althdc hdc\n"
        connected="192.168.1.20:9711 TCP Connected althdc hdc\n"
        with patch.object(module,"run",side_effect=[offline,"Connect OK",connected]):
            self.assertEqual(module.resolve_hdc("hdc","192.168.1.20:9711"),"192.168.1.20:9711")

    def test_offline_gui_still_opens(self):
        with patch.object(module,"run",return_value="SERIAL USB Offline localhost hdc\n") as run:
            self.assertEqual(module.resolve_hdc("hdc","SERIAL",gui=True),"SERIAL")
            self.assertEqual(run.call_count,1)

    def test_prefers_native_usb(self):
        devices = "100.99.1.1:9711 TCP Connected althdc hdc\nSERIAL USB Connected localhost hdc\n"
        self.assertEqual(module.choose_hdc(devices), "SERIAL")

    def test_requires_explicit_ambiguous_device(self):
        devices = "ONE USB Connected localhost hdc\nTWO USB Connected localhost hdc\n"
        with self.assertRaises(module.Failure):
            module.choose_hdc(devices)
        self.assertEqual(module.choose_hdc(devices, "TWO"), "TWO")

    def test_interactive_selection_lists_usb_and_network_targets(self):
        devices = "100.99.52.94:9711 TCP Connected localhost hdc\nSERIAL USB Connected localhost hdc\n"
        shown = []
        self.assertEqual(module.select_hdc(devices, input_fn=lambda prompt: shown.append(prompt) or "1",
                                           output_fn=shown.append), "100.99.52.94:9711")
        self.assertIn("Connected HDC devices:", shown)
        self.assertTrue(any("SERIAL (USB)" in line for line in shown))

    def test_single_connected_target_is_selected_without_prompt(self):
        devices = "100.99.52.94:9711 TCP Connected localhost hdc\n"
        self.assertEqual(module.select_hdc(devices, input_fn=lambda _: self.fail("prompted")), "100.99.52.94:9711")

    def test_resolve_interactive_does_not_silently_prefer_usb(self):
        devices = "100.99.52.94:9711 TCP Connected localhost hdc\nSERIAL USB Connected localhost hdc\n"
        with patch.object(module, "run", return_value=devices), patch.object(module, "select_hdc", return_value="100.99.52.94:9711") as select:
            self.assertEqual(module.resolve_hdc("hdc", interactive=True), "100.99.52.94:9711")
            select.assert_called_once_with(devices)

    def test_rejects_offline_device(self):
        with self.assertRaises(module.Failure):
            module.choose_hdc("SERIAL USB Offline localhost hdc", "SERIAL")

    def test_requires_android_framework(self):
        self.assertEqual(module.android_release("16\n"), "16")
        for value in ["", "getprop: inaccessible or not found", "HarmonyOS localhost kernel"]:
            with self.assertRaises(module.Failure):
                module.android_release(value)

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
