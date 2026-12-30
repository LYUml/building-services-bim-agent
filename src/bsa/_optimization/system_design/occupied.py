"""Route round the reference room equipment and check every as-simulated arrangement."""

from bsa import routing_site
from bsa.distribution_model.project import project
from bsa.readback.codec import load_json
from bsa.roomair import coordination
from bsa.roomair.optimization import choices, planning

from . import evidence, maintenance, thermal_input


class OccupiedFloor:
    units = {"room_air_gap_m": "m", "room_air_conflicts": "count"}

    def __init__(self, template, files, site, baseline, operation):
        self.template, self.files, self.site = template, files, site
        self.baseline = baseline
        self.mode = operation["coordination"]
        self.access = operation.get("service_access")
        self.reviews = {}
        if self.access:
            self.units = dict(self.units, **maintenance.UNITS)
        self.model = load_json(files["model"])
        self.arrangements = {}
        self.geometry_by_job = {}
        self.checks = {}

    def reserve(self, root, verify):
        if self.mode == "check":
            return self.site
        # Select outlets on the free part of the grid. This restricts the search
        # to routes clear of the reference layout even if another unit later moves.
        brief, rank = choices.resolve(self.template, self.baseline)
        _, plan = planning.plan(self.model, brief, rank)
        occupied = coordination.occupancy(self.model, self.template, self.baseline, plan, self.site)
        evidence.record(root / "site-before-equipment.json", self.site, verify)
        evidence.record(root / "room-air-reference.json", dict(choices=self.baseline, plan=plan), verify)
        kwargs = dict(model=self.files["model"], occupied=occupied.floor.model)
        if verify:
            return routing_site.verify(self.site["brief"], site=load_json(root / "site.json"), **kwargs)
        return routing_site.build(self.site["brief"], **kwargs)

    def _actual(self, thermal, uid):
        request = thermal.requests[uid]
        config = thermal_input.bind(self.template, thermal.operation, request["zones"])
        plan = load_json(thermal.root / uid / "plan.json")
        return coordination.occupancy(self.model, config, request["choices"], plan, thermal.domain.grid.site)

    def evaluate(self, thermal, uid, layout, trees, cases, result):
        # Key on complete projected components, including ports, device envelopes,
        # sizes and room ducts. Sharing a thermostat ID alone would be unsafe.
        if uid not in self.geometry_by_job:
            occ = self._actual(thermal, uid)
            key = occ.floor.model.elements
            self.geometry_by_job[uid] = self.arrangements.setdefault(key, (len(self.arrangements), occ))
        index, occ = self.geometry_by_job[uid]
        # Supply bodies always use the full site envelope, independent of bore.
        if (index, layout) not in self.checks:
            supply, _ = project(thermal.domain.grid, trees, cases)
            self.checks[index, layout] = coordination.interferences(occ, supply)
            if self.access:
                self.reviews[index, layout] = maintenance.check(self.access, coordination.service_access(occ, supply))
        record = self.checks[index, layout]
        result["metrics"].update(room_air_gap_m=record["minimum_gap_m"],
                                 room_air_conflicts=len(record["pairs"]))
        result["failures"].extend(record["failures"])
        if self.access:
            review = self.reviews[index, layout]
            result["metrics"].update(review["metrics"])
            result["failures"].extend(review["failures"])

    def issue(self, thermal, uid, layout, trees, cases, folder, verify):
        index = self.geometry_by_job[uid][0]
        occupied = self._actual(thermal, uid)
        supply, _ = project(thermal.domain.grid, trees, cases)
        checks = coordination.interferences(occupied, supply)
        if checks != self.checks[index, layout]:
            raise ValueError("Room air clearance differs on design replay")
        evidence.record(folder / "clearance.json", checks, verify)
        if self.access:
            findings = maintenance.check(self.access, coordination.service_access(occupied, supply))
            if findings != self.reviews[index, layout]:
                raise ValueError("Room access differs on actual design replay")
            evidence.record(folder / "service-access.json", findings, verify)
            if findings["failures"]:
                return
        if not checks["failures"]:
            saved = coordination.issue(occupied, supply, folder / "coordinated", verify=verify)
            if saved["failures"]:
                raise ValueError(f'Additional findings on combined IFC replay: {saved["failures"]}')

    def finish(self, root, verify):
        data = dict(
            mode=self.mode, geometry_by_job={k: v[0] for k, v in self.geometry_by_job.items()},
            checks=[dict(arrangement=n, layout=layout, **v) for (n, layout), v in sorted(self.checks.items())],
            source="As-simulated room air assemblies and supply reserves in the original coordinate frame.",
            design_accepted=False,
        )
        evidence.record(root / "coordination.json", data, verify, compact=True)
        result = dict(mode=self.mode, arrangements=len(self.arrangements), checked=len(self.checks),
                      clear=sum(not v["failures"] for v in self.checks.values()))
        if self.access:
            records = [dict(arrangement=i, layout=k, **v) for (i, k), v in sorted(self.reviews.items())]
            evidence.record(root / "service-access.json", records, verify, compact=True)
            result["service_access"] = dict(requirement=self.access, checked=len(records),
                                            clear=sum(not v["failures"] for v in records))
        return result
