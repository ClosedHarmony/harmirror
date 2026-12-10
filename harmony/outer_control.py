"""Explicit, bounded outer-host uitest input commands; no clipboard polling."""
import shlex


class ControlError(RuntimeError):
    pass


def control_command(args):
    operations = [args.tap is not None, args.swipe is not None, args.key is not None, args.text is not None]
    if sum(operations) != 1:
        raise ControlError("Choose exactly one --tap, --swipe, --key or --text operation")
    command = ["uitest", "uiInput"]
    if args.tap is not None:
        if any(not 0 <= value <= 32767 for value in args.tap):
            raise ControlError("Tap coordinates out of range")
        command += ["click", *map(str, args.tap)]
    elif args.swipe is not None:
        if any(not 0 <= value <= 32767 for value in args.swipe) or not 200 <= args.velocity <= 40000:
            raise ControlError("Swipe coordinates/velocity out of range")
        command += ["swipe", *map(str, args.swipe), str(args.velocity)]
    elif args.key is not None:
        if args.key not in {"Home", "Back", "Power"}:
            raise ControlError("Unsupported uitest key")
        command += ["keyEvent", args.key]
    else:
        if not args.text or len(args.text.encode()) > 4096 or any(c in args.text for c in "\0\r\n"):
            raise ControlError("Text must be one nonempty line of at most 4096 bytes")
        command += ["text", args.text]
    return " ".join(shlex.quote(item) for item in command)
