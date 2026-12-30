"""Use the installed translator. Attach provenance only, never overwrite geometry or ratings."""

from .. import gbxml
from ..base import Host
from ..gbxml.profile import ENVELOPE
from . import features as attr


def _sources(model, settings):
    sources = {}
    for role, item in settings["opaque_constructions"].items():
        sources["C-" + role] = item["source"]
        for i, layer in enumerate(item["layers"], 1):
            sources[f"M-{role}-{i}"] = layer["source"]
    windows = settings["windows"]
    for i, uid in enumerate(sorted(windows), 1):
        sources[f"Glass-{i}"] = windows[uid]["source"]
    for part in (*model.getConstructions(), *model.getStandardOpaqueMaterials()):
        ref = attr.ref(part)
        if ref not in sources:
            raise ValueError("Unexpected OpenStudio material or construction " + ref)
        attr.set_text(part, attr.SOURCE, sources.pop(ref))
    if sources:
        raise ValueError("Missing OpenStudio material or construction")


def translate(sdk, xml, path, frame):
    observed = gbxml.read(xml, frame=frame, host=Host())
    if observed.evidence["exchange_profile"] != ENVELOPE:
        raise ValueError("Select a validated gbXML envelope")
    translator = sdk.gbxml.GbXMLReverseTranslator()
    result = translator.loadModel(str(xml))
    messages = [msg.logMessage() for msg in (*translator.errors(), *translator.warnings())]
    if result.empty() or messages:
        raise ValueError("OpenStudio gbXML import failed or reported issues: " + " | ".join(messages))
    model = result.get()
    if len(model.getSpaces()) != 1:
        raise ValueError("Expected a single translated room")
    building = model.getBuilding()
    space = model.getSpaces()[0]
    room = observed.model.spaces[0]
    if attr.uid(space) != room.uid:
        raise ValueError("Lost room identity during gbXML import")
    settings = observed.native[room.uid]["envelope"]
    attr.set_text(building, attr.MARK, attr.PROFILE)
    attr.set_text(building, attr.FRAME, frame)
    attr.set_text(building, attr.ORIGIN, observed.evidence["source_sha256"])
    attr.set_text(building, attr.BASIS, settings["basis"])
    if room.number is not None:
        attr.set_text(space, attr.NUMBER, room.number)
    _sources(model, settings)
    if not model.save(str(path), False) or not path.is_file():
        raise ValueError("OpenStudio did not save the envelope")
    return dict(
        sdk=sdk.openStudioVersion(),
        schema_version=observed.evidence["version"],
        translator="GbXMLReverseTranslator",
        errors=[],
        warnings=[],
    )
