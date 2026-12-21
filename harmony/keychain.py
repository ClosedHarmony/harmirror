"""macOS Keychain storage for the lock-screen credential.

The secret never enters harmirror's config files, logs, argv of a remote
shell, or the repository. `security` is invoked with the password on stdin so
it does not appear in this process's argv either.
"""
import subprocess

SERVICE = "harmirror-unlock"


class KeychainError(RuntimeError):
    pass


def _run(arguments, secret=None):
    try:
        result = subprocess.run(
            ["security", *arguments],
            input=secret.encode() if secret is not None else None,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise KeychainError("keychain unavailable: %s" % error) from error
    message = (result.stderr or "").strip()
    if result.returncode:
        if "could not be found" in message or "User interaction is not allowed" in message:
            return None, message
        raise KeychainError(message or "keychain error %d" % result.returncode)
    return result.stdout, message


def exists():
    stdout, _ = _run(["find-generic-password", "-s", SERVICE])
    return stdout is not None


def load():
    stdout, message = _run(["find-generic-password", "-s", SERVICE, "-w"])
    if stdout is None:
        if "User interaction is not allowed" in message:
            raise KeychainError("keychain access was denied or needs an unlocked login keychain")
        return None
    return stdout.rstrip("\n")


def store(secret):
    if not secret or len(secret) > 64 or "\n" in secret or "\r" in secret or "\0" in secret:
        raise KeychainError("refusing an empty, multi-line or oversized secret")
    if not secret.isdigit():
        raise KeychainError("the lock-screen credential must be numeric")
    if exists():
        _run(["delete-generic-password", "-s", SERVICE])
    stdout, stderr = _run(
        ["add-generic-password", "-U", "-a", "lockscreen", "-s", SERVICE, "-w"],
        secret=secret + "\n",
    )
    if stdout is None:
        raise KeychainError("keychain refused to store the secret: " + stderr)
    return True


def forget():
    if not exists():
        return False
    _run(["delete-generic-password", "-s", SERVICE])
    return True
