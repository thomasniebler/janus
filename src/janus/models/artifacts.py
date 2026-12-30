"""Artifacts: what Janus made and the user keeps, with every version of it."""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import backref, deferred, relationship

from janus import database
from janus.time_utils import utcnow


class Artifact(database.Base):
    """One thing Janus made: a text, a table, a chart, an image or a Google file. It outlives the chat."""

    __tablename__ = "artifacts"
    __table_args__ = (
        UniqueConstraint("user_id", "external_id", name="uq_artifacts_user_external"),
        # Chat cards keep the id of a deleted artifact, so no later one may get it.
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    #: ``services.artifacts.ArtifactKind``.
    kind = Column(String(16), nullable=False)
    title = Column(String(200), nullable=False)
    topic_id = Column(Integer, ForeignKey("tracked_topics.id", ondelete="SET NULL"), nullable=True, index=True)
    #: The id and address of a Google file; ``NULL`` for what Janus stores itself.
    external_id = Column(String(200), nullable=True)
    external_url = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    #: When its newest version was made.
    updated_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    topic = relationship("TrackedTopic")
    versions = relationship(
        "ArtifactVersion", back_populates="artifact", cascade="all, delete-orphan", order_by="ArtifactVersion.number"
    )


class ArtifactVersion(database.Base):
    """What an artifact looked like after Janus made or changed it, and where that happened."""

    __tablename__ = "artifact_versions"
    __table_args__ = (UniqueConstraint("artifact_id", "number", name="uq_artifact_versions_number"),)

    id = Column(Integer, primary_key=True)
    artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False)
    number = Column(Integer, nullable=False)
    #: What changed, in a few words.
    note = Column(String(200), nullable=True)
    #: ``{"text": …}``, ``{"block": <table or chart block>}``, or ``NULL`` when only the image or the file has it.
    content = deferred(Column(JSON, nullable=True))
    image_id = Column(String(64), ForeignKey("generated_images.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    definition_id = Column(
        Integer, ForeignKey("trigger_definitions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    artifact = relationship("Artifact", back_populates="versions")
    # SQLite reuses ids and does not enforce foreign keys: the ORM empties these when a chat or automation goes.
    conversation = relationship("Conversation", backref=backref("artifact_versions"))
    definition = relationship("TriggerDefinition", backref=backref("artifact_versions"))


__all__ = ["Artifact", "ArtifactVersion"]
