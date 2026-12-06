import re
from pathlib import Path

from ai_client import call_api

PROMPTS_DIR = Path(__file__).parent / "prompts"
SECTIONS = ("Why", "What", "How to Test")


def generate(
    command,
    status,
    diff,
    *,
    api_key,
    base_url,
    model,
    temperature,
    max_tokens,
    safe_mode,
):
    rules = (PROMPTS_DIR / f"{command}.txt").read_text(encoding="utf-8").strip()
    context = f"git status (스테이징된 파일):\n{status}\n\ngit diff --cached:\n{diff}"
    if safe_mode:
        context = mask_sensitive(context, api_key)
    messages = [
        {"role": "system", "content": rules},
        {"role": "user", "content": context},
    ]
    for attempt in range(2):
        print(f"[INFO] AI API 요청: {attempt + 1}회")
        result = call_api(
            messages,
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            return validate_output(command, result)
        except ValueError as error:
            if attempt == 1:
                raise RuntimeError(f"생성 결과 형식 오류: {error}") from error
            print(f"[INFO] 형식 수정 요청: {error}")
            messages.extend(
                [
                    {"role": "assistant", "content": result},
                    {
                        "role": "user",
                        "content": f"형식 오류를 수정해 전체 결과를 다시 출력하세요: {error}",
                    },
                ]
            )


def mask_sensitive(text, api_key):
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    text = re.sub(r"\bsk-[A-Za-z0-9_-]+", "[REDACTED]", text)
    return re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[REDACTED]", text)


def validate_output(command, text):
    text = text.strip()
    lines = text.splitlines()
    limit = 72 if command == "commit" else 80
    if not lines or not lines[0].strip() or len(lines[0]) > limit:
        raise ValueError(f"제목은 비어 있지 않은 1줄, 최대 {limit}자여야 합니다")
    if command == "commit":
        if len(lines) != 1:
            raise ValueError("커밋 메시지는 제목 1줄만 출력해야 합니다")
        return text

    headers = [line for line in lines[1:] if line.startswith("## ")]
    if headers != [f"## {section}" for section in SECTIONS]:
        raise ValueError(
            "PR 본문에 ## Why, ## What, ## How to Test를 순서대로 넣어야 합니다"
        )
    for index, section in enumerate(SECTIONS):
        start = lines.index(f"## {section}") + 1
        end = lines.index(f"## {SECTIONS[index + 1]}") if index < 2 else len(lines)
        if not any(re.match(r"^[-*] \S", line.strip()) for line in lines[start:end]):
            raise ValueError(
                f"{section} 섹션에 내용이 있는 불릿을 1개 이상 넣어야 합니다"
            )
    return text
