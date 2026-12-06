from pathlib import Path

from harness.src.case_study.deepagents_compat import safe_ripgrep_search


class FakeBackend:
    def __init__(self) -> None:
        self.calls = []

    def _python_search(self, pattern, base_full, include_glob):
        self.calls.append((pattern, base_full, include_glob))
        return {"/fallback.txt": [(1, "matched")]}


def test_safe_ripgrep_search_falls_back_on_none_stdout_attribute_error() -> None:
    backend = FakeBackend()

    def broken(_backend, _pattern, _base_full, _include_glob):
        raise AttributeError("'NoneType' object has no attribute 'splitlines'")

    result = safe_ripgrep_search(
        backend,
        broken,
        "a+b",
        Path("D:/workspace"),
        "*.md",
    )

    assert result == {"/fallback.txt": [(1, "matched")]}
    assert backend.calls[0][0] == "a\\+b"


def test_safe_ripgrep_search_does_not_hide_unrelated_attribute_errors() -> None:
    backend = FakeBackend()

    def unrelated(_backend, _pattern, _base_full, _include_glob):
        raise AttributeError("different bug")

    try:
        safe_ripgrep_search(backend, unrelated, "x", Path("."), None)
    except AttributeError as exc:
        assert str(exc) == "different bug"
    else:
        raise AssertionError("Expected unrelated AttributeError to be re-raised")
