"""Shared pinned JSON Schema validation."""
import importlib.metadata
from .module_contract import read_json


def validate_schema(data, path, label='Engineering data contract'):
    import jsonschema
    if importlib.metadata.version('jsonschema') != '4.26.0':
        raise ValueError('Pinned jsonschema4.26.0 required')
    schema = read_json(path)
    jsonschema.Draft202012Validator.check_schema(schema)
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(data))
    if errors:
        raise ValueError(label+': '+errors[0].message)
