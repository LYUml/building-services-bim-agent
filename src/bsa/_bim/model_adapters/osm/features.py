"""Small native attributes for identity and provenance. Geometry and ratings remain SDK objects."""

from ...readback.model import identifier

PROFILE = "bsa.openstudio-envelope/1"
MARK = "BSAEnvelope"
FRAME = "BSAFrame"
BASIS = "BSAEnvelopeBasis"
ORIGIN = "BSAGbxmlSHA256"
NUMBER = "BSARoomNumber"
SOURCE = "BSASource"


def feature(item, key, *, required=False):
    if item.hasAdditionalProperties():
        raw = item.additionalProperties().getFeatureAsString(key)
        if raw.is_initialized():
            return identifier(raw.get(), key)
        if item.additionalProperties().hasFeature(key):
            raise ValueError("Expected text for OpenStudio property " + key)
    if required:
        raise ValueError("Missing OpenStudio property " + key)
    return None


def set_text(item, key, value):
    if not item.additionalProperties().setFeature(key, identifier(value, key)):
        raise ValueError("Cannot write OpenStudio property " + key)
    if feature(item, key) != value:
        raise ValueError("OpenStudio changed property " + key)


def ref(item):
    return feature(item, "gbXMLId", required=True)


def uid(item):
    return feature(item, "CADObjectId", required=True)


def get(optional, label):
    if optional.empty():
        raise ValueError("Missing OpenStudio " + label)
    return optional.get()


def construction(item):
    base = get(item.construction(), "assigned construction")
    return get(base.to_Construction(), "layered construction")
