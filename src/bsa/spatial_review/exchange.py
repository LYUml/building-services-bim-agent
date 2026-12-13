"""BCF 3.0 issue writer. Refer to Revit UniqueId instead of inventing IFC IDs."""

from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from tempfile import TemporaryDirectory
import shutil
import numpy as np
from .text2bim import inspect_bcf


def export(path, identity, findings, lookup):
    from bcf.v3.bcfxml import BcfXml
    from bcf.v3.model import Component
    from bcf.v3.topic import TopicHandler
    from bcf.v3.visinfo import VisualizationInfoHandler

    project = BcfXml.create_new("BSA coordination / " + identity)
    project_id = uuid5(NAMESPACE_URL, "bsa/coordination/" + identity)
    project.project.project_id = str(project_id)
    expected = {}
    for issue in findings:
        guid = str(uuid5(project_id, issue["key"]))
        if guid in project.topics:
            raise ValueError("Duplicate issue")
        provisional = TopicHandler.create_new(
            issue["key"], issue["message"], "BSA", "Issue", "Open"
        )
        provisional.topic.guid = guid
        topic = TopicHandler(topic_dir=Path(guid))
        topic.markup = provisional.markup
        project.topics[guid] = topic
        if issue.get("at"):
            view = VisualizationInfoHandler.create_from_point_and_guids(
                np.asarray(issue["at"], dtype=float)
            )
            parts = view.visualization_info.components
            if issue["uids"]:
                parts.selection.component = [
                    Component(originating_system="Autodesk Revit", authoring_tool_id=k)
                    for k in issue["uids"]
                ]
            else:
                parts.selection = None
            topic.add_visinfo_handler(view)
        expected[guid] = (
            issue["key"],
            issue["message"],
            sorted(issue["uids"]),
            int(bool(issue.get("at"))),
        )
    with TemporaryDirectory(dir=path.parent) as temp:
        output = Path(temp) / "review.bcf"
        project.save(output)
        with BcfXml.load(output) as checked:
            if set(checked.topics) != set(
                expected
            ) or checked.project.project_id != str(project_id):
                raise ValueError("BCF project mismatch")
        result = inspect_bcf(output, lookup)
        observed = {
            t["guid"]: (
                t["title"],
                t["description"],
                sorted(
                    c["authoring_tool_id"]
                    for v in t["viewpoints"]
                    for c in v["components"]
                ),
                len(t["viewpoints"]),
            )
            for t in result["topics"]
        }
        if observed != expected or result["unresolved"]:
            raise ValueError("BCF viewpoint mismatch")
        with output.open("rb") as a, path.open("xb") as b:
            shutil.copyfileobj(a, b)
    return result
