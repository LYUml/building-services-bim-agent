"""Host-side orchestration for integrated building service searches."""


def _execute(model, folder, verify, **settings):
    from .solve import execute

    try:
        return execute(model, folder, verify=verify, **settings)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid building optimization input ({exc})") from exc


def run(model, out, **settings):
    return _execute(model, out, False, **settings)


def verify(model, run_dir, **settings):
    return _execute(model, run_dir, True, **settings)
