"""dcy0577's Text2BIM Solibri reader, adapted under MIT. See text2bim.LICENSE.
Read-only topic and viewpoint association. No filesystem extraction or host execution.
"""

from collections import Counter
import re
from zipfile import ZipFile
from pathlib import PurePosixPath
from defusedxml.ElementTree import fromstring


def extract_issue_descriptions(text):
    pattern = r"^\s*Issue description:[ \t]*([^\n\r]+?)[ \t]*$"
    descriptions = re.findall(pattern, text, re.M) if isinstance(text, str) else []
    counts = Counter(
        desc.strip()
        for desc in descriptions
        if desc.strip() and not desc.strip().startswith("Issue description:")
    )
    return dict(
        total_issues=sum(counts.values()),
        unique_types=len(counts),
        type_counts=dict(counts),
    )


def elements(xml, name):
    return (el for el in xml.iter() if el.tag.split("}")[-1] == name)


def value(xml, name):
    element = next(elements(xml, name), None)
    return (element.text or "").strip() if element is not None else ""


def inspect_bcf(path, lookup):
    topics = []
    seen = set()
    unresolved = set()
    with ZipFile(path) as z:
        files = z.infolist()
        if (
            len(files) > 20000
            or len(set(z.namelist())) != len(files)
            or sum(f.file_size for f in files) > 256 * 1024**2
        ):
            raise ValueError("Invalid or oversized BCF")

        def xml(name):
            if z.getinfo(name).file_size > 4 * 1024**2:
                raise ValueError("Oversized BCF record")
            return fromstring(z.read(name), forbid_dtd=True)

        names = set(z.namelist())
        version = (
            xml("bcf.version").get("VersionId") if "bcf.version" in names else None
        )
        if not version and not any(
            PurePosixPath(p).name.lower() == "markup.bcf" for p in names
        ):
            raise ValueError("Missing BCF package metadata")
        for name in sorted(names):
            if PurePosixPath(name).name.lower() != "markup.bcf":
                continue
            markup = xml(name)
            topic = next(elements(markup, "Topic"), None)
            if topic is None:
                raise ValueError("Missing BCF topic")
            key = topic.get("Guid")
            if not key or key in seen:
                raise ValueError("Missing or duplicate BCF identity")
            seen.add(key)
            title = value(topic, "Title")
            description = value(topic, "Description")
            views = []
            for entry in elements(markup, "Viewpoint"):
                view = (entry.text or "").strip()
                if not view:
                    continue
                if "/" in view or "\\" in view or not view.lower().endswith(".bcfv"):
                    raise ValueError("Unsupported BCF viewpoint")
                location = str(PurePosixPath(name).parent / view)
                if location not in names:
                    raise ValueError("Missing referenced viewpoint")
                data = xml(location)
                selected = []
                for root in elements(data, "Selection"):
                    for component in elements(root, "Component"):
                        code = component.get("IfcGuid") or None
                        native = value(component, "AuthoringToolId") or None
                        ids = [lookup[i] for i in (native, code) if i in lookup]
                        if len(set(ids)) > 1:
                            raise ValueError("Conflicting component identities")
                        if not ids:
                            unresolved.add(native or code or "unknown")
                        selected.append(
                            dict(
                                ifc_guid=code,
                                authoring_tool_id=native,
                                element=ids[0] if ids else None,
                            )
                        )
                views.append(dict(file=view, components=selected))
            topics.append(
                dict(
                    guid=key,
                    title=title,
                    status=topic.get("TopicStatus"),
                    description=description,
                    viewpoints=views,
                )
            )
    summary = extract_issue_descriptions(
        "\n".join(
            "Issue description: " + " ".join(t["description"].split()) for t in topics
        )
    )
    return dict(
        version=version,
        topics=topics,
        count=len(topics),
        unresolved=sorted(unresolved),
        descriptions=summary,
    )
