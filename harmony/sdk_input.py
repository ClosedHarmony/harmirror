"""Local SDK agent RPC. Input stays in memory/socket data, never exec argv.

Framing reference: HdcMirror's documented uitest input channel. No vendor
binary or third-party implementation is embedded in this module.
"""
import json
import socket
import struct

HEAD = b"_uitestkit_rpc_message_head_"
TAIL = b"_uitestkit_rpc_message_tail_"
MODULE = "com.ohos.devicetest.hypiumApiHelper"


def framed(request):
    data = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
    if len(data) > 16384:
        raise ValueError("SDK input message exceeds size limit")
    return HEAD + struct.pack("!Q", len(data)) + data + TAIL


class Connection:
    def __init__(self, port, protected=False):
        self.socket = socket.create_connection(("127.0.0.1", port), 3)
        self.socket.settimeout(5)
        self.pending = b""
        self.protected = protected
        self.down = False
        self.last = (0, 0)
        self.driver = None
        try:
            self.driver = self.request("callHypiumApi", {"api": "Driver.create", "this": None, "args": []})
            if not isinstance(self.driver, str) or not self.driver.startswith("Driver#") or len(self.driver) > 128:
                raise ValueError("SDK did not create a valid input Driver")
        except Exception:
            self.socket.close()
            raise

    def request(self, method, params):
        self.socket.sendall(framed({"module": MODULE, "method": method, "params": params}))
        decoder = json.JSONDecoder()
        while True:
            try:
                text = self.pending.decode("utf-8").lstrip()
                response, end = decoder.raw_decode(text)
                self.pending = text[end:].encode()
                if not isinstance(response, dict):
                    raise ValueError("Invalid SDK input response")
                if response.get("exception"):
                    raise ValueError("SDK rejected input operation")
                return response.get("result")
            except (json.JSONDecodeError, UnicodeDecodeError):
                chunk = self.socket.recv(4096)
                if not chunk:
                    raise OSError("SDK input connection closed")
                self.pending += chunk
                if len(self.pending) > 65536:
                    raise ValueError("SDK input response exceeds size limit")

    def call(self, api, args):
        return self.request("callHypiumApi", {"api": api, "this": self.driver, "args": args})

    def execute(self, op, body):
        if op == 1 and len(body) == 12:
            stage, x, y = struct.unpack("!III", body)
            if stage not in (1, 2, 3) or max(x, y) > 32767:
                raise ValueError("Invalid touch")
            if (stage == 1 and self.down) or (stage != 1 and not self.down):
                raise ValueError("Out-of-order touch")
            api = {1: "touchDown", 2: "touchMove", 3: "touchUp"}[stage]
            self.request("Gestures", {"api": api, "args": {"x": x, "y": y}})
            self.down, self.last = stage != 3, (x, y)
        elif op == 2 and len(body) == 4:
            key = struct.unpack("!I", body)[0]
            if key > 65535:
                raise ValueError("Key code out of range")
            self.call("Driver.triggerKey", [key])
        elif op == 4 and len(body) == 4:
            key = struct.unpack("!I", body)[0]
            if key not in (1, 2):
                raise ValueError("Invalid navigation key")
            self.call("Driver.pressBack", []) if key == 2 else self.call("Driver.triggerKey", [1])
        elif op == 6 and len(body) in (8, 12):
            keys = list(struct.unpack("!" + "I" * (len(body) // 4), body))
            if max(keys) > 65535:
                raise ValueError("Key code out of range")
            self.call("Driver.triggerCombineKeys", keys)
        elif op == 3 and 8 < len(body) <= 4104:
            if self.protected:
                raise ValueError("Text is disabled in protected sessions")
            x, y = struct.unpack("!II", body[:8])
            text = body[8:].decode("utf-8")
            if max(x, y) > 32767 or "\0" in text:
                raise ValueError("Invalid text input")
            self.call("Driver.inputText", [{"x": x, "y": y}, text])
        elif op == 5 and not body:
            self.call("Driver.getDisplaySize", [])
        else:
            raise ValueError("Unsupported input operation")

    def close(self):
        try:
            if self.down:
                self.request("Gestures", {"api": "touchUp", "args": {"x": self.last[0], "y": self.last[1]}})
        except (OSError, ValueError):
            pass
        finally:
            self.socket.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
