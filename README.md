# Git 커밋 메시지·PR 초안 생성기

스테이징된 코드 변경을 Codyssey AI API로 보내 커밋 메시지와 PR 초안을 생성하는 Python CLI다.

## 설정

Python 3.10 이상과 Git이 필요하다. 외부 Python 패키지는 사용하지 않는다.

```sh
git clone https://github.com/jagaldol-codyssey/codyssey-ai-gitgen.git
cd codyssey-ai-gitgen
cp -n .env.example .env
```

[Codyssey API 콘솔](https://usr.codyssey.kr/public-api-console)에서 발급한 OpenAI 호환 키를 `.env`의 `OPENAI_API_KEY`에 입력한다. 다음 명령으로 현재 터미널의 환경변수에 적용한다.

```sh
set -a
. ./.env
set +a
```

| 설정 | 기본값 |
| --- | --- |
| API Base URL | `https://copa.codyssey.kr/v1` |
| 요청 경로 | `POST /chat/completions` |
| 모델 | `gemini-3.1-flash-lite` |
| temperature | `0.2` |
| max_tokens | `1024` |

API 주소는 `OPENAI_BASE_URL` 환경변수 또는 `--base-url`로 바꿀 수 있다. 주소에는 `/v1`까지 포함한다.

## 실행

Git 저장소 루트에서 실행한다. 수정한 파일을 `git add`로 선택하면 `git diff --cached`에 포함된 변경을 요약한다. 새 파일도 먼저 `git add`해야 한다.

예를 들어 `main.py`를 수정했다면:

```sh
git add main.py
git diff --cached
python3 main.py commit --safe-mode
python3 main.py pr --safe-mode
```

- `commit`: 커밋 제목 한 줄을 생성한다. 50자 이내를 요청하고 최대 72자를 검사한다.
- `pr`: 최대 80자의 제목과 `Why`, `What`, `How to Test` 본문을 생성한다. 각 섹션에 내용이 있는 불릿이 한 개 이상 있어야 한다.
- 스테이징된 변경이 없으면 API를 호출하지 않고 종료한다.

결과를 검토한 뒤 커밋 메시지나 PR 작성란에 복사한다.

```sh
python3 main.py pr --model gemini-3.1-flash-lite --temperature 0.3 --max-tokens 1500 --safe-mode
python3 main.py --help
```

`temperature`는 생성의 다양성, `max-tokens`는 출력 토큰 한도를 조절한다. 제목 길이와 본문 형식은 코드에서 검사하며, 형식이 맞지 않으면 한 번 더 생성을 요청한다. 실행당 API 요청은 최대 두 번이다.

### 모델

2026-12-06 Codyssey의 `GET /v1/models`에서 확인한 모델 ID다. `--model`에 지정할 수 있다.

| 제공자 | 모델 ID |
| --- | --- |
| Google | `gemini-3-flash`, `gemini-3.1-flash-lite`, `gemini-3.1-pro` |
| Anthropic | `claude-haiku-4`, `claude-sonnet-4`, `claude-opus-4-7`, `claude-opus-4-8` |
| OpenAI | `gpt-5-mini`, `gpt-5.5`, `gpt-5.4`, `gpt-5.4-mini` |

### 안전 모드

`--safe-mode`는 전송할 파일 목록과 diff에서 현재 API 키, `sk-`로 시작하는 키, 이메일 주소를 `[REDACTED]`로 바꾼다. `.env`는 Git에서 제외한다. 전송 전 `git diff --cached`로 내용을 확인한다.

## 출력 예시

`budget.py`의 `expense` 함수에 음수 입력을 거부하는 조건을 추가한 변경으로 생성한 결과다.

### commit

```text
[INFO] 스테이징된 변경:
M  budget.py
[INFO] AI API 요청: 1회

--- Commit Message ---
feat: budget.py에 음수 금액 입력 시 예외 처리 추가
----------------------
```

### pr

```text
[INFO] 스테이징된 변경:
M  budget.py
[INFO] AI API 요청: 1회

--- PR Title ---
budget.py의 expense 함수에 음수 입력 방지 로직 추가

--- PR Body ---
## Why
- 지출 금액 입력 시 음수 값이 들어오는 오류를 방지하기 위해 변경되었습니다.

## What
- budget.py: expense 함수 내부에 amount가 0보다 작을 경우 ValueError를 발생시키는 조건문을 추가했습니다.

## How to Test
- budget.py의 expense 함수에 음수 값을 인자로 전달하여 ValueError가 정상적으로 발생하는지 확인합니다.
- 0 이상의 값을 전달하여 정상적으로 반환되는지 확인합니다.
----------------------
```

## 코드 구조

`main.py`에서 인자 읽기 → Git 변경 수집 → 초안 생성 → 결과 출력 순서로 실행한다.

| 파일 | 역할 |
| --- | --- |
| [main.py](main.py) | 실행 흐름 연결, API 키 읽기, 종료 처리 |
| [cli.py](cli.py) | 명령행 인자와 결과 출력 |
| [git_changes.py](git_changes.py) | 스테이징된 파일 목록과 diff 수집 |
| [service.py](service.py) | 프롬프트 읽기, 마스킹, 생성 결과 검증과 재생성 |
| [ai_client.py](ai_client.py) | API 설정, HTTP 요청과 응답 처리 |
| [prompts/commit.txt](prompts/commit.txt), [prompts/pr.txt](prompts/pr.txt) | 명령별 작성 지침 |

프롬프트는 각 텍스트 파일에서 수정한다. 서비스는 API 설정과 진행 메시지를 받을 함수를 전달받는다.

## 테스트

```sh
python3 -m unittest -v
```

Git 변경 수집, API 요청과 오류 처리, 출력 형식, 재생성 횟수, 마스킹을 검증한다. 테스트는 임시 Git 저장소와 모의 API 응답을 사용한다.

미션 요구사항은 [MISSION.md](MISSION.md)에 있다.
