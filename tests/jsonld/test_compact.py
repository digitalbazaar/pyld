import pytest

import pyld.jsonld as jsonld


# Issue 59 - PR: https://github.com/digitalbazaar/pyld/pull/60
def test_compaction_with_and_without_explicit_datatypes():
    """
    Values with explicit datatypes should be compacted during compaction while values
    without explicit dataypes should not.
    """
    input = {
        "http://example.org/a": "A",
        "http://example.org/b": "B",
        "http://example.org/c": {"@value": "C", "@type": "urn:C"},
    }

    context = {
        "@context": {
            "ex": "http://example.org/",
            "a": {"@id": "http://example.org/a"},
            "b": {"@id": "http://example.org/b", "@type": "urn:B"},
            "c": {"@id": "http://example.org/c", "@type": "urn:C"},
        }
    }

    expected = {
        "@context": {
            "ex": "http://example.org/",
            "a": {"@id": "http://example.org/a"},
            "b": {"@id": "http://example.org/b", "@type": "urn:B"},
            "c": {"@id": "http://example.org/c", "@type": "urn:C"},
        },
        "a": "A",
        "ex:b": "B",
        "c": "C",
    }

    compacted = jsonld.compact(input, context)
    assert compacted == expected

# Issue 247 - term selection order during compaction
def test_compact_prefers_shortest_term():
    """
    When two terms map to the same IRI, compaction should prefer the
    shorter term, per the Inverse Context Creation algorithm (spec
    section 4.3 step 3: "ordered by shortest term first").
    """
    context = {
        "schema": "https://schema.org/",
        "name": "schema:name",
        "full_name": "schema:name",
    }
    doc = {"https://schema.org/name": [{"@value": "Alice"}]}
    result = jsonld.compact(doc, context)
    assert "name" in result
    assert "full_name" not in result

def test_compact_shortest_wins_over_underscore_prefix():
    """
    A shorter term should be preferred even when a longer
    underscore-prefixed term sorts lexicographically first.
    """
    context = {
        "schema": "https://schema.org/",
        "name": "schema:name",
        "_internal_name": {"@id": "schema:name"},
    }
    doc = {"https://schema.org/name": [{"@value": "Alice"}]}
    result = jsonld.compact(doc, context)
    assert "name" in result
    assert "_internal_name" not in result

def test_compact_same_length_uses_lexicographic_tiebreak():
    """
    When two terms of the same length map to the same IRI, the
    lexicographically least term (by code point order) should win.
    """
    context = {
        "schema": "https://schema.org/",
        "name": "schema:name",
        "nick": "schema:name",
    }
    doc = {"https://schema.org/name": [{"@value": "Alice"}]}
    result = jsonld.compact(doc, context)
    assert "name" in result
    assert "nick" not in result

def test_index_map_with_compact_iri_index_round_trips():
    """
    When an @index container uses a compact IRI as its @index mapping,
    compaction should use the indexed property value as the map key and
    preserve the expanded representation on round-trip.
    """
    context = {
        "@context": {
            "ex": "http://example.com/",
            "items": {
                "@id": "ex:items",
                "@container": "@index",
                "@index": "ex:rank",
            },
        }
    }
    expanded = [
        {
            "http://example.com/items": [
                {
                    "http://example.com/rank": [{"@value": "first"}],
                    "http://example.com/name": [{"@value": "Alice"}],
                }
            ]
        }
    ]

    compacted = jsonld.compact(expanded, context, {"skipExpansion": True})

    assert compacted == {
        "@context": context["@context"],
        "items": {"first": {"ex:name": "Alice"}},
    }
    assert jsonld.expand(compacted) == expanded

def test_reverse_index_map_with_term_index_uses_property_value_as_key():
    """
    When an @index container uses a term as its @index mapping, compaction
    should still find the property key selected using the indexed value.
    """
    context = {
        "@context": {
            "@version": 1.1,
            "@base": "https://example.org/",
            "@vocab": "https://example.net/ns#",
            "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
            "statement": {
                "@reverse": "rdf:subject",
                "@container": "@index",
                "@index": "predicate",
            },
            "predicate": {"@id": "rdf:predicate", "@type": "@vocab"},
            "term": {"@id": "rdf:object", "@type": "@vocab"},
            "addedIn": {"@type": "@id"},
        }
    }
    expanded = [
        {
            "@id": "https://example.org/item/1",
            "@reverse": {
                "http://www.w3.org/1999/02/22-rdf-syntax-ns#subject": [
                    {
                        "https://example.net/ns#addedIn": [
                            {"@id": "https://example.org/v1"}
                        ],
                        "http://www.w3.org/1999/02/22-rdf-syntax-ns#object": [
                            {"@id": "https://example.net/ns#A"}
                        ],
                        "http://www.w3.org/1999/02/22-rdf-syntax-ns#predicate": [
                            {
                                "@id": (
                                    "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                                    "type"
                                )
                            }
                        ],
                    }
                ]
            },
        }
    ]

    compacted = jsonld.compact(expanded, context, {"skipExpansion": True})

    assert compacted == {
        "@context": context["@context"],
        "@id": "item/1",
        "statement": {"rdf:type": {"term": "A", "addedIn": "v1"}},
    }

def test_node_reference_compacts_to_string_value_of_type_map():
    """
    A node reference in a type map can compact to a string when the term
    is type-coerced to @id. In that case the type map should use @none.
    """
    input = {
        "@context": {"@vocab": "http://schema.org/"},
        "@type": "Event",
        "location": {"@id": "http://kg.artsdata.ca/resource/K11-200"},
    }
    context = {
        "@context": {
            "@vocab": "http://schema.org/",
            "location": {"@type": "@id", "@container": "@type"},
        }
    }

    compacted = jsonld.compact(input, context)

    assert compacted == {
        "@context": context["@context"],
        "@type": "Event",
        "location": {"@none": "http://kg.artsdata.ca/resource/K11-200"},
    }

@pytest.mark.parametrize("coercion", ["@id", "@vocab"])
def test_node_reference_compacts_to_string_value_of_id_map(coercion):
    """
    A node reference in an id map compacts to a string when the term is
    type-coerced to @id or @vocab. It has no @id entry left to use as the
    map key, so the id map uses @none, and the result expands back.

    See: https://www.w3.org/TR/json-ld11-api/#compaction-algorithm
    """
    context = {
        "@context": {
            "p": {
                "@id": "http://e.org/p",
                "@type": coercion,
                "@container": "@id",
            }
        }
    }
    input = {**context, "p": {"http://e.org/x": {}}}

    compacted = jsonld.compact(input, context)

    assert compacted == {
        "@context": context["@context"],
        "p": {"@none": "http://e.org/x"},
    }
    assert jsonld.expand(compacted) == jsonld.expand(input)

def test_node_reference_in_id_set_map_compacts_to_array_under_none():
    """
    With an @id and @set container, the node reference under @none is an
    array.
    """
    context = {
        "@context": {
            "p": {
                "@id": "http://e.org/p",
                "@type": "@id",
                "@container": ["@id", "@set"],
            }
        }
    }
    input = {"http://e.org/p": {"@id": "http://e.org/x"}}

    compacted = jsonld.compact(input, context)

    assert compacted == {
        "@context": context["@context"],
        "p": {"@none": ["http://e.org/x"]},
    }

def test_node_references_share_none_in_id_map():
    """
    Two node references in the same id map both compact to strings with no
    @id to use as the map key, so they are listed together under @none.
    """
    context = {
        "@context": {
            "p": {
                "@id": "http://e.org/p",
                "@type": "@id",
                "@container": "@id",
            }
        }
    }
    input = {**context, "p": {"http://e.org/x": {}, "http://e.org/y": {}}}

    compacted = jsonld.compact(input, context)

    assert compacted == {
        **context,
        "p": {"@none": ["http://e.org/x", "http://e.org/y"]},
    }
    assert jsonld.expand(compacted) == jsonld.expand(input)

def test_id_map_keeps_nodes_with_properties_under_their_id():
    """
    In an id map with an @id coerced term, node references go under @none
    (here aliased) and nodes with properties stay under their own @id.
    """
    context = {
        "@context": {
            "none": "@none",
            "p": {
                "@id": "http://e.org/p",
                "@type": "@id",
                "@container": "@id",
            },
        }
    }
    input = {
        "http://e.org/p": [
            {"@id": "http://e.org/y", "http://e.org/q": "v"},
            {"@id": "http://e.org/x"},
        ]
    }

    compacted = jsonld.compact(input, context)

    assert compacted == {
        "@context": context["@context"],
        "p": {
            "none": "http://e.org/x",
            "http://e.org/y": {"http://e.org/q": "v"},
        },
    }
    assert jsonld.expand(compacted) == jsonld.expand(input)

def test_node_reference_in_id_map_without_type_uses_its_id():
    """
    Without type coercion a node reference stays an object, so the id map
    uses its @id as the key.
    """
    context = {"@context": {"p": {"@id": "http://e.org/p", "@container": "@id"}}}
    input = {"http://e.org/p": {"@id": "http://e.org/x"}}

    compacted = jsonld.compact(input, context)

    assert compacted == {
        "@context": context["@context"],
        "p": {"http://e.org/x": {}},
    }

def test_empty_property_scoped_context_preserves_outer_terms():
    """
    An empty property-scoped context should not reset the active context
    during compaction.
    """
    expanded = [
        {
            "http://example.com/title": [{"@value": "top"}],
            "http://example.com/thing": [
                {
                    "http://example.com/title": [{"@value": "sub"}],
                }
            ],
        }
    ]
    context = {
        "@context": {
            "ex": "http://example.com/",
            "thing": {"@id": "ex:thing", "@context": {}},
            "title": "ex:title",
        }
    }

    compacted = jsonld.compact(expanded, context, {"skipExpansion": True})

    assert compacted == {
        "@context": context["@context"],
        "title": "top",
        "thing": {"title": "sub"},
    }

# Issue 91
def test_empty_context():
    """
    Compacting with an empty context should return the input unchanged.
    """
    input = {'http://schema.org/codeRepository': {'@id': 'http:'}}
    compacted = jsonld.compact(input, {})
    assert compacted == input

# Issue 82
def test_no_initial_context_drops_property():
    """
    Compacting without initial context should drop the original input.
    """

    input = {'name': 'Bob'}

    compacted = jsonld.compact(input, {"@vocab": "http://example.org#"})
    expected = {"@context": {"@vocab": "http://example.org#"}}

    assert compacted == expected

@pytest.mark.xfail
def test_no_initial_context_and_with_skip_expand_does_not_drop_property_whe_not_array(
    ):
    """
    Compacting document with singular value and without initial context should
    output the original input when skipExpansion is enabled.
    """

    input = {'name': 'Bob'}

    compacted = jsonld.compact(
        input, {"@vocab": "http://example.org#"}, {"skipExpansion": True}
    )
    expected = {"@context": {"@vocab": "http://example.org#"}, "name": "Bob"}
    assert compacted == expected

def test_no_initial_context_and_with_skip_expand_does_not_drop_property_when_array(
    ):
    """
    Compacting document with array value and without initial context should
    output the original input when skipExpansion is enabled.
    """

    input = {'name': ['Bob']}

    compacted = jsonld.compact(
        input, {"@vocab": "http://example.org#"}, {"skipExpansion": True}
    )
    expected = {"@context": {"@vocab": "http://example.org#"}, "name": "Bob"}
    assert compacted == expected

# Issue 83
def test_with_vocab_no_id():
    """
    Compacting with @vocab should not compact a plain string value
    """
    ctx = {'@vocab': 'http://ex.org/#', 'path': {'@type': '@id'}}
    input = {
        'http://ex.org/#path': 'http://ex.org/#shortname',
    }
    expected = {
        "@context": {"@vocab": "http://ex.org/#", "path": {"@type": "@id"}},
        "http://ex.org/#path": "http://ex.org/#shortname",
    }

    compacted = jsonld.compact(input, ctx)

    assert compacted == expected

def test_with_vocab_with_id():
    """
    Compacting with @vocab should compact an @id value
    """
    ctx = {'@vocab': 'http://ex.org/#', 'path': {'@type': '@id'}}
    input = {
        'http://ex.org/#path': {'@id': 'http://ex.org/#shortname'},
    }
    expected = {
        "@context": {"@vocab": "http://ex.org/#", "path": {"@type": "@id"}},
        "path": "http://ex.org/#shortname",
    }

    compacted = jsonld.compact(input, ctx)

    assert compacted == expected

def test_term_with_slash_is_not_used_as_a_prefix():
    """
    Compaction must not write a compact IRI with a term whose name contains
    a '/': a reader resolves '/a/:b' as a relative IRI.

    See: https://www.w3.org/TR/json-ld11-api/#create-term-definition
    (step 14.2.5)
    """
    ctx = {'@vocab': 'http://example.org', '/a/': 'http://example.org/a/'}
    input = {
        '@id': 'http://example.org/s',
        'http://example.org/p': {'@id': 'http://example.org/a/b'},
    }

    compacted = jsonld.compact(input, ctx)

    assert compacted['/p'] == {'@id': 'http://example.org/a/b'}

@pytest.mark.parametrize(
    ('ctx', 'iri'),
    [
        # '/a/:b' is a term for the IRI, but '/a/' is not a prefix
        (
            {
                '@vocab': 'http://other.org',
                '/a/': 'http://other.org/a/',
                '/a/:b': {'@type': '@id'},
            },
            'http://other.org/a/b',
        ),
        # 'ex:foo' is a term for the IRI, but 'ex' is not a prefix
        (
            {'ex': 'http://example.org/ns', 'ex:foo': {'@type': '@id'}},
            'http://example.org/nsfoo',
        ),
    ],
)
def test_compact_iri_from_a_term_that_is_not_a_prefix_is_not_used(ctx, iri):
    """
    A compact IRI is only built from a term with the prefix flag, also when
    the compact IRI is itself a term for the IRI: otherwise it doesn't
    expand back to the IRI.

    See: https://www.w3.org/TR/json-ld11-api/#iri-compaction (step 7.1)
    """
    input = {'@id': iri, 'http://example.org/p': {'@id': iri}}

    compacted = jsonld.compact(input, ctx)

    assert jsonld.expand(compacted) == jsonld.expand(input)
