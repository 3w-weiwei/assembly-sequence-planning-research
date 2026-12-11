"""Run the three archive commands and preserve their output and exit status."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time


def main():
    repo = Path(__file__).resolve().parents[3]
    output = Path(sys.argv[1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    commands = {
        "verify_archive": ["scripts/verify_archive.py"],
        **{
            case: ["scripts/rebuild_offline.py", case, "--output-dir", f".local-rebuild/{case}"]
            for case in ("vise", "battery")
        },
    }
    runs = {}
    for name, args in commands.items():
        started = time.perf_counter()
        result = subprocess.run([sys.executable, "-X", "utf8", *args], cwd=repo, capture_output=True)
        for stream in ("stdout", "stderr"):
            content = getattr(result, stream).decode("utf-8", errors="replace")
            for spelling in (str(repo), str(repo).replace("\\", "\\\\"), repo.as_posix()):
                content = content.replace(spelling, "<repo>")
            content = content.replace("\r\n", "\n").rstrip("\n")
            if content:
                content += "\n"
            (output / f"{name}.{stream}.txt").write_text(content, encoding="utf-8")
        runs[name] = {
            "argv": ["python", "-X", "utf8", *args],
            "wall_s": time.perf_counter() - started,
            "exit_code": result.returncode,
        }
        if name != "verify_archive" and result.returncode == 0:
            shutil.copytree(repo / ".local-rebuild" / name, output / "rebuilt" / name, dirs_exist_ok=True)
    (output / "runs.json").write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")
    return max(run["exit_code"] for run in runs.values())


if __name__ == "__main__":
    raise SystemExit(main())
