"""Fund synthetic F-013 tablets in the disposable browser database."""

import json
from datetime import datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

from app.core.economy.ledger import MissionGrant, StarterGrant, TreasuryScope
from app.kid_routes import KID_COOKIE, TABLET_COOKIE
from app.repositories import economy, kid_auth, onboarding
from app.repositories.database import make_engine
from app.services.auth_credentials import new_refresh
from app.services.kid_auth import IDLE_TTL, SESSION_TTL, TABLET_TTL
from app.services.parent_auth import provision_local_parent


def campaign_tablets(url: str, now: datetime) -> str:
    engine = make_engine(url)
    tablets = {}
    try:
        for route in ("maker", "explorer"):
            family = provision_local_parent(url, f"{route}@example.test", token_urlsafe())
            tablet_token, tablet_digest = new_refresh()
            kid_token, session_digest = new_refresh()
            with engine.begin() as connection:
                # Like a returning saver, start with a history but no valley purchases.
                # Every turn after this baseline must come from a completed mission.
                start = now - timedelta(days=161)
                kid = onboarding.create(connection, family, "amber-castle", 1, start).kid_id
                scope = TreasuryScope(family, kid)
                economy.apply(connection, scope, StarterGrant(), str(uuid4()), lambda: start)
                for day in range(1, 161):
                    instant = start + timedelta(days=day)
                    economy.apply(connection, scope, MissionGrant(uuid4(), 1, 0), str(uuid4()), lambda: instant)
                assert economy.balance(connection, scope) >= 1600
                assert kid_auth.set_pin(connection, kid, "unused-in-browser-fixture")
                kid_auth.consume_code(connection, kid, tablet_digest, now + TABLET_TTL)
                tablet = kid_auth.find_tablet(connection, tablet_digest, lock=True)
                assert tablet is not None
                kid_auth.start_session(
                    connection, tablet, session_digest, now + TABLET_TTL, now + SESSION_TTL, now + IDLE_TTL,
                )
            tablets[route] = {TABLET_COOKIE: tablet_token, KID_COOKIE: kid_token}
    finally:
        engine.dispose()
    return json.dumps(tablets)
