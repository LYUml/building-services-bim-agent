"""Standalone knowledge index with full numerical receipt verification."""
from functools import partial

from ..project_corpus import corpus
from ..project_corpus.corpus import (
    MAX_RESPONSE_BYTES as MAX_RESPONSE_BYTES,
    connect as connect,
    methods as methods,
    runtime as runtime,
)
from .sources import documents, verify as verify_data

build = partial(corpus.build, verify_data=verify_data, documents=documents)
verify = partial(corpus.verify, verify_data=verify_data, documents=documents)


def query(out, text, *, role=None, discipline=None, jurisdiction=None, limit=5,
          include_project_facts=False, expected_context=None):
    return corpus.query(out, text, verify_data=verify_data, documents=documents, response_bytes=MAX_RESPONSE_BYTES,
                        role=role, discipline=discipline, jurisdiction=jurisdiction, limit=limit,
                        include_project_facts=include_project_facts, expected_context=expected_context)
