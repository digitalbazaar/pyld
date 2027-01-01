"""YAML parsing for YAML-LD documents."""

from importlib.util import find_spec
from math import isfinite


class YamlLdError(ValueError):
    """YAML-LD syntax error with a processing error code."""

    code = 'mapping-key-error'


def is_yaml_available() -> bool:
    """Check whether the optional `ruamel.yaml` parser is installed."""
    return find_spec('ruamel') is not None and find_spec('ruamel.yaml') is not None


def parse_yaml(document):
    """Construct a mapping, sequence, or null from one YAML 1.2 document."""
    from ruamel.yaml import YAML
    from ruamel.yaml.nodes import ScalarNode

    from pyld.yaml_core_schema import CoreSchemaConstructor, CoreSchemaResolver

    class YamlLdConstructor(CoreSchemaConstructor):
        def construct_mapping(self, node, deep=False):
            for key_node, _ in node.value:
                if (
                    not isinstance(key_node, ScalarNode)
                    or key_node.tag != 'tag:yaml.org,2002:str'
                ):
                    raise YamlLdError('YAML-LD mapping keys must be strings.')
            return super().construct_mapping(node, deep=deep)

        def construct_yaml_float(self, node):
            value = super().construct_yaml_float(node)
            if not isfinite(value):
                raise ValueError('YAML-LD numbers must be finite.')
            return value

    YamlLdConstructor.add_constructor(
        'tag:yaml.org,2002:float', YamlLdConstructor.construct_yaml_float
    )

    parser = YAML(typ='safe', pure=True)
    parser.Constructor = YamlLdConstructor
    parser.Resolver = CoreSchemaResolver
    parser.version = (1, 2)
    parsed_document = parser.load(document)
    if parsed_document is not None and not isinstance(parsed_document, (dict, list)):
        raise ValueError('YAML-LD document root must be a mapping, sequence, or null.')
    return parsed_document
