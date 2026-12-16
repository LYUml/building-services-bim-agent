"""Place the nodes of a duct tree using d3-hierarchy's cluster layout.

Python adaptation of src/cluster.js from d3/d3-hierarchy v3.1.2.
See duct_cluster.json for revision, source hashes and changes.
"""
# Copyright 2010-2021 Mike Bostock
#
# Permission to use, copy, modify, and/or distribute this software for any purpose
# with or without fee is hereby granted, provided that the above copyright notice
# and this permission notice appear in all copies.
#
# THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
# REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
# FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
# INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
# OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
# TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
# THIS SOFTWARE.


def cluster(root, children):
    """Return (leaf row, distance to leaves) in diagram slots.

    Leaves align on the terminal side. Closely related branches share the
    smaller pitch. Every node on the panel must have a unique parent.
    """
    visited = set()
    parents = {}
    points = {}
    previous = None
    cursor = 0.0

    def visit(key):
        nonlocal previous, cursor
        if key in visited:
            raise ValueError("Repeated branch on a duct panel " + key)
        visited.add(key)
        next_nodes = children.get(key, ())
        if next_nodes:
            for child in next_nodes:
                parents[child] = key
                visit(child)
            x = sum(points[v][0] for v in next_nodes) / len(next_nodes)
            y = 1 + max(points[v][1] for v in next_nodes)
        else:
            if previous is not None:
                cursor += 1 if parents[previous] == parents[key] else 1.25
            x, y = cursor, 0
            previous = key
        points[key] = (x, y)

    visit(root)
    if children.keys() - visited:
        raise ValueError("Disconnected duct panel")
    return points
