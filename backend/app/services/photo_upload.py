from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from app.determinism import Clock
from app.repositories import onboarding, photo_upload
from app.repositories.database import make_engine
from app.services.parent_auth import Principal
from app.services.photo_sanitization import sanitize_photo

PHOTO_LIFETIME = timedelta(hours=1)


class UploadNotFound(Exception):
    pass


class UploadKeyConflict(Exception):
    pass


@dataclass(frozen=True)
class UploadOutcome:
    identity: photo_upload.UploadIdentity
    duplicate: bool


class PhotoUploads:
    def __init__(self, url: str, clock: Clock) -> None:
        self._engine = make_engine(url, hide_parameters=True)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    def receive(
        self, parent: Principal, kid_id: UUID, key: UUID, media_type: str, content: bytes,
    ) -> UploadOutcome:
        uploaded_at = self._clock()
        digest = sha256(content).hexdigest()
        sanitized = sanitize_photo(content, media_type)
        family = parent.family_id
        with self._engine.begin() as connection:
            if not onboarding.lock_family(connection, family) or not onboarding.is_synthetic_parent(
                connection, family, parent.id,
            ):
                raise UploadNotFound
            profile = onboarding.load(connection, family)
            if profile is None or profile.kid_id != kid_id:
                raise UploadNotFound
            replay = photo_upload.find_replay(connection, family, parent.id, key)
            if replay is not None:
                if replay.received_sha256 != digest:
                    raise UploadKeyConflict
                return UploadOutcome(replay.identity, replay.duplicate)
            identity = photo_upload.find_duplicate(connection, family, digest)
            duplicate = identity is not None
            if identity is None:
                identity = photo_upload.create_upload(
                    connection, family, kid_id, digest, uploaded_at, uploaded_at + PHOTO_LIFETIME,
                    media_type, sanitized,
                )
                photo_upload.enqueue_extraction(connection, family, identity.photo_id)
            photo_upload.record_request(
                connection, family, parent.id, key, identity.photo_id, duplicate=duplicate,
            )
            return UploadOutcome(identity, duplicate)
