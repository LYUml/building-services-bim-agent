"""Shared settings for a static, unlit orthographic view in Blender."""

from ...result_layout import DATA, KEY, PANES

SIZE = (1680, 1540)
TITLE = "BSA Workplane"
CATEGORIES = (DATA, KEY, PANES)


def colour(rgb):
    from mathutils import Color

    return (*Color([c / 255.0 for c in rgb]).from_srgb_to_scene_linear(), 1.0)


def text_size(plan):
    return plan["height_m"] * 0.019


def shading(mode):
    mode.light = "FLAT"
    mode.color_type = "MATERIAL"
    mode.show_specular_highlight = False
    mode.show_shadows = False
    mode.show_object_outline = False
    mode.show_cavity = False
    mode.show_xray = False
    mode.background_type = "WORLD"
