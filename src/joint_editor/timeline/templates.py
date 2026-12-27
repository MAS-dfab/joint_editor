"""Joints to start from: compas_timber's usual joints, as timelines of steps to change.

Each is a design (see `design`), made of the same steps the + menu adds, so each step can be
looked at, changed or taken out.
"""
from __future__ import annotations

from compas.geometry import Line
from compas.geometry import Point

from joint_editor.fixture import BeamSpec
from joint_editor.timeline.design import default_design
from joint_editor.timeline.design import new_parameter
from joint_editor.timeline.design import new_step
from joint_editor.timeline.library import LIBRARY


def _design(name, description, topology):
    design = default_design()
    design.update(name=name, description=description, topology=topology)
    return design


def _step(design, kind, label, **fields):
    step = new_step(kind, design)
    step["label"] = label
    step["fields"].update(fields)
    design["steps"].append(step)
    return step


def _parameter(design, name, expression, description, kind="length"):
    parameter = new_parameter(design, kind)
    parameter.update(name=name, expression=expression, description=description)
    design["parameters"].append(parameter)
    return parameter


def t_butt():
    design = _design("TButtJoint", "The end of main_beam is cut flush with the side of cross_beam.", "T")
    _step(design, "extend", "Extend main beam", beam="main_beam", plane="cross_beam.ref")
    _step(design, "cut", "Cut main beam", beam="main_beam", plane="cross_beam.ref", keep="rest")
    return design


def notched_t_butt():
    design = _design("NotchedTButtJoint", "The end of main_beam butts against cross_beam, which gets a lap as deep as mill_depth.", "T")
    _parameter(design, "mill_depth", "20", "Depth of the lap in cross_beam")
    _step(design, "plane", "Butt plane", name="butt_plane", base="cross_beam.ref", offset="mill_depth", flip=True)
    _step(design, "extend", "Extend main beam", beam="main_beam", plane="@butt_plane")
    _step(design, "cut", "Cut main beam", beam="main_beam", plane="@butt_plane", keep="rest")
    lap = _step(design, "lap", "Lap in cross beam", beam="cross_beam", plane="main_beam.ref", width="main_beam.side_depth", depth="mill_depth")
    lap["condition"] = "mill_depth > 0"
    return design


def l_butt():
    design = _design("LButtJoint", "The end of main_beam butts against the side of cross_beam, whose end is cut flush with main_beam's outer side.", "L")
    _step(design, "extend", "Extend main beam", beam="main_beam", plane="cross_beam.ref")
    _step(design, "cut", "Cut main beam", beam="main_beam", plane="cross_beam.ref", keep="rest")
    _step(design, "extend", "Extend cross beam", beam="cross_beam", plane="main_beam.opp")
    _step(design, "cut", "Cut cross beam", beam="cross_beam", plane="main_beam.opp", keep="rest")
    return design


def l_miter():
    design = _design("LMiterJoint", "Both beams are cut on the plane halfway between them: a miter.", "L")
    _step(design, "halfway", "Miter plane", name="miter_plane", a="main_beam.axis", b="cross_beam.axis")
    _step(design, "extend", "Extend main beam", beam="main_beam", plane="@miter_plane")
    _step(design, "extend", "Extend cross beam", beam="cross_beam", plane="@miter_plane")
    _step(design, "cut", "Cut main beam", beam="main_beam", plane="@miter_plane", keep="rest")
    _step(design, "cut", "Cut cross beam", beam="cross_beam", plane="@miter_plane", keep="rest")
    return design


def x_half_lap():
    design = _design("XHalfLapJoint", "The beams cross, each with a lap half as deep as it is high, so they sit flush.", "X")
    # In an X, each beam's reference side faces the other beam: the laps are cut from them
    _step(design, "lap", "Lap in main beam", beam="main_beam", side="ref", plane="cross_beam.back", width="cross_beam.side_width", depth="main_beam.side_depth / 2")
    _step(design, "lap", "Lap in cross beam", beam="cross_beam", side="ref", plane="main_beam.front", width="main_beam.side_width", depth="cross_beam.side_depth / 2")
    return design


def tenon_mortise():
    design = _design("TenonMortiseJoint", "A tenon at the end of main_beam, into a mortise in cross_beam.", "T")
    _parameter(design, "tenon_length", "60", "How far the tenon goes into cross_beam")
    _step(design, "extend", "Extend main beam", beam="main_beam", plane="cross_beam.ref")
    _step(design, "cut", "Cut main beam", beam="main_beam", plane="cross_beam.ref", keep="rest")
    _step(
        design,
        "tenon",
        "Tenon and mortise",
        beam="main_beam",
        into="cross_beam",
        plane="cross_beam.ref",
        height="tenon_length",
        width="main_beam.side_width / 3",
        length="main_beam.side_depth * 2 / 3",
        lengthen=True,
    )
    return design


