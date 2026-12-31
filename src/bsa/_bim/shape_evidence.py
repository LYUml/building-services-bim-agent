"""Forward IFC attributes, geometry fingerprints and property evidence.

The native reader supplies its concrete entity class and property accessor.
Only forward attributes enter the encoding. Context and openings belong to
the caller's model-specific checks.
"""
from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import json


@dataclass(frozen=True)
class ShapeEvidence:
    entity_type: type

    def value(self, item):
        if isinstance(item, (tuple, list)):
            return [self.value(child) for child in item]
        cache = {}

        def forward(node):
            if isinstance(node, self.entity_type):
                # A STEP id is unique within one model traversal only.
                key = node.id()
                if key and key in cache:
                    return cache[key]
                attributes = []
                for index in range(len(node)):
                    name = node.attribute_name(index)
                    if name != 'ContextOfItems':
                        attributes.append((name, forward(node[index])))
                result = [node.is_a(), attributes]
                if key:
                    cache[key] = result
                return result
            if isinstance(node, (tuple, list)):
                return [forward(child) for child in node]
            return node

        try:
            return forward(item)
        finally:
            cache.clear()

    def shape_hash(self, obj):
        encoded = json.dumps(self.value(obj.Representation), ensure_ascii=False, separators=(',', ':'))
        return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True)
class ProductEvidence(ShapeEvidence):
    get_psets: Callable

    def properties(self, obj):
        return {
            name: {key: value for key, value in props.items() if key != 'id'}
            for name, props in self.get_psets(obj).items()
        }
