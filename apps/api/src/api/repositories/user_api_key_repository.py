"""Repository for managing and resolving User BYOK API Keys."""

from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.crypto import CryptoError, decrypt_byok_key
from api.db.models.user import UserModel
from api.db.models.user_api_key import UserApiKeyModel

logger = structlog.get_logger(__name__)


class UserApiKeyRepository:
    """Encapsulates database access and decryption for user API keys."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_active_key(
        self, user_id: UUID | str, provider: str = "openai"
    ) -> UserApiKeyModel | None:
        """Find the most recent active key model for a user and provider."""
        uid = UUID(str(user_id)) if not isinstance(user_id, UUID) else user_id
        stmt = (
            select(UserApiKeyModel)
            .where(
                UserApiKeyModel.user_id == uid,
                UserApiKeyModel.provider == provider,
                UserApiKeyModel.is_active.is_(True),
            )
            .order_by(UserApiKeyModel.created_at.desc())
            .limit(1)
        )
        res = await self.db.execute(stmt)
        return res.scalars().first()

    async def get_decrypted_key(
        self, user_id: UUID | str, provider: str = "openai"
    ) -> str | None:
        """Retrieve and decrypt an active BYOK key for user and provider.

        Checks UserApiKeyModel first. If not found or fails and provider is openai,
        checks UserModel.byok_api_key_encrypted as fallback.
        """
        master_key = getattr(settings, "BYOK_ENCRYPTION_KEY", None)
        if not master_key:
            return None

        # 1. Check UserApiKeyModel table
        try:
            key_record = await self.get_active_key(user_id, provider=provider)
            if key_record and key_record.encrypted_key:
                decrypted = decrypt_byok_key(key_record.encrypted_key, master_key)
                if decrypted and decrypted.strip():
                    return decrypted.strip()
        except CryptoError as ce:
            logger.warning("user_api_key_decrypt_crypto_error", user_id=str(user_id), error=str(ce))
        except Exception as exc:
            logger.warning("user_api_key_lookup_failed", user_id=str(user_id), error=str(exc))

        # 2. Check UserModel.byok_api_key_encrypted for openai provider
        if provider == "openai":
            try:
                uid = UUID(str(user_id)) if not isinstance(user_id, UUID) else user_id
                user_stmt = select(UserModel).where(UserModel.id == uid)
                user_res = await self.db.execute(user_stmt)
                user = user_res.scalar_one_or_none()
                if user and user.byok_api_key_encrypted:
                    decrypted = decrypt_byok_key(user.byok_api_key_encrypted, master_key)
                    if decrypted and decrypted.strip():
                        return decrypted.strip()
            except CryptoError as ce:
                logger.warning(
                    "user_model_byok_decrypt_failed", user_id=str(user_id), error=str(ce)
                )
            except Exception as exc:
                logger.warning(
                    "user_model_byok_lookup_failed", user_id=str(user_id), error=str(exc)
                )

        return None
