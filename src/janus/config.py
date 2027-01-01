"""Configuration management for Janus."""

import os
import re
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

_DEFAULT_SECRET = "replace-with-a-secure-random-string-in-production"


def _xdg_path(env_var: str, fallback: Path) -> Path:
    """Returns an XDG directory override or the given fallback path."""
    value = os.environ.get(env_var)
    if value:
        return Path(value)
    return fallback


def get_config_file_path() -> Path:
    """Returns the XDG-compliant path to the user settings file.

    Uses ``$XDG_CONFIG_HOME/janus/settings.toml`` when ``XDG_CONFIG_HOME`` is
    set; otherwise falls back to ``~/.config/janus/settings.toml``.
    """
    return get_config_dir() / "settings.toml"


def get_config_dir() -> Path:
    """Returns the XDG-compliant directory for Janus user configuration."""
    return _xdg_path("XDG_CONFIG_HOME", Path.home() / ".config") / "janus"


def get_data_dir() -> Path:
    """Returns the XDG-compliant persistent data directory for Janus."""
    return _xdg_path("XDG_DATA_HOME", Path.home() / ".local" / "share") / "janus"


def get_state_dir() -> Path:
    """Returns the XDG-compliant persistent state directory for Janus."""
    return _xdg_path("XDG_STATE_HOME", Path.home() / ".local" / "state") / "janus"


def get_default_database_url() -> str:
    """Returns the default SQLite database URL at a persistent absolute path."""
    return f"sqlite:///{get_data_dir() / 'janus.db'}"


def get_default_fernet_key_path() -> Path:
    """Returns the default absolute path of the Fernet key file."""
    return get_data_dir() / ".janus_key"


def get_default_image_storage_dir() -> Path:
    """Returns the default absolute directory for chat-generated images (JAN-253)."""
    return get_data_dir() / "images"


def get_default_log_file_path() -> Path:
    """Returns the default absolute path of the Janus runtime log file."""
    return get_state_dir() / "janus.log"


_DEFAULT_DATABASE_URL = get_default_database_url()
_DEFAULT_FERNET_KEY_PATH = get_default_fernet_key_path()
_DEFAULT_LOG_FILE_PATH = get_default_log_file_path()


def _normalize_allowed_host(value: str) -> str:
    entry = value.strip().lower()
    if not entry:
        raise ValueError("Host allowlist entries must not be empty.")
    if any(char.isspace() for char in entry) or any(char in entry for char in "/?#@"):
        raise ValueError(f"Invalid host allowlist entry: {value!r}")

    try:
        parsed = urlsplit(f"http://{entry}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid host allowlist entry: {value!r}") from exc

    if hostname is None:
        raise ValueError(f"Invalid host allowlist entry: {value!r}")

    normalized_host = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None:
        return f"{normalized_host}:{port}"
    return normalized_host


def _normalize_allowed_origin(value: str) -> str:
    origin = value.strip()
    if not origin:
        raise ValueError("Origin allowlist entries must not be empty.")

    try:
        parsed = urlsplit(origin)
    except ValueError as exc:
        raise ValueError(f"Invalid origin allowlist entry: {value!r}") from exc

    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError(f"Invalid origin allowlist entry: {value!r}")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError(f"Invalid origin allowlist entry: {value!r}")

    default_port = 80 if parsed.scheme == "http" else 443
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    if parsed.port in {None, default_port}:
        return f"{parsed.scheme}://{host}"
    return f"{parsed.scheme}://{host}:{parsed.port}"


def mask_database_url(url: str) -> str:
    """Masks the password component of a database URL.

    Args:
        url: A database connection string that may contain credentials.

    Returns:
        The connection string with any password replaced by ``***``.
    """
    return re.sub(r"(?<=://)([^:@]+):([^@]+)@", r"\1:***@", url)


