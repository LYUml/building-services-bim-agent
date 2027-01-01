"""Exercise the optimizer boundary with a picklable, in-memory test host."""

import pickle
import subprocess
import sys
from types import SimpleNamespace

import pytest

from bsa import readback, workspace
from bsa.optimization import air_model, coupled, factored
from bsa.readback.codec import load_json

DATA = workspace.ROOT / "examples/optimization"


def test_optimizer_loads_without_the_host_stack():
    subprocess.run([sys.executable, "-B", "-c", """
import sys
from bsa.optimization import air, air_model, coupled, factored, study
blocked = ('bsa.annual_evaluator', 'bsa.model_adapters', 'bsa.optimization.report', 'ifcopenshell')
assert not [name for name in sys.modules if name.startswith(blocked)]
"""], check=True)


class _Services:
    ifc_precision = {}

    def read_model(self, adapter, source, *, frame):
        assert adapter == "exchange"
        model = readback.read(source)
        assert model.frame == frame
        return SimpleNamespace(model=model)

    def write_ifc(self, model, path):
        self.saved = model, path

    def read_ifc(self, path, *, frame):
        model, expected = self.saved
        assert frame == model.frame and path == expected
        count = sum(e.role == "duct" for e in model.elements)
        return SimpleNamespace(model=model, evidence={"swept_envelopes_checked": count})

    def build(self, config, **host):
        return SimpleNamespace(variables={}, baseline={}, units={})

    def space_ids(self, path):
        return [(s.number, s.uid) for s in self.saved[0].spaces]


def test_worker_roundtrip_preserves_service_identity_and_space_binding(tmp_path):
    config = load_json(DATA / "annual-config.json")
    joint = coupled.Coupled(load_json(DATA / "branches.json"), DATA / "supply.json",
                            config, services=_Services())
    worker = pickle.loads(pickle.dumps(factored._AnnualJobs(joint)))
    restored = worker.joint
    assert restored.services is restored.air.services
    model, host = restored.air.model, restored.services
    folder = tmp_path / "trial"
    air_model.reopen(model, folder, verify=False, services=host)
    observed, count = air_model.reopen(model, folder, verify=True, services=host)
    assert observed == model and count > 0
    config = restored.thermal_config(folder / "model.ifc", 130)
    assert [s["id"] for s in config["binding"]["spaces"]] == restored.zones
    assert config["project"]["building"]["operation"]["ventilation"]["fan_pressure_rise_pa"] == 130


@pytest.mark.parametrize("pairs", [[("a", "1"), ("a", "2")], [("b", "1")], []])
def test_space_list_must_preserve_zone_coverage_and_uniqueness(pairs):
    with pytest.raises(ValueError, match="space identifiers"):
        coupled._binding(pairs, ["a"], 30, "exchange")
