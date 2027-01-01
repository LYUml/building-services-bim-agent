"""Original MOOSAS XML entry points backed by the BSA geometry codec."""

from ..geometry_xml import (
    build_xml as build_xml,
    edge_to_xml as edge_to_xml,
    element_to_xml as element_to_xml,
    floor_to_xml as floor_to_xml,
    praseXml as praseXml,
    read_into,
    space_to_xml as space_to_xml,
    writeXml as writeXml,
)
from ..model import MoosasModel


def loadXml(filePath, geoPath):
    return read_into(MoosasModel(), filePath, geoPath)
