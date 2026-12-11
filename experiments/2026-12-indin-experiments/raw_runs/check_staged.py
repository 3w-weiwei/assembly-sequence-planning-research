"""Check the staged index for scope, exact artifact bytes and credential patterns."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
DELIVERY = Path(__file__).resolve().parents[1].relative_to(ROOT).as_posix()
CREDENTIAL_NAME = re.compile(r"(?:pass(?:word|wd)?|api[-_ ]?key|token|secret|credential|authorization)", re.I)
SIGNATURES = re.compile(
    rb"(?i)(?:\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,}|"
    rb"AKIA[A-Z0-9]{16})\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    rb"\b(?:authorization\s*[:=]\s*(?:bearer|basic)\s+[a-z0-9_./+=-]{8,})|"
    rb"https?://[^/\s:@]+:[^/\s@]+@)"
)
ASSIGNMENT = re.compile(rb"(?im)^\s*(?:export\s+)?([a-z_][a-z0-9_]*)(?:[\"']?\s*[:=])\s*([^\r\n]+)")
LITERAL = re.compile(rb"^[\"']([^\"']{6,})[\"']\s*[,;]?$|^([a-zA-Z0-9+/_.-]{10,})\s*$")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.PIPE)


def known_values(path):
    found = {value.encode() for name, value in os.environ.items() if CREDENTIAL_NAME.search(name) and len(value) >= 6}
    if path is not None:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            value = value.strip().strip("\"'")
            if separator and CREDENTIAL_NAME.search(key) and len(value) >= 6:
                found.add(value.encode())
    return found


def issue(data, values):
    if SIGNATURES.search(data):
        return "credential-like signature"
    if any(re.search(rb"(?<![A-Za-z0-9])" + re.escape(value) + rb"(?![A-Za-z0-9])", data) for value in values):
        return "matches a local configuration value"
    for match in ASSIGNMENT.finditer(data):
        name, value = match.groups()
        if CREDENTIAL_NAME.search(name.decode()) and LITERAL.fullmatch(value):
            return "literal in a credential-like assignment"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-config", type=Path)
    args = parser.parse_args()
    paths = [part.decode("utf-8") for part in git("diff", "--cached", "--name-only", "-z").split(b"\0") if part]
    if not paths:
        raise SystemExit("No staged paths")
    values = known_values(args.local_config)
    findings = []
    manifest = json.loads(git("show", f":{DELIVERY}/metrics_summary.json"))
    expected = {item["path"]: item for item in manifest["artifacts"]}
    staged_artifacts = set()
    for path in paths:
        if not path.startswith(DELIVERY + "/") or re.search(r"(?i)(?:^|/)(?:\.env[^/]*|node_modules|__pycache__)(?:/|$)", path):
            findings.append(f"path outside scope or excluded: {path}")
            continue
        data = git("show", ":" + path)
        if len(data) > 5_000_000 or b"\x00" in data:
            findings.append(f"large or binary payload: {path}")
        reason = issue(data, values)
        if reason:
            findings.append(f"{reason}: {path}")
        if path.startswith(DELIVERY + "/raw_runs/"):
            staged_artifacts.add(path)
            record = expected.get(path, {})
            if record.get("sha256") != hashlib.sha256(data).hexdigest() or record.get("bytes") != len(data):
                findings.append(f"missing or mismatched staged artifact hash: {path}")
    if staged_artifacts != set(expected):
        findings.append("Staged raw artifact names differ from the manifest")
    diff = git("diff", "--cached", "--no-ext-diff", "--binary")
    # Check added lines as well as whole staged files. Removed lines, if any,
    # and diff text are kept out of terminal transcripts.
    added = b"\n".join(line[1:] for line in diff.splitlines() if line.startswith(b"+") and not line.startswith(b"+++"))
    if issue(added, values):
        findings.append("Credential-like payload in cached diff")
    if findings:
        raise SystemExit("\n".join(findings))
    print(f"Checked cached diff and {len(paths)} staged files, including {len(expected)} artifact hashes")


if __name__ == "__main__":
    main()
