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

    def test_no_recording(self):
        for extra in [dict(record="secret.h264"), dict(play=False)]:
            with self.assertRaises(module.ProtectedCaptureError):
                module.options(args(protected_window_debug=True, capture_app_pid=100,
                                    capture_window_id=[1], **extra))

    def test_no_time_limit_and_long_sessions_supported(self):
        for duration in (0,301,7200):
            self.assertTrue(module.options(args(protected_window_debug=True, capture_app_pid=100,
                                                capture_window_id=[1], duration=duration)))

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

    def test_lockscreen_preset_is_narrow(self):
        metadata = "SCBScreenLock13 0 3613 16 2110\nSCBDesktop8 0 3613 11 2001\nOtherApp 0 99 30 1\n"
        self.assertEqual(module.lockscreen_scope(metadata), (3613, [16]))
        with self.assertRaises(module.ProtectedCaptureError):
            module.lockscreen_scope(metadata + "SCBScreenLockOther 0 5000 22 2110\n")
        with self.assertRaises(module.ProtectedCaptureError):
            module.lockscreen_scope("SCBScreenLock 1 3613 16 2110\n")


if __name__ == "__main__":
    unittest.main()
