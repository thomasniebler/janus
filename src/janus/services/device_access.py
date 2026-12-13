"""What a user's devices hold: device tokens and Web Push subscriptions, closed together.

Both let a device see what waits in the owner's inbox, so whatever ends the owner's sessions ends them too.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from janus.services.device_token_service import DeviceTokenService
from janus.services.push_subscription_service import PushSubscriptionService


def revoke_all(db: Session, user_id: int) -> None:
    """Close every device of the owner (no commit): on a password change or a session revocation."""
    DeviceTokenService(db).revoke_all(user_id)
    PushSubscriptionService(db).delete_all(user_id)


def delete_all(db: Session, user_id: int) -> None:
    """Delete every device row of the owner (no commit), for account deletion.

    SQLite enforces no foreign key and may reuse a deleted user's id, so a row left behind would belong
    to a later user.
    """
    DeviceTokenService(db).delete_all(user_id)
    PushSubscriptionService(db).delete_all(user_id)


__all__ = ["delete_all", "revoke_all"]
