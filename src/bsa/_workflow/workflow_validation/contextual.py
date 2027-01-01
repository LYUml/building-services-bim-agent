"""Input checks for contextual tasks."""

from .context import ValidationContext


def check_knowledge(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    plan = context.plan
    from ..project_corpus.workflow import inputs as knowledge_inputs

    inputs.update(knowledge_inputs(root, plan, task, list(prior.values())))


def check_engineering_data(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    plan = context.plan
    from ..project_data.workflow import inputs as data_inputs

    inputs.update(data_inputs(root, plan, task, list(prior.values())))


RULES = (
    (("knowledge_index", "knowledge_query"), check_knowledge),
    (("engineering_data",), check_engineering_data),
)
