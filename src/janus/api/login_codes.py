"""The one-time login code: set it up, see its state, switch it off."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.request_origin import request_client_ip
from janus.schemas import login_codes as schemas
from janus.services import login_codes

router = APIRouter(prefix="/api/auth/login-code", tags=["auth"])

WRONG_PASSWORD = HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="That is not your password.")


@router.get("", response_model=schemas.LoginCodeStatus)
def login_code_status(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Whether this user's password sign-in asks for a code."""
    return schemas.LoginCodeStatus(
        enabled=login_codes.is_on(db, user.id), recovery_codes_left=login_codes.recovery_codes_left(db, user.id)
    )


@router.post("/start", response_model=schemas.LoginCodeEnrolment)
def start_login_code(
    proof: schemas.PasswordProof,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """A new secret for the authenticator app; nothing changes at sign-in until a first code confirms it."""
    if not security.security_service.verify_password(proof.password, user.hashed_password or ""):
        raise WRONG_PASSWORD
    try:
        enrolment = login_codes.start(db, user)
    except login_codes.AlreadyOn:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Sign-in already asks for a code.") from None
    return schemas.LoginCodeEnrolment(secret=enrolment.secret, uri=enrolment.uri, qr=enrolment.qr)


@router.post("/confirm", response_model=schemas.RecoveryCodes)
def confirm_login_code(
    answer: schemas.LoginCodeAnswer,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The first code from the app switches the second step on and shows the recovery codes once."""
    try:
        recovery = login_codes.confirm(db, user, answer.code)
    except login_codes.NotStarted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Start the setup first.") from None
    if recovery is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That code is not right. Try the next one.")
    login_codes.log_change(user, "switched on")
    return schemas.RecoveryCodes(recovery_codes=recovery)


@router.post("/off", response_model=schemas.LoginCodeStatus)
def switch_login_code_off(
    proof: schemas.LoginCodeOff,
    request: Request,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Back to the password alone; takes the password and a code from the app or a recovery code."""
    if not security.security_service.verify_password(proof.password, user.hashed_password or ""):
        raise WRONG_PASSWORD
    refusal = login_codes.second_step(db, user, proof.code, request_client_ip(request))
    if refusal is not None:
        raise HTTPException(status_code=refusal.status_code, detail=refusal.detail)
    login_codes.switch_off(db, user.id)
    login_codes.log_change(user, "switched off")
    return schemas.LoginCodeStatus(enabled=False)
