import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("model", Path(__file__).with_name("gui_model.py"))
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


class Tests(unittest.TestCase):
    def test_needs_both_channels(self):
        state=model.SessionState()
        self.assertEqual(state.phase,"connecting")
        self.assertFalse(state.input_enabled)
        state.control(True)
        self.assertFalse(state.input_enabled)
        self.assertTrue(state.power_enabled)
        state.video(True)
        self.assertTrue(state.input_enabled)

    def test_disconnect_and_recovery(self):
        state=model.SessionState()
        state.video(True);state.control(True)
        state.control(False)
        self.assertEqual(state.phase,"disconnected")
        self.assertFalse(state.input_enabled)
        self.assertFalse(state.media_enabled)
        self.assertFalse(state.power_enabled)
        state.control(True)
        self.assertEqual(state.phase,"connected")

    def test_finished_cannot_reenable(self):
        state=model.SessionState()
        state.video(True);state.control(True);state.end()
        state.control(True);state.video(True)
        self.assertEqual(state.phase,"disconnected")
        self.assertFalse(state.input_enabled)

    def test_view_only_and_protected(self):
        state=model.SessionState(view_only=True)
        state.video(True)
        self.assertEqual(state.phase,"connected")
        self.assertFalse(state.input_enabled)
        self.assertTrue(state.media_enabled)
        state=model.SessionState(protected=True)
        state.video(True);state.control(True)
        self.assertTrue(state.input_enabled)
        self.assertFalse(state.text_enabled)
        self.assertFalse(state.media_enabled)

    def test_letterbox_mapping(self):
        self.assertEqual(model.map_point(500, 250, 1000, 500, 500, 1000), (250, 500))
        self.assertIsNone(model.map_point(100, 250, 1000, 500, 500, 1000))
        self.assertEqual(model.map_point(0, 0, 1000, 500, 500, 1000, True), (0, 0))

    def test_resize_and_orientation(self):
        self.assertEqual(model.map_point(250, 500, 500, 1000, 1000, 2000), (500, 1000))
        self.assertEqual(model.map_point(500, 250, 1000, 500, 2000, 1000), (1000, 500))

    def test_no_password_in_key_payload(self):
        self.assertEqual(model.ascii_key("5"), (2005, False))
        self.assertEqual(model.ascii_key("A"), (2017, True))
        self.assertIsNone(model.ascii_key("汉"))


if __name__ == "__main__":
    unittest.main()
