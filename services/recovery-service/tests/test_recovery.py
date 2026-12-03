import os
import unittest
from unittest.mock import AsyncMock, patch

os.environ.setdefault("RECOVERY_TOKEN_SECRET_KEY", "test-recovery-secret")
os.environ.setdefault("RECOVERY_SERVICE_SECRET", "test-service-secret")

from app.api.v1.endpoints import recovery  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.schemas.recovery import RecoveryRequest  # noqa: E402


class RecoveryTokenExposureTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_development_can_return_token_only_when_enabled(self) -> None:
        with (
            patch.object(settings, "ENVIRONMENT", "development"),
            patch.object(settings, "RECOVERY_EXPOSE_TOKEN_IN_RESPONSE", True),
            patch.object(
                recovery.asyncio, "to_thread", new_callable=AsyncMock
            ) as send_email,
        ):
            response = await recovery.request_password_recovery(
                RecoveryRequest(email="player@example.com")
            )

        self.assertIsNotNone(response.reset_token)
        send_email.assert_not_awaited()

    async def test_production_never_returns_token_and_sends_email(self) -> None:
        with (
            patch.object(settings, "ENVIRONMENT", "production"),
            patch.object(settings, "RECOVERY_EXPOSE_TOKEN_IN_RESPONSE", True),
            patch.object(
                recovery.asyncio, "to_thread", new_callable=AsyncMock
            ) as send_email,
        ):
            response = await recovery.request_password_recovery(
                RecoveryRequest(email="player@example.com")
            )

        self.assertIsNone(response.reset_token)
        send_email.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
