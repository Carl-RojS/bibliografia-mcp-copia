"""Lectura local de credenciales sin escribirlas ni registrarlas."""

import os
import sys


def read_credential(name: str) -> str | None:
    """Lee el entorno y, en Windows, el registro persistente del usuario."""
    value = os.environ.get(name)
    if value and value.strip():
        return value.strip()
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as registry:
                value, _ = winreg.QueryValueEx(registry, name)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        except OSError:
            pass
    return None
