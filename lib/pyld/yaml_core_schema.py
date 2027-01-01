"""YAML 1.2 Core Schema resolution and construction for `ruamel.yaml`.

See https://yaml.org/spec/1.2.2/#103-core-schema.
"""

import re

from ruamel.yaml.constructor import SafeConstructor
from ruamel.yaml.nodes import ScalarNode
from ruamel.yaml.resolver import VersionedResolver
from ruamel.yaml.tag import Tag

TAG_PREFIX = 'tag:yaml.org,2002:'
SCALAR_PATTERNS = {
    'null': re.compile(r'null|Null|NULL|~|'),
    'bool': re.compile(r'true|True|TRUE|false|False|FALSE'),
    'int': re.compile(r'[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+'),
    'float': re.compile(
        r'[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?'
        r'|[-+]?\.(inf|Inf|INF)'
        r'|\.(nan|NaN|NAN)'
    ),
}


class CoreSchemaResolver(VersionedResolver):
    """Resolve untagged scalars by the Core Schema, whatever `%YAML` declares."""

    def resolve(self, kind, value, implicit):
        """Return the tag of an untagged node."""
        if kind is not ScalarNode:
            return super().resolve(kind, value, implicit)
        is_plain = implicit[0]
        if is_plain:
            for name, pattern in SCALAR_PATTERNS.items():
                if pattern.fullmatch(value):
                    return Tag(suffix=TAG_PREFIX + name)
        return Tag(suffix=TAG_PREFIX + 'str')


class CoreSchemaConstructor(SafeConstructor):
    """Construct Core Schema nodes and reject every other tag."""

    def construct_scalar(self, node):
        """Return scalar text, checking that it suits an explicit tag."""
        value = super().construct_scalar(node)
        name = str(node.tag).removeprefix(TAG_PREFIX)
        pattern = SCALAR_PATTERNS.get(name)
        if pattern and not pattern.fullmatch(value):
            raise ValueError(f'Not a YAML Core Schema {name}: {value}')
        return value

    def construct_yaml_int(self, node):
        """Construct a decimal, `0o` octal or `0x` hexadecimal integer."""
        value = self.construct_scalar(node)
        base = {'0o': 8, '0x': 16}.get(value[:2], 10)
        return int(value, base)


CoreSchemaConstructor.yaml_constructors = {
    **{
        TAG_PREFIX + name: SafeConstructor.yaml_constructors[TAG_PREFIX + name]
        for name in ('null', 'bool', 'float', 'str', 'seq', 'map')
    },
    TAG_PREFIX + 'int': CoreSchemaConstructor.construct_yaml_int,
    None: SafeConstructor.construct_undefined,
}
