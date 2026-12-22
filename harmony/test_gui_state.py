import os
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from unittest.mock import Mock
from pathlib import Path
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    import gui
    import outer_sdk
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication, QPushButton, QMainWindow
except ImportError:
    gui = None


@unittest.skipIf(gui is None, "Install harmirror GUI requirements to run Qt tests")
class Tests(unittest.TestCase):
    def test_wait_until_unlocked_allows_window_manager_delay(self):
        states = iter([True, True, False])
        from unlock_controller import wait_until_unlocked
        self.assertTrue(wait_until_unlocked(lambda: next(states), timeout=1,
                                            sleep=lambda _: None))

    def test_operation_target_prefers_explicit_remote_endpoint(self):
        self.assertEqual(gui.operation_target(SimpleNamespace(video_hdc_target="netbird:9711"), "usb"), "netbird:9711")
        self.assertEqual(gui.operation_target(SimpleNamespace(video_hdc_target=None), "usb"), "usb")

    def test_recording_waits_for_keyframe_and_refuses_overwrite(self):
        sink=gui.Sink(gui.Events())
        sink.configuration=b"config"
        sink.codec=Mock()
        sink.codec.decode.return_value=[]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.h264"
            sink.start_recording(path)
            sink.feed(b"discard",0)
            sink.feed(b"key",2)
            sink.feed(b"frame",0)
            sink.stop_recording()
            self.assertEqual(path.read_bytes(),b"configkeyframe")
            with self.assertRaises(FileExistsError):
                sink.start_recording(path)
            self.assertEqual(path.read_bytes(),b"configkeyframe")

    def test_buttons_and_overlay_follow_both_channels(self):
        args = SimpleNamespace(view_only=False, protected_window_debug=False, duration=30)
        errors = []

        def fake_capture(args, hdc, target):
            args._gui_sink.stop.wait(5)

        def window():
            return next(w for w in QApplication.topLevelWidgets()
                        if isinstance(w, QMainWindow) and w.isVisible())

        def buttons():
            return {b.text(): b for b in window().findChildren(QPushButton)}

        def step(function):
            def wrapped():
                try:
                    function()
                except BaseException as error:
                    errors.append(error)
                    window().close()
            return wrapped

        def initial():
            self.assertFalse(buttons()["主页"].isEnabled())
            self.assertFalse(buttons()["输入文本"].isEnabled())
            args._gui_sink.events.connected.emit(True)
            self.assertFalse(buttons()["主页"].isEnabled())
            args._gui_sink.latest = QImage(8, 16, QImage.Format.Format_RGB888)
            args._gui_sink.events.video_ready.emit(True)

        def connected():
            self.assertTrue(buttons()["主页"].isEnabled())
            self.assertTrue(buttons()["输入文本"].isEnabled())
            args._gui_sink.events.connected.emit(False)

        def disconnected():
            self.assertFalse(buttons()["主页"].isEnabled())
            self.assertFalse(buttons()["截图"].isEnabled())
            self.assertTrue(buttons()["重新连接"].isEnabled())
            screen = window().findChild(gui.Screen)
            self.assertFalse(screen.connection_state)
            self.assertIn("断开", screen.connection_message)
            args._gui_sink.events.connected.emit(True)

        def restored():
            self.assertTrue(buttons()["主页"].isEnabled())
            args._gui_sink.events.ended.emit("")
            args._gui_sink.events.connected.emit(True)

        def ended():
            self.assertFalse(buttons()["主页"].isEnabled())
            self.assertIn("结束", window().findChild(gui.Screen).connection_message)
            window().close()

        app = QApplication.instance() or QApplication([])
        for delay, function in [(50, initial), (100, connected), (150, disconnected), (200, restored), (250, ended)]:
            QTimer.singleShot(delay, step(function))
        with patch.object(outer_sdk, "capture", fake_capture):
            self.assertEqual(gui.launch(args, "not-used", "not-used"), 0)
        self.assertFalse(errors, repr(errors))


if __name__ == "__main__":
    unittest.main()
