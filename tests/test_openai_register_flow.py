import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from account_register_manager.register import openai_register as register


class _Response:
    def __init__(self, status_code, payload, url=""):
        self.status_code = status_code
        self._payload = payload
        self.url = url
        self.headers = {}
        self.history = []
        self.text = ""

    def json(self):
        return self._payload


class OpenAIRegisterFlowTests(unittest.TestCase):
    def test_auth_navigation_headers_are_cross_site(self):
        headers = register._auth_navigation_headers(
            register.DEFAULT_BROWSER_FINGERPRINT,
            referer="https://chatgpt.com/",
        )

        self.assertEqual(headers["referer"], "https://chatgpt.com/")
        self.assertEqual(headers["sec-fetch-site"], "cross-site")
        self.assertEqual(headers["sec-fetch-mode"], "navigate")
        self.assertEqual(headers["sec-fetch-dest"], "document")
        self.assertEqual(headers["sec-fetch-user"], "?1")

    def test_platform_authorize_refreshes_clearance_for_exact_target_url(self):
        registrar = object.__new__(register.PlatformRegistrar)
        registrar.proxy = ""
        registrar.fingerprint = register.DEFAULT_BROWSER_FINGERPRINT
        registrar.clearance_user_agent = ""
        registrar.session = object()

        target_url = (
            "https://auth.openai.com/api/accounts/authorize?"
            "redirect_uri=https%3A%2F%2Fchatgpt.com%2Fapi%2Fauth%2Fcallback%2Fopenai&state=state-1"
        )
        challenge = _Response(403, {}, target_url)
        success = _Response(200, {}, "https://auth.openai.com/email-verification")

        with (
            patch.object(registrar, "_get_authorize_url", return_value=target_url),
            patch.object(registrar, "_refresh_cloudflare_clearance", return_value=object()) as refresh,
            patch.object(register, "_is_cloudflare_challenge", side_effect=[True, False]),
            patch.object(register, "request_with_local_retry", side_effect=[(challenge, ""), (success, "")]),
        ):
            registrar._platform_authorize("user@example.com", 1)

        refresh.assert_called_once_with(target_url, 1)

    def test_validate_otp_refreshes_clearance_for_otp_endpoint(self):
        registrar = object.__new__(register.PlatformRegistrar)
        registrar.session = object()
        registrar.device_id = "device-1"
        registrar.fingerprint = register.DEFAULT_BROWSER_FINGERPRINT
        registrar.proxy = ""
        registrar.clearance_failure_reason = ""
        registrar.clearance_user_agent = ""
        registrar.last_otp_continue_url = ""

        challenge = _Response(403, {}, "https://auth.openai.com/api/accounts/email-otp/validate")
        success = _Response(
            200,
            {"external_url": "https://auth.openai.com/about-you"},
            "https://auth.openai.com/api/accounts/email-otp/validate",
        )
        otp_url = "https://auth.openai.com/api/accounts/email-otp/validate"

        with (
            patch.object(register, "validate_otp", side_effect=[(challenge, ""), (success, "")]),
            patch.object(registrar, "_refresh_cloudflare_clearance", return_value=object()) as refresh,
            patch.object(register, "_is_cloudflare_challenge", side_effect=[True, False]),
        ):
            result = registrar._validate_otp("123456", 1)

        self.assertEqual(result["external_url"], "https://auth.openai.com/about-you")
        refresh.assert_called_once_with(otp_url, 1)

    def test_authorize_context_preserves_server_redirect_and_state(self):
        source = (
            "https://auth.openai.com/api/accounts/authorize?"
            "redirect_uri=https%3A%2F%2Fchatgpt.com%2Fapi%2Fauth%2Fcallback%2Fopenai&state=server-state"
        )

        result = register._ensure_authorize_context(source, "device-1", "logging-1", "user@example.com")
        query = parse_qs(urlparse(result).query)

        self.assertEqual(query["redirect_uri"], ["https://chatgpt.com/api/auth/callback/openai"])
        self.assertEqual(query["state"], ["server-state"])
        self.assertEqual(query["ext-oai-did"], ["device-1"])
        self.assertEqual(query["auth_session_logging_id"], ["logging-1"])
        self.assertEqual(query["login_hint"], ["user@example.com"])

    def test_extract_continue_url_accepts_external_url(self):
        self.assertEqual(
            register.extract_continue_url({"external_url": "https://chatgpt.com/api/auth/callback/openai?code=x"}),
            "https://chatgpt.com/api/auth/callback/openai?code=x",
        )
        self.assertEqual(
            register.extract_continue_url({"page": {"type": "about_you", "payload": {"continue_url": "/about-you"}}}),
            "/about-you",
        )

    def test_get_authorize_url_uses_nextauth_response(self):
        registrar = object.__new__(register.PlatformRegistrar)
        registrar.device_id = "device-1"
        registrar.auth_session_logging_id = "logging-1"
        registrar.oai_session_id = "session-1"
        registrar.fingerprint = register.DEFAULT_BROWSER_FINGERPRINT
        registrar.session = object()

        csrf = _Response(200, {"csrfToken": "csrf-1"})
        signin = _Response(
            200,
            {
                "url": (
                    "https://auth.openai.com/api/accounts/authorize?"
                    "redirect_uri=https%3A%2F%2Fchatgpt.com%2Fapi%2Fauth%2Fcallback%2Fopenai&state=server-state"
                )
            },
        )
        with patch.object(register, "request_with_local_retry", side_effect=[(csrf, ""), (signin, "")]) as request:
            result = registrar._get_authorize_url("user@example.com", 1)

        result_query = parse_qs(urlparse(result).query)
        self.assertEqual(result_query["redirect_uri"], ["https://chatgpt.com/api/auth/callback/openai"])
        self.assertEqual(result_query["state"], ["server-state"])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[1:3], ("get", "https://chatgpt.com/api/auth/csrf"))
        self.assertEqual(request.call_args_list[1].args[1], "post")
        self.assertIn("csrf-1", request.call_args_list[1].kwargs["data"])


if __name__ == "__main__":
    unittest.main()
