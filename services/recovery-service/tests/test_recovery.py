import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

os.environ.setdefault("RECOVERY_TOKEN_SECRET_KEY", "test-recovery-secret")
os.environ.setdefault("RECOVERY_SERVICE_SECRET", "test-service-secret")

from app.api.v1.endpoints import recovery  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.schemas.recovery import (  # noqa: E402
    RecoveryRequest,
    VerifyTokenRequest,
)


class RecoveryTokenExposureTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_development_can_return_token_only_when_enabled(self) -> None:
        with (
            patch.object(settings, "ENVIRONMENT", "development"),
            patch.object(settings, "RECOVERY_EXPOSE_TOKEN_IN_RESPONSE", True),
            patch.object(
                recovery, "deliver_recovery_email", new_callable=AsyncMock
            ) as send_email,
            patch.object(recovery, "prepare_recovery", new_callable=AsyncMock,
                         return_value=1) as prepare,
        ):
            response = await recovery.request_password_recovery(
                RecoveryRequest(email="player@example.com")
            )

        self.assertIsNotNone(response.reset_token)
        send_email.assert_not_awaited()
        prepare.assert_awaited_once()

    async def test_production_never_returns_token_and_sends_email(self) -> None:
        with (
            patch.object(settings, "ENVIRONMENT", "production"),
            patch.object(settings, "RECOVERY_EXPOSE_TOKEN_IN_RESPONSE", True),
            patch.object(
                recovery, "deliver_recovery_email", new_callable=AsyncMock
            ) as send_email,
            patch.object(recovery, "prepare_recovery", new_callable=AsyncMock,
                         return_value=1),
        ):
            response = await recovery.request_password_recovery(
                RecoveryRequest(email="player@example.com")
            )

        self.assertIsNone(response.reset_token)
        send_email.assert_awaited_once()

    async def test_resend_receives_recovery_email_over_https(self) -> None:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(200, json={"id": "email-id"})

        with (
            patch.object(settings, "RESEND_API_KEY", "test-resend-key"),
            patch.object(settings, "RECOVERY_FROM_EMAIL", "Playground <no-reply@example.com>"),
            patch.object(recovery.httpx, "AsyncClient", return_value=mock_client),
        ):
            await recovery.deliver_recovery_email("player@example.com", "recovery-token")

        mock_client.post.assert_awaited_once()
        args, kwargs = mock_client.post.call_args
        self.assertEqual(args[0], "https://api.resend.com/emails")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-resend-key")
        self.assertEqual(kwargs["json"]["to"], ["player@example.com"])
        self.assertIn("recovery-token", kwargs["json"]["text"])

    async def test_resend_failure_is_reported(self) -> None:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = httpx.Response(401)

        with (
            patch.object(settings, "RESEND_API_KEY", "test-resend-key"),
            patch.object(settings, "RECOVERY_FROM_EMAIL", "no-reply@example.com"),
            patch.object(recovery.httpx, "AsyncClient", return_value=mock_client),
        ):
            with self.assertRaises(RuntimeError):
                await recovery.deliver_recovery_email(
                    "player@example.com", "recovery-token"
                )

    async def test_email_failure_returns_service_unavailable(self) -> None:
        with (
            patch.object(settings, "ENVIRONMENT", "production"),
            patch.object(settings, "RECOVERY_EXPOSE_TOKEN_IN_RESPONSE", False),
            patch.object(
                recovery,
                "deliver_recovery_email",
                new_callable=AsyncMock,
                side_effect=RuntimeError("provider unavailable"),
            ),
            patch.object(recovery, "prepare_recovery", new_callable=AsyncMock,
                         return_value=1),
        ):
            with self.assertRaises(HTTPException) as raised:
                await recovery.request_password_recovery(
                    RecoveryRequest(email="player@example.com")
                )

        self.assertEqual(raised.exception.status_code, 503)

    async def test_verify_reports_consumed_token_as_invalid(self) -> None:
        token = recovery.create_recovery_token("player@example.com", 1)
        with patch.object(
            recovery, "is_recovery_token_consumed", new_callable=AsyncMock,
            return_value=True
        ):
            response = await recovery.verify_recovery_token(
                VerifyTokenRequest(token=token)
            )

        self.assertFalse(response.valid)
        self.assertIn("já utilizado", response.message)

    async def test_nonexistent_email_returns_generic_response(self) -> None:
        with patch.object(
            recovery, "prepare_recovery", new_callable=AsyncMock,
            return_value=None
        ):
            response = await recovery.request_password_recovery(
                RecoveryRequest(email="missing@example.com")
            )

        self.assertIsNone(response.reset_token)
        self.assertEqual(response.message, "Solicitação de recuperação processada.")


if __name__ == "__main__":
    unittest.main()
