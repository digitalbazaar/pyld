import sys

import pytest

import pyld.jsonld as jsonld
from pyld import ContextResolver, FrozenDocumentLoader


def raise_this(value):
    raise ValueError(value)


def test_preserves_recursion_error_for_acyclic_document(monkeypatch):
    error = RecursionError('expansion depth exceeded')

    def fail_expansion(*args, **kwargs):
        raise error

    monkeypatch.setattr(jsonld.JsonLdProcessor, '_expand', fail_expansion)

    with pytest.raises(RecursionError) as caught:
        jsonld.expand({'https://example.org/value': 'item'})

    assert caught.value is error


def test_deep_acyclic_document_retains_recursion_error():
    document = {}
    current = document
    for _ in range(sys.getrecursionlimit() + 50):
        child = {}
        current['https://example.org/child'] = child
        current = child

    with pytest.raises(RecursionError):
        jsonld.expand(document)


def test_successful_expansion_does_not_check_for_cycles(monkeypatch):
    def unexpected_cycle_check(document):
        pytest.fail('Cycle checking ran after successful expansion')

    monkeypatch.setattr(jsonld, 'has_cycles', unexpected_cycle_check)

    assert jsonld.expand({'https://example.org/value': 'item'}) == [
        {'https://example.org/value': [{'@value': 'item'}]}
    ]


# Issue 50 - PR: https://github.com/digitalbazaar/pyld/pull/51
def test_silently_ignored():
    """
    Simple example with keys not in the context should silently ignore
    dropped keys during expansion when no on_property_dropped handler was
    passed.
    """
    input = {"fooo": "bar"}
    context = {"foo": {"@id": "http://example.com/foo"}}
    got = jsonld.expand(input, {"expandContext": context, "base": None})
    assert got == []

def test_silently_ignored_complex():
    """
    Complex example with keys not in the context should silently ignore
    dropped keys during expansion when no on_property_dropped handler was
    passed.
    """
    input = {
        "@id": "foo",
        "foo": "bar",
        "fooo": "baz",
        "http://example.com/other": "blah",
    }
    expected = [
        {
            "@id": "foo",
            "http://example.com/foo": [{"@value": "bar"}],
            "http://example.com/other": [{"@value": "blah"}],
        }
    ]
    context = {"foo": {"@id": "http://example.com/foo"}}
    got = jsonld.expand(input, {"expandContext": context, "base": None})
    assert got == expected

def test_dropped_keys_fails():
    """
    Simple example with keys not in the context should fail during
    expansion when on_property_dropped handler raises error.
    """
    input = {"fooo": "bar"}
    context = {"foo": {"@id": "http://example.com/foo"}}
    with pytest.raises(ValueError):
        jsonld.expand(
            input,
            {"expandContext": context, "base": None},
            on_property_dropped=raise_this,
        )

def test_dropped_keys_fails_complex():
    """
    Complex example with keys not in the context should fail during
    expansion when on_property_dropped handler raises error.
    """
    input = {
        "@id": "foo",
        "foo": "bar",
        "fooo": "baz",
        "http://example.com/other": "blah",
    }
    context = {"foo": {"@id": "http://example.com/foo"}}
    with pytest.raises(ValueError):
        jsonld.expand(
            input,
            {"expandContext": context, "base": None},
            on_property_dropped=raise_this,
        )

def test_dropped_keys():
    """
    Simple example with keys not in the context should correctly store
    dropped keys during expansion using the on_property_dropped handler.
    """
    input = {"fooo": "bar"}
    context = {"foo": {"@id": "http://example.com/foo"}}
    dropped_keys = set()
    got = jsonld.expand(
        input,
        {"expandContext": context, "base": None},
        on_property_dropped=dropped_keys.add,
    )
    assert got == []
    assert dropped_keys == {"fooo"}

