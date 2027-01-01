"""Shared format selection for processor documents and test fixtures."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from pyld.document_parsing import (
    content_type_from_path,
    parse_content_type,
    parse_json,
)
from tests.runtests import read_test_property


@pytest.mark.parametrize('filename', ['result.json', 'result.jsonld'])
def test_json_fixtures_are_parsed(tmp_path, filename):
    (tmp_path / filename).write_text('{"value": "item"}')
    fixture_test = SimpleNamespace(data={'expect': filename}, dirname=str(tmp_path))

    assert read_test_property('expect')(fixture_test) == {'value': 'item'}


@pytest.mark.parametrize(
    'filename', ['result.nq', 'result.html', 'result.htm', 'result.xhtml', 'result.txt']
)
def test_unstructured_fixtures_retain_raw_text(tmp_path, filename):
    document = '<https://example.org/subject> <https://example.org/predicate> "item" .\n'
    (tmp_path / filename).write_text(document)
    fixture_test = SimpleNamespace(data={'expect': filename}, dirname=str(tmp_path))

    assert read_test_property('expect')(fixture_test) == document


def test_json_text_may_start_with_byte_order_mark():
    assert parse_json('\ufeff{"value": "item"}') == {'value': 'item'}


def test_content_type_normalizes_essence_and_decodes_profile():
    assert parse_content_type(
        'Application/LD+JSON ; PROFILE="https://example.org/one https://example.org/two"'
    ) == (
        'application/ld+json',
        'https://example.org/one https://example.org/two',
    )
    assert parse_content_type(
        "application/ld+json; profile*=utf-8''https%3A%2F%2Fexample.org%2Fprofile"
    ) == ('application/ld+json', 'https://example.org/profile')


def test_unknown_extension_has_no_registered_format():
    assert content_type_from_path(Path('result.nq')) is None


@pytest.mark.parametrize(
    ('filename', 'content_type'),
    [
        ('document.JSONLD', 'application/ld+json'),
        ('document.json', 'application/json'),
        ('document.HTM', 'text/html'),
        ('document.XHTML', 'application/xhtml+xml'),
    ],
)
def test_extension_lookup_is_case_insensitive(filename, content_type):
    assert content_type_from_path(Path(filename)) == content_type
