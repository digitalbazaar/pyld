import pytest

import pyld.jsonld as jsonld
from pyld.documentloader.file import FileDocumentLoader


@pytest.mark.parametrize(
    'key', ['1', '1.5', 'null', 'true', '[one, two]', '{one: two}', '!!str [one]']
)
@pytest.mark.parametrize('nested', [False, True])
def test_yaml_nonstring_mapping_keys_raise_mapping_key_error(tmp_path, key, nested):
    document = f'? {key}\n: value\n'
    if nested:
        document = 'https://example.org/nested:\n' + ''.join(
            f'  {line}\n' for line in document.splitlines()
        )
    path = tmp_path / 'document.yamlld'
    path.write_text(document)

    with pytest.raises(jsonld.JsonLdError) as caught:
        jsonld.expand(path.as_uri(), {'documentLoader': FileDocumentLoader()})

    assert caught.value.type == 'yamlld.SyntaxError'
    assert caught.value.code == 'mapping-key-error'


@pytest.mark.parametrize('key', ['1', '1.5', 'null', 'true'])
def test_yaml_quoted_mapping_keys_expand_as_strings(tmp_path, key):
    path = tmp_path / 'document.yamlld'
    path.write_text(f'"@context":\n  "@vocab": https://example.org/\n"{key}": value\n')

    assert jsonld.expand(path.as_uri(), {'documentLoader': FileDocumentLoader()}) == [
        {f'https://example.org/{key}': [{'@value': 'value'}]}
    ]


@pytest.mark.parametrize('document', ['null', '', '# Only a comment\n'])
def test_yaml_null_document_expands_to_empty_array(tmp_path, document):
    path = tmp_path / 'document.yamlld'
    path.write_text(document)

    assert jsonld.expand(path.as_uri(), {'documentLoader': FileDocumentLoader()}) == []
