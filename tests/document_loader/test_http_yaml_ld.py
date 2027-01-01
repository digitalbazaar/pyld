"""HTTP loading of YAML-LD documents."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from pyld import AioHttpDocumentLoader, RequestsDocumentLoader, jsonld

YAML_LD = '"http://example.org/name": café\n'.encode()
NAME = [{'http://example.org/name': [{'@value': 'café'}]}]


# JSON-LD API: a linked context applies only to JSON media types.
CONTEXT_LINK = '</missing>; rel="http://www.w3.org/ns/json-ld#context"'
RESPONSES = {
    '/yaml': ('application/ld+yaml', YAML_LD),
    '/yaml-charset': ('Application/LD+YAML; charset=utf-8', YAML_LD),
    '/yaml-utf-16': ('application/ld+yaml', YAML_LD.decode().encode('utf-16')),
}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.server.accept = self.headers['Accept']
        content_type, body = RESPONSES[self.path]
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Link', CONTEXT_LINK)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """Keep test output quiet."""


@pytest.fixture
def server():
    server = HTTPServer(('127.0.0.1', 0), _Handler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture(params=[RequestsDocumentLoader, AioHttpDocumentLoader])
def expand(request, server):
    def _expand(path):
        url = f'http://127.0.0.1:{server.server_port}{path}'
        return jsonld.expand(url, {'documentLoader': request.param()})

    return _expand


@pytest.mark.parametrize('path', ['/yaml', '/yaml-charset'])
def test_http_loaders_expand_yaml_ld(expand, path):
    """YAML-LD responses expand, whatever their media type parameters."""
    assert expand(path) == NAME


def test_http_loaders_reject_yaml_ld_that_is_not_utf_8(expand):
    """A YAML-LD response in another encoding has its own error code."""
    with pytest.raises(jsonld.JsonLdError) as error:
        expand('/yaml-utf-16')
    assert error.value.code == 'invalid encoding'


@pytest.mark.parametrize('is_available', [True, False])
def test_yaml_ld_is_requested_only_with_a_parser(
    expand, server, monkeypatch, is_available
):
    """The `Accept` header offers YAML-LD only if `ruamel.yaml` is installed."""
    monkeypatch.setattr(jsonld, 'is_yaml_available', lambda: is_available)
    expand('/yaml')
    assert ('application/ld+yaml' in server.accept) is is_available