def test_value_object_type_array_fails():
    """
    Value objects must not allow array values for @type during expansion.
    """
    input = {
        "@context": {"ex": "http://example.com/"},
        "ex:prop": {"@value": "value", "@type": ["ex:a", "ex:b"]},
    }

    with pytest.raises(jsonld.JsonLdError) as exc:
        jsonld.expand(input)

    assert exc.value.code == 'invalid typed value'

def test_value_object_type_null_expands():
    """
    Value objects with @type set to null should expand without @type.
    """
    input = {
        "@context": {"ex": "http://example.com/"},
        "ex:prop": {"@value": "value", "@type": None},
    }

    assert jsonld.expand(input) == [
        {"http://example.com/prop": [{"@value": "value"}]}
    ]

def test_context_keyword_redefinition_fails():
    """
    A local context must not define @context as a term.
    """
    input = {
        "@context": {
            "@context": {
                "p": "ex:p",
            },
        },
        "@id": "ex:1",
        "p": "value",
    }

    with pytest.raises(jsonld.JsonLdError) as exc:
        jsonld.expand(input)

    assert exc.value.code == 'keyword redefinition'

def test_dropped_keys_complex():
    """
    Complex example with keys not in the context should correctly store
    dropped keys during expansion using the on_property_dropped handler.
    """
    input = {
        "@id": "foo",
        "foo": "bar",
        "fooo": "baz",
        "http://example.com/other": "blah",
    }
    expected = [
        {
            "@id": "foo",
            "http://example.com/foo": [{"@value": "bar"}],
            "http://example.com/other": [{"@value": "blah"}],
        }
    ]
    context = {"foo": {"@id": "http://example.com/foo"}}
    dropped_keys = set()
    got = jsonld.expand(
        input,
        {"expandContext": context, "base": None},
        on_property_dropped=dropped_keys.add,
    )
    assert got == expected
    assert dropped_keys == {"fooo"}

# Issue 187
def test_missing_base():
    """
    Document where `@base` is absent or explicitely set to `null` should
    use the default base IRI 'http://example.org/base/'
    when no base parameter is set during expansion .
    """
    input = {
        "@context": {"property": "http://example.com/vocab#property"},
        "@id": "../document-relative",
        "@type": "#document-relative",
        "property": {
            "@context": {"@base": "http://example.org/test/"},
            "@id": "../document-base-overwritten",
            "@type": "#document-base-overwritten",
            "property": [
                {
                    "@context": None,
                    "@id": "../document-relative",
                    "@type": "#document-relative",
                    "property": "context completely reset, drops property",
                },
                {
                    "@context": {"@base": None},
                    "@id": "../document-relative",
                    "@type": "#document-relative",
                    "property": "only @base is cleared",
                },
            ],
        },
    }

    expected = [
        {
            "@id": "http://example.org/document-relative",
            "@type": ["http://example.org/base/#document-relative"],
            "http://example.com/vocab#property": [
                {
                    "@id": "http://example.org/document-base-overwritten",
                    "@type": ["http://example.org/test/#document-base-overwritten"],
                    "http://example.com/vocab#property": [
                        {
                            "@id": "http://example.org/document-relative",
                            "@type": ["http://example.org/base/#document-relative"],
                        },
                        {
                            "@id": "../document-relative",
                            "@type": ["#document-relative"],
                            "http://example.com/vocab#property": [
                                {"@value": "only @base is cleared"}
                            ],
                        },
                    ],
                }
            ],
        }
    ]
    got = jsonld.expand(input)
    assert got == expected

