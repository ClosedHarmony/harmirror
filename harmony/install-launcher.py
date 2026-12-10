#!/usr/bin/env python3
"""Install a user-local launcher without touching shell configuration."""
import os
from pathlib import Path
import shlex

source = Path(__file__).with_name("harmirror.py").resolve()
destination = Path.home() / ".local/bin/harmirror"
destination.parent.mkdir(parents=True, exist_ok=True)
venv_python = Path.home() / ".local/share/harmirror/venv/bin/python"
python = shlex.quote(str(venv_python)) if venv_python.is_file() else "python3"
content = '#!/bin/sh\nexec %s %s "$@"\n' % (python, shlex.quote(str(source)))
if destination.exists() or destination.is_symlink():
    if destination.is_symlink() or "harmirror.py" not in destination.read_text():
        raise SystemExit("Refusing to overwrite an unrelated existing launcher")
temporary = destination.with_name(destination.name + ".new")
fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o755)
try:
    with os.fdopen(fd, "w") as output:
        output.write(content)
    os.replace(temporary, destination)
finally:
    if temporary.exists():
        temporary.unlink()
print("Installed:", destination)
print("Add ~/.local/bin, Homebrew bin, and Android platform-tools to PATH.")
