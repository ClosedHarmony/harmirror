import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("outer_sdk", Path(__file__).with_name("outer_sdk.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def varint(value):
    result = bytearray()
    while value >= 128:
        result.append(value & 127 | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def field(number, value):
    if isinstance(value, int):
        return varint(number << 3) + varint(value)
    return varint(number << 3 | 2) + varint(len(value)) + value


def entry(key, value):
    return field(3, field(1, key.encode()) + field(2, value))


class Tests(unittest.TestCase):
    def test_already_removed_forward_is_success(self):
        error = module.CaptureError("[Fail]Remove forward ruler failed, ruler is not exist tcp:12345 localabstract:scrcpy_grpc_socket")
        with patch.object(module, "hdc_call", side_effect=error):
            module.remove_forward("hdc", "target", 12345, module.SOCKET_NAME)

    def test_unrelated_cleanup_errors_are_not_suppressed(self):
        for message in ["[Fail][E001005] Device not found or connected", "[Fail]Permission denied",
                        "[Fail]Remove forward ruler failed, ruler is not exist tcp:99999 localabstract:scrcpy_grpc_socket"]:
            with self.subTest(message=message), patch.object(module, "hdc_call", side_effect=module.CaptureError(message)):
                with self.assertRaises(module.CaptureError):
                    module.remove_forward("hdc", "target", 12345, module.SOCKET_NAME)

    def test_device_disconnect_classification_is_specific(self):
        self.assertTrue(module.disconnected_device(module.CaptureError("[Fail][E001005] Device not found or connected")))
        self.assertFalse(module.disconnected_device(module.CaptureError("Permission denied")))

    def test_protected_endpoint_accepts_root_tcp_without_usb(self):
        with patch.object(module, "hdc_call", side_effect=[
            "100.99.52.94:9711 TCP Connected localhost hdc\n",
            "0\n",
        ]):
            self.assertEqual(module.protected_endpoint_rows("hdc", "100.99.52.94:9711"),
                             [["100.99.52.94:9711", "TCP", "Connected", "localhost", "hdc"]])

    def test_protected_endpoint_rejects_non_root_transport(self):
        with patch.object(module, "hdc_call", side_effect=["SERIAL USB Connected localhost hdc\n", "2000\n"]):
            with self.assertRaises(module.CaptureError):
                module.protected_endpoint_rows("hdc", "SERIAL")

    def test_frame(self):
        data = b"\0\0\0\1\x67abc"
        message = entry("data", field(5, data)) + entry("len", field(1, len(data))) + entry("flags", field(1, 8))
        self.assertEqual(module.decode_frame(message), (data, None, 8))

    def test_length_mismatch(self):
        with self.assertRaises(module.CaptureError):
            module.decode_frame(entry("data", field(5, b"abc")) + entry("len", field(1, 10)))

    def test_truncated_and_overflow(self):
        for data in [b"\x0a\xff", b"\xff" * 10, b"\x0a\x08x", b"\x00"]:
            with self.assertRaises(module.CaptureError):
                module.parse_fields(data)

    def test_unknown_fields(self):
        self.assertEqual(module.decode_frame(field(20, 5) + entry("data", field(5, b"abc"))), (b"abc", None, None))

    def test_duplicate_map(self):
        with self.assertRaises(module.CaptureError):
            module.decode_frame(entry("data", field(5, b"a")) * 2)

    def test_owned_processes_only(self):
        output = "root 111 1 0 12:00 ? 00:00:00 uitest start-daemon singleness --extension-name ours.z.so\n"
        output += "root 112 1 0 12:00 ? 00:00:00 uitest start-daemon singleness --extension-name other.z.so\n"
        output += "root 113 1 0 12:00 ? 00:00:00 sh -c uitest start-daemon --extension-name ours.z.so\n"
        self.assertEqual(module.extension_pids(output, "ours.z.so"), {111})

    def test_harmirror_processes_are_scoped_to_private_directory(self):
        output = "root 111 1 0 12:00 ? 00:00:00 uitest start-daemon --extension-name harmirror_old/libharmirror_old.z.so\n"
        output += "root 112 1 0 12:00 ? 00:00:00 uitest start-daemon --extension-name other/libother.z.so\n"
        self.assertEqual(module.harmirror_process_pids(output), {111})

    def test_socket_owner_must_match(self):
        listing = "0000: 00000002 00000000 00010000 0001 01 54321 @scrcpy_grpc_socket\n"
        with patch.object(module, "hdc_call", side_effect=[listing, "3 -> socket:[54321]"]):
            self.assertTrue(module.verify_owner("hdc", "target", {111}))
        with patch.object(module, "hdc_call", side_effect=[listing, "3 -> socket:[99999]"]):
            self.assertFalse(module.verify_owner("hdc", "target", {111}))

    def test_ambiguous_socket_rejected(self):
        listing = "0000: 2 0 10000 1 01 11111 @scrcpy_grpc_socket\n0000: 2 0 10000 1 01 22222 @scrcpy_grpc_socket\n"
        with patch.object(module, "hdc_call", return_value=listing):
            self.assertFalse(module.verify_owner("hdc", "target", {111}))


if __name__ == "__main__":
    unittest.main()
