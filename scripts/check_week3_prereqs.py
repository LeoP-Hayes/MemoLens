#!/usr/bin/env python3
"""Check local prerequisites required before starting MemoLens Week 3."""

import json
import subprocess


def run(command: list[str]) -> dict[str, object]:
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    output = (completed.stdout or completed.stderr).strip()
    return {
        "command": " ".join(command),
        "ok": completed.returncode == 0,
        "output": output,
    }


def main() -> int:
    checks = {
        "developer_dir": run(["xcode-select", "-p"]),
        "xcodebuild": run(["xcodebuild", "-version"]),
        "swift": run(["swift", "--version"]),
        "simulator": run(["xcrun", "simctl", "list", "devices", "available"]),
    }
    ready = all(checks[name]["ok"] for name in ("xcodebuild", "swift", "simulator"))
    print(
        json.dumps(
            {
                "ready_for_week3": ready,
                "checks": checks,
                "remediation": None
                if ready
                else (
                    "Install full Xcode, select /Applications/Xcode.app/Contents/Developer, "
                    "complete first-launch setup, then rerun this command."
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