def test_base_does_not_expand_property_terms():
    """
    Regression test: @base must not be used to expand property keys.

    Property names are expanded vocabulary-relative: @vocab, term
    definitions, compact IRIs with a defined prefix, etc. The active
    context's @base is for document-relative IRI resolution where the
    algorithms pass that flag (e.g. certain @id and @type values), not
    for turning arbitrary keys into absolute IRIs. Here the context sets
    only @base; `name` has no term definition and no @vocab, so it
    cannot become an absolute property IRI and must be dropped.

    See: https://www.w3.org/TR/json-ld11-api/#iri-expansion
    """
    doc = {
        '@context': {'@base': 'https://schema.org/'},
        '@id': 'https://w3.org/yaml-ld/',
        '@type': 'WebContent',
        'name': 'YAML-LD',
    }
    result = jsonld.expand(doc)
    # `name` has no vocabulary-relative mapping (@vocab or term
    # definition); @base must not supply one. The key is dropped.
    assert result == [
        {
            '@id': 'https://w3.org/yaml-ld/',
            '@type': ['https://schema.org/WebContent'],
        }
    ]

def test_term_with_slash_is_not_a_prefix():
    """
    A term whose name contains a '/' is not a prefix, so '/a/:b' is no
    compact IRI: as an @id it is resolved against @base, and as a property
    it is relative to @vocab.

    See: https://www.w3.org/TR/json-ld11-api/#create-term-definition
    (step 14.2.5)
    """
    doc = {
        '@context': {
            '@base': 'http://example.org/ns/doc',
            '@vocab': 'http://other.org',
            '/a/': 'http://other.org/a/',
        },
        '@id': '/a/:b',
        '/a/:b': {'@id': '/a/:b'},
    }
    assert jsonld.expand(doc) == [
        {
            '@id': 'http://example.org/a/:b',
            'http://other.org/a/:b': [{'@id': 'http://example.org/a/:b'}],
        }
    ]

def test_term_name_with_slash_takes_iri_of_its_prefix_term():
    """
    A term such as '/a/:b' without an @id takes the IRI of the term before
    its first ':', whether or not that term may be a prefix.

    See: https://www.w3.org/TR/json-ld11-api/#create-term-definition
    (step 15)
    """
    doc = {
        '@context': {
            '@vocab': 'http://other.org',
            '/a/': 'http://other.org/a/',
            '/a/:b': {'@type': '@id'},
        },
        '/a/:b': 'http://example.org/o',
    }
    assert jsonld.expand(doc) == [
        {'http://other.org/a/b': [{'@id': 'http://example.org/o'}]}
    ]

# Issue 143
def test_expand_with_base_from_context():
    """Expand with set or not should rely upon @base inside its @context."""

    input = {
        "@context": {
            "name": "https://www.exmaple.com/name",
            "@base": "https://www.example.com/",
        },
        "@id": "c/123",
        "name": "alice",
    }
    expected = [
        {
            "@id": "https://www.example.com/c/123",
            "https://www.exmaple.com/name": [{"@value": "alice"}],
        }
    ]
    assert jsonld.expand(input, options={'base': ''}) == expected
    assert jsonld.expand(input) == expected
    assert jsonld.expand(input, options={'base': 'abc'}) == expected

def _make_context(num_terms):
    """Build a context with `num_terms` @type:@vocab terms sharing a scoped context."""
    ctx = {"ex": "https://example.org/"}

    # A context with multiple terms sharing the same scoped @context.
    # This triggers the bug: the first scoped context pre-validation caches
    # a result with partial mappings, and subsequent expansion-time lookups
    # get a stale cache hit.
    shared_scoped_ctx = {
        "@vocab": "https://example.org/",
        "text": "http://www.w3.org/2004/02/skos/core#notation",
        "description": "http://www.w3.org/2004/02/skos/core#prefLabel",
        "meaning": "@id",
    }
    for i in range(num_terms):
        ctx[f"EnumProp{i}"] = {
            "@id": f"ex:EnumProp{i}",
            "@type": "@vocab",
            "@context": dict(shared_scoped_ctx),
        }
    # Add some plain string terms to increase context size
    for i in range(80):
        ctx[f"prop{i}"] = f"ex:prop{i}"
    return ctx

