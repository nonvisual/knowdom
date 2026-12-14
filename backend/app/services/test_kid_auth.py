from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from hypothesis import assume, given
from hypothesis import strategies as st

from app.repositories.kid_auth import Tablet
from app.services.kid_auth import _session_status
from app.services.parent_auth import Role


@given(st.uuids(), st.uuids(), st.uuids(), st.uuids())
def test_pbt_010_session_is_bound_to_child_and_tablet(
    own_family: UUID, other_family: UUID, own_kid: UUID, other_kid: UUID,
) -> None:
    assume(own_family != other_family and own_kid != other_kid)
    now = datetime(2026, 12, 14, tzinfo=UTC)
    expires = now + timedelta(minutes=15)
    own_digest = sha256(own_kid.bytes).hexdigest()
    foreign_digest = sha256(other_kid.bytes).hexdigest()
    own = Tablet(uuid4(), own_kid, own_family, expires, uuid4(), own_digest, expires, expires)
    foreign = Tablet(uuid4(), other_kid, other_family, expires, uuid4(), foreign_digest, expires, expires)
    principal = _session_status(own, own_digest, now).principal
    assert principal is not None
    assert (principal.id, principal.family_id, principal.role) == (own_kid, own_family, Role.KID)
    assert _session_status(foreign, own_digest, now).principal is None
    assert _session_status(own, own_digest, expires).principal is None