class Settings(BaseSettings):
    """System-wide settings for Janus.

    Attributes:
        janus_secret_key (str): Secret key for JWT token generation.
        algorithm (str): Algorithm used for JWT encoding.
        access_token_expire_minutes (int): JWT token expiration time in minutes.
        allowed_origins (list[str]): CORS allowed origins.
        database_url (str): SQLAlchemy database connection string.
        host (str): Host interface the API server binds to.
        port (int): Port the API server listens on.
    """

    # Accepts both the legacy env-var name JANUS_SECRET_KEY and the TOML key
    # ``secret_key`` so that users can write ``secret_key = "..."`` in their
    # settings.toml without needing the ``janus_`` prefix.
    janus_secret_key: str = Field(
        default=_DEFAULT_SECRET,
        validation_alias=AliasChoices("JANUS_SECRET_KEY", "janus_secret_key", "secret_key"),
    )
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    database_url: str = Field(default_factory=get_default_database_url)
    fernet_key_path: Path = Field(
        default_factory=get_default_fernet_key_path,
        validation_alias=AliasChoices("JANUS_FERNET_KEY_PATH", "fernet_key_path"),
    )
    log_file_path: Path = Field(
        default_factory=get_default_log_file_path,
        validation_alias=AliasChoices("JANUS_LOG_FILE_PATH", "log_file_path"),
    )
    server_mode: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_SERVER_MODE", "server_mode"),
    )
    host: str = "127.0.0.1"
    port: int = 8080
    base_url: str = Field(
        default="http://localhost:8080",
        validation_alias=AliasChoices("JANUS_BASE_URL", "BASE_URL", "base_url"),
    )
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default=["localhost", "127.0.0.1", "[::1]"],
        validation_alias=AliasChoices("JANUS_ALLOWED_HOSTS", "allowed_hosts"),
    )
    trusted_proxy_hops: int = Field(
        default=0,
        ge=0,
        validation_alias=AliasChoices("JANUS_TRUSTED_PROXY_HOPS", "trusted_proxy_hops"),
    )
    public_api_docs_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_PUBLIC_API_DOCS_ENABLED", "public_api_docs_enabled"),
    )
    public_setup_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_PUBLIC_SETUP_ENABLED", "public_setup_enabled"),
    )
    runtime_trigger_worker_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("JANUS_RUNTIME_TRIGGER_WORKER_ENABLED", "runtime_trigger_worker_enabled"),
    )
    knowledge_index_worker_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("JANUS_KNOWLEDGE_INDEX_WORKER_ENABLED", "knowledge_index_worker_enabled"),
    )
    runtime_trigger_max_attempts: int = Field(
        default=3,
        ge=1,
        validation_alias=AliasChoices("JANUS_RUNTIME_TRIGGER_MAX_ATTEMPTS", "runtime_trigger_max_attempts"),
    )
    runtime_trigger_retry_backoff_seconds: float = Field(
        default=30,
        ge=0,
        validation_alias=AliasChoices(
            "JANUS_RUNTIME_TRIGGER_RETRY_BACKOFF_SECONDS", "runtime_trigger_retry_backoff_seconds"
        ),
    )
    backup_enabled: bool = Field(default=True, validation_alias=AliasChoices("JANUS_BACKUP_ENABLED", "backup_enabled"))
    backup_dir: Path | None = Field(default=None, validation_alias=AliasChoices("JANUS_BACKUP_DIR", "backup_dir"))
    backup_keep: int = Field(default=14, ge=1, validation_alias=AliasChoices("JANUS_BACKUP_KEEP", "backup_keep"))
    backup_passphrase: str | None = Field(
        default=None, validation_alias=AliasChoices("JANUS_BACKUP_PASSPHRASE", "backup_passphrase")
    )
    retention_event_log_days: int = Field(
        default=90,
        ge=0,
        validation_alias=AliasChoices("JANUS_RETENTION_EVENT_LOG_DAYS", "retention_event_log_days"),
    )
    retention_run_days: int = Field(
        default=180,
        ge=0,
        validation_alias=AliasChoices("JANUS_RETENTION_RUN_DAYS", "retention_run_days"),
    )
    chat_tool_approval_timeout_seconds: float = Field(
        default=900,
        gt=0,
        validation_alias=AliasChoices("JANUS_CHAT_TOOL_APPROVAL_TIMEOUT_SECONDS", "chat_tool_approval_timeout_seconds"),
    )
    chat_max_steps: int = Field(
        default=15,
        ge=1,
        le=200,
        validation_alias=AliasChoices("JANUS_CHAT_MAX_STEPS", "chat_max_steps"),
    )
    chat_ui_action_timeout_seconds: float = Field(
        default=10,
        gt=0,
        validation_alias=AliasChoices("JANUS_CHAT_UI_ACTION_TIMEOUT_SECONDS", "chat_ui_action_timeout_seconds"),
    )
    # Brain-selected, task-scoped toolsets (JAN-300).
    tool_selection_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("JANUS_TOOL_SELECTION_ENABLED", "tool_selection_enabled"),
    )
    #: How a chat message gets its tools: ``selector`` asks the utility model, ``on_demand`` offers a fixed core.
    tool_selection_mode: Literal["selector", "on_demand"] = Field(
        default="on_demand",
        validation_alias=AliasChoices("JANUS_TOOL_SELECTION_MODE", "tool_selection_mode"),
    )
    tool_selection_timeout_seconds: float = Field(
        default=10,
        gt=0,
        validation_alias=AliasChoices("JANUS_TOOL_SELECTION_TIMEOUT_SECONDS", "tool_selection_timeout_seconds"),
    )

    # Chat image generation (JAN-253): where generated images are stored, and
    # the per-user total above which generate_image refuses.
    image_storage_dir: Path = Field(
        default_factory=get_default_image_storage_dir,
        validation_alias=AliasChoices("JANUS_IMAGE_STORAGE_DIR", "image_storage_dir"),
    )
    image_storage_limit_mb: int = Field(
        default=200,
        ge=1,
        validation_alias=AliasChoices("JANUS_IMAGE_STORAGE_LIMIT_MB", "image_storage_limit_mb"),
    )

    # Shell tool (JAN-353): off unless the operator opts in (local installs).
    shell_tool_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_SHELL_TOOL_ENABLED", "shell_tool_enabled"),
    )
    shell_tool_working_dir: Path = Field(
        default_factory=Path.home,
        validation_alias=AliasChoices("JANUS_SHELL_TOOL_WORKING_DIR", "shell_tool_working_dir"),
    )
    shell_tool_timeout_seconds: float = Field(
        default=30,
        gt=0,
        le=600,
        validation_alias=AliasChoices("JANUS_SHELL_TOOL_TIMEOUT_SECONDS", "shell_tool_timeout_seconds"),
    )
    shell_tool_output_max_bytes: int = Field(
        default=16000,
        ge=256,
        le=1_000_000,
        validation_alias=AliasChoices("JANUS_SHELL_TOOL_OUTPUT_MAX_BYTES", "shell_tool_output_max_bytes"),
    )
    shell_tool_allow_shell_syntax: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_SHELL_TOOL_ALLOW_SHELL_SYNTAX", "shell_tool_allow_shell_syntax"),
    )

    # Coding agents tool (JAN-403): off unless the operator opts in (local installs).
    coding_agents_enabled: bool = Field(
        default=False, validation_alias=AliasChoices("JANUS_CODING_AGENTS_ENABLED", "coding_agents_enabled")
    )
    coding_agents_working_dir: Path = Field(
        default_factory=Path.home,
        validation_alias=AliasChoices("JANUS_CODING_AGENTS_WORKING_DIR", "coding_agents_working_dir"),
    )
    coding_agents_timeout_seconds: float = Field(
        default=300,
        gt=0,
        le=3600,
        validation_alias=AliasChoices("JANUS_CODING_AGENTS_TIMEOUT_SECONDS", "coding_agents_timeout_seconds"),
    )
    coding_agents_output_max_bytes: int = Field(
        default=50000,
        ge=256,
        le=1_000_000,
        validation_alias=AliasChoices("JANUS_CODING_AGENTS_OUTPUT_MAX_BYTES", "coding_agents_output_max_bytes"),
    )
    coding_agents_allow_edits: bool = Field(
        default=False, validation_alias=AliasChoices("JANUS_CODING_AGENTS_ALLOW_EDITS", "coding_agents_allow_edits")
    )
    coding_agents_env_passthrough: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("JANUS_CODING_AGENTS_ENV_PASSTHROUGH", "coding_agents_env_passthrough"),
    )
    #: Prices for the cost estimate, per ``provider/model`` label: US dollars for a million input and a million
    #: output tokens, e.g. ``{"openai/gpt-x": [1.25, 10]}``. A model without a price shows tokens only.
    llm_prices: dict[str, list[float]] = Field(
        default_factory=dict, validation_alias=AliasChoices("JANUS_LLM_PRICES", "llm_prices")
    )
    coding_agents_commands: dict[str, list[str]] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("JANUS_CODING_AGENTS_COMMANDS", "coding_agents_commands"),
    )

    # Test seam (JAN-221): send the backend's own Google calls (OAuth token
    # exchange, userinfo, Calendar and Tasks APIs) to a fake Google at this
    # base URL instead of Google. The Playwright e2e backend points it at a
    # local fake; it is never set on a real install. The browser's consent
    # redirect still goes to accounts.google.com.
    google_api_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("JANUS_GOOGLE_API_BASE_URL", "google_api_base_url"),
    )
    # Test seam (JAN-405): the Telegram Bot API base URL; the e2e backend points it at a local fake.
    telegram_api_base_url: str = Field(
        default="https://api.telegram.org",
        validation_alias=AliasChoices("JANUS_TELEGRAM_API_BASE_URL", "telegram_api_base_url"),
    )
    # Test seam (JAN-349): accept plain-http Azure OpenAI endpoints on loopback hosts, so the
    # Playwright e2e backend can reach its local fake. Never set on a real install, where
    # Azure endpoints must be https.
    azure_openai_allow_loopback_http: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_AZURE_OPENAI_ALLOW_LOOPBACK_HTTP", "azure_openai_allow_loopback_http"),
    )

    # Microsoft 365 (Graph) access for Outlook and Teams: the Entra ID app registration Janus signs in with,
    # as the user (delegated permissions). Both ids are public identifiers; leave them empty to keep it off.
    microsoft_client_id: str = Field(
        default="", validation_alias=AliasChoices("JANUS_MICROSOFT_CLIENT_ID", "microsoft_client_id")
    )
    microsoft_tenant_id: str = Field(
        default="", validation_alias=AliasChoices("JANUS_MICROSOFT_TENANT_ID", "microsoft_tenant_id")
    )
    # Opt-in: Microsoft may refuse a sign-in that asks for a permission the registration lacks.
    microsoft_mail_send: bool = Field(
        default=False, validation_alias=AliasChoices("JANUS_MICROSOFT_MAIL_SEND", "microsoft_mail_send")
    )

    # Google OAuth client ("Connect Google" for Calendar, Tasks and Gmail, and Google Sign-In).
    # Instance-wide operator configuration, never in the database or the API. Keep settings.toml private (0600).
    google_client_id: str = Field(
        default="",
        validation_alias=AliasChoices("JANUS_GOOGLE_CLIENT_ID", "google_client_id"),
    )
    google_client_secret: str = Field(
        default="",
        repr=False,
        validation_alias=AliasChoices("JANUS_GOOGLE_CLIENT_SECRET", "google_client_secret"),
    )

    # Polar AccessLink client (https://admin.polaraccesslink.com): lets a coach read its owner's Polar watch.
    # Empty keeps it off. Operator configuration like the Google client, never in the database or the API.
    polar_client_id: str = Field(default="", validation_alias=AliasChoices("JANUS_POLAR_CLIENT_ID", "polar_client_id"))
    polar_client_secret: str = Field(
        default="", repr=False, validation_alias=AliasChoices("JANUS_POLAR_CLIENT_SECRET", "polar_client_secret")
    )
    # Test seam: a fake Polar for the e2e backend; never set on a real install.
    polar_api_base_url: str | None = Field(
        default=None, validation_alias=AliasChoices("JANUS_POLAR_API_BASE_URL", "polar_api_base_url")
    )

    # Opt-in read-only Azure Resource Manager access via DefaultAzureCredential (az login etc.).
    azure_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("JANUS_AZURE_ENABLED", "azure_enabled"),
    )

    auto_update_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("JANUS_AUTO_UPDATE_ENABLED", "auto_update_enabled"),
    )
    auto_update_repository: str = Field(
        default="thomasniebler/janus",
        pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$",
        validation_alias=AliasChoices("JANUS_AUTO_UPDATE_REPOSITORY", "auto_update_repository"),
    )
    auto_update_interval_minutes: int = Field(
        default=60,
        ge=15,
        validation_alias=AliasChoices("JANUS_AUTO_UPDATE_INTERVAL_MINUTES", "auto_update_interval_minutes"),
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # The TOML config file path is evaluated once at class definition time so
    # that it can be overridden in tests via monkeypatching.
    _toml_config_file: ClassVar[Path] = get_config_file_path()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Add the user TOML file as a settings source with lower priority than env vars."""
        sources: list[PydanticBaseSettingsSource] = [
            init_settings,
            env_settings,
            dotenv_settings,
        ]
        toml_path = cls._toml_config_file
        if toml_path.exists():
            sources.append(TomlConfigSettingsSource(settings_cls, toml_file=toml_path))
        sources.append(file_secret_settings)
        return tuple(sources)

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, v: object) -> list[str]:
        """Normalizes comma-separated origins from the environment."""
        if isinstance(v, str):
            origins = [o.strip() for o in v.split(",") if o.strip()]
        elif v is None:
            origins = []
        elif isinstance(v, list | tuple | set):
            origins = list(v)
        else:
            raise ValueError("allowed_origins must be a comma-separated string or iterable of origins.")
        return [_normalize_allowed_origin(str(origin)) for origin in origins]

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, v: object) -> list[str]:
        """Normalizes comma-separated Host allowlists from the environment."""
        if isinstance(v, str):  # noqa: SIM108
            hosts = [host.strip() for host in v.split(",") if host.strip()]
        else:
            hosts = v  # type: ignore[assignment]

        return [_normalize_allowed_host(str(host)) for host in hosts]

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_sqlite_url(cls, v: object) -> object:
        """Catches the common mistake of writing sqlite:///path instead of sqlite:////path for absolute paths.

        sqlite:///./relative.db  is correct for a relative path.
        sqlite:////home/you/db   is correct for an absolute path.
        sqlite:///home/you/db    is WRONG — SQLAlchemy treats it as a relative path
                                 named ``home/you/db`` under the current working directory.
        """
        if isinstance(v, str) and re.match(r"^sqlite:///[a-zA-Z][^/]*/", v):
            corrected = f"sqlite:////{v[len('sqlite:///') :]}"
            raise ValueError(
                f"database_url looks like an absolute path written with three slashes.\n"
                f"  Got:      {v}\n"
                f"  Correct:  {corrected}\n"
                "Use four slashes for absolute SQLite paths (sqlite:////path) "
                "or three slashes with ./ for relative paths (sqlite:///./path)."
            )
        return v

    @field_validator("fernet_key_path", "log_file_path", "image_storage_dir", mode="before")
    @classmethod
    def validate_absolute_path(cls, v: object) -> Path:
        """Ensures runtime file paths are explicit absolute paths."""
        path = v if isinstance(v, Path) else Path(str(v)).expanduser()
        if not path.is_absolute():
            raise ValueError("Runtime file paths must use absolute persistent paths.")
        return path

    @property
    def is_placeholder_key(self) -> bool:
        """Returns True when the secret key is still the default placeholder."""
        return self.janus_secret_key == _DEFAULT_SECRET

    def require_secret_key(self) -> None:
        """Raises RuntimeError if the secret key is still the default placeholder.

        Call this from startup paths (``janus start``, API lifespan) rather than
        at import time so that ``janus --help`` and ``janus config init`` work for
        new users who haven't configured a key yet.
        """
        if self.is_placeholder_key:
            config_path = get_config_file_path()
            raise RuntimeError(
                "JANUS_SECRET_KEY is still the default placeholder. "
                f"Set a secure random value in {config_path} "
                "under the key 'secret_key', or export JANUS_SECRET_KEY before "
                "starting Janus.\n\n"
                "Quick start:\n"
                "  janus config init          # create config file\n"
                f"  # then edit {config_path} and set secret_key\n"
                "  janus start                # start the server"
            )

    def show(self) -> dict[str, Any]:
        """Returns effective settings with sensitive values masked.

        Returns:
            A dict of setting name to display value. Sensitive fields
            (``janus_secret_key``, ``database_url`` credentials) are replaced
            with ``***``.
        """
        return {
            "database_url": mask_database_url(self.database_url),
            "fernet_key_path": str(self.fernet_key_path),
            "log_file_path": str(self.log_file_path),
            "secret_key": "***",
            "server_mode": self.server_mode,
            "host": self.host,
            "port": self.port,
            "base_url": self.base_url,
            "allowed_origins": self.allowed_origins,
            "allowed_hosts": self.allowed_hosts,
            "trusted_proxy_hops": self.trusted_proxy_hops,
            "public_api_docs_enabled": self.public_api_docs_enabled,
            "public_setup_enabled": self.public_setup_enabled,
            "runtime_trigger_worker_enabled": self.runtime_trigger_worker_enabled,
            "runtime_trigger_max_attempts": self.runtime_trigger_max_attempts,
            "knowledge_index_worker_enabled": self.knowledge_index_worker_enabled,
            "runtime_trigger_retry_backoff_seconds": self.runtime_trigger_retry_backoff_seconds,
            "backup_enabled": self.backup_enabled,
            "backup_dir": str(self.backup_dir) if self.backup_dir else None,
            "backup_keep": self.backup_keep,
            "backup_passphrase": "***" if self.backup_passphrase else None,
            "retention_event_log_days": self.retention_event_log_days,
            "retention_run_days": self.retention_run_days,
            "chat_tool_approval_timeout_seconds": self.chat_tool_approval_timeout_seconds,
            "chat_max_steps": self.chat_max_steps,
            "chat_ui_action_timeout_seconds": self.chat_ui_action_timeout_seconds,
            "tool_selection_enabled": self.tool_selection_enabled,
            "tool_selection_mode": self.tool_selection_mode,
            "tool_selection_timeout_seconds": self.tool_selection_timeout_seconds,
            "shell_tool_enabled": self.shell_tool_enabled,
            "shell_tool_working_dir": str(self.shell_tool_working_dir),
            "shell_tool_timeout_seconds": self.shell_tool_timeout_seconds,
            "shell_tool_output_max_bytes": self.shell_tool_output_max_bytes,
            "shell_tool_allow_shell_syntax": self.shell_tool_allow_shell_syntax,
            "coding_agents_enabled": self.coding_agents_enabled,
            "coding_agents_working_dir": str(self.coding_agents_working_dir),
            "coding_agents_allow_edits": self.coding_agents_allow_edits,
            "coding_agents_env_passthrough": list(self.coding_agents_env_passthrough),
        }


settings = Settings()