def test_single_vocab_term_expands_correctly():
    """Single @type:@vocab term should expand bare string to @id."""
    ctx = {
        "ex": "https://example.org/",
        "Color": {
            "@id": "ex:Color",
            "@type": "@vocab",
            "@context": {"@vocab": "https://example.org/"},
        },
    }
    doc = {"@context": ctx, "Color": "Red"}
    result = jsonld.expand(doc)
    assert result[0]["https://example.org/Color"] == [
        {"@id": "https://example.org/Red"}
    ]

def test_many_shared_scoped_contexts_expand_correctly():
    """
    Regression test for scoped context cache pollution during context processing.

    When a JSON-LD context has multiple terms that share the same scoped @context
    (e.g., enum-typed properties using @type: @vocab with a scoped @vocab), the
    pre-validation of scoped contexts during _process_context would cache the
    processed result keyed by rval['_uuid']. Since rval is mutated (mappings added)
    during the loop, later expansion-time lookups of the same scoped context would
    get a stale cache hit with incomplete mappings, causing @type coercion to fail.

    The fix regenerates rval['_uuid'] after all term definitions are created,
    ensuring expansion-time lookups miss the pre-validation cache.

    Multiple @type:@vocab terms with identical scoped contexts should all expand.
    """
    ctx = _make_context(num_terms=30)
    doc = {"@context": ctx}
    # Set a value for each enum property
    for i in range(30):
        doc[f"EnumProp{i}"] = f"Value{i}"

    result = jsonld.expand(doc)
    expanded = result[0]

    for i in range(30):
        prop_iri = f"https://example.org/EnumProp{i}"
        assert prop_iri in expanded, f"EnumProp{i} not in expanded result"
        assert expanded[prop_iri] == [{"@id": f"https://example.org/Value{i}"}], (
            f"EnumProp{i} did not expand to @id"
        )

def test_last_vocab_term_expands_with_large_context():
    """The LAST @type:@vocab term in a large context must also expand correctly.

    This is the most likely to fail because all prior scoped context
    pre-validations have already populated the cache.
    """
    ctx = _make_context(num_terms=27)
    # Only test the last term
    doc = {"@context": ctx, "EnumProp26": "TestValue"}
    result = jsonld.expand(doc)
    assert result[0]["https://example.org/EnumProp26"] == [
        {"@id": "https://example.org/TestValue"}
    ]

def test_structured_value_still_works_with_scoped_context():
    """Structured values (objects) should still use the scoped context mappings."""
    ctx = _make_context(num_terms=10)
    doc = {
        "@context": ctx,
        "EnumProp5": {
            "text": "MyLabel",
            "description": "A description",
            "meaning": "https://example.org/SomeValue",
        },
    }
    result = jsonld.expand(doc)
    prop_val = result[0]["https://example.org/EnumProp5"][0]
    # text -> skos:notation
    assert "http://www.w3.org/2004/02/skos/core#notation" in prop_val
    # meaning -> @id
    assert "@id" in prop_val

# Issue 204
def test_scoped_context_on_nest_term_expands_nested_properties():
    """A scoped context on a @nest term should apply to nested properties."""
    input = {
        "@context": {
            "@vocab": "http://example.org/vocab#",
            "p1": {
                "@id": "@nest",
                "@context": {"p2": "http://example.org/ns#P2"},
            },
        },
        "p1": {"p2": "foo"},
    }

    expected = [
        {
            "http://example.org/ns#P2": [
                {
                    "@value": "foo",
                }
            ],
        }
    ]

    result = jsonld.expand(input)

    assert result == expected

