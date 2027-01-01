"""Standalone export and verification of numerical producer receipts."""
from ..project_data import projection
from ..project_data.projection import methods as methods, SCOPE as SCOPE
from .report import render
from ..source_refs import reference as reference
from ..modules import verify_result


def project_result(path):
    return projection.project_result(path, verify_result=verify_result)


def export(source, out, *, include_inputs=False):
    return projection.export(source, out, include_inputs=include_inputs, verify_result=verify_result, render=render)


def verify(out):
    return projection.verify(out, verify_result=verify_result, render=render)
