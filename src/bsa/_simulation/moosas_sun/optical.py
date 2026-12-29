"""Check the normal, direct-only and paired transport scenes against observed glazing."""

from ..moosas_light.scene import meshes


def inspect(files, optics, geometry, subdivision):
    normal = files["scene.rad"].decode("ascii").split()
    review = meshes(normal, optics, geometry)
    # Every material has already been identified and checked in the normal scene.
    # In the other two scenes only the diffuse reflectance channels may change.
    for name, reflect in (("coefficients.rad", True), ("black.rad", False)):
        expected = normal.copy()
        for i, t in enumerate(normal):
            if t == "plastic":
                if not reflect:
                    expected[i + 5] = expected[i + 7] = "0"
                expected[i + 6] = "0"
        if files[name].decode("ascii").split() != expected:
            raise ValueError(f"Annual geometry or optical channels changed in {name}")
    receiver = files["receiver.rad"].decode("ascii").split()
    expected = []
    for tag, mode, z in (("ground", "u", "-1"), ("sky", f"r{subdivision} u=Y", "1")):
        expected.extend(
            (
                f"#@rfluxmtx h={mode} void glow {tag}_glow 0 0 4 1 1 1 0 "
                f"{tag}_glow source {tag} 0 0 4 0 0 {z} 180"
            ).split()
        )
    if receiver != expected:
        raise ValueError("Unexpected sky subdivision or receiver orientation")
    return review
