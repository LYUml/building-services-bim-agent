"""Host-only runtime option names, independent of optional engineering engines."""

# Only these paths may enter workflow execution options. Setup also configures
# tools used separately by individual host operations.
ENGINE_PATHS = (
    "energyplus", "autocad", "radiance_bin", "ifcmcp_python",
    "three_phase_python", "graphviz", "pdf2plot_python", "honeybee_python",
)
OPTIONS = frozenset((*ENGINE_PATHS, "module_providers", "module_runtime", "disabled_module_providers"))

# Shared host-only path flags. Installing a path is not execution acceptance.
PATH_ARGUMENTS={
    'autocad':'file','pdftoppm':'file','energyplus':'file',
    'ifcmcp-python':'file','three-phase-python':'file','graphviz':'file',
    'pdf2plot-python':'file','honeybee-python':'file','report-font':'file',
    'fds-release':'file','revit':'file','pyrevit-runner':'file',
    'web-ifc-runtime':'directory','cadquery-python':'file','kselect-python':'file','horizun':'file','module-sources':'directory',
    'radiance-bin':'directory','moosas-upstream':'directory','moosas-deps':'directory',
}


def parse_provider_options(values):
    """Parse host-selected task overrides. The workflow checks registered IDs."""
    overrides = {}
    for value in values:
        if not isinstance(value, str) or value.count("=") != 1:
            raise ValueError("Module provider must be TASK=PROVIDER")
        task, provider = value.split("=")
        if not task or not provider or task in overrides:
            raise ValueError("Unique nonempty TASK=PROVIDER options required")
        overrides[task] = provider
    return overrides
