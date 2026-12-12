import importlib.util
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location("input", Path(__file__).with_name("sdk_input.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def connection(protected=False):
    c = module.Connection.__new__(module.Connection)
    c.protected = protected
    c.driver = "Driver#1"
    c.request = Mock(return_value=None)
    c.down = False
    c.last = (0, 0)
    return c


class Tests(unittest.TestCase):
    def test_unicode_framing(self):
        request = {"text": "汉字"}
        b = module.framed(request)
        self.assertTrue(b.startswith(module.HEAD))
        size = struct.unpack("!Q", b[len(module.HEAD):len(module.HEAD) + 8])[0]
        data = b[len(module.HEAD) + 8:-len(module.TAIL)]
        self.assertEqual(len(data), size)
        self.assertEqual(json.loads(data), request)

    def test_frame_size_bound(self):
        with self.assertRaises(ValueError):
            module.framed({"text": "x" * 20000})

    def test_touch_and_release_coordinates(self):
        c = connection()
        c.execute(1, struct.pack("!III", 1, 100, 200))
        self.assertTrue(c.down)
        c.execute(1, struct.pack("!III", 3, 100, 200))
        self.assertFalse(c.down)
        self.assertEqual(c.last, (100, 200))
        self.assertEqual(c.request.call_args.args[1]["api"], "touchUp")

    def test_protected_text_denied(self):
        c = connection(True)
        with self.assertRaises(ValueError):
            c.execute(3, struct.pack("!II", 100, 200) + b"private")
        c.request.assert_not_called()

    def test_text_uses_socket_api(self):
        c = connection()
        c.execute(3, struct.pack("!II", 100, 200) + "汉字".encode())
        params = c.request.call_args.args[1]
        self.assertEqual(params["api"], "Driver.inputText")
        self.assertEqual(params["args"], [{"x": 100, "y": 200}, "汉字"])

    def test_bad_packets(self):
        c = connection()
        for op, body in [(1, b"bad"), (2, b""), (4, struct.pack("!I", 100)), (99, b"")]:
            with self.assertRaises(ValueError):
                c.execute(op, body)

    def test_recent_tasks_uses_app_select(self):
        c = connection()
        c.execute(2, struct.pack("!I", 2720))
        self.assertEqual(c.request.call_args.args[1]["args"], [2720])


if __name__ == "__main__":
    unittest.main()
