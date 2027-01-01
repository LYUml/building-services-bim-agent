"""Fixed EnergyPlus evidence inventory shared by producers and archive retention."""

from . import candidate_evidence

ENGINE_FILES = ("engine.log", "eplusout.err", "eplusout.end", "eplusout.sql")
MODEL_FILES = ("model.osm", "model.idf", "weather.epw")
FILES = (
    *MODEL_FILES,
    *ENGINE_FILES,
    "completion.json",
    "source.json",
    "geometry.json",
    "annual.json",
    "hourly.csv",
    "result.json",
)
ARTIFACTS = candidate_evidence.Inventory("bsa.annual-evidence/1", FILES)
