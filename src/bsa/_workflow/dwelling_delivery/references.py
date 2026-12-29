"""Join each simulated room to its saved drawing, model elements and section."""

from dataclasses import dataclass

from bsa.dwelling_sheets import Room
from bsa.exchange_files import artifact
from bsa.readback.codec import load_json
from bsa.sheet_templates import Register
from bsa.source_refs import file_hash

from bsa import readback

from .inputs import FRAME


@dataclass(frozen=True, slots=True)
class SheetRef:
    number: str
    page: int
    title: str
    pdf: str
    sha256: str

    def entry(self):
        return (f"{self.number} / {self.page}    {self.title}", self.pdf, self.sha256)


def _pages(folder, root, plan):
    directory = folder + "/drawings/"
    report = load_json(artifact(root, directory + "plan-report.json"))
    bundle = report["sheet_set"]
    if report["drawing_no"] != plan.drawing_no or bundle["pages"] != 1 + len(bundle["schedules"]) + len(
        bundle["details"]
    ):
        raise ValueError("Changed floor register or page count")
    for i in range(1, bundle["pages"] + 1):
        if i == 1:
            stem, title = "plan", "Air distribution plan"
        elif i <= 1 + len(bundle["schedules"]):
            stem, title = f"schedule-{i:02d}", "Air and space schedules"
        else:
            stem, title = f"detail-{i:02d}", "Duct layout detail"
        filename = stem + ".pdf"
        yield SheetRef(plan.drawing_no, i, title, directory + filename, report["files"][filename])


def _detail(schedule, checks):
    members = set(checks["members"])
    details = [v for v in schedule["details"] if members.intersection(v["owners"])]
    pages = tuple(v["page"] for v in details)
    grids = tuple(sorted({g for v in details for g in v["grids"]}))
    return pages, grids


def _different(installation, zone):
    hosts = installation["by_target"]
    chosen = hosts[installation["drawing_source"]][zone]
    return any(
        item[zone][name] != chosen[name] for name in ("holds", "review", "status") for item in hosts.values()
    )


def resolve(root, records, floors, readings, placements):
    lookup = {r["zone"]: r for r in records}
    if not records or len(lookup) != len(records):
        raise ValueError("Missing or repeated performance record")
    rooms = []
    pages = []
    for floor, paths, install in zip(floors, readings, placements, strict=True):
        if paths["floor"] != floor["floor"] or install["floor"] != floor["floor"]:
            raise ValueError("Different storeys in drawing register")
        folder = floor["folder"]
        plan = Register.parse(load_json(artifact(root, folder + "/sheet.json")), FRAME)
        pages.extend(_pages(folder, root, plan))
        drawing = folder + "/drawings/"
        schedule = load_json(artifact(root, drawing + "schedule.json"))
        observation = artifact(root, drawing + "inspection/observation.json")
        if file_hash(observation) != schedule["observation_sha256"] or plan.hold != install["hold"]:
            raise ValueError("Changed room cut basis or hold")
        spaces = {s.uid: s for s in readback.read(observation).spaces}
        for checks in paths["circuits"]:
            key = checks["zone"]
            row = lookup.pop(key, None)
            space = spaces.get(checks["room"])
            if (
                not row
                or not space
                or row["room_id"] != space.uid
                or row["floor"] != floor["floor"]
                or row["indoor"] != checks["indoor"]
                or key != space.number
            ):
                raise ValueError("Cannot link room and indoor unit to " + key)
            details, grids = _detail(schedule, checks)
            indexed = floor["drawing"]["index"].get(key)
            if indexed is not None and tuple(indexed) != details:
                raise ValueError("Inconsistent floor detail references for " + key)
            rooms.append(
                Room(
                    row,
                    checks,
                    install["units"][key],
                    space.loops_m,
                    plan,
                    details,
                    grids,
                    f"M-{301 + len(rooms)}",
                    schedule["observation_sha256"],
                    key in install["held_zones"],
                    _different(install, key),
                )
            )
    if lookup or {r.section_no for r in rooms}.intersection(p.number for p in pages):
        raise ValueError("Incomplete or conflicting room sheet index")
    return rooms, pages
