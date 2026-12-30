"""Compile separate search planes against the same space identities and model."""

from bsa import routing_site


def compile_layers(config, air_site, model):
    for h in config["levels_m"]:
        brief = dict(schema="bsa.routing-brief/1", model=air_site["brief"]["model"],
                     layer=dict(config["layer"], above_floor_m=h),
                     service=config["service"], connections=config["connections"])
        yield routing_site.build(brief, model=model)
