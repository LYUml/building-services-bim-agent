"""Thin provider for the existing rectangular air-tree budget and pinned fluids."""
from pathlib import Path
from ..source_refs import file_hash as digest
from .. import air_budget_evidence
from ..air_budget_evidence import verify_evidence as verify_evidence

ROOT=Path(__file__).resolve().parents[3]
EVIDENCE_METHODS = (*air_budget_evidence.METHODS, 'providers/rectangular_air.py')
CAPABILITY='analysis.air.rectangular-tree'
PAYLOAD='bsa.air-budget/1'
DESCRIPTION=dict(id='fluids.rectangular-air-budget',version='1.3.1',license='MIT')
ACCEPTANCE_SCOPE='Prescribed level constant-density rectangular air-tree budget only;source applicability,K,fan selection,physical geometry,regulations and full design acceptance remain separate'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'project'}:raise ValueError('Rectangular air budget requires exact project source and supported capability')
