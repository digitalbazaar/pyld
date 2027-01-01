import pytest

from pyld import jsonld
from pyld.documentloader.file import FileDocumentLoader

PROFILE = 'https://example.org/profile'


def _expand_html(tmp_path, document, fragment='', **options):
    path = tmp_path / 'document.html'
    path.write_text(document)
    return jsonld.expand(
        path.as_uri() + fragment,
        {'documentLoader': FileDocumentLoader(), **options},
    )


def _expand_profile(tmp_path, document):
    path = tmp_path / 'document.html'
    path.write_text(document)
    remote_document = jsonld.load_document(
        path.as_uri(), {'documentLoader': FileDocumentLoader()}, profile=PROFILE
    )
    return jsonld.expand(remote_document['document'])


def _script(content_type, value, attributes=''):
    return (
        f"<script {attributes} type='{content_type}'>"
        f'{{"https://example.org/value": "{value}"}}</script>'
    )


SELECTED = [{'https://example.org/value': [{'@value': 'selected'}]}]


def test_script_media_type_ignores_case_and_parameters(tmp_path):
    content_type = 'Application/LD+JSON ; CHARSET="UTF-8"'
    assert _expand_html(tmp_path, _script(content_type, 'selected')) == SELECTED


@pytest.mark.parametrize('extract_all_scripts', [False, True])
def test_unsupported_mime_prefix_does_not_select_script(tmp_path, extract_all_scripts):
    assert _expand_html(
        tmp_path,
        _script('application/ld+json-template', 'wrong')
        + _script('application/ld+json', 'selected'),
        extractAllScripts=extract_all_scripts,
    ) == SELECTED


@pytest.mark.parametrize(
    'content_type',
    ['text/x; a*0=1; a*=2', 'application/ld+json; profile*=idna&#39;&#39;%ff'],
)
def test_malformed_script_type_parameters_are_ignored(tmp_path, content_type):
    assert _expand_profile(
        tmp_path,
        _script(content_type, 'wrong')
        + _script(f'application/ld+json; profile={PROFILE}', 'selected'),
    ) == SELECTED


def test_fragment_rejects_unsupported_mime_prefix(tmp_path):
    with pytest.raises(jsonld.JsonLdError) as caught:
        _expand_html(
            tmp_path,
            _script('application/ld+json-template', 'wrong', 'id="selected"'),
            fragment='#selected',
        )
    assert caught.value.code == 'loading document failed'


@pytest.mark.parametrize(
    'parameter',
    [
        f'profile={PROFILE}',
        f'PROFILE="https://example.org/other {PROFILE}"',
        'profile*=utf-8&#39;&#39;https%3A%2F%2Fexample.org%2Fprofile',
    ],
)
def test_profile_matches_exact_iri(tmp_path, parameter):
    assert _expand_profile(
        tmp_path,
        _script(f'application/ld+json;profile={PROFILE}-extra', 'wrong')
        + _script(f'application/ld+json; {parameter}', 'selected'),
    ) == SELECTED


@pytest.mark.parametrize('content', ['invalid', ''])
@pytest.mark.parametrize('fragment', ['', '#selected'])
def test_selected_script_reports_json_error(tmp_path, content, fragment):
    with pytest.raises(jsonld.JsonLdError) as caught:
        _expand_html(
            tmp_path,
            f'<script id="selected" type="application/ld+json">{content}</script>',
            fragment=fragment,
        )
    assert caught.value.code == 'invalid script element'


def test_expands_first_yaml_script_and_ignores_later_invalid_scripts(tmp_path):
    assert _expand_html(
        tmp_path,
        '''<script type="application/ld+yaml">
https://example.org/value: first
</script>
<script type="application/ld+yaml">invalid: [</script>
<script type="application/ld+json">invalid</script>''',
    ) == [{'https://example.org/value': [{'@value': 'first'}]}]


def test_fragment_selects_yaml_script_and_ignores_other_scripts(tmp_path):
    assert _expand_html(
        tmp_path,
        '''<script type="application/ld+yaml">invalid: [</script>
<script id="selected" type="application/ld+yaml">
https://example.org/value: selected
</script>''',
        fragment='#selected',
        extractAllScripts=True,
    ) == [{'https://example.org/value': [{'@value': 'selected'}]}]


def test_extracts_mixed_script_types_in_document_order(tmp_path):
    assert _expand_html(
        tmp_path,
        '''<script type="application/ld+yaml">
- https://example.org/value: first
- https://example.org/value: second
</script>
<script type="application/ld+json">
{"https://example.org/value": "third"}
</script>
<script type="application/ld+yaml">null</script>''',
        extractAllScripts=True,
    ) == [
        {'https://example.org/value': [{'@value': value}]}
        for value in ['first', 'second', 'third']
    ]


@pytest.mark.parametrize('extract_all_scripts', [False, True])
def test_empty_yaml_script_expands_to_empty_array(tmp_path, extract_all_scripts):
    assert _expand_html(
        tmp_path,
        '<script type="application/ld+yaml"></script>',
        extractAllScripts=extract_all_scripts,
    ) == []


def test_parameterized_yaml_script_uses_yaml_parser(tmp_path):
    assert _expand_html(
        tmp_path,
        '''<script type='Application/LD+YAML ; CHARSET="UTF-8"'>
https://example.org/value: selected
</script>''',
    ) == [{'https://example.org/value': [{'@value': 'selected'}]}]


@pytest.mark.parametrize('extract_all_scripts', [False, True])
def test_unsupported_yaml_mime_prefix_does_not_select_script(
    tmp_path, extract_all_scripts
):
    assert _expand_html(
        tmp_path,
        '<script type="application/ld+yaml-template">invalid: [</script>'
        + _script('application/ld+yaml', 'selected'),
        extractAllScripts=extract_all_scripts,
    ) == SELECTED


def test_profile_selects_yaml_script(tmp_path):
    assert _expand_profile(
        tmp_path,
        '<script type="application/ld+yaml">invalid: [</script>'
        + _script(f'application/ld+yaml; profile="{PROFILE}"', 'selected'),
    ) == SELECTED


@pytest.mark.parametrize(
    ('content', 'code'),
    [
        ('invalid: [', 'loading document failed'),
        ('one: two\n---\nthree: four', 'loading document failed'),
        ('1: value', 'mapping-key-error'),
    ],
)
@pytest.mark.parametrize('fragment', ['', '#selected'])
def test_selected_script_reports_yaml_error(tmp_path, content, code, fragment):
    with pytest.raises(jsonld.JsonLdError) as caught:
        _expand_html(
            tmp_path,
            f'<script id="selected" type="application/ld+yaml">{content}</script>',
            fragment=fragment,
        )
    assert caught.value.code == code
