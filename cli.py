import argparse
import os

from ai_client import APISettings


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="스테이징된 Git 변경으로 커밋 메시지와 PR 초안을 생성합니다."
    )
    parser.add_argument("command", choices=("commit", "pr"))
    parser.add_argument(
        "--model",
        default=APISettings.model,
        help=f"모델 ID (기본: {APISettings.model})",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=APISettings.temperature,
        help="생성 다양성 (0~2, 기본: 0.2)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=APISettings.max_tokens,
        help="출력 토큰 한도 (기본: 1024)",
    )
    parser.add_argument(
        "--safe-mode", action="store_true", help="API 키와 이메일을 마스킹합니다"
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("OPENAI_BASE_URL", APISettings.base_url),
        help="API 기본 주소 (/v1 포함)",
    )
    args = parser.parse_args(argv)
    if not 0 <= args.temperature <= 2:
        parser.error("--temperature는 0 이상 2 이하여야 합니다")
    if args.max_tokens < 1:
        parser.error("--max-tokens는 양수여야 합니다")
    return args


def print_result(command, result):
    if command == "commit":
        print(f"\n--- Commit Message ---\n{result}\n----------------------")
    else:
        title, body = result.split("\n", 1)
        print(
            f"\n--- PR Title ---\n{title}\n\n--- PR Body ---\n{body.strip()}\n----------------------"
        )
