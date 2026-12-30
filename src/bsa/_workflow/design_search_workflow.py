"""Dispatch host design studies without a reverse dependency from the optimizer."""

from bsa.optimization import study


def _dispatch(problem, folder, *, verify, workers=1, radiance_bin=None, **inputs):
    args = study.prepare(problem, folder, **inputs)
    spec = args[0]
    if isinstance(spec, dict) and spec.get("evaluator") == "distribution":
        from bsa.system_design.workflow import execute
    else:
        execute = study.execute
    return execute(*args, workers=workers, verify=verify, radiance_bin=radiance_bin)


def run(problem, out, **inputs):
    return _dispatch(problem, out, verify=False, **inputs)


def verify(problem, run_dir, **inputs):
    return _dispatch(problem, run_dir, verify=True, **inputs)
