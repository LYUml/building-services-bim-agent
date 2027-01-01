"""Public BSA XML/GEO entry points for MOOSAS, Apache-2.0."""

from ..geometry_files import geometry_paths as geometry_paths, save_model as save_model
from ..model import MoosasModel
from .result import SaveResult as SaveResult


def load_model(file_path):
    return MoosasModel.load(file_path)
