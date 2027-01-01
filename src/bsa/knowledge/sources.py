"""Standalone corpus extraction with verified engineering input bundles."""
from functools import partial

from .. import documents
from ..engineering_data.module_bridge import verify
from ..project_corpus import extraction
from ..project_corpus.extraction import (
    canonical as canonical,
    digest_value as digest_value,
    project_context as project_context,
    search_text as search_text,
)

passages = partial(extraction.passages, verify_data=verify, documents=documents)
records = partial(extraction.records, verify_data=verify, documents=documents)
