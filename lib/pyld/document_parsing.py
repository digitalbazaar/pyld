"""Format detection and parsing for document text."""

import json
from email.message import Message
from email.utils import collapse_rfc2231_value
from pathlib import Path
from typing import Any

CONTENT_TYPES = {
    '.jsonld': 'application/ld+json',
    '.json': 'application/json',
    '.html': 'text/html',
    '.htm': 'text/html',
    '.xhtml': 'application/xhtml+xml',
}


def parse_content_type(content_type: str) -> tuple[str, str | None]:
    """Return a media type's normalized essence and decoded profile parameter.

    Malformed parameters count as no profile.
    """
    media_type = Message()
    media_type['content-type'] = content_type
    try:
        profile = media_type.get_param('profile', header='content-type')
        if profile is not None:
            profile = collapse_rfc2231_value(profile)
    except (TypeError, ValueError):
        profile = None
    return media_type.get_content_type(), profile


def content_type_from_path(path: Path) -> str | None:
    """Identify a document's media type from its path extension."""
    return CONTENT_TYPES.get(path.suffix.lower())


def parse_json(document: str) -> Any:
    """Parse JSON text, ignoring a leading byte order mark."""
    return json.loads(document.removeprefix('\ufeff'))
