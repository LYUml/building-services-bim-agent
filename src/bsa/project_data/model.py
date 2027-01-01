"""Versioned common identity/data view, retaining a verified original producer."""
import hashlib
import json
from pathlib import PurePosixPath

from ..schema_validation import validate_schema as validate_schema
from ..workspace import ROOT
from .quantities import validate_quantity

SCHEMA_PATH = ROOT/'contracts/engineering-data-v1.json'


def entity_id(project_id, kind, source_id):
    key = json.dumps([project_id, kind, source_id], ensure_ascii=False,
                     separators=(',', ':')).encode('utf-8')
    return 'bsa:'+hashlib.sha256(key).hexdigest()[:32]


def validate_reference(reference):
    name = reference['path']
    if '\\' in name or ':' in name or PurePosixPath(name).is_absolute() or any(
            part in ('', '.', '..') for part in name.split('/')):
        raise ValueError('Normalized workspace-relative source reference required')


def validate(data):
    validate_schema(data, SCHEMA_PATH)
    validate_reference(data['source_result'])
    ids, identities = set(), set()
    for entity in data['entities']:
        key = (entity['kind'], entity['source_id'])
        expected = entity_id(data['project_id'], *key)
        if key in identities or entity['id'] in ids or entity['id'] != expected:
            raise ValueError('Duplicate or inconsistent common entity identity')
        identities.add(key)
        ids.add(entity['id'])
        for row in entity['quantities'].values():
            validate_quantity(row)
    edges = set()
    for edge in data['relationships']:
        key = (edge['kind'], edge['from'], edge['to'])
        if edge['from'] not in ids or edge['to'] not in ids or edge['from'] == edge['to'] or key in edges:
            raise ValueError('Invalid or duplicate common relationship')
        edges.add(key)
    return data
