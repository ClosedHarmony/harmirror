import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location("protected_capture", Path(__file__).with_name("protected_capture.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def args(**values):
    result = dict(protected_window_debug=False, capture_app_pid=None, capture_window_id=None,
                  play=True, record=None, duration=10)
    result.update(values)
    return SimpleNamespace(**result)


class Tests(unittest.TestCase):
    def test_default_off(self):
        self.assertEqual(module.options(args()), [])
        with self.assertRaises(module.ProtectedCaptureError):
            module.options(args(capture_app_pid=100, capture_window_id=[1]))

    def test_explicit_scoped_options(self):
        self.assertEqual(module.options(args(protected_window_debug=True, capture_app_pid=100,
                                             capture_window_id=[1, 2])),
                         ["-appPid", "100", "-windowsId", "1,2"])

    def test_no_recording_or_unbounded_session(self):
        for extra in [dict(record="secret.h264"), dict(play=False), dict(duration=301)]:
            with self.assertRaises(module.ProtectedCaptureError):
                module.options(args(protected_window_debug=True, capture_app_pid=100,
                                    capture_window_id=[1], **extra))

    def test_requires_valid_window_scope(self):
        for windows in [[], [0], [-1], [1, 1], list(range(1, 18))]:
            with self.assertRaises(module.ProtectedCaptureError):
                module.options(args(protected_window_debug=True, capture_app_pid=100,
                                    capture_window_id=windows))

    def test_metadata_owner(self):
        output = "WindowName DisplayId Pid WinId\nSCBScreenLock13 0 3613 16 2110\nOther 0 99 25 1\n"
        module.check_window_owner(output, 3613, [16])
        with self.assertRaises(module.ProtectedCaptureError):
            module.check_window_owner(output, 3613, [25])


if __name__ == "__main__":
    unittest.main()
