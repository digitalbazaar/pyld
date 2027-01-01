import json

import pytest

from pyld.yaml_ld import parse_yaml


@pytest.mark.parametrize(
    ('scalar', 'expected'),
    [
        ('null', None),
        ('~', None),
        ('', None),
        ('TRUE', True),
        ('False', False),
        ('+12', 12),
        ('0777', 777),
        ('0o77', 63),
        ('0x3A', 58),
        ('1.', 1.0),
        ('.5', 0.5),
        ('1e3', 1000.0),
    ],
)
def test_core_schema_scalars_are_typed(scalar, expected):
    """Scalars that match the Core Schema become JSON null, booleans or numbers."""
    value = parse_yaml(f'value: {scalar}')['value']
    assert value == expected
    assert type(value) is type(expected)


@pytest.mark.parametrize(
    'scalar',
    [
        '2018-04-01',
        '2018-04-01T10:00:00Z',
        'yes',
        'off',
        '1_000',
        '0b101',
        '1:30',
        '=',
        '<<',
    ],
)
@pytest.mark.parametrize('header', ['', '%YAML 1.1\n---\n'])
def test_scalars_outside_core_schema_stay_strings(header, scalar):
    """YAML 1.1 scalar types stay strings, also under a `%YAML 1.1` directive."""
    assert parse_yaml(f'{header}value: {scalar}') == {'value': scalar}


def test_yaml_1_1_directive_keeps_core_schema_integers():
    """A leading zero does not mean octal, whatever version the document declares."""
    assert parse_yaml('%YAML 1.1\n---\nvalue: 0777') == {'value': 777}


@pytest.mark.parametrize(
    'node',
    [
        '!!timestamp 2018-04-01',
        '!!binary aGk=',
        '!!set {x, y}',
        '!!omap [x: 1]',
        '!custom x',
        '!!int 1_000',
        '!!float 1_000.5',
        '!!bool yes',
        '!!null x',
    ],
)
def test_nodes_outside_core_schema_are_rejected(node):
    """Explicit tags outside the Core Schema, and text that does not suit its tag, are errors."""
    with pytest.raises(Exception, match=r'constructor for the tag|Not a YAML Core Schema'):
        parse_yaml(f'value: {node}')


def test_merge_key_is_an_ordinary_string_key():
    """The Core Schema has no merge key, so `<<` is kept as a string key."""
    assert parse_yaml('a: &a {x: 1}\nb: {<<: *a}') == {
        'a': {'x': 1},
        'b': {'<<': {'x': 1}},
    }


def test_parsed_document_contains_only_json_types():
    """A document with YAML 1.1 types and aliases serializes to JSON unchanged."""
    document = parse_yaml(
        'shared: &shared [2018-04-01, 1, 1.5, true, ~]\n'
        '2018-04-01: {nested: *shared}\n'
    )
    assert json.loads(json.dumps(document)) == document
