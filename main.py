import os
import sys

from ai_client import APISettings
from cli import parse_args, print_result
from git_changes import collect_changes
from service import generate


def main(argv=None):
    args = parse_args(argv)
    try:
        status, staged_status, diff = collect_changes()
        if not diff.strip():
            if status:
                print(
                    "[INFO] 스테이징된 변경 사항이 없습니다. git add로 생성 대상을 선택하세요."
                )
            else:
                print("[INFO] 변경 사항이 없습니다.")
            return 0

        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY 환경변수가 설정되지 않았습니다")
        settings = APISettings(
            api_key=api_key,
            base_url=args.base_url,
            model=args.model,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
        )
        print(f"[INFO] 스테이징된 변경:\n{staged_status}")
        result = generate(
            args.command,
            staged_status,
            diff,
            settings=settings,
            safe_mode=args.safe_mode,
            report=print,
        )
        print_result(args.command, result)
        return 0
    except (RuntimeError, OSError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
