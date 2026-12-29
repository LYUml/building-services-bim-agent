"""Bind the isolated-ground-floor scenario to the project's real coordinates."""

from math import isclose

from MoosasPy.model.io.gbxml import BOT, MOOSAS
from rdflib import RDF, Graph, URIRef


def apply(model, source, scenario, geometry):
    """Ignore only the generated, unused datum in our own temporary gbXML to RDF conversion."""
    floor = geometry["floor_m"]
    if scenario["scope"] != "isolated_ground_floor" or len(model.spaceList) != 1:
        raise ValueError("Expected one explicitly ground-contact thermal zone")
    levels = model.levelList
    if floor > 0 and 0.0 in levels:
        # The pinned gbXML converter always adds a zero storey. The IDF exporter
        # assigns ground-contact materials to the *first* level only. Do not
        # discard any actual reference, attribute, geometry or spatial relation.
        graph = Graph().parse(source, format="turtle")
        node = URIRef("urn:bsa:geometry:Level_0.0")
        building = URIRef("urn:bsa:geometry:Building_1")
        elevation = graph.value(node, MOOSAS.altitute, any=False)
        if (
            elevation is None
            or float(elevation) != 0
            or set(graph.subject_predicates(node)) != {(building, BOT.hasStorey)}
            or set(graph.predicate_objects(node)) != {(RDF.type, BOT.Storey), (MOOSAS.altitute, elevation)}
        ):
            raise ValueError("Cannot ignore a referenced or unknown project datum")
        levels.remove(0.0)
    if not levels or not isclose(levels[0], floor, abs_tol=1e-6, rel_tol=0):
        raise ValueError("First MOOSAS thermal level differs from the declared ground-contact room")
