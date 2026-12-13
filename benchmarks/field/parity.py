"""Optional differential test. No checkout execution before hash verification."""

import json
import runpy
import sys
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace as NS
from bsa.field import physics as b


class Air:
    """Deterministic ideal convective emission for both heating and cooling."""

    def set_builder(self, value):
        self.w = value

    def calc_flows(self):
        return NS(
            phi_ia_plus=self.w,
            phi_st_plus=0,
            phi_m_plus=0,
            heating_supply_temperature=None,
            cooling_supply_temperature=None,
        )


def compare(root):
    pinned = json.loads(Path(b.__file__).with_name("upstream.json").read_bytes())
    for key, row in pinned.items():
        for path, digest in row["files_sha256"].items():
            if sha256((root / key / path).read_bytes()).hexdigest() != digest:
                raise ValueError(path)
    sys.modules["supply_system"] = NS(OilBoilerMed=None, HeatPumpAir=None)
    sys.modules["emission_system"] = NS(
        NewRadiators=None, AirConditioning=None, EmissionDirector=Air
    )
    upstream = runpy.run_path(str(root / "rc/rc_simulator/building_physics.py"))["Zone"]
    ref = upstream.__new__(upstream)
    z = b.Zone(20, 85, 3300000, 18, 6, 12)
    ref.__dict__.update(vars(z))
    ref.heating_emission_system = ref.cooling_emission_system = (
        lambda energy_demand: energy_demand
    )
    for i in range(100):
        args = (15 + i * 0.15, -12 + i * 0.5, 35 + 2 * i, 4 * i, 50 * i - 2500)
        prev, out, *rest = args
        ref.calc_heat_flow(out, *rest)
        ref.calc_phi_m_tot(out)
        ref.calc_t_m_next(prev)
        ref.calc_t_m(prev)
        ref.calc_t_s(out)
        ref.calc_t_air(out)
        z.step(*args)
        for name in ("t_m_next", "t_s", "t_air"):
            assert abs(getattr(z, name) - getattr(ref, name)) < 1e-10
        for obj in (ref, z):
            obj.calc_energy_demand_unrestricted(200, 25, ref.t_air, ref.t_air + 0.4)
        assert z.energy_demand_unrestricted == ref.energy_demand_unrestricted
    psy = runpy.run_path(str(root / "psy/src/python/psychrolib/__init__.py"))
    psy["SetUnitSystem"](psy["SI"])
    for t in range(-40, 61):
        p = b.GetSatVapPres(t)
        w = b.GetHumRatioFromVapPres(0.55 * p, 101325)
        for fn, args in [
            ("GetSatVapPres", (t,)),
            ("GetHumRatioFromVapPres", (0.55 * p, 101325)),
            ("GetMoistAirEnthalpy", (t, w)),
        ]:
            assert abs(psy[fn](*args) - getattr(b, fn)(*args)) < 1e-8
    print("100 RC steps + 101 SI state vectors agree")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
