"""
Tests for document loaders: Accept header content negotiation and Link rel=alternate.

- PR #170: load_document and Accept header content negotiation (e.g. ActivityStreams).
- Issue #128: When a context URL returns non-JSON-LD (e.g. text/html), the loader must
  follow a Link header with rel="alternate" and type="application/ld+json" to get the
  actual JSON-LD. Example: https://schema.org responds with text/html and provides the
  JSON-LD context via Link: </docs/jsonldcontext.jsonld>; rel="alternate"; type="application/ld+json"
"""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from pyld import (
    AioHttpDocumentLoader,
    DocumentLoader,
    RequestsDocumentLoader,
    jsonld,
)
from pyld.documentloader.base import MAX_ALTERNATE_LINKS


@pytest.mark.network
def test_activitystreams_context_loads_as_json():
    """
    The ActivityStreams context URL should return JSON-LD, not the HTML spec.

    This was the original bug report for PR #170.

    This test requires network access and may be slow or flaky.
    """
    options = {'documentLoader': jsonld.requests_document_loader()}

    result = jsonld.load_document('https://www.w3.org/ns/activitystreams', options)

    # Should be JSON-LD context, not HTML spec
    assert isinstance(result['document'], dict)
    assert '@context' in result['document']


# Minimal JSON-LD document that uses https://schema.org as context.
# schema.org serves text/html with Link rel="alternate" to the JSON-LD context.
_DOC_CONTEXT_VIA_LINK_ALTERNATE = {
    "@context": "https://schema.org",
    "@type": "Person",
    "name": "Jane Doe",
    "jobTitle": "Professor",
    "telephone": "(425) 123-4567",
    "url": "http://www.janedoe.com",
}


def _expand_with_loader(loader):
    """Expand _DOC_CONTEXT_VIA_LINK_ALTERNATE with the given loader."""
    return jsonld.expand(
        _DOC_CONTEXT_VIA_LINK_ALTERNATE,
        options={"documentLoader": loader},
    )


def _assert_expanded_link_alternate_result(result):
    """Verify expansion produced the expected structure (context loaded via Link rel=alternate)."""
    assert isinstance(result, list)
    assert len(result) == 1
    item = result[0]
    assert "http://schema.org/name" in item
    assert item["http://schema.org/name"] == [{"@value": "Jane Doe"}]
    assert "@type" in item
    assert "http://schema.org/Person" in item["@type"]


_LOADERS = {
    "requests": jsonld.requests_document_loader,
    "aiohttp": jsonld.aiohttp_document_loader,
}


@pytest.fixture(params=["requests", "aiohttp"])
def document_loader(request):
    """Parametrizing fixture: yields requests and aiohttp document loaders."""
    return _LOADERS[request.param]()


def test_requests_document_loader_factory_returns_document_loader():
    """Requests factory returns a class-based callable document loader."""
    pytest.importorskip("requests")
    loader = jsonld.requests_document_loader()
    assert isinstance(loader, RequestsDocumentLoader)
    assert isinstance(loader, DocumentLoader)
    assert callable(loader)


def test_requests_document_loader_accepts_custom_headers():
    """Requests factory accepts default headers without passing headers twice."""
    class Response:
        headers = {'content-type': 'application/ld+json'}
        url = 'http://example.com/context'

        def json(self):
            return {'@context': {}}

    class Session:
        def __init__(self):
            self.headers = None

        def get(self, url, headers=None):
            self.headers = headers
            return Response()

    session = Session()
    headers = {'Accept': 'application/json'}

    loader = jsonld.requests_document_loader(session=session, headers=headers)
    loader('http://example.com/context')

    assert session.headers == headers


def test_aiohttp_document_loader_factory_returns_document_loader():
    """Aiohttp factory returns a class-based callable document loader."""
    pytest.importorskip("aiohttp")
    loader = jsonld.aiohttp_document_loader()
    assert isinstance(loader, AioHttpDocumentLoader)
    assert isinstance(loader, DocumentLoader)
    assert callable(loader)


def test_built_in_document_loader_classes_are_top_level_exports():
    """Built-in loader classes are public imports from pyld."""
    pytest.importorskip("requests")
    pytest.importorskip("aiohttp")
    assert isinstance(RequestsDocumentLoader(), DocumentLoader)
    assert isinstance(AioHttpDocumentLoader(), DocumentLoader)


@pytest.mark.network
def test_remote_context_via_link_alternate(document_loader):
    """
    When context URL returns non-JSON-LD (e.g. text/html) with Link rel=alternate
    type=application/ld+json, the loader follows that link to load the context.
    """
    result = _expand_with_loader(document_loader)
    _assert_expanded_link_alternate_result(result)


class _AlternateHandler(BaseHTTPRequestHandler):
    request_count = 0

    def do_GET(self):
        type(self).request_count += 1
        if self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', '/dir/page.html')
            self.end_headers()
        elif self.path.endswith('.jsonld'):
            self.send_response(200)
            self.send_header('Content-Type', 'application/ld+json')
            self.end_headers()
            self.wfile.write(b'{"path": "%s"}' % self.path.encode())
        else:
            # HTML pages: /dir/page.html links to the JSON-LD document,
            # /chain.html to /dir/page.html, and any other page to itself
            targets = {'/dir/page.html': 'doc.jsonld', '/chain.html': 'dir/page.html'}
            target = targets.get(self.path, 'loop')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header(
                'Link', f'<{target}>; rel="alternate"; type="application/ld+json"'
            )
            self.end_headers()
            self.wfile.write(b'<html></html>')

    def log_message(self, format, *args):
        pass


@pytest.fixture
def alternate_server_url():
    """Local HTTP server serving HTML pages with Link rel=alternate."""
    _AlternateHandler.request_count = 0
    server = HTTPServer(('127.0.0.1', 0), _AlternateHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_address[1]}'
    server.shutdown()


@pytest.mark.parametrize('loader_class', [RequestsDocumentLoader, AioHttpDocumentLoader])
def test_link_alternate_resolves_against_redirected_url(
    loader_class, alternate_server_url
):
    """
    A relative alternate link resolves against the URL after redirects, the
    URL of the response that carries the link.
    """
    remote_doc = loader_class()(f'{alternate_server_url}/redirect')

    assert remote_doc['document'] == {'path': '/dir/doc.jsonld'}
    assert remote_doc['documentUrl'] == f'{alternate_server_url}/dir/doc.jsonld'


@pytest.mark.parametrize('loader_class', [RequestsDocumentLoader, AioHttpDocumentLoader])
def test_link_alternate_chain_is_followed(loader_class, alternate_server_url):
    """
    An alternate link of a document that was itself loaded through an
    alternate link is followed as well.
    """
    remote_doc = loader_class()(f'{alternate_server_url}/chain.html')

    assert remote_doc['document'] == {'path': '/dir/doc.jsonld'}
    assert _AlternateHandler.request_count == 3


@pytest.mark.parametrize('loader_class', [RequestsDocumentLoader, AioHttpDocumentLoader])
def test_link_alternate_loop_is_cut_off(loader_class, alternate_server_url):
    """
    A page whose alternate link points to itself does not make the loader
    request it until the recursion limit is reached.
    """
    with pytest.raises(jsonld.JsonLdError, match='too many alternate links'):
        loader_class()(f'{alternate_server_url}/loop')

    assert _AlternateHandler.request_count == MAX_ALTERNATE_LINKS + 1