def pegged_tenon():
    design = tenon_mortise()
    design.update(name="PeggedTenonJoint", description="A tenon into a mortise, held by a peg drilled across both beams.")
    _parameter(design, "peg_diameter", "16", "The peg's hole")
    _step(design, "point", "Peg point", name="peg_point", base="joint", distance="tenon_length / 2 - cross_beam.side_depth / 2", along="main_beam.axis")
    _step(
        design,
        "drilling",
        "Peg hole in cross beam",
        beam="cross_beam",
        through="@peg_point",
        along="cross_beam.front",
        length="max(main_beam.side_width, cross_beam.side_width) + 40",
        diameter="peg_diameter",
    )
    _step(
        design,
        "drilling",
        "Peg hole in main beam",
        beam="main_beam",
        through="@peg_point",
        along="cross_beam.front",
        length="max(main_beam.side_width, cross_beam.side_width) + 40",
        diameter="peg_diameter",
    )
    return design


def multi_step_lap():
    """Two beams cross at a slant, each half as deep there; the walls of the lap go in steps, so that wood pushes on wood
    squarely. It looks the same from both ends, so each corner has its opposite: the same numbers, negated."""
    design = _design("MultiStepLapJoint", "A half lap between two beams that cross at a slant, with walls in two steps.", "X")
    _parameter(design, "step_size", "16", "How long the short face of a step is", "number").update(min="1", max="40")
    _parameter(design, "first_step", "0.34", "Where the first step ends, as a share of the crossing", "number").update(min="0.2", max="0.8")
    for name, expression, description in (
        ("y_end", "cross_beam.side_width / 2", "The edge of cross_beam"),
        ("y_step", "2 * y_end * first_step - y_end", "Where the first step ends, across cross_beam"),
        ("half", "main_beam.side_width / 2 / sin(angle)", "Half of main_beam, along cross_beam"),
        ("x_start", "-y_end / tan(angle) - half", "main_beam's side where it comes in"),
        ("x_step", "y_step / tan(angle) - half", "main_beam's side where the first step ends"),
        ("x_end", "y_end / tan(angle) - half", "main_beam's side where it goes out"),
        ("slope_1", "(y_step - step_size + y_end) / (x_step - x_start)", "The long face of the first step"),
        ("slope_2", "(y_end - step_size - y_step) / (x_end - x_step)", "The long face of the second step"),
    ):
        _parameter(design, name, expression, description, "number")["exposed"] = False

    def corners(*points, opposite=False):
        return ", ".join(f"(-({x}), -({y}))" if opposite else f"({x}, {y})" for x, y in points)

    middle = [("x_step", "2 * x_step * slope_2 - y_step"), ("x_step", "y_step"), ("-x_step", "y_step - 2 * x_step * slope_2")]
    edge = [("x_start - 5", "-y_end - 5 * slope_1"), ("-x_end", "-y_end - (x_end + x_start) * slope_1"), ("-x_end", "-y_end - 5")]
    first = [("x_start", "-y_end"), ("x_step", "y_step - step_size"), ("x_step", "y_step")]
    second = [("x_step", "y_step"), ("x_end", "y_end - step_size"), ("x_end", "y_end")]
    in_cross = {"beam": "cross_beam", "other": "main_beam", "side": "ref", "depth": "cross_beam.side_depth / 2"}
    in_main = {"beam": "main_beam", "other": "cross_beam", "side": "opp", "depth": "main_beam.side_depth / 2"}
    _step(design, "room", "Middle", **in_cross, corners=corners(*middle))
    _step(design, "room", "Edge", **in_cross, corners=corners(*edge))
    _step(design, "room", "Other edge", **in_cross, corners=corners(*edge, opposite=True))
    _step(design, "lap", "Lap", beam="main_beam", side="ref", plane="cross_beam.back", width="cross_beam.side_width", depth="main_beam.side_depth / 2")
    _step(design, "room", "Step 1", **in_main, corners=corners(*first))
    _step(design, "room", "Step 2", **in_main, corners=corners(*second))
    _step(design, "room", "Step 3", **in_main, corners=corners(*first, opposite=True))
    _step(design, "room", "Step 4", **in_main, corners=corners(*second, opposite=True))
    return design


