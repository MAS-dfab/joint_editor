"""Joints to start from: compas_timber's usual joints, as timelines of steps to change.

Each is a design (see `design`), made of the same steps the + menu adds, so each step can be
looked at, changed or taken out.
"""
from __future__ import annotations

from compas.geometry import Line
from compas.geometry import Point

from joint_editor.fixture import BeamSpec
from joint_editor.timeline.catalogue import closing_sides
from joint_editor.timeline.design import base_of
from joint_editor.timeline.design import default_design
from joint_editor.timeline.design import new_parameter
from joint_editor.timeline.design import new_step
from joint_editor.timeline.design import rename_role
from joint_editor.timeline.library import LIBRARY
from joint_editor.timeline.library import setting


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
        "single_tenon",
        "Tenon",
        beam="main_beam",
        plane="cross_beam.ref",
        height="tenon_length",
        width="main_beam.side_width / 3",
        length="main_beam.side_depth * 2 / 3",
        lengthen=True,
    )
    _step(design, "mortise", "Mortise", beam="cross_beam", tenon=design["steps"][-1]["id"])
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


def rotational_lap(chevron=False):
    """Anja's lap (compas_timber's XRotationalLapJoint) with straight walls: main_beam turns into cross_beam about a line beside
    it, under a hook that then holds it down. What main_beam's bottom edge passes through is cut from cross_beam; main_beam
    keeps only what fits in there.

    As a `chevron`, its walls lean by the flank of a dovetail cutter, to either side of the middle of cross_beam: the lap has
    the outline of an arrow."""
    if chevron:
        design = _design("RotationalChevronJoint", "A rotational lap in the shape of an arrow, whose walls lean like a dovetail cutter. After Anja's rotational lap.", "X")
        _parameter(design, "tool_angle", "15", "The flank of the dovetail cutter: how much the walls lean", "angle").update(min="0", max="30")
    else:
        design = _design("RotationalLapJoint", "main_beam turns into cross_beam and is held there by a hook. After Anja's rotational lap.", "X")
    _parameter(design, "rotation_radius", "(main_beam.side_width + (main_beam.side_width + cross_beam.side_width * abs(cos(angle))) / sin(angle)) / 2", "From the middle of main_beam to the line it turns about")
    _parameter(design, "floor_angle", "15", "How much the floor slopes, away from that line", "angle").update(min="0", max="30")
    _parameter(design, "floor_depth", "(main_beam.side_depth + cross_beam.side_depth) / 4", "How deep the floor lies in the middle")
    for name, expression, description in (
        ("half", "main_beam.side_width / 2 / sin(angle)", "Half of main_beam, along cross_beam"),
        ("rise", "tan(floor_angle)", "How much the floor rises per mm"),
        ("near_y", "half * rise - floor_depth", "The floor's end under the hook"),
        ("far_p", "(rotation_radius + floor_depth * rise) / (1 + rise ** 2)", "For the floor's other end"),
        # an arrow's outer wall touches that edge in one point, and the geometry kernel can't cut there: just past it
        ("reach", "rotation_radius + half + 0.1" if chevron else "rotation_radius + half", "From that line to main_beam's far edge"),
        ("far_q", "(rotation_radius ** 2 + floor_depth ** 2 - reach ** 2) / (1 + rise ** 2)", "For the floor's other end"),
        ("far_x", "far_p - sqrt(max(0, far_p ** 2 - far_q))", "The floor's other end: from there it swings up to main_beam's top edge"),
        ("far_y", "far_x * rise - floor_depth", "The floor's other end, how deep"),
        ("near_up", "rise + (floor_depth - rotation_radius * rise) / reach", "At a slant: how the floor's end under the hook rises"),
    ):
        _parameter(design, name, expression, description, "number")["exposed"] = False
    far = far_wall = "far_x, far_y, (rotation_radius - far_x) / reach, -far_y / reach"
    near = near_wall = "half, near_y, 1, near_up"
    if chevron:
        at_radius = "far_p - sqrt(max(0, far_p ** 2 - (rotation_radius ** 2 + floor_depth ** 2 - ({}) ** 2) / (1 + rise ** 2)))"
        for name, expression, description in (
            ("lean", "tan(tool_angle) * cross_beam.side_width / 2", "How far the walls lean from the middle of cross_beam to its sides"),
            ("near_x", at_radius.format("sqrt((rotation_radius - half) ** 2 + near_y ** 2) + lean"), "The floor's end under the hook, in the middle of cross_beam"),
            ("near_out", "(half - near_x) / (cross_beam.side_width / 2)", "How it moves for each mm away from the middle"),
            ("far_out", f"({at_radius.format('reach - lean')} - far_x) / (cross_beam.side_width / 2)", "How the floor's other end moves for each mm away from the middle"),
        ):
            _parameter(design, name, expression, description, "number")["exposed"] = False
        near = "near_x, near_x * rise - floor_depth, 1, near_up"
        far_wall, near_wall = f"{far}, far_out, far_out * rise", f"{near}, near_out, near_out * rise"
    centre = "(rotation_radius, 0)"
    # an arrow has a front and a back half
    halves = ((", front", "front"), (", back", "back")) if chevron else (("", ""),)
    depth = "cross_beam.side_width / 2" if chevron else "cross_beam.side_width"
    for label, half in halves:
        _step(design, "contour", f"Way in{label}", beam="cross_beam", side=half or "front", depth=depth, swept=f"({far_wall}), ({near_wall}), {centre}")
    _step(design, "room", "Floor", beam="main_beam", other="cross_beam", side="ref", floor=f"({far}), ({near})")
    for label, half in halves:
        _step(design, "surface", f"Hook wall{label}", beam="main_beam", side="opp", swept=f"({near_wall}), {centre}", half=half)
    for label, half in halves:
        _step(design, "surface", f"Outer wall{label}", beam="main_beam", side="ref", swept=f"({far_wall}), {centre}", half=half)
    return design


