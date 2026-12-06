import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class APISettings:
    api_key: str
    base_url: str = "https://copa.codyssey.kr/v1"
    model: str = "gemini-3.1-flash-lite"
    temperature: float = 0.2
    max_tokens: int = 1024


def call_api(settings, messages):
    data = json.dumps(
        {
            "model": settings.model,
            "temperature": settings.temperature,
            "max_tokens": settings.max_tokens,
            "messages": messages,
        }
    ).encode("utf-8")
    request = Request(
        settings.base_url.rstrip("/") + "/chat/completions",
        data=data,
        headers={
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=60) as response:
            payload = json.load(response)
    except HTTPError as error:
        causes = {
            400: "요청 설정을 확인하세요: 모델, temperature, max_tokens",
            401: "API 키 인증 실패",
            403: "API 키의 모델 접근 권한을 확인하세요",
            404: "API 주소와 모델 ID를 확인하세요",
            429: "요청 한도 또는 토큰 잔량을 확인하세요",
        }
        cause = causes.get(error.code, "API 서버가 요청을 처리하지 못했습니다")
        raise RuntimeError(f"API 오류 HTTP {error.code}: {cause}") from error
    except URLError as error:
        raise RuntimeError(f"API 연결 실패: {error.reason}") from error
    except TimeoutError as error:
        raise RuntimeError("API 응답 대기 시간(60초)을 초과했습니다") from error
    except (ValueError, UnicodeError) as error:
        raise RuntimeError("API 응답을 JSON으로 읽을 수 없습니다") from error

    try:
        choice = payload["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError("API 응답에 생성 결과가 없습니다") from error
    if choice.get("finish_reason") == "length":
        raise RuntimeError(
            "출력 토큰 한도에 도달했습니다. --max-tokens 값을 늘려 주세요"
        )
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("API가 빈 생성 결과를 반환했습니다")
    return content.strip()
