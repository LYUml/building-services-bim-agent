"""Public dispatch for trusted, versioned building services providers."""
import argparse

from . import module_runtime
from .module_runtime import method_paths as method_paths
from . import providers
from .workspace import ROOT as ROOT


def get_provider(id):
    if id == "bsa.source-requirements":
        from .workflow_checks import validate_plan
        return providers.get_provider(id, validate_plan=validate_plan)
    return providers.get_provider(id)


def run(request_path, provider_id, out, *, runtime=None, disabled=False):
    return module_runtime.run(request_path, get_provider(provider_id), out, runtime=runtime, disabled=disabled)


def verify_result(path):
    saved = module_runtime.SavedResult(path)
    return saved.verify(get_provider(saved.provider_id))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('request');p.add_argument('--provider',required=True);p.add_argument('--out',required=True)
    p.add_argument('--upstream');p.add_argument('--deps');p.add_argument('--sources');p.add_argument('--disable-provider',action='store_true');a=p.parse_args()
    result=run(a.request,a.provider,a.out,runtime=dict(upstream=a.upstream,deps=a.deps,sources=a.sources),disabled=a.disable_provider)
    print(result['execution']['status']+';engineering acceptance pending')
    raise SystemExit(0 if result['execution']['status']=='completed' else 2)
