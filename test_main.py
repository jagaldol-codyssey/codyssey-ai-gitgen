import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import ai_client
import main
import service
from ai_client import APISettings

PR_TEXT = """fix: 음수 금액 입력 방지

## Why
- 음수 지출이 기록되는 문제를 막습니다.

## What
- budget.py에 금액 검증을 추가합니다.

## How to Test
- 음수 입력 시 ValueError가 발생하는지 확인합니다.
"""


class OutputTests(unittest.TestCase):
    def test_commit_title_and_length(self):
        self.assertEqual(
            service.validate_output("commit", "fix: 금액 검증\n"), "fix: 금액 검증"
        )
        self.assertEqual(service.validate_output("commit", "가" * 72), "가" * 72)
        for text in ("", "가" * 73, "제목\n본문"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                service.validate_output("commit", text)

    def test_pr_sections_and_bullets(self):
        self.assertEqual(service.validate_output("pr", PR_TEXT), PR_TEXT.strip())
        invalid = [
            PR_TEXT.replace("fix: 음수 금액 입력 방지", "가" * 81),
            PR_TEXT.replace("## Why", "## Background"),
            PR_TEXT.replace("- 음수 지출이 기록되는 문제를 막습니다.", "- "),
            PR_TEXT.replace("- budget.py에 금액 검증을 추가합니다.", "변경 내용"),
            PR_TEXT.replace("## How to Test", "## Tests"),
        ]
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                service.validate_output("pr", text)

    def test_safe_mode_masks_key_and_email(self):
        text = 'key="sk-cody-live-fake123" email="person@example.com" token="private-test-key"'
        masked = service.mask_sensitive(text, "private-test-key")
        self.assertNotIn("sk-cody-live-fake123", masked)
        self.assertNotIn("person@example.com", masked)
        self.assertNotIn("private-test-key", masked)
        self.assertIn("[REDACTED]", masked)
        self.assertEqual(
            service.mask_sensitive("return amount + 1", ""), "return amount + 1"
        )


class ApiTests(unittest.TestCase):
    def test_request_parameters_and_response(self):
        payload = {
            "choices": [
                {"message": {"content": "fix: 금액 검증"}, "finish_reason": "stop"}
            ]
        }
        response = io.BytesIO(json.dumps(payload).encode())
        messages = [{"role": "user", "content": "변경 내용"}]
        with patch("ai_client.urlopen", return_value=response) as send:
            result = ai_client.call_api(
                APISettings(
                    api_key="test-key",
                    base_url="https://example.com/v1/",
                    model="test-model",
                    temperature=0.3,
                    max_tokens=512,
                ),
                messages,
            )
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.com/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(
            json.loads(request.data),
            {
                "model": "test-model",
                "temperature": 0.3,
                "max_tokens": 512,
                "messages": messages,
            },
        )
        self.assertEqual(result, "fix: 금액 검증")

    def test_api_failures_are_explicit(self):
        errors = [
            (HTTPError("https://example.com", 401, "Unauthorized", {}, None), "401"),
            (
                HTTPError("https://example.com", 429, "Too Many Requests", {}, None),
                "429",
            ),
            (URLError("connection refused"), "연결"),
            (TimeoutError(), "시간"),
        ]
        for error, message in errors:
            with (
                self.subTest(error=error),
                patch("ai_client.urlopen", side_effect=error),
                self.assertRaisesRegex(RuntimeError, message),
            ):
                ai_client.call_api(
                    APISettings(
                        api_key="test-key",
                        base_url="https://example.com/v1",
                        model="model",
                        temperature=0.2,
                        max_tokens=1024,
                    ),
                    [],
                )

    def test_malformed_or_truncated_response(self):
        responses = [
            b"not-json",
            b"{}",
            json.dumps(
                {
                    "choices": [
                        {"message": {"content": "partial"}, "finish_reason": "length"}
                    ],
                }
            ).encode(),
        ]
        for body in responses:
            with (
                self.subTest(body=body),
                patch("ai_client.urlopen", return_value=io.BytesIO(body)),
                self.assertRaises(RuntimeError),
            ):
                ai_client.call_api(
                    APISettings(
                        api_key="key",
                        base_url="https://example.com/v1",
                        model="model",
                        temperature=0.2,
                        max_tokens=1024,
                    ),
                    [],
                )


class ServiceTests(unittest.TestCase):
    def test_prompt_files_and_explicit_settings(self):
        settings = APISettings(api_key="test-key")
        with tempfile.TemporaryDirectory() as directory:
            prompts = Path(directory)
            for command, response in (("commit", "fix: 금액 검증"), ("pr", PR_TEXT)):
                prompt = f"{command} 프롬프트를 파일에서 수정했습니다."
                (prompts / f"{command}.txt").write_text(prompt, encoding="utf-8")
                events = []
                output = io.StringIO()
                with (
                    self.subTest(command=command),
                    patch.dict(os.environ, {}, clear=True),
                    patch("service.PROMPTS_DIR", prompts),
                    patch("service.call_api", return_value=response) as call,
                    contextlib.redirect_stdout(output),
                ):
                    result = service.generate(
                        command,
                        "M  budget.py",
                        "+return amount",
                        settings=settings,
                        safe_mode=False,
                        report=events.append,
                    )
                self.assertEqual(result, response.strip())
                self.assertIs(call.call_args.args[0], settings)
                self.assertEqual(call.call_args.args[1][0]["content"], prompt)
                self.assertEqual(events, ["[INFO] AI API 요청: 1회"])
                self.assertEqual(output.getvalue(), "")


class CliTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        previous = Path.cwd()
        os.chdir(self.directory.name)
        self.addCleanup(os.chdir, previous)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        Path("budget.py").write_text("def expense(amount):\n    return amount\n")
        self.git("add", "budget.py")
        self.git("commit", "-qm", "initial")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], check=True, capture_output=True, text=True
        ).stdout

    def stage_change(self):
        Path("budget.py").write_text(
            'def expense(amount):\n    if amount < 0:\n        raise ValueError("금액은 0 이상")\n    return amount\n'
        )
        self.git("add", "budget.py")

    def run_cli(self, args, key="test-key"):
        output = io.StringIO()
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": key}),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            code = main.main(args)
        return code, output.getvalue()

    def test_clean_repo_does_not_call_api(self):
        with patch("service.call_api") as call:
            code, text = self.run_cli(["commit"], key="")
        self.assertEqual(code, 0)
        self.assertIn("변경 사항이 없습니다", text)
        call.assert_not_called()

    def test_unstaged_changes_need_git_add(self):
        Path("budget.py").write_text("changed\n")
        Path("new.py").write_text("new\n")
        with patch("service.call_api") as call:
            code, text = self.run_cli(["commit"])
        self.assertEqual(code, 0)
        self.assertIn("git add", text)
        call.assert_not_called()

    def test_commit_uses_staged_diff_and_safe_mode(self):
        self.stage_change()
        with Path("budget.py").open("a") as file:
            file.write("# contact: person@example.com\n# key: sk-cody-live-fake123\n")
        self.git("add", "budget.py")
        with Path("budget.py").open("a") as file:
            file.write("# unstaged-marker\n")
        before = self.git("status", "--porcelain")
        with patch("service.call_api", return_value="fix: 음수 금액 입력 방지") as call:
            code, text = self.run_cli(
                [
                    "commit",
                    "--safe-mode",
                    "--model",
                    "test-model",
                    "--temperature",
                    "0.4",
                    "--max-tokens",
                    "512",
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("--- Commit Message ---", text)
        args = call.call_args.args
        settings = args[0]
        self.assertEqual(
            (settings.model, settings.temperature, settings.max_tokens),
            ("test-model", 0.4, 512),
        )
        prompt = args[1][-1]["content"]
        self.assertIn("raise ValueError", prompt)
        self.assertNotIn("unstaged-marker", prompt)
        self.assertNotIn("person@example.com", prompt)
        self.assertNotIn("sk-cody-live-fake123", prompt)
        self.assertEqual(before, self.git("status", "--porcelain"))
        self.assertEqual(call.call_count, 1)

    def test_pr_output(self):
        self.stage_change()
        with patch("service.call_api", return_value=PR_TEXT):
            code, text = self.run_cli(["pr"])
        self.assertEqual(code, 0)
        for part in (
            "--- PR Title ---",
            "--- PR Body ---",
            "## Why",
            "## What",
            "## How to Test",
        ):
            self.assertIn(part, text)

    def test_invalid_format_is_regenerated_once(self):
        self.stage_change()
        with patch(
            "service.call_api", side_effect=["가" * 73, "fix: 금액 검증"]
        ) as call:
            code, text = self.run_cli(["commit"])
        self.assertEqual(code, 0)
        self.assertEqual(call.call_count, 2)
        self.assertIn("fix: 금액 검증", text)

    def test_repeated_invalid_format_fails(self):
        self.stage_change()
        with patch("service.call_api", return_value="제목\n본문") as call:
            code, text = self.run_cli(["commit"])
        self.assertEqual(code, 1)
        self.assertEqual(call.call_count, 2)
        self.assertIn("형식", text)
        self.assertNotIn("--- Commit Message ---", text)

    def test_missing_key_and_network_failure(self):
        self.stage_change()
        with patch("service.call_api") as call:
            code, text = self.run_cli(["commit"], key="")
        self.assertEqual(code, 1)
        self.assertIn("OPENAI_API_KEY", text)
        call.assert_not_called()
        with patch(
            "service.call_api", side_effect=RuntimeError("API 연결 실패")
        ) as call:
            code, text = self.run_cli(["commit"])
        self.assertEqual(code, 1)
        self.assertIn("API 연결 실패", text)
        self.assertEqual(call.call_count, 1)

    def test_initial_commit_diff(self):
        Path("fresh").mkdir()
        os.chdir("fresh")
        self.git("init", "-q", "-b", "main")
        Path("new.py").write_text("print('hello')\n")
        self.git("add", "new.py")
        with patch("service.call_api", return_value="feat: 인사 출력") as call:
            code, _ = self.run_cli(["commit"])
        self.assertEqual(code, 0)
        self.assertIn("+print('hello')", call.call_args.args[1][-1]["content"])

    def test_requires_repository_root(self):
        Path("subdir").mkdir()
        os.chdir("subdir")
        with patch("service.call_api") as call:
            code, text = self.run_cli(["commit"])
        self.assertEqual(code, 1)
        self.assertIn("루트", text)
        call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
