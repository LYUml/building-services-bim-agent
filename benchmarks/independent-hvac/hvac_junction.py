# SPDX-License-Identifier: LGPL-2.1-or-later
# SPDX-FileNotice: Part of the HVAC addon.

################################################################################
#                                                                              #
#   Copyright (c) 2026 Francisco Rosa                                          #
#                                                                              #
#   This addon is free software; you can redistribute it and/or modify it      #
#   under the terms of the GNU Lesser General Public License as published      #
#   by the Free Software Foundation; either version 2.1 of the License, or     #
#   (at your option) any later version.                                        #
#                                                                              #
#   This addon is distributed in the hope that it will be useful,              #
#   but WITHOUT ANY WARRANTY; without even the implied warranty of             #
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.                       #
#                                                                              #
#   See the GNU Lesser General Public License for more details.                #
#                                                                              #
#   You should have received a copy of the GNU Lesser General Public           #
#   License along with this addon. If not, see https://www.gnu.org/licenses    #
#                                                                              #
################################################################################
# 2026-12-17 BSA adaptation of DuctNetworkParser.classify_junction_family.
# Degree three only. Input is three measured port directions, independent
# of FreeCAD. Return the branch index with the family. See hvac_junction.json.
"""Port geometry for a three-way fitting. Units are degrees."""

from itertools import combinations
import math


def classify(directions, angle_tol_degree=0.01):
    if len(directions) != 3 or not 0 < angle_tol_degree < 45:
        raise ValueError("Expected three ports and a small angular tolerance")
    ports = []
    for v in directions:
        length = math.hypot(*v)
        if len(v) != 3 or not math.isfinite(length) or length <= 0:
            raise ValueError("Invalid port direction")
        ports.append([x / length for x in v])

    def _pair_angle(i, j):
        dot = sum(x * y for x, y in zip(ports[i], ports[j]))
        return math.degrees(math.acos(min(1.0, max(-1.0, dot))))

    collinear_pairs = [
        (i, j)
        for i, j in combinations(range(3), 2)
        if abs(_pair_angle(i, j) - 180) <= angle_tol_degree
    ]
    if len(collinear_pairs) == 1:
        a, b = collinear_pairs[0]
        branch_idx = next(idx for idx in range(3) if idx not in (a, b))
        ang1 = _pair_angle(branch_idx, a)
        ang2 = _pair_angle(branch_idx, b)
        branch_ang = min(ang1, ang2)
        if abs(branch_ang - 90.0) <= angle_tol_degree:
            return "tee", branch_idx
        return "lateral_tee", branch_idx
    if len(collinear_pairs) == 0:
        return "wye", None
    return "generic", None