# Issue 204
def test_scoped_context_on_nest_term_expands_nested_type_scoped_context():
    """
    A scoped context on a @nest term should be in effect when expanding the
    nested node, including when processing any type-scoped contexts found on
    that node.
    """
    input = {
        "@context": {
            "@vocab": "http://example.org/outer#",
            # p1 is an @nest term with a property-scoped context. That context defines
            # Type and gives Type its own type-scoped context.
            "p1": {
                "@id": "@nest",
                "@context": {
                    # The nested node uses Type and then uses p2 from Type's scoped context.
                    "Type": {
                        "@id": "http://example.org/ns#Type",
                        "@context": {
                            "p2": "http://example.org/ns#P2",
                        },
                    },
                },
            },
        },
        "p1": {
            "@type": "Type",
            "p2": "foo",
        },
    }

    # The @nest term context is active before @type is expanded and before Type's scoped
    # context is applied.
    expected = [
        {
            # If nested values are expanded by directly walking their keys instead of
            # running the normal expansion setup for the nested node, Type and p2 fall
            # back to the outer @vocab.
            "@type": ["http://example.org/ns#Type"],
            "http://example.org/ns#P2": [
                {
                    "@value": "foo",
                }
            ],
        }
    ]

    result = jsonld.expand(input)

    assert result == expected

def test_mixed_plain_and_vocab_terms():
    """Contexts with both plain and @type:@vocab terms should work correctly."""
    ctx = {
        "ex": "https://example.org/",
        "name": "ex:name",
        "Color": {
            "@id": "ex:Color",
            "@type": "@vocab",
            "@context": {"@vocab": "https://example.org/"},
        },
        "Shape": {
            "@id": "ex:Shape",
            "@type": "@vocab",
            "@context": {"@vocab": "https://example.org/"},
        },
    }
    # Add many plain terms to make context large enough to trigger caching
    for i in range(100):
        ctx[f"field{i}"] = f"ex:field{i}"

    doc = {
        "@context": ctx,
        "name": "test",
        "Color": "Blue",
        "Shape": "Circle",
    }
    result = jsonld.expand(doc)
    expanded = result[0]
    assert expanded["https://example.org/Color"] == [
        {"@id": "https://example.org/Blue"}
    ]
    assert expanded["https://example.org/Shape"] == [
        {"@id": "https://example.org/Circle"}
    ]
    assert expanded["https://example.org/name"] == [{"@value": "test"}]

# Issue 145
def test_context_contained_with_propagate():
    """
    The same context object contained under the node with @propagate
    should properly expand.
    """
    input = {
        "@context": {
            "@propagate": False,
            "a": {
                "@id": "http://abc/a",
                "@context": {"b": "http://abc/b", "c": "http://abc/c"},
            },
            "d": {
                "@id": "http://abc/d",
                "@context": {"b": "http://abc/b", "c": "http://abc/c"},
            },
        },
        "a": {"b": "bb", "c": "cc"},
        "d": {"b": "bbb", "c": "ccc"},
    }

    expected = [
        {
            "http://abc/a": [
                {
                    "http://abc/b": [{"@value": "bb"}],
                    "http://abc/c": [{"@value": "cc"}],
                }
            ],
            "http://abc/d": [
                {
                    "http://abc/b": [{"@value": "bbb"}],
                    "http://abc/c": [{"@value": "ccc"}],
                }
            ],
        }
    ]

    expanded = jsonld.expand(input)
    assert expanded == expected

def test_expand_stringifies_datetime_date_values():
    """
    Non-JSON scalar objects such as datetime.date should get stringified.
    """
    from datetime import date

    expanded = jsonld.expand({
        '@context': {'@vocab': 'https://schema.org/'},
        '@id': 'https://example.blog/post',
        'publicationDate': date(2021, 1, 11),
    })

    assert expanded == [{
        '@id': 'https://example.blog/post',
        'https://schema.org/publicationDate': [{'@value': '2021-01-11'}],
    }]

# Issue 167
def test_blank_node_prefixes():
    """
    Blank nodes as prefix should be used in IRI expansion.
    """
    input = {"@context": {"t": "_:b"}, "@type": "t:x"}

    expected = [{"@type": ["_:bx"]}]

    expanded = jsonld.expand(input)

    assert expanded == expected


