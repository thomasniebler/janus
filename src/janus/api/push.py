"""Web Push endpoints: the browser's subscription to inbox notifications (web session only)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import push as push_schemas
from janus.services import web_push
from janus.services.push_subscription_service import PushSubscriptionError, PushSubscriptionService

router = APIRouter(prefix="/api/push", tags=["push"])

_NOT_FOUND = "Push subscription not found."


@router.get("/config", response_model=push_schemas.PushConfig)
def get_push_config(_user: models.User = Depends(security.get_current_user)):
    """The VAPID public key a browser subscribes with."""
    return push_schemas.PushConfig(public_key=web_push.vapid_public_key())


@router.get("/subscriptions", response_model=list[push_schemas.PushSubscriptionInfo])
def list_push_subscriptions(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The owner's subscribed devices, newest first."""
    return PushSubscriptionService(db).list_subscriptions(user.id)


@router.post("/subscriptions", response_model=push_schemas.PushSubscriptionInfo, status_code=status.HTTP_201_CREATED)
def create_push_subscription(
    payload: push_schemas.PushSubscriptionCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Store this browser's subscription. Only endpoints at the known push services are accepted."""
    try:
        return PushSubscriptionService(db).subscribe(
            user.id, payload.name, payload.endpoint, payload.keys.p256dh, payload.keys.auth
        )
    except PushSubscriptionError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error


@router.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_push_subscription(
    subscription_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Stop notifying one device."""
    if not PushSubscriptionService(db).unsubscribe(user.id, subscription_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/subscriptions/{subscription_id}/test", response_model=push_schemas.PushTestResult)
def send_test_notification(
    subscription_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Send one test notification to a device and report whether the push service accepted it."""
    service = PushSubscriptionService(db)
    record = service.get(user.id, subscription_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_NOT_FOUND)
    result = service.send_test(record)
    if result.gone:
        service.unsubscribe(user.id, subscription_id)
    return push_schemas.PushTestResult(ok=result.ok, error=result.error)
