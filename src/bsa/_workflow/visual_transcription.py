"""Explicit host visual transcription bound to actual rendered PDF pages."""
import json
from pathlib import Path
from .source_refs import file_hash as digest
from .visual_evidence import SCHEMA as SCHEMA, apply as apply, validate as validate
from .workspace import allowed,intake_output

def prepare(source,pages,sidecar,target):
    source,sidecar,target=[Path(p).resolve() for p in (source,sidecar,target)]
    if not all(allowed(p) for p in (source,sidecar,target)) or not intake_output(target) or sidecar.parent!=target.parent or not source.is_relative_to(target.parent) or sidecar.exists() or target.exists() or sidecar==target or any(p.suffix!='.json' for p in (sidecar,target)):raise ValueError('Fresh distinct project-local sidecar and scaffold beside source tree required')
    if source.suffix.lower()!='.pdf':raise ValueError('Visual transcription currently supports PDF only')
    from pypdf import PdfReader
    reader=PdfReader(source)
    if reader.is_encrypted:raise ValueError('Authorized decrypted PDF required')
    data=dict(schema=SCHEMA,source_sha256=digest(source),pages=pages)
    rows,pins,_=validate(source,sidecar,data,len(reader.pages))
    if not any(row['lines'] for row in rows):raise ValueError('At least one literal source line required')
    sidecar.parent.mkdir(parents=True,exist_ok=True)
    with sidecar.open('x',encoding='utf-8') as stream:json.dump(data,stream,indent=2,ensure_ascii=False,allow_nan=False)
    from .workflow_draft import draft
    result=draft(source,target,ocr=sidecar)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Source changed during visual scaffold preparation')
    return dict(status='needs_source_review',sidecar=str(sidecar),plan=str(target),pages=len(rows),lines=sum(len(p['lines']) for p in rows),
        transcription_method='host_visual_transcription',draft=result,source_unchanged=True,design_accepted=False)