def rotational_lap():
    """Anja's lap (compas_timber's XRotationalLapJoint) with straight walls: main_beam turns into cross_beam about a line beside
    it, under a hook that then holds it down. What main_beam's bottom edge passes through is cut from cross_beam; main_beam
    keeps only what fits in there."""
    design = _design("RotationalLapJoint", "main_beam turns into cross_beam and is held there by a hook. After Anja's rotational lap.", "X")
    _parameter(design, "rotation_radius", "(main_beam.side_width + (main_beam.side_width + cross_beam.side_width * abs(cos(angle))) / sin(angle)) / 2", "From the middle of main_beam to the line it turns about")
    _parameter(design, "floor_angle", "15", "How much the floor slopes, away from that line", "angle").update(min="0", max="30")
    _parameter(design, "floor_depth", "(main_beam.side_depth + cross_beam.side_depth) / 4", "How deep the floor lies in the middle")
    for name, expression, description in (
        ("half", "main_beam.side_width / 2 / sin(angle)", "Half of main_beam, along cross_beam"),
        ("rise", "tan(floor_angle)", "How much the floor rises per mm"),
        ("near_y", "half * rise - floor_depth", "The floor's end under the hook"),
        ("far_p", "(rotation_radius + floor_depth * rise) / (1 + rise ** 2)", "For the floor's other end"),
        ("far_q", "(rotation_radius ** 2 + floor_depth ** 2 - (rotation_radius + half) ** 2) / (1 + rise ** 2)", "For the floor's other end"),
        ("far_x", "far_p - sqrt(max(0, far_p ** 2 - far_q))", "The floor's other end: from there it swings up to main_beam's top edge"),
        ("far_y", "far_x * rise - floor_depth", "The floor's other end, how deep"),
        ("reach", "rotation_radius + half", "From that line to main_beam's far edge"),
        ("near_up", "rise + (floor_depth - rotation_radius * rise) / reach", "At a slant: how the floor's end under the hook rises"),
    ):
        _parameter(design, name, expression, description, "number")["exposed"] = False
    far = "(far_x, far_y, (rotation_radius - far_x) / reach, -far_y / reach)"
    near, centre = "(half, near_y, 1, near_up)", "(rotation_radius, 0)"
    _step(design, "contour", "Way in", beam="cross_beam", side="front", depth="cross_beam.side_width", swept=f"{far}, {near}, {centre}")
    _step(design, "room", "Floor", beam="main_beam", other="cross_beam", side="ref", floor=f"{far}, {near}")
    _step(design, "surface", "Hook wall", beam="main_beam", side="opp", swept=f"{near}, {centre}")
    _step(design, "surface", "Outer wall", beam="main_beam", side="ref", swept=f"{far}, {centre}")
    return design


#: key -> (label, what it is, the function making its design)
TEMPLATES = {
    "blank": ("Empty T joint", "Two beams in T, no steps", default_design),
    "t_butt": ("T butt", "main_beam cut flush with cross_beam's side", t_butt),
    "notched_t_butt": ("Notched T butt", "A T butt sitting in a lap, as deep as a parameter", notched_t_butt),
    "tenon_mortise": ("Tenon and mortise", "A tenon at main_beam's end, into cross_beam", tenon_mortise),
    "pegged_tenon": ("Pegged tenon", "A tenon and mortise, with a peg hole across", pegged_tenon),
    "l_butt": ("L butt", "Two ends meet: one butts, one runs through", l_butt),
    "l_miter": ("L miter", "Two ends meet, both cut on the halfway plane", l_miter),
    "multi_step_lap": ("Multi-step lap", "Two beams cross at a slant, lapped with walls in steps", multi_step_lap),
    "rotational_lap": ("Rotational lap", "main_beam turns into cross_beam, under a hook that holds it (Anja's)", rotational_lap),
    "x_half_lap": ("X half lap", "Two beams cross, each lapped half deep", x_half_lap),
}


#: What a template opens on, where the first Stock Fixture of its topology won't do: key -> (name, beams).
#: This one needs a slant. The beams cross 2 mm off their middles, so that each has a nearer end.
BEAMS = {
    "multi_step_lap": (
        "45°, 100 × 100",
        [
            BeamSpec(Line(Point(-211.4, -211.4, 0), Point(212.8, 212.8, 0)), 100, 100),
            BeamSpec(Line(Point(-299, 0, 0), Point(301, 0, 0)), 100, 100),
        ],
    ),
}

#: What starts a joint from scratch, by how the two beams meet
SCRATCH = {"scratch:L": "L", "scratch:T": "T", "scratch:X": "X"}


def existing(joint: str) -> dict:
    """A joint that starts from one of compas_timber's, with nothing added yet."""
    base = LIBRARY[joint]
    design = _design(f"My{joint}", base.help, base.topology)
    design["base"] = {"joint": joint, "values": {}}
    return design


def keys() -> list:
    """Every key `template` takes."""
    return [*TEMPLATES, *SCRATCH, *(f"existing:{joint}" for joint in LIBRARY)]


def template(key: str) -> dict:
    """A new joint from the template `key`, from scratch, or from an existing joint."""
    if key in SCRATCH:
        return _design("NewJoint", "", SCRATCH[key])
    if key.startswith("existing:"):
        return existing(key.partition(":")[2])
    try:
        return TEMPLATES[key][2]()
    except KeyError:
        raise ValueError(f"No template {key!r}; there are {', '.join(TEMPLATES)}") from None
