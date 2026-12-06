import subprocess
from pathlib import Path


def _git(*args):
    result = subprocess.run(
        ["git", *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"Git 명령 실패: {result.stderr.strip()}")
    return result.stdout


def collect_changes():
    if not Path(".git").exists():
        raise RuntimeError("Git 저장소의 루트 디렉토리에서 실행하세요")
    status = _git("status", "--short")
    diff = _git("diff", "--cached", "--no-ext-diff", "--no-textconv", "--no-color")
    staged_status = "\n".join(
        line for line in status.splitlines() if line[0] not in " ?"
    )
    return status, staged_status, diff
