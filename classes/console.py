"""Настройка UTF-8 для stdout/stderr.

На Windows при перенаправлении вывода (pipe, лог, CI, PowerShell) Python
берёт кодировку локали (cp1251/cp866), и русский текст в логах превращается
в кракозябры или ``?``. Принудительный UTF-8 в точках входа решает проблему.
"""

from __future__ import annotations

import sys


def configure_utf8_stdio() -> None:
    """Переводит stdout/stderr в UTF-8, если поток это поддерживает."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            # Поток уже закрыт или не является TextIOWrapper — не мешаем запуску.
            pass