# Issue 337
def test_default_direction_survives_context_layers():
    """
    The default @direction should be kept across context layers, like the
    default @language.
    """
    input = {
        "@context": [
            {"@language": "en", "@direction": "rtl"},
            {"dummy": "http://example.com/dummy"},
        ],
        "http://example.com/p": "v",
    }

    expected = [
        {
            "http://example.com/p": [
                {"@language": "en", "@direction": "rtl", "@value": "v"}
            ],
        }
    ]

    expanded = jsonld.expand(input)

    assert expanded == expected

# Issue 337
def test_default_direction_inherited_into_scoped_context():
    """
    A property-scoped context should inherit the default @direction.
    """
    input = {
        "@context": {
            "@language": "en",
            "@direction": "rtl",
            "thing": {
                "@id": "http://example.com/thing",
                "@context": {"other": "http://example.com/other"},
            },
        },
        "thing": {"http://example.com/label": "hello"},
    }

    expected = [
        {
            "http://example.com/thing": [
                {
                    "http://example.com/label": [
                        {
                            "@language": "en",
                            "@direction": "rtl",
                            "@value": "hello",
                        }
                    ],
                }
            ],
        }
    ]

    expanded = jsonld.expand(input)

    assert expanded == expected

# Issue 337
def test_scoped_context_can_override_or_clear_default_direction():
    """
    A scoped @direction entry should still override or clear the default.
    """
    input = {
        "@context": {
            "@direction": "rtl",
            "ltr": {
                "@id": "http://example.com/ltr",
                "@context": {"@direction": "ltr"},
            },
            "none": {
                "@id": "http://example.com/none",
                "@context": {"@direction": None},
            },
        },
        "ltr": {"http://example.com/label": "a"},
        "none": {"http://example.com/label": "b"},
    }

    expected = [
        {
            "http://example.com/ltr": [
                {
                    "http://example.com/label": [
                        {"@direction": "ltr", "@value": "a"}
                    ],
                }
            ],
            "http://example.com/none": [
                {
                    "http://example.com/label": [{"@value": "b"}],
                }
            ],
        }
    ]

    expanded = jsonld.expand(input)

    assert expanded == expected


# Issue 337
def test_default_direction_null_reset_is_noop_when_unset():
    input = {
        "@context": {"@direction": None},
        "http://example.com/p": "v",
    }

    expected = [
        {
            "http://example.com/p": [
                {"@value": "v"},
            ],
        },
    ]

    assert jsonld.expand(input) == expected


def test_vocab_null_reset_is_noop_when_unset():
    """
    A @vocab null reset should not fail when no vocabulary mapping is set.
    """
    input = {
        "@context": {"@vocab": None},
        "http://example.com/p": "v",
    }

    expected = [
        {
            "http://example.com/p": [
                {"@value": "v"},
            ],
        },
    ]

    assert jsonld.expand(input) == expected


def test_language_null_reset_is_noop_when_unset():
    """
    A @language null reset should not fail when no default language is set.
    """
    input = {
        "@context": {"@language": None},
        "http://example.com/p": "v",
    }

    expected = [
        {
            "http://example.com/p": [
                {"@value": "v"},
            ],
        },
    ]

    assert jsonld.expand(input) == expected


def test_integer_beyond_double_range_is_kept():
    """
    Integers too large for a double should be kept as numbers during expansion
    instead of raising OverflowError.
    """
    input = {"@id": "http://example.com/s", "http://example.com/p": 10**309}

    expected = [
        {
            "@id": "http://example.com/s",
            "http://example.com/p": [{"@value": 10**309}],
        },
    ]

    assert jsonld.expand(input) == expected


_REMOTE_BASE_URL = "https://example.org/context.jsonld"
_REMOTE_BASE_CONTEXT = {
    "@base": "https://remote.example/",
    "name": "https://schema.org/name",
}


def _expand_relative_id_with_context(context, loader):
    return jsonld.expand(
        {"@context": context, "@id": "thing", "name": "x"},
        {"documentLoader": loader, "base": "https://doc.example/"},
    )


