"""Deterministic tests for the Termux Phase 0 upload spike.

No test contacts OpenHands or performs an upload. The redirect test uses a
local loopback HTTP server that returns 302 and nothing else.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tools" / "termux_file_upload_spike.py"
_SPEC = importlib.util.spec_from_file_location("termux_file_upload_spike", MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
spike = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = spike
_SPEC.loader.exec_module(spike)

VALID_ENV = """\
# supported values
OPENHANDS_API_KEY="test-key-123"
OPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev
SPIKE_CONVERSATION_ID=conv-123
OPENHANDS_BASE_URL=https://app.all-hands.dev
UNRELATED_SETTING="ignored value"
"""

# Test-only reserved suffix. It is never added to the production allowlist.
TEST_SUFFIX = ".test.invalid.test"
TEST_HOST = "agent.test.invalid.test"
TEST_CONVERSATION_URL = f"https://{TEST_HOST}/api/conversations/conv-123"
TEST_ENV = f"""\
OPENHANDS_API_KEY=test-key-123
OPENHANDS_AGENT_HOST_SUFFIXES={TEST_SUFFIX}
SPIKE_CONVERSATION_ID=conv-123
OPENHANDS_BASE_URL=https://app.all-hands.dev
"""


class SpikeTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def write_env(self, text: str, name: str = ".env") -> Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path


class ConfigParsingTests(SpikeTestBase):
    def test_valid_configuration_is_parsed_but_fails_closed(self) -> None:
        values = spike.parse_env_file(self.write_env(VALID_ENV))
        self.assertEqual(values["OPENHANDS_API_KEY"], "test-key-123")
        self.assertEqual(values["OPENHANDS_AGENT_HOST_SUFFIXES"], ".prod-runtime.all-hands.dev")
        self.assertEqual(values["SPIKE_CONVERSATION_ID"], "conv-123")
        self.assertEqual(values["OPENHANDS_BASE_URL"], "https://app.all-hands.dev")
        with self.assertRaisesRegex(spike.SpikeError, "trust boundary"):
            spike.load_config(self.write_env(VALID_ENV, "fail-closed.env"))

    def test_no_agent_suffix_is_approved(self) -> None:
        self.assertEqual(spike.APPROVED_AGENT_HOST_SUFFIXES, frozenset())

    def test_arbitrary_suffix_cannot_authorize(self) -> None:
        env = self.write_env(
            "OPENHANDS_API_KEY=test-key-123\n"
            "OPENHANDS_AGENT_HOST_SUFFIXES=.attacker.example.test\n"
            "SPIKE_CONVERSATION_ID=conv-123\n"
        )
        with self.assertRaisesRegex(spike.SpikeError, "trust boundary"):
            spike.load_config(env)

    def test_command_substitution_is_rejected_and_not_executed(self) -> None:
        marker = self.tmp / "pwned"
        env = self.write_env(
            f"OPENHANDS_API_KEY=$(touch {marker})\n"
            "OPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev\n"
            "SPIKE_CONVERSATION_ID=conv-123\n"
        )
        with self.assertRaises(spike.SpikeError):
            spike.load_config(env)
        self.assertFalse(marker.exists())

    def test_backticks_and_shell_operators_are_rejected(self) -> None:
        marker = self.tmp / "pwned"
        cases = [
            f"OPENHANDS_API_KEY=`touch {marker}`",
            f"OPENHANDS_API_KEY=x; touch {marker}",
            f"OPENHANDS_API_KEY=x && touch {marker}",
            f"OPENHANDS_API_KEY=x | touch {marker}",
            f"OPENHANDS_API_KEY=x > {marker}",
            f"OPENHANDS_API_KEY=${{HOME}}",
        ]
        for value in cases:
            with self.subTest(value=value):
                env = self.write_env(
                    value + "\n"
                    "OPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev\n"
                    "SPIKE_CONVERSATION_ID=conv-123\n"
                )
                with self.assertRaises(spike.SpikeError):
                    spike.load_config(env)
        self.assertFalse(marker.exists())

    def test_malformed_configuration_values(self) -> None:
        cases = [
            "OPENHANDS_API_KEY=key with space\n",
            "OPENHANDS_API_KEY=key\x01\n",
            'OPENHANDS_API_KEY="unterminated\n',
            "export OPENHANDS_API_KEY=key\n",
            "OPENHANDS_API_KEY=one\nOPENHANDS_API_KEY=two\n",
            "THIS_IS_NOT_AN_ASSIGNMENT\n",
            "EVIL=$(touch /tmp/should-not-exist)\n",
            "OPENHANDS_API_KEY=key\nOPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev\n",
        ]
        for text in cases:
            with self.subTest(text=text):
                env = self.write_env(text)
                with self.assertRaises(spike.SpikeError):
                    spike.load_config(env)

    def test_missing_required_variable(self) -> None:
        env = self.write_env(
            "OPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev\n"
            "SPIKE_CONVERSATION_ID=conv-123\n"
        )
        with self.assertRaises(spike.SpikeError):
            spike.load_config(env)


class DestinationValidationTests(unittest.TestCase):
    def test_cloud_base_url_allowlist(self) -> None:
        valid = [
            "https://app.all-hands.dev",
            "https://app.all-hands.dev/",
            "https://app.all-hands.dev:443",
            "https://APP.ALL-HANDS.DEV",
        ]
        for url in valid:
            with self.subTest(url=url):
                self.assertEqual(spike.validate_cloud_base_url(url), "https://app.all-hands.dev")

    def test_untrusted_cloud_base_url(self) -> None:
        invalid = [
            "http://app.all-hands.dev",
            "https://app.all-hands.dev.evil",
            "https://user:pass@app.all-hands.dev",
            "https://app.all-hands.dev:8443",
            "https://app.all-hands.dev/api",
            "https://app.all-hands.dev?x=1",
            "https://app.all-hands.dev#fragment",
            "https://127.0.0.1",
            "https://[::1]",
            "https://1.2.3.4.5",
            "https://999.999.999.999",
            "https://app.all-hands.dev.",
        ]
        for url in invalid:
            with self.subTest(url=url):
                with self.assertRaises(spike.SpikeError):
                    spike.validate_cloud_base_url(url)

    def test_suffix_validation(self) -> None:
        invalid = [
            ".com",
            "prod-runtime.all-hands.dev",
            "*.prod-runtime.all-hands.dev",
            ".prod-runtime..all-hands.dev",
            ".127.0.0.1",
            ".all-hands.dev",
        ]
        for raw in invalid:
            with self.subTest(raw=raw):
                with self.assertRaises(spike.SpikeError):
                    spike.parse_suffixes(raw)

        # The official-looking example is not an approved allowlist entry.
        with self.assertRaisesRegex(spike.SpikeError, "trust boundary"):
            spike.parse_suffixes(".prod-runtime.all-hands.dev")

        # A test-only reserved suffix can exercise the mechanics after an
        # explicit test patch; production remains empty.
        with mock.patch.object(
            spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
        ):
            self.assertEqual(spike.parse_suffixes(TEST_SUFFIX), (TEST_SUFFIX,))

    def test_valid_conversation_url_with_test_only_approval(self) -> None:
        with mock.patch.object(
            spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
        ):
            endpoint = spike.validate_conversation_url(
                TEST_CONVERSATION_URL,
                (TEST_SUFFIX,),
                "conv-123",
            )
        self.assertEqual(endpoint.base, f"https://{TEST_HOST}")
        self.assertEqual(endpoint.host, TEST_HOST)

    def test_official_looking_suffix_cannot_authorize(self) -> None:
        with self.assertRaisesRegex(spike.SpikeError, "trust boundary"):
            spike.validate_conversation_url(
                "https://agent.prod-runtime.all-hands.dev/api/conversations/conv-123",
                (".prod-runtime.all-hands.dev",),
                "conv-123",
            )

    def test_suffix_confusion_and_path_confusion(self) -> None:
        suffixes = (TEST_SUFFIX,)
        invalid = [
            f"http://{TEST_HOST}/api/conversations/conv-123",
            f"https://{TEST_HOST}:8443/api/conversations/conv-123",
            f"https://user:pass@{TEST_HOST}/api/conversations/conv-123",
            f"https://{TEST_HOST}/api/conversations/conv-123/extra",
            f"https://{TEST_HOST}/api/conversation/conv-123",
            f"https://{TEST_HOST}/api/conversations/conv-123%2Fextra",
            f"https://{TEST_HOST}/api/conversations/conv-123%2e%2e",
            f"https://{TEST_HOST}/api/conversations/../conv-123",
            f"https://{TEST_HOST}/api/conversations/conv-123?x=1",
            f"https://{TEST_HOST}/api/conversations/conv-123#fragment",
            f"https://{TEST_HOST}/api/conversations/conv-123\x00",
            "https://127.0.0.1/api/conversations/conv-123",
            f"https://{TEST_HOST}/api/conversations/other-id",
        ]
        with mock.patch.object(
            spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
        ):
            for url in invalid:
                with self.subTest(url=url):
                    with self.assertRaises(spike.SpikeError):
                        spike.validate_conversation_url(url, suffixes, "conv-123")

    def test_suffix_confusion_is_rejected(self) -> None:
        approved = ".trusted.example.test"
        with mock.patch.object(
            spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({approved})
        ):
            with self.assertRaises(spike.SpikeError):
                spike.validate_conversation_url(
                    "https://trusted.example.test.attacker.test/api/conversations/conv-123",
                    (approved,),
                    "conv-123",
                )
            with self.assertRaises(spike.SpikeError):
                spike.validate_conversation_url(
                    "https://trusted.example.test/api/conversations/conv-123",
                    (approved,),
                    "conv-123",
                )


class ResponseAndSecretTests(unittest.TestCase):
    def test_secret_redaction(self) -> None:
        text = "failed for sk-secret and session-secret"
        redacted = spike.redact_text(text, ["sk-secret", "session-secret"])
        self.assertNotIn("sk-secret", redacted)
        self.assertNotIn("session-secret", redacted)
        self.assertIn("<redacted>", redacted)

    def test_conversation_response_validation(self) -> None:
        valid = json.dumps(
            [
                {
                    "id": "conv-123",
                    "conversation_url": "https://agent.prod-runtime.all-hands.dev/api/conversations/conv-123",
                    "session_api_key": "session-secret",
                }
            ]
        ).encode("utf-8")
        url, key = spike.parse_conversation_response(valid, "conv-123")
        self.assertIn("/api/conversations/conv-123", url)
        self.assertEqual(key, "session-secret")
        for body in (
            b"not-json",
            b"[]",
            b'[{"conversation_url": "https://x"}]',
            b'[{"id": "other", "conversation_url": "https://x", "session_api_key": "k"}]',
            b'[{"id": "conv-123", "conversation_url": "https://x", "session_api_key": ""}]',
            b'[{"id": "conv-123", "conversation_url": "https://x", "session_api_key": "k\\u0001"}]',
        ):
            with self.subTest(body=body):
                with self.assertRaises(spike.SpikeError):
                    spike.parse_conversation_response(body, "conv-123")

    def test_upload_response_validation(self) -> None:
        self.assertEqual(spike.parse_upload_response(b'{"file_size": 5}'), 5)
        for body in (b"not-json", b"[]", b"{}", b'{"file_size": "5"}', b'{"file_size": true}'):
            with self.subTest(body=body):
                with self.assertRaises(spike.SpikeError):
                    spike.parse_upload_response(body)
        with self.assertRaises(spike.SpikeError):
            spike.validate_upload_size(5, 4)

    def test_upload_uses_session_header_without_authorization(self) -> None:
        captured: dict[str, object] = {}

        def fake_request(url, method, headers, data, timeout):
            captured.update(url=url, method=method, headers=headers, data=data, timeout=timeout)
            return 200, b'{"file_size": 5}'

        with mock.patch.object(
            spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
        ):
            status, size = spike.upload_file(
                spike.AgentEndpoint(f"https://{TEST_HOST}", TEST_HOST),
                "session-secret",
                b"hello",
                request=fake_request,
            )
        self.assertEqual(status, 200)
        self.assertEqual(size, 5)
        self.assertNotIn("Authorization", captured["headers"])
        self.assertEqual(captured["headers"]["X-Session-API-Key"], "session-secret")
        self.assertIn(b'name="file"', captured["data"])
        self.assertIn(b"hello", captured["data"])

    def test_upload_file_rejects_unapproved_endpoint(self) -> None:
        def fake_request(*args, **kwargs):
            raise AssertionError("unapproved upload must not send a request")

        with self.assertRaisesRegex(spike.SpikeError, "trust boundary"):
            spike.upload_file(
                spike.AgentEndpoint("https://agent.attacker.example.test", "agent.attacker.example.test"),
                "session-secret",
                b"hello",
                request=fake_request,
            )

    def test_cloud_bearer_is_not_sent_to_untrusted_base(self) -> None:
        calls: list[tuple] = []

        def fake_request(*args, **kwargs):
            calls.append(args)
            return 200, b"{}"

        config = spike.SpikeConfig(
            api_key="API_KEY_SENTINEL",
            suffixes=(TEST_SUFFIX,),
            conversation_id="conv-123",
            base_url="https://app.all-hands.dev.evil",
        )
        with self.assertRaises(spike.SpikeError):
            spike.fetch_agent_access(config, request=fake_request)
        self.assertEqual(calls, [])

    def test_session_key_is_redacted_from_runtime_errors(self) -> None:
        calls = 0

        def fake_request(url, method, headers, data, timeout):
            nonlocal calls
            calls += 1
            if calls == 1:
                return 200, json.dumps(
                    [
                        {
                            "id": "conv-123",
                            "conversation_url": TEST_CONVERSATION_URL,
                            "session_api_key": "SESSION_SENTINEL_123",
                        }
                    ]
                ).encode("utf-8")
            raise spike.SpikeError(f"boom {headers.get('X-Session-API-Key', '')}")

        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text(TEST_ENV, encoding="utf-8")
            with mock.patch.object(
                spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
            ):
                with self.assertRaises(spike.SpikeError) as caught:
                    spike.run(env, request=fake_request, output=io.StringIO())
        self.assertNotIn("SESSION_SENTINEL_123", str(caught.exception))
        self.assertIn("<redacted>", str(caught.exception))

    def test_keyboard_interrupt_is_sanitized_and_not_retried(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(spike, "run", side_effect=KeyboardInterrupt):
            with contextlib.redirect_stderr(stderr):
                code = spike.main([])
        self.assertEqual(code, 130)
        output = stderr.getvalue()
        self.assertIn("no retry attempted", output)
        self.assertNotIn("Traceback", output)

    def test_untrusted_base_prevents_cloud_request(self) -> None:
        calls: list[tuple] = []

        def fake_request(*args, **kwargs):
            calls.append(args)
            return 200, b"{}"

        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text(
                TEST_ENV.replace(
                    "https://app.all-hands.dev",
                    "https://app.all-hands.dev.evil",
                ),
                encoding="utf-8",
            )
            with mock.patch.object(
                spike, "APPROVED_AGENT_HOST_SUFFIXES", frozenset({TEST_SUFFIX})
            ):
                with self.assertRaises(spike.SpikeError):
                    spike.run(env, request=fake_request, output=io.StringIO())
        self.assertEqual(calls, [])


class RedirectTests(unittest.TestCase):
    def test_redirect_is_not_followed(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - stdlib handler name
                self.send_response(302)
                self.send_header("Location", "https://example.invalid/")
                self.end_headers()
                self.wfile.write(b"redirect-body")

            def log_message(self, format, *args):  # noqa: A002 - stdlib signature
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, body = spike.request_bytes(
                f"http://127.0.0.1:{server.server_port}/",
                "GET",
                {},
                None,
                2,
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        self.assertEqual(status, 302)
        self.assertEqual(body, b"redirect-body")


if __name__ == "__main__":
    unittest.main()
