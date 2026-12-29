"""Safe XML identification without resolving DTDs, links or external schemas."""

from xml.etree.ElementTree import ParseError


def inspect_xml(path, *, root_only=False):
    from defusedxml.common import DefusedXmlException
    from defusedxml.ElementTree import iterparse, parse

    try:
        with path.open("rb") as stream:
            if root_only:
                return next(iterparse(stream, events=("start",), forbid_dtd=True))[1].tag
            return parse(stream, forbid_dtd=True).getroot()
    except (DefusedXmlException, ParseError, LookupError, StopIteration) as exc:
        raise ValueError("A well-formed model XML without a DTD is required") from exc
