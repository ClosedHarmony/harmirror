"""macOS Keychain storage for the lock-screen credential."""
import ctypes
import ctypes.util

SERVICE = b"harmirror-unlock"
ACCOUNT = b"lockscreen"
ERR_NOT_FOUND = -25300
ERR_INTERACTION_NOT_ALLOWED = -25308


class KeychainError(RuntimeError):
    pass


def _security():
    path = ctypes.util.find_library("Security") or "/System/Library/Frameworks/Security.framework/Security"
    try:
        library = ctypes.CDLL(path)
    except OSError as error:
        raise KeychainError("macOS Keychain unavailable: %s" % error) from error
    library.SecKeychainFindGenericPassword.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32,
        ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    library.SecKeychainFindGenericPassword.restype = ctypes.c_int32
    library.SecKeychainAddGenericPassword.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32,
        ctypes.c_char_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    ]
    library.SecKeychainAddGenericPassword.restype = ctypes.c_int32
    library.SecKeychainItemDelete.argtypes = [ctypes.c_void_p]
    library.SecKeychainItemDelete.restype = ctypes.c_int32
    library.SecKeychainItemFreeContent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    library.SecKeychainItemFreeContent.restype = ctypes.c_int32
    return library


def _find():
    security = _security()
    length = ctypes.c_uint32()
    data = ctypes.c_void_p()
    item = ctypes.c_void_p()
    status = security.SecKeychainFindGenericPassword(
        None, len(SERVICE), SERVICE, len(ACCOUNT), ACCOUNT,
        ctypes.byref(length), ctypes.byref(data), ctypes.byref(item),
    )
    if status == ERR_NOT_FOUND:
        return None
    if status == ERR_INTERACTION_NOT_ALLOWED:
        raise KeychainError("keychain access was denied or needs an unlocked login keychain")
    if status != 0:
        raise KeychainError("keychain lookup failed (%d)" % status)
    try:
        value = ctypes.string_at(data, length.value)
    finally:
        security.SecKeychainItemFreeContent(None, data)
    return item, value


def exists():
    return _find() is not None


def load():
    found = _find()
    return None if found is None else found[1].decode("utf-8")


def store(secret):
    if not secret or len(secret) > 64 or "\n" in secret or "\r" in secret or "\0" in secret:
        raise KeychainError("refusing an empty, multi-line or oversized secret")
    if not secret.isdigit():
        raise KeychainError("the lock-screen credential must be numeric")
    security = _security()
    found = _find()
    if found is not None:
        status = security.SecKeychainItemDelete(found[0])
        if status != 0:
            raise KeychainError("keychain replacement failed (%d)" % status)
    item = ctypes.c_void_p()
    encoded = secret.encode("utf-8")
    buffer = ctypes.create_string_buffer(encoded)
    status = security.SecKeychainAddGenericPassword(
        None, len(SERVICE), SERVICE, len(ACCOUNT), ACCOUNT,
        len(encoded), ctypes.cast(buffer, ctypes.c_void_p), ctypes.byref(item),
    )
    if status != 0:
        raise KeychainError("keychain refused to store the secret (%d)" % status)
    return True


def forget():
    found = _find()
    if found is None:
        return False
    security = _security()
    status = security.SecKeychainItemDelete(found[0])
    if status != 0:
        raise KeychainError("keychain deletion failed (%d)" % status)
    return True
