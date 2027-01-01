"""Public parameter catalogue from a freshly verified numerical result."""

from ..project_data.parameter_catalogue import (
    SCHEMA_PATH as SCHEMA_PATH,
    SCOPE as SCOPE,
    from_projection,
    numeric_leaves as numeric_leaves,
    parameter_id as parameter_id,
    pointer_part as pointer_part,
    project_parameters as project_parameters,
    validate as validate,
)


def build(source):
    from .module_bridge import project_result

    return from_projection(source, project_result(source))