def rotational_chevron():
    """The rotational lap with walls for a dovetail cutter."""
    return rotational_lap(chevron=True)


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
    "x_half_lap": ("X half lap", "Two beams cross, each lapped half deep", x_half_lap),
}

#: Not offered any more, since compas_timber has a `RotationalLapJoint`: what shows that joints made from them still open
RETIRED = {"rotational_lap": rotational_lap, "rotational_chevron": rotational_chevron}


#: What a template opens on, where the first Stock Fixture of its topology won't do: key -> (name, beams).
#: This one needs a slant. The beams cross 2 mm off their middles, so that each has a nearer end.
BEAMS = {
    "multi_step_lap": (
        "45°, 80 × 80",
        [
            BeamSpec(Line(Point(-211.4, -211.4, 0), Point(212.8, 212.8, 0)), 80, 80),
            BeamSpec(Line(Point(-299, 0, 0), Point(301, 0, 0)), 80, 80),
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


def lap(joint, cut_plane_bias=None, flip_lap_side=False):
    """compas_timber's `LLapJoint`, `TLapJoint` or `XLapJoint` as steps, its processings in the order it makes them.

    Both laps go down to one plane, `lap_floor`. `flip_lap_side` cuts each from its own outer side, not the other's.
    """
    base, bias = LIBRARY[joint], setting(joint, "cut_plane_bias")
    design = _design(f"My{joint}", base.help, base.topology)
    _parameter(design, bias.name, str(bias.default if cut_plane_bias is None else cut_plane_bias), bias.help, bias.kind).update(min=str(bias.low), max=str(bias.high))
    ending = {"L": ("main_beam", "cross_beam"), "T": ("main_beam",), "X": ()}[base.topology]
    far_side = {"main_beam": "cross_beam.opp", "cross_beam": "main_beam.opp"}

    def in_words(role):
        return role.replace("_", " ")

    def lap_in(role):
        other = next(one for one in design["roles"] if one != role)
        one, two = closing_sides(base.topology)
        planes = {"floor": "@lap_floor", "start": f"{role if flip_lap_side else other}.outer", "wall_a": f"{other}.{one}", "wall_b": f"{other}.{two}"}
        _step(design, "lap", f"Lap in {in_words(role)}", beam=role, depth="", plane="", width="", **planes)

    def cut(role):
        _step(design, "cut", f"Cut {in_words(role)}", beam=role, plane=far_side[role])

    for role in ending:
        _step(design, "extend", f"Extend {in_words(role)}", beam=role, plane=far_side[role])
    _step(design, "distance", "Overlap", name="overlap", start="main_beam.outer", end="cross_beam.outer")
    _step(design, "move", "Lap floor", name="lap_floor", base="main_beam.outer", distance=f"overlap * {bias.name}")
    if base.topology == "T":
        lap_in("cross_beam")
        lap_in("main_beam")
        cut("main_beam")
        return design
    for role in design["roles"]:
        if role in ending:
            cut(role)
        lap_in(role)
    return design


#: compas_timber's joints that open into steps of their own: name -> the function making them, from the joint's settings
OPENED = dict.fromkeys(("LLapJoint", "TLapJoint", "XLapJoint"), lap)


def opened(design: dict) -> dict:
    """What one's own joint starts as, from an existing one: its steps, to change; or the joint itself, to add to."""
    base = base_of(design)
    if base is None or base.joint not in OPENED or design["steps"]:
        return design
    made = OPENED[base.joint](base.joint, **design["base"].get("values", {}))
    for old, new in zip(list(made["roles"]), design["roles"]):
        rename_role(made, old, new)
    return made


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
