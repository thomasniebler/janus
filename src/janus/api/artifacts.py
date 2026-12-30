"""The user's artifacts: list, open a version, rename, delete. Janus makes them with its tools."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas import artifacts as schemas
from janus.schemas.topics import ArtifactSummary
from janus.services import artifacts

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])


def found_or_404(action: Callable[[], Any]) -> Any:
    """What ``action`` returns, or a 404 with its reason."""
    try:
        return action()
    except artifacts.ArtifactError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/", response_model=list[ArtifactSummary])
def list_artifacts(
    text: str = Query(default="", max_length=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The user's artifacts, last changed first."""
    return artifacts.list_all(db, user.id, text=text)


@router.get("/{artifact_id}", response_model=schemas.ArtifactDetail)
def get_artifact(
    artifact_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """One artifact with the list of its versions."""
    return found_or_404(lambda: artifacts.detail(db, user.id, artifact_id))


@router.get("/{artifact_id}/versions/{number}", response_model=schemas.ArtifactContent)
def get_version(
    artifact_id: int,
    number: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """What one version holds."""
    return found_or_404(lambda: artifacts.content(db, user.id, artifact_id, number))


@router.patch("/{artifact_id}", response_model=schemas.ArtifactDetail)
def rename_artifact(
    artifact_id: int,
    payload: schemas.ArtifactRename,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Give an artifact another title."""
    found_or_404(lambda: artifacts.rename(db, user.id, artifact_id, payload.title))
    return artifacts.detail(db, user.id, artifact_id)


@router.delete("/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_artifact(
    artifact_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """Delete an artifact with its versions; a Google file stays in Google Drive."""
    found_or_404(lambda: artifacts.delete(db, user.id, artifact_id))
