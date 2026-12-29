"""Plan, issue, revise and reopen room and shared plant designs."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_issue_room_air(
        model: str,
        brief: str,
        weather: str,
        out: str,
        proposal: str | None = None,
        refine_from: str | None = None,
        revise_from: str | None = None,
    ) -> dict[str, Any]:
        """Issue native room HVAC and annual evidence. On named IFC floors a sourced shared_alternative may cover all rooms when direct split axes are missing. Use bsa_review_plant for that issue. revise_from replans changed inputs. refine_from compares solar control on unchanged split inputs."""
        if not host.has_revit_and_autocad:
            raise ValueError("Select Revit, the pinned runner and AutoCAD Core Console at server start")
        return invoke(
            "bsa.roomair.issue.run",
            local(model),
            local(brief),
            local(out),
            weather=local(weather),
            refine_from=local(refine_from) if refine_from else None,
            revise_from=local(revise_from) if revise_from else None,
            proposal=local(proposal) if proposal else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )

    @server.tool(annotations=WRITE)
    def bsa_author_air_network(
        model: str, design: str, out: str, revise_from: str | None = None, weather: str | None = None
    ) -> dict[str, Any]:
        """Size and author round air circuits from an IFC and a bsa.routed-air/1 design. For independent room recirculation provide a bsa.routed-layout/1 brief instead. Supply room uses, sensible loads and permitted equipment without coordinates. For section cells, thermal adds two perimeter cases, window and door glazing fractions, use profiles and simultaneous cooling and heating limits. Provide roof and base fractions with each room load. For coupled room fans set fan_control with minimum_retained_fraction and provide fan_options per cabinet. BSA resizes both trees, rejects inadequate predicted flow before reset and rechecks the selected operating points. Review room_layout in plan.json. Default room service is local_recirculation_only. For separate proposed intake and extract at confirmed exterior walls set service to local_with_balanced_ventilation. In ventilation supply rooms, source, hood, terminal, intake and extract ratings and fan choices, hood_clear_m, opening_clear_m and step_m. Requires thermal and fan_control. Check field delivery, recirculation risk and treatment independently. For a compatible local cabinet add plant by room with dx, drain, cooling_w, heating_w and compatible selection names. Provide pipe face offsets and candidate runs. For simultaneous exterior sound and wind checks supply exterior with powers_dba by role and selection, near_m, limit_dba, reserve_db, directivity, intake_gap_m, max_aligned_h, source, basis and epw_sha256. Pass the same weather EPW file on first issue and revision. Sensitivity only. Requires a clear wall cell. Confirm ports, outdoor installation, drainage, capacities and structural approvals separately. Set fans to select variable-speed fans and size ducts for clean and loaded filters, including a series inlet and outlet. Check filter_response for predicted branch flows before and after a speed reset. Fan curves use m3/s, terminal loss_curve uses m3/h. Optional services per AHU route DX pairs and gravity drains. Select rooms by guid and use or by cell, use and basis. For needs_group include all select_together cells with zero net air per cell. Keep paired openings clear. Normal wall crossings can follow rotated survey axes. Check H-PASS, M-401 onwards and the reopened wall measurements. Oblique crossings require separate design. For a surveyed straight perimeter soffit gap within project clearance, an explicit room field soffit=reserve_edge reserves the strip plus clearance for air-only coordination. Leave the slab and thermal boundary under review. Retain receipt_sha256. Use bsa.routed-load-change/1 with previous_sha256, source and complete replacement loads for named rooms to release their entire local layout and select equipment and terminals again. Supply revise_from and keep other rooms unchanged. For a bsa.routed-air-change/1 order supply the previous issue as revise_from. BSA shares any balance change among adjustable returns of the same unit and room. List protected return marks in fixed_returns. For room overhead limits use ceiling_reserves with soffit_m, depth_m, basis and source. A ceiling-only change uses an empty terminals object. BSA automatically excludes surveyed ceiling zones in eligible sections. Equipment stays fixed unless max_drop_m explicitly authorizes limited lowering by unit mark for a ceiling change on an independent supply and return circuit without pipes or risers. Rechecks Revit ports, duties, schedules and AutoCAD readback. For review only. With thermal and fan_control, add simulation and weather for bounded seasonal trials, M-901 and EnergyPlus replay of the reopened duties on both wall cases. To screen humidity, set simulation.humidity with a sourced occupied RH limit and eligible integral electric heater ratings. Include a sensible-only baseline before any dry_rh target. Keep missing plant and outdoor paths unresolved. See docs/workflow/ROUTED_AIR.md."""
        if not host.has_revit_and_autocad:
            raise ValueError("Select Revit, the pinned runner and AutoCAD Core Console at server start")
        return invoke(
            "bsa.plant.routed_issue.run",
            local(model),
            local(design),
            local(out),
            weather=local(weather) if weather else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
            revise_from=local(revise_from) if revise_from else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_deliver_hvac(
        model: str,
        brief: str,
        weather: str,
        out: str,
        work: str | None = None,
        revise_from: str | None = None,
        previous_sha256: str | None = None,
        siting_seed: str | None = None,
    ) -> dict[str, Any]:
        """Deliver from IFC or surveyed rooms, a room-air brief and EPW. Design, simulate, issue, package and reopen the actual transfer in Revit and AutoCAD. Use a new out and optional separate new work directory. For changes give the previous package and its saved manifest digest. For a bsa.routed-layout/1 wall cell study include simulation. Use the same weather file for a linked change. Keep receipt_sha256 for the change order and manifest_sha256 for previous_sha256 on this tool. Check thermal, moisture, intake limits and missing paths in review_items. For scoped IFC rooms, split.parallel_service permits matched pairs per room with a sourced limit and synchronous duty assumption. Use siting_seed only for a fresh single-pair control study. Check indoor_height separately from headroom. ifc.ceiling_study tests a named layer and a reserve by space GUID. An authorised shared_alternative can replace an unmountable split. In shared_air use condensate, paired heat_rejection and coil_bypass for eligible wet-coil retries. Review short-step capacity, clearance, rating and site limitations."""
        if not host.has_revit_and_autocad:
            raise ValueError("Select Revit, the pinned runner and AutoCAD Core Console at server start")
        return invoke(
            "bsa.plant.routed_delivery.run",
            local(model),
            local(brief),
            local(out),
            weather=local(weather),
            work=local(work) if work is not None else None,
            revise_from=local(revise_from) if revise_from is not None else None,
            previous_sha256=previous_sha256,
            siting_seed=local(siting_seed) if siting_seed is not None else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )

    @server.tool(annotations=WRITE)
    def bsa_package_hvac(model: str, issued: str, out: str, revise_from: str | None = None) -> dict[str, Any]:
        """Recheck an issued shared-air or ducted split design and copy the single native model, plotted drawings, report and replay evidence to a new local review directory. Use the original model and, for changes, the previous issue. Keep private within the project. No new host run or approval."""
        return invoke(
            "bsa.roomair.transmittal.run",
            local(model),
            local(issued),
            local(out),
            revise_from=local(revise_from) if revise_from else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_design_room_air(
        model: str, brief: str, out: str, revise_from: str | None = None, weather: str | None = None
    ) -> dict[str, Any]:
        """Size ducted splits from IFC or surveyed JSON. For multiple matched pairs in an IFC room, provide split.parallel_service with basis, source and max_units_per_room, plus whole-window receivers, set-out and low-flow checks. Pass weather to test a permitted shared_alternative on a named IFC floor with missing installation axes or insufficient FDXM mounting height. Use revise_from to recheck a previous split issue."""
        return invoke(
            "bsa.roomair.design.run",
            local(model),
            local(brief),
            local(out),
            revise_from=local(revise_from) if revise_from else None,
            weather=local(weather) if weather else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_connect_hvac(model: str, intent: str, out: str) -> dict[str, Any]:
        """Install explicitly designed connections from bsa.hvac-joints/1 on a fresh standalone RVT copy. Reopen to verify both faces, identity, service, geometry and unaffected connections. Review withholds Connected.rvt. Inspect other open ports, air duties, warnings and interference separately."""
        if not host.has_revit:
            raise ValueError("Select Revit and its runner at server start")
        return invoke(
            "bsa.plant.connect.run",
            local(model),
            local(intent),
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
        )

    @server.tool(annotations=WRITE)
    def bsa_reconcile_airflow(
        model: str, duties: str, out: str, stage_presets: bool = False, intent: str | None = None
    ) -> dict[str, Any]:
        """Bind a bsa.air-duties/1 schedule on a fresh standalone RVT. Fill blank duct transition marks only with two proven adjacent connections. Pass intent to repair and verify bsa.hvac-joints/1 connections first. Optional pressure and condensate blocks recalculate ventilation and gravity drains. Independently reopen, verify and issue registers when configured. For incomplete networks stage_presets applies the full terminal schedule, mark recovery and approved stage_controls to a working copy. It always returns review and withholds Air.rvt. No field verdict."""
        if not host.has_revit:
            raise ValueError("Select Revit and its runner at server start")
        return invoke(
            "bsa.plant.reconcile.run",
            local(model),
            local(duties),
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options.get("autocad"),
            stage_presets=stage_presets,
            intent=local(intent) if intent is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_reopen_hvac(model: str, out: str, drawings: list[str] | None = None) -> dict[str, Any]:
        """Reopen private copies of a standalone same-version RVT and up to 32 DWGs in dedicated hosts. Record air paths, duties, rectangular connector profiles and roll, unmarked fitting proposals, named condensate routes, local falls, warning leads, straight overlaps and native CAD exports in a new project folder. Read only. Review faults and pending evidence separately. No field, visual or engineering verdict."""
        if not (host.has_revit and (not drawings or host.options.get("autocad"))):
            raise ValueError("Select Revit and its runner at server start. Add AutoCAD for DWG readback.")
        return invoke(
            "bsa.revit_services.run",
            local(model),
            local(out),
            drawings=[local(p) for p in drawings or []],
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options.get("autocad"),
        )

    @server.tool(annotations=READ)
    def bsa_verify_hvac_package(package: str, manifest_sha256: str) -> dict[str, Any]:
        """Confirm a local review package against the separate digest returned at issue. Detect added, missing or modified files and retain open review items. No native execution or engineering approval."""
        return invoke("bsa.roomair.transmittal.verify", local(package), manifest_sha256)

    @server.tool(annotations=READ)
    def bsa_review_plant(
        model: str, brief: str, issued: str, revise_from: str | None = None
    ) -> dict[str, Any]:
        """Read-only replay of IFC shared-air design, RVT and DWG receipts, annual SQL and report. Pass revise_from to replay the previous issue and authenticate the change. Does not launch hosts or approve construction."""
        return invoke(
            "bsa.plant.bank_review.run",
            local(model),
            local(brief),
            local(issued),
            revise_from=local(revise_from) if revise_from else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_design_plant(model: str, brief: str, out: str, weather: str | None = None) -> dict[str, Any]:
        """Size shared air on a shell or named IFC floor. For an IFC simulation brief supply the project EPW as weather to revise the design and check every room."""
        return invoke(
            "bsa.plant.design.run",
            local(model),
            local(brief),
            local(out),
            weather=local(weather) if weather else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_plant(
        model: str,
        brief: str,
        out: str,
        proposal: str | None = None,
        weather: str | None = None,
        revise_from: str | None = None,
    ) -> dict[str, Any]:
        """Issue shared air, reopen RVT and DWGs and produce a report. With an IFC simulation brief, pass project weather to optimise and replay after reopening. Pass revise_from to compare against a previous annual issue. Review plots."""
        if not host.has_revit_and_autocad:
            raise ValueError("Select Revit, the pinned runner and AutoCAD Core Console at server start")
        return invoke(
            "bsa.plant.issue.run",
            local(model),
            local(brief),
            local(out),
            revise_from=local(revise_from) if revise_from else None,
            weather=local(weather) if weather else None,
            proposal=local(proposal) if proposal else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )
