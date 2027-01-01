"""Media type parsing for documents and the scripts embedded in them."""

from email.message import Message
from email.utils import collapse_rfc2231_value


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
