"""Decoding of YAML-LD document bytes for document loaders."""

from pyld.document_parsing import parse_content_type
from pyld.jsonld import JsonLdError


def is_yaml_ld(content_type: str) -> bool:
    """Check for the YAML-LD media type, whatever its parameters."""
    return parse_content_type(content_type)[0] == 'application/ld+yaml'


def decode_yaml_ld(body: bytes) -> str:
    """Decode a YAML-LD document, which must be encoded in UTF-8."""
    try:
        return body.decode('utf-8')
    except UnicodeDecodeError as cause:
        raise JsonLdError(
            'A YAML-LD document must be encoded in UTF-8.',
            'jsonld.LoadDocumentError',
            code='invalid encoding',
        ) from cause