def test_base_in_remote_context_is_ignored():
    """
    @base in a context loaded by URL must be ignored (JSON-LD 1.1 API,
    Context Processing, step 5.7), so a relative @id resolves against the
    base option.
    """
    loader = FrozenDocumentLoader(
        documents={_REMOTE_BASE_URL: {"@context": _REMOTE_BASE_CONTEXT}}
    )

    got = _expand_relative_id_with_context(_REMOTE_BASE_URL, loader)

    assert got == [
        {
            "@id": "https://doc.example/thing",
            "https://schema.org/name": [{"@value": "x"}],
        }
    ]


def test_base_in_inline_context_is_applied():
    """
    @base in an inline context still applies, even when an identical context
    was also loaded by URL.
    """
    loader = FrozenDocumentLoader(
        documents={_REMOTE_BASE_URL: {"@context": _REMOTE_BASE_CONTEXT}}
    )

    inline = _expand_relative_id_with_context(_REMOTE_BASE_CONTEXT, loader)
    remote = _expand_relative_id_with_context(_REMOTE_BASE_URL, loader)

    assert inline[0]["@id"] == "https://remote.example/thing"
    assert remote[0]["@id"] == "https://doc.example/thing"


def test_base_in_inline_context_is_applied_after_remote_context():
    """
    The order does not matter: a remote context processed first must not
    make an identical inline context ignore @base.
    """
    loader = FrozenDocumentLoader(
        documents={_REMOTE_BASE_URL: {"@context": _REMOTE_BASE_CONTEXT}}
    )

    remote = _expand_relative_id_with_context(_REMOTE_BASE_URL, loader)
    inline = _expand_relative_id_with_context(_REMOTE_BASE_CONTEXT, loader)

    assert remote[0]["@id"] == "https://doc.example/thing"
    assert inline[0]["@id"] == "https://remote.example/thing"


@pytest.mark.parametrize(
    "documents",
    [
        # a remote context referenced by URL from another remote context
        {
            "https://example.org/outer.jsonld": {
                "@context": "https://example.org/inner.jsonld"
            },
            "https://example.org/inner.jsonld": {"@context": _REMOTE_BASE_CONTEXT},
        },
        # every entry of an array in a remote document
        {
            "https://example.org/outer.jsonld": {
                "@context": [
                    {"name": "https://schema.org/name"},
                    {"@base": "https://remote.example/"},
                ]
            },
        },
    ],
    ids=["url-in-remote-context", "array-in-remote-context"],
)
def test_base_is_ignored_in_nested_remote_contexts(documents):
    loader = FrozenDocumentLoader(documents=documents)

    got = _expand_relative_id_with_context("https://example.org/outer.jsonld", loader)

    assert got[0]["@id"] == "https://doc.example/thing"


def test_invalid_base_in_remote_context_is_ignored():
    loader = FrozenDocumentLoader(
        documents={
            _REMOTE_BASE_URL: {
                "@context": {"@base": 5, "name": "https://schema.org/name"}
            }
        }
    )

    got = _expand_relative_id_with_context(_REMOTE_BASE_URL, loader)

    assert got[0]["@id"] == "https://doc.example/thing"


def test_remote_context_is_shared_between_operations():
    """
    Processed contexts are cached on the resolved context, so the remote
    context must be the same object in each operation that shares the cache.
    """
    loader = FrozenDocumentLoader(
        documents={_REMOTE_BASE_URL: {"@context": _REMOTE_BASE_CONTEXT}}
    )
    shared_cache = {}
    active_ctx = {"_uuid": "test", "mappings": {}}

    first = ContextResolver(shared_cache, loader).resolve(
        active_ctx, _REMOTE_BASE_URL, "https://doc.example/"
    )
    second = ContextResolver(shared_cache, loader).resolve(
        active_ctx, _REMOTE_BASE_URL, "https://doc.example/"
    )

    assert first[0].remote
    assert second[0] is first[0]
