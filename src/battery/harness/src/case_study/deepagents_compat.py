from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable


RipgrepMethod = Callable[[Any, str, Path, str | None], Any]


def safe_ripgrep_search(
    backend: Any,
    original: RipgrepMethod,
    pattern: str,
    base_full: Path,
    include_glob: str | None,
) -> Any:
    try:
        return original(backend, pattern, base_full, include_glob)
    except AttributeError as exc:
        if "NoneType" not in str(exc) or "splitlines" not in str(exc):
            raise
        return backend._python_search(re.escape(pattern), base_full, include_glob)


def install_deepagents_grep_fallback() -> bool:
    """Patch one upstream Windows edge case without changing site-packages."""

    from deepagents.backends.filesystem import FilesystemBackend

    if getattr(FilesystemBackend, "_battery_case_safe_grep", False):
        return False
    original = FilesystemBackend._ripgrep_search

    def patched(
        self: Any,
        pattern: str,
        base_full: Path,
        include_glob: str | None,
    ) -> Any:
        return safe_ripgrep_search(
            self,
            original,
            pattern,
            base_full,
            include_glob,
        )

    FilesystemBackend._ripgrep_search = patched
    FilesystemBackend._battery_case_safe_grep = True
    return True


__all__ = ["install_deepagents_grep_fallback", "safe_ripgrep_search"]
