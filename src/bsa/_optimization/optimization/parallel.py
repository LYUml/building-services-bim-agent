"""Bounded, process-isolated evaluation of a finite, feedback-free catalogue."""

from collections import deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from itertools import islice
from multiprocessing import get_context

from .search import exact_trials


def validate_workers(policy, workers):
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("Use 1 to 8 optimization workers")
    if workers > 1 and policy["search"]["method"] == "adaptive":
        raise ValueError("Multiple workers require exact search. Adaptive choices depend on feedback")


@contextmanager
def evaluation(evaluator, root, verify, workers, *, jobs=None):
    action = evaluator.verify if verify else evaluator.evaluate
    if workers == 1:
        yield action
        return

    # Each layout has one shared evidence folder. Finish these in the parent
    # before sending copies of the populated cache to independent children.
    optics = getattr(evaluator, "optics", None)
    if optics:
        for layout in optics.scenes:
            optics.check(layout, root, verify)

    requested = iter(jobs) if jobs is not None else exact_trials(evaluator)
    pending = deque()
    pool = ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"))

    def fill():
        for uid, choices in islice(requested, 2 * workers - len(pending)):
            folder = root / uid
            pending.append((choices, folder, pool.submit(action, choices, folder)))

    def ordered(choices, folder):
        # A worker can finish out of order. Never let completion order affect
        # a candidate ID, a tie, the diagnostic for a failure, or the ledger.
        fill()
        expected, path, future = pending.popleft()
        if path != folder or choices != expected:
            raise RuntimeError("Parallel evaluation disagrees with search order")
        return future.result()

    try:
        yield ordered
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
