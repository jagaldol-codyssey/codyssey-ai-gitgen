# Git 커밋 메시지·PR 초안 생성기

스테이징된 Git 변경으로 커밋 메시지와 PR 초안을 생성하는 Python CLI.

## 설정

- 필요 환경: Python 3.10 이상, Git
- API: `https://copa.codyssey.kr/v1/chat/completions`

```sh
git clone https://github.com/jagaldol-codyssey/codyssey-ai-gitgen.git
cd codyssey-ai-gitgen
cp -n .env.example .env
```

1. [Codyssey API 콘솔](https://usr.codyssey.kr/public-api-console)에서 OpenAI 호환 키 발급
2. `.env`의 `OPENAI_API_KEY`에 키 입력
3. 환경변수 불러오기

```sh
set -a
. ./.env
set +a
```

## 실행

- 실행 위치: Git 저장소 루트
- 입력: `git add`로 선택한 변경 (`git diff --cached`)
- 예시: `main.py` 수정 후 실행

```sh
git add main.py
git diff --cached
python3 main.py commit --safe-mode
python3 main.py pr --safe-mode
```

| 명령 | 출력 |
| --- | --- |
| `commit` | 커밋 제목 1줄 — 50자 이내 권장, 최대 72자 |
| `pr` | 제목 최대 80자 + `Why` / `What` / `How to Test` 본문, 섹션별 불릿 1개 이상 |

- 스테이징된 변경이 없으면 종료
- 형식 오류 시 한 번 재생성 — 실행당 최대 2회 요청
- 생성 결과를 검토한 뒤 커밋 메시지·PR 작성란에 복사

### 옵션

| 옵션 | 용도 | 기본값 |
| --- | --- | --- |
| `--model` | 모델 ID | `gemini-3.1-flash-lite` |
| `--temperature` | 생성 다양성 (0~2) | `0.2` |
| `--max-tokens` | 출력 토큰 한도 | `1024` |
| `--safe-mode` | API 키·이메일 마스킹 | 꺼짐 |
| `--base-url` | API 주소 (`/v1` 포함) | `OPENAI_BASE_URL` 또는 `https://copa.codyssey.kr/v1` |

```sh
python3 main.py pr --model gemini-3.1-flash-lite --temperature 0.3 --max-tokens 1500 --safe-mode
python3 main.py --help
```

### 코디세이 호환 모델 (2026-12-06 기준)

| 제공자 | 모델 ID |
| --- | --- |
| Google | `gemini-3-flash`, `gemini-3.1-flash-lite`, `gemini-3.1-pro` |
| Anthropic | `claude-haiku-4`, `claude-sonnet-4`, `claude-opus-4-7`, `claude-opus-4-8` |
| OpenAI | `gpt-5-mini`, `gpt-5.5`, `gpt-5.4`, `gpt-5.4-mini` |

### 안전 모드

- `--safe-mode`: 파일 목록과 diff의 현재 API 키, `sk-` 형식 키, 이메일을 `[REDACTED]`로 마스킹
- `.env`: Git 업로드 제외
- 전송 전 `git diff --cached`로 변경 내용 확인

## 출력 예시

변경 내용: `budget.py`의 `expense` 함수에 음수 입력 검증 추가.

### commit

```text
--- Commit Message ---
feat: budget.py에 음수 금액 입력 시 예외 처리 추가
----------------------
```

### pr

```text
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

실행 흐름: 인자 읽기 → Git 변경 수집 → 초안 생성 → 결과 출력

| 파일 | 역할 |
| --- | --- |
| [main.py](main.py) | 실행 흐름 연결, API 키 읽기, 종료 처리 |
| [cli.py](cli.py) | 명령행 인자와 결과 출력 |
| [git_changes.py](git_changes.py) | 스테이징된 파일 목록과 diff 수집 |
| [service.py](service.py) | 프롬프트 읽기, 마스킹, 생성 결과 검증과 재생성 |
| [ai_client.py](ai_client.py) | HTTP 요청과 응답 처리 |
| [prompts/commit.txt](prompts/commit.txt), [prompts/pr.txt](prompts/pr.txt) | 명령별 프롬프트 |

## 테스트

```sh
python3 -m unittest discover -s tests -v
```

- 테스트 파일: [tests/test_main.py](tests/test_main.py)
- 검증 항목: Git 변경 수집, API 오류, 출력 형식, 재생성, 마스킹

## Temperature

다음 토큰의 점수(logit)를 temperature로 나눈 뒤 softmax로 확률을 계산한다.

$$
P_i(T) = \frac{\exp(z_i / T)}{\sum_j \exp(z_j / T)}
$$

- $z_i$: 후보 토큰 $i$의 logit
- $T > 0$: temperature
- $P_i(T)$: 토큰 $i$의 선택 확률

logit이 `[2, 1, 0]`일 때:

| Temperature | A | B | C |
| --- | ---: | ---: | ---: |
| 0.5 | 86.7% | 11.7% | 1.6% |
| 1.0 | 66.5% | 24.5% | 9.0% |
| 2.0 | 50.6% | 30.7% | 18.6% |

- 낮을수록 높은 점수의 토큰에 확률 집중
- 높을수록 후보 간 확률 차이가 줄어 다양한 토큰 선택
- 토큰의 점수 순위는 유지
- `T=0`은 수식에 직접 대입할 수 없으며, 일반적으로 최고 점수의 토큰을 선택
