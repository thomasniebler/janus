"""The user's sender and keyword filters for alerts about important mail."""

from janus import models


def parse_filter_values(raw_values: str | None) -> list[str]:
    """Parse a comma/newline-delimited preference field into normalized tokens."""
    if not raw_values:
        return []
    values = []
    for token in raw_values.replace("\n", ",").split(","):
        normalized = token.strip().lower()
        if normalized:
            values.append(normalized)
    return values


def email_matches(email_record: models.EmailRecord, preference: models.NotificationPreference | None) -> bool:
    """Return whether an email passes configured sender/keyword allow/block filters."""
    if preference is None:
        return True

    sender_text = (email_record.sender or "").lower()
    content_text = f"{email_record.subject or ''} {email_record.snippet or ''}".lower()

    sender_allowlist = parse_filter_values(preference.sender_allowlist)
    sender_blocklist = parse_filter_values(preference.sender_blocklist)
    keyword_allowlist = parse_filter_values(preference.keyword_allowlist)
    keyword_blocklist = parse_filter_values(preference.keyword_blocklist)

    if sender_blocklist and any(token in sender_text for token in sender_blocklist):
        return False
    if keyword_blocklist and any(token in content_text for token in keyword_blocklist):
        return False
    if sender_allowlist and not any(token in sender_text for token in sender_allowlist):
        return False
    if keyword_allowlist and not any(token in content_text for token in keyword_allowlist):  # noqa: SIM103
        return False
    return True
