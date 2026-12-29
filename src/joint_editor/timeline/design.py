"""A joint's design: its setup, parameters and timeline of steps. The beams it is tried on are the Fixture's (ADR-0023).

A design is plain data (``to_data``/``from_data``): it is what the designer edits, what the
generated file embeds, and what reopens it. `check` says which parameters and steps can be
used, and why the others can't, so the code is only generated from the parts that work.

The kinds of step and their fields are in `joint_editor.timeline.catalogue`.
"""
from __future__ import annotations

import copy
import re

from joint_editor.timeline.catalogue import AGAINST_NORMAL
from joint_editor.timeline.catalogue import ANCHOR_KINDS
from joint_editor.timeline.catalogue import AXIS
from joint_editor.timeline.catalogue import BEAM_POINTS
from joint_editor.timeline.catalogue import CATEGORIES
from joint_editor.timeline.catalogue import EXTENSION_KINDS
from joint_editor.timeline.catalogue import FEATURE_KINDS
from joint_editor.timeline.catalogue import JOINT
from joint_editor.timeline.catalogue import LONG_SIDES
from joint_editor.timeline.catalogue import NEAREST
from joint_editor.timeline.catalogue import OWN_NORMAL
from joint_editor.timeline.catalogue import PAIR_KINDS
from joint_editor.timeline.catalogue import REFERENCE_KINDS
from joint_editor.timeline.catalogue import REFERENCE_TYPES
from joint_editor.timeline.catalogue import SIDES
from joint_editor.timeline.catalogue import STEP_KINDS
from joint_editor.timeline.catalogue import WORLD_DIRECTIONS
from joint_editor.timeline.catalogue import Field
from joint_editor.timeline.catalogue import DOWN_TO
from joint_editor.timeline.catalogue import FITS
from joint_editor.timeline.catalogue import THERE
from joint_editor.timeline.catalogue import closing_sides
from joint_editor.timeline.catalogue import makes
from joint_editor.timeline.catalogue import relative
from joint_editor.timeline.expressions import ANGLE
from joint_editor.timeline.expressions import RESERVED
from joint_editor.timeline.expressions import Expression
from joint_editor.timeline.expressions import ExpressionError
from joint_editor.timeline.expressions import is_identifier
from joint_editor.timeline.library import LIBRARY

#: The design format's version, kept in every file
VERSION = 2

#: So many beams, and each has only one other: its sides are relative to that one
PAIR = 2

#: The topologies a design can be made for: key -> (label, compas_timber name, beams: (min, max))
TOPOLOGIES = {
    "L": ("L: the ends of both beams meet", "TOPO_L", (2, 2)),
    "T": ("T: the end of one beam meets the side of the other", "TOPO_T", (2, 2)),
    "X": ("X: the beams cross", "TOPO_X", (2, 2)),
    "Y": ("Y: three or more beams meet at their ends", "TOPO_Y", (3, None)),
    "K": ("K: three or more beams, one or more meeting another's side", "TOPO_K", (3, None)),
}

#: Kinds of parameter: kind -> label
PARAMETER_KINDS = {"length": "Length", "angle": "Angle (°)", "number": "Number", "bool": "Yes/No"}


def default_design() -> dict:
    """A new design: a T joint between two beams, no parameters, no steps."""
    return {
        "version": VERSION,
        "face_to_face": True,  # in X, the first beam's side is the one opposite the second's
        "name": "MyJoint",
        "description": "",
        "topology": "T",
        "roles": ["main_beam", "cross_beam"],
        "beams": [{"faces": "cross_beam"}, {"faces": "main_beam"}],
        "parameters": [],
        "steps": [],
        "marker": None,
    }


def default_faces(roles, index):
    """The beam a beam's reference side faces, unless chosen: the second faces the first, the
    others the second (in a T or K, the beam the others meet)."""
    return roles[0] if index == 1 else roles[1]


def beam_met(design, beam):
    """The beam a new step on `beam` starts from: one whose reference side faces it, so that this side crosses it."""
    roles = design["roles"]
    facing = (role for role, spec in zip(roles, design["beams"], strict=True) if spec["faces"] == beam)
    return next(facing, default_faces(roles, roles.index(beam)))


def seen_from(design, role, side, other):
    """The key of a long side of `role`, relative to `other`: ``"ref>post"``, or ``"ref"`` if that is the beam it faces."""
    faces = design["beams"][design["roles"].index(role)]["faces"]
    return side if other in (None, faces, role) else f"{side}>{other}"


def between(design, fields, kind, beam, other):
    """`fields` with the sides of `beam` relative to `other`, and those of the others relative to `beam`."""
    if len(design["roles"]) == PAIR or beam not in design["roles"]:
        return fields
    types = {field.key: field.type for field in STEP_KINDS[kind]["fields"]}
    found = dict(fields)
    for key, value in fields.items():
        if types.get(key) == "side" and value in LONG_SIDES:
            found[key] = seen_from(design, beam, value, other)
        elif types.get(key) in REFERENCE_TYPES and (side_of(value) or ("", ""))[1] in LONG_SIDES:
            role, side = side_of(value)
            found[key] = f"{role}.{seen_from(design, role, side, other if role == beam else beam)}"
    return found


def new_beam(design) -> tuple:
    """A beam to add to `design`: ``(role, spec)``."""
    roles = design["roles"]
    count = len(roles) + 1
    while f"beam_{count}" in roles:
        count += 1
    return f"beam_{count}", {"faces": roles[1]}


def new_step(kind: str, design: dict, position=None, beam=None) -> dict:
    """A step of `kind`, to go at `position` in the timeline (the end by default), with its id
    and name unused in `design`, and values that make a working step to start from. A kind
    that works on a beam works on `beam`, if given."""
    if kind not in STEP_KINDS:
        raise ValueError(f"Unknown kind of step: {kind!r}")
    spec = STEP_KINDS[kind]
    ids = {step["id"] for step in design["steps"]}
    number = 1
    while f"s{number}" in ids:
        number += 1
    names = {step["fields"].get("name") for step in design["steps"]} | {p["name"] for p in design["parameters"]}
    prefix = {"plane": "plane", "point": "point"}.get(makes(kind), _ANCHOR_PREFIX.get(kind, kind))
    count = sum(1 for step in design["steps"] if step["kind"] == kind) + 1
    while f"{prefix}_{count}" in names:
        count += 1
    fields = {}
    for field in spec["fields"]:
        if field.type in ("name", "tag"):
            fields[field.key] = f"{prefix}_{count}"
        elif field.type == "roles":
            fields[field.key] = list(design["roles"])
        elif field.type == "bool":
            fields[field.key] = bool(field.default)
        else:
            fields[field.key] = field.default if field.default is not None else ""
    fields.update(_starting_values(kind, design, position, beam))
    if fields.get("beam") in design["roles"]:
        fields = between(design, fields, kind, fields["beam"], fields.get("other") or fields.get("into") or beam_met(design, fields["beam"]))
    return {
        "id": f"s{number}",
        "kind": kind,
        "label": f"{spec['label']} {count}",
        "fields": fields,
        "condition": "",
        "suppressed": False,
    }


#: What a new anchor's role starts as: face_1, axis_1, node_1
_ANCHOR_PREFIX = {"face_anchor": "face", "axis_anchor": "axis", "point_anchor": "node"}


def _made_from(plane, steps):
    """The beam's side a plane was made from, through the planes in between: ``(role, side)``, or a pair of None."""
    made = {f"@{step['fields'].get('name')}": step["fields"].get("base", "") for step in steps}
    for _ in steps:  # no longer a way back than there are steps, even if two name each other
        plane = made.get(plane, plane)
    return side_of(plane) or (None, None)


def _starting_values(kind, design, position, beam=None):
    """What a new step starts with: the usual case, from what is before it in the timeline.
    `a` is the first beam (in a T, the one whose end meets the other), `b` the second. For a
    chosen `beam` it is the usual case with that beam in its place, facing the other."""
    roles = design["roles"]
    a, b = roles[:2]
    steps = design["steps"][: len(design["steps"]) if position is None else position]
    if beam is None or (kind in PAIR_KINDS and design["topology"] == "T"):
        return _values_between(kind, design, steps, a, b)
    # a pocket has room for a beam that runs along its side, not for one that this beam ends on
    other = default_faces(roles, roles.index(beam)) if kind == "room" else beam_met(design, beam)
    usual = _values_between(kind, design, steps, a, b)
    if "beam" not in usual:
        return usual
    if usual["beam"] == b:
        return _values_between(kind, design, steps, other, beam)
    # Its own plane would cut the beam along its side, and so would one along both, as a lap's floor; the other beam's is what it meets.
    made = [(step, *_made_from(f"@{step['fields'].get('name')}", steps)) for step in steps]
    met = [step for step, role, side in made if role != beam and side != "outer"]
    return _values_between(kind, design, met, beam, other)


def _values_between(kind, design, steps, a, b):

    def made(what):
        return [f"@{step['fields']['name']}" for step in steps if makes(step["kind"]) == what and step["fields"].get("name")]

    planes, points = made("plane"), made("point")
    last_plane = planes[-1] if planes else f"{b}.ref"
    last_point = points[-1] if points else JOINT
    lengths = [p["name"] for p in design["parameters"] if p["kind"] == "length"]
    depth = lengths[0] if lengths else "20"
    side = side_of(last_plane)
    axis_of_plane = f"{side[0]}.{AXIS}" if side else f"{a}.{AXIS}"
    point = f"min({ANGLE}, 180 - {ANGLE}) / 2"  # half of what is between the beams: a point both of whose faces cut across the beam
    starts = {
        "plane": {"base": f"{b}.ref"},
        "move": {"base": last_plane, "distance": depth if lengths else "0"},
        "rotate": {"base": last_plane, "axis": axis_of_plane},
        "plane_at": {"point": last_point, "normal": f"{a}.{AXIS}"},
        "plane_3p": {"a": f"{a}.joint_point", "b": f"{a}.far_point", "c": f"{b}.far_point"},
        "halfway": {"a": f"{a}.{AXIS}", "b": f"{b}.{AXIS}"},
        "point": {"along": f"{a}.{AXIS}"},
        "intersection": {"through": f"{a}.far_point", "along": f"{a}.{AXIS}", "plane": f"{b}.ref"},
        "project": {"point": last_point, "plane": last_plane},
        "distance": {"start": f"{b}.ref", "end": f"{b}.opp"},
        "angle": {"a": f"{a}.{AXIS}", "b": f"{b}.{AXIS}"},
        "extend": {"beam": a, "plane": last_plane},
        "extend_by": {"beam": a, "length": depth},
        "cut": {"beam": a, "plane": last_plane},
        "double_cut": {"beam": a, "plane_a": f"{b}.ref", "plane_b": f"{b}.ref", "reach": f"{b}.side_depth / 3", "turn_a": point, "turn_b": f"-{point}"},
        "lap": {"beam": b, "plane": f"{a}.ref", "width": f"{a}.side_depth", "depth": depth},
        "room": {"beam": b, "other": a, "side": "ref", "depth": f"{b}.side_depth / 2"},
        "slot": {"beam": a, "plane": f"{a}.ref", "offset": f"{a}.side_depth / 2", "depth": f"{b}.side_depth", "thickness": "20"},
        "drilling": {"beam": b, "through": JOINT, "along": f"{b}.front", "length": f"{b}.side_width + 40", "diameter": "16"},
        "face_anchor": {"plane": f"{b}.front", "center": JOINT, "xaxis": f"{b}.{AXIS}"},
        "axis_anchor": {"through": JOINT, "along": f"{a}.{AXIS}", "surface": f"{b}.opp", "xaxis": f"{b}.{AXIS}"},
        "point_anchor": {"point": JOINT},
        "tenon": {"beam": a, "into": b, "plane": f"{b}.ref", "length": f"{a}.side_depth / 2", "width": f"{a}.side_width / 3", "height": f"{b}.side_depth / 2", "lengthen": True},
        "mortise": {"beam": b, "side": "ref", "length": f"{a}.side_depth / 2", "width": f"{a}.side_width / 3", "depth": f"{b}.side_depth / 2", "shape": "round"},
        "dovetail": {"beam": a, "into": b, "plane": f"{b}.ref", "length": f"{a}.width", "width": f"{a}.width / 3", "height": f"{b}.side_depth / 3"},
        "dovetail_mortise": {"beam": b, "side": "ref", "length": f"{a}.width", "width": f"{a}.width / 3", "depth": f"{b}.side_depth / 3", "cone_angle": "10", "flank_angle": "15", "radius": "10"},
        "single_step": {"beam": a, "plane": f"{b}.ref", "depth": f"{b}.side_depth / 4", "heel_depth": f"{b}.side_depth / 4"},
        "notch": {"beam": b, "side": "ref", "shape": "step", "depth": f"{b}.side_depth / 4", "heel_depth": f"{b}.side_depth / 4", "tenon": "0"},
        "step_joint": {"beam": a, "into": b, "depth": f"{b}.side_depth / 4", "heel_depth": f"{b}.side_depth / 4"},
        "birdsmouth": {"beam": b, "depth": f"{b}.side_depth / 3", "lean_a": f"90 - {point}", "lean_b": f"90 - {point}"},
        "ridge_lap": {"beam": a, "into": b},
        "scarf": {"beam": a, "length": f"{a}.side_depth * 3", "depth": f"{a}.side_depth / 4", "depth_far": f"{a}.side_depth / 4"},
        "contour": {"beam": b, "length": f"{a}.side_depth", "width": f"{b}.side_width / 2", "depth": f"{b}.side_depth / 3"},
        "surface": {"beam": b, "length": f"{a}.side_depth * 2", "depth": f"{b}.side_depth / 3"},
    }
    if kind in FITS:  # the last one there is that goes in, or on its own
        named, fitted = FITS[kind]
        there = [step["id"] for step in steps if step["kind"] == fitted and step["fields"]["beam"] != b]
        return {"beam": b, named: there[-1]} if there else starts[kind]
    for alone, both in (("single_tenon", "tenon"), ("single_dovetail", "dovetail")):
        starts[alone] = {key: value for key, value in starts[both].items() if key != "into"}
    # A slot's plane has to look the right way for Slot.from_plane_and_beam: for the first beam that is the far side.
    if a == design["roles"][0]:
        starts["slot"]["plane"] = f"{a}.opp"
    if design["topology"] == "X":
        # The reference sides face each other here, so it is the front and back sides that close the other beam's width.
        starts["lap"] = {"beam": b, "side": "ref", "plane": f"{a}.front" if b != design["roles"][0] else f"{a}.back", "width": f"{a}.side_width", "depth": depth if lengths else f"{b}.side_depth / 2"}
    return starts.get(kind, {})


def lap_between(design, fields) -> dict:
    """The beam a lap down to a plane is as wide as, and its two walls: those chosen, or else the sides of that beam that
    this one runs between, as in compas_timber's lap joints."""
    beam = fields["beam"]
    other = fields.get("other") or next(role for role in design["roles"] if role != beam)
    walls = zip(("wall_a", "wall_b"), closing_sides(design["topology"]), strict=True)
    return {"other": other, **{key: fields.get(key) or f"{other}.{seen_from(design, other, side, beam)}" for key, side in walls}}


def what_it_fits(step, steps):
    """The step of `steps` that a mortise or notch fits, or None: it is on its own, or something else."""
    key, _ = FITS.get(step["kind"], ("", ""))
    return next((one for one in steps if one["id"] == step["fields"].get(key)), None) if step["fields"].get(key) else None


def own_fields(kind) -> list:
    """The fields of a mortise or notch that come from what it fits, unless they are its own."""
    named = FITS[kind][0]
    return [field for field in STEP_KINDS[kind]["fields"] if field.found and field.key != named]


def fitting(design, step, other: str) -> dict:
    """The fields of the mortise or notch `step` where it comes to fit the step `other` (its id), or, without one, to be
    on its own: with the same sizes."""
    named, fields = FITS[step["kind"]][0], own_fields(step["kind"])
    if other:
        return {named: other, **{field.key: "" for field in fields}}
    before = what_it_fits(step, design["steps"])
    there = before["fields"] if before else {}
    beam = step["fields"]["beam"]
    usual = new_step(step["kind"], {**design, "steps": []}, 0, beam)["fields"]
    if before:
        usual["side"] = seen_from(design, beam, "ref", there["beam"])
    sizes = {}
    for field in fields:
        its = there.get(THERE.get(f"{step['kind']}.{field.key}", field.key), "") if field.section == "Size" else ""
        sizes[field.key] = step["fields"].get(field.key) or its or usual[field.key]
    return {named: "", **sizes}


def goes_down_to(step) -> str:
    """The plane a lap or pocket goes down to, or "": it has a depth, or is something else."""
    return step["fields"].get(DOWN_TO.get(step["kind"])) or ""


def lap_down_to(design, step, floor, steps) -> dict:
    """The fields of the lap or pocket `step` down to the plane `floor`, after `steps`: the half that one there leaves, on
    the other side of the same plane, or else what the plane's normal points to."""
    beam, key = step["fields"]["beam"], DOWN_TO[step["kind"]]
    replaced = next(field.instead_of for field in STEP_KINDS[step["kind"]]["fields"] if field.key == key)
    empty = {**dict.fromkeys((*replaced, "start", "wall_a", "wall_b"), ""), "side": "ref", key: floor}
    half = lap_left_open(design, beam, steps, floor)
    if half is None:
        return {**empty, "other": step["fields"].get("other") or _lapped_with(design, beam, floor, steps), "way": "along"}
    fields, other = half["fields"], half["fields"]["beam"]
    found = {**empty, "other": other, "way": {"along": "opposite", "opposite": "along"}.get(fields.get("way"), "")}
    if not found["way"]:  # drawn between the beams' outer sides, not from the plane: the two beams change places
        names = {beam: other, other: beam}
        found["start"] = re.sub(r"^\w+", lambda role: names.get(role[0], role[0]), fields["start"])
    return found


def lap_left_open(design, beam, steps, floor=None):
    """The lap or pocket in `steps` (down to `floor`, if given) that `beam` goes into and has none for yet, or None."""
    laps = [step for step in steps if goes_down_to(step) and floor in (None, goes_down_to(step))]
    own = {goes_down_to(step) for step in laps if step["fields"]["beam"] == beam}
    return next((step for step in laps if goes_down_to(step) not in own and lap_between(design, step["fields"])["other"] == beam), None)


def _lapped_with(design, beam, floor, steps) -> str:
    """The beam a first lap in `beam` is most likely with. Its floor lies between the two: it faces neither."""
    role, side = _made_from(floor, steps)
    others = [one for one in design["roles"] if one != beam]
    if role in others:
        return role
    key, faced = relative(side or "")
    if role != beam or key not in LONG_SIDES:
        return beam_met(design, beam)
    faced = faced or design["beams"][design["roles"].index(beam)]["faces"]
    if key in ("front", "back"):
        return faced
    return next((one for one in others if one != faced), faced)


def new_parameter(design: dict, kind="length") -> dict:
    """A parameter with a name unused in `design`."""
    names = {p["name"] for p in design["parameters"]} | {step["fields"].get("name") for step in design["steps"]}
    count = len(design["parameters"]) + 1
    while f"param_{count}" in names:
        count += 1
    value = {"length": "10", "angle": "0", "number": "1", "bool": "False"}[kind]
    return {"name": f"param_{count}", "expression": value, "kind": kind, "exposed": True, "description": "", "min": "", "max": ""}


def parameter_range(parameter) -> tuple:
    """A parameter's range, ``(min, max)``: numbers, or None where it has none. Raises
    ExpressionError if one isn't a number, or the minimum is above the maximum."""
    bounds = []
    for key, word in (("min", "minimum"), ("max", "maximum")):
        text = str(parameter.get(key) or "").strip()
        if not text:
            bounds.append(None)
            continue
        try:
            bounds.append(float(text))
        except ValueError:
            raise ExpressionError(f"The {word} must be a number, not {text!r}") from None
    low, high = bounds
    if low is not None and high is not None and low > high:
        raise ExpressionError(f"The minimum ({low:g}) is above the maximum ({high:g})")
    return low, high


def out_of_range(value, low, high):
    """Why `value` is outside ``[low, high]`` (either may be None), or None."""
    if low is not None and value < low:
        return f"{value:g} is below its minimum, {low:g}"
    if high is not None and value > high:
        return f"{value:g} is above its maximum, {high:g}"
    return None


def base_of(design: dict):
    """The joint of compas_timber the design starts from (a `library.Existing`), or None."""
    base = design.get("base")
    return LIBRARY.get(base["joint"]) if base else None


def normalized(data: dict) -> dict:
    """A copy of a design read from a file or the browser, with what is missing filled in."""
    design = default_design()
    design.update(copy.deepcopy(data))
    design["version"] = VERSION
    design["face_to_face"] = bool(data.get("face_to_face"))  # a file from before this keeps its sides, and its code
    for index, beam in enumerate(design["beams"]):
        if beam.get("faces") not in design["roles"] or beam.get("faces") == design["roles"][index]:
            beam["faces"] = default_faces(design["roles"], index)
    for parameter in design["parameters"]:
        parameter.setdefault("kind", "length")
        parameter.setdefault("exposed", True)
        parameter.setdefault("description", "")
        parameter.setdefault("min", "")
        parameter.setdefault("max", "")
    for step in design["steps"]:
        step.setdefault("label", STEP_KINDS.get(step["kind"], {}).get("label", step["kind"]))
        step.setdefault("condition", "")
        step.setdefault("suppressed", False)
        step.setdefault("fields", {})
        for field in STEP_KINDS.get(step["kind"], {}).get("fields", []):
            if field.key not in step["fields"] and field.default is not None:
                step["fields"][field.key] = field.default  # a field newer than the file
    return design


def class_name_error(name: str):
    """Why `name` can't be the joint's class name, or None."""
    if not is_identifier(name):
        return "The joint's name must be a Python name, e.g. NotchedTButtJoint"
    if not re.match(r"[A-Z]", name):
        return "Start the joint's name with a capital letter, e.g. NotchedTButtJoint"
    return None


def side_of(ref: str):
    """``(role, key)`` of a reference that names a beam (``"cross_beam.ref"``,
    ``"main_beam.axis"``), or None (``"@name"``, ``"joint"``, ``"normal"``, ``"world.x"``)."""
    if not ref or ref.startswith(("@", "world.")) or "." not in ref:
        return None
    role, _, key = ref.partition(".")
    return role, key


def topology_count_error(topology, count):
    """Why `count` beams can't make a `topology` joint, or None."""
    low, high = TOPOLOGIES[topology][2]
    if count < low:
        return f"A {topology} joint needs at least {low} beams: add one, or choose L, T or X"
    if high is not None and count > high:
        return f"A {topology} joint is between {high} beams: remove one, or choose Y or K"
    return None


class Checked:
    """What `check` found: the usable parameters and steps, and the problems.

    Attributes
    ----------
    parameters : dict
        Usable parameters: name -> (parameter, Expression).
    steps : list of (step, {field key: Expression})
        Usable steps, in timeline order (not suppressed, before the marker).
    outputs : dict
        What the usable steps make: name -> "plane", "point" or "number".
    errors : dict
        ``"param:<name>"`` or a step id -> message.
    skipped : set
        Step ids left out: suppressed, or after the marker.
    """

    def __init__(self):
        self.parameters = {}
        self.steps = []
        self.outputs = {}
        self.errors = {}
        self.skipped = set()
        self.design_errors = []
        self.made_by_steps = set()  # every name a step of the design makes, usable or not

    @property
    def planes(self) -> dict:
        """Usable planes: name -> step."""
        return {step["fields"]["name"]: step for step, _ in self.steps if makes(step["kind"]) == "plane"}

    def numbers(self) -> list:
        """The names of the usable measurements."""
        return [name for name, what in self.outputs.items() if what == "number"]

    def uses_angle(self) -> bool:
        expressions = [expression for _, expression in self.parameters.values()]
        expressions += [expression for _, fields in self.steps for expression in fields.values()]
        return any(expression.uses_angle for expression in expressions)


def check(design: dict, until_marker=True) -> Checked:
    """Checks a design: which parameters and steps can go into the code.

    A parameter or step is left out with a message if it is wrong itself or uses something
    left out, so one mistake doesn't stop the rest of the joint from previewing.

    Parameters
    ----------
    until_marker : bool
        Leave out the steps after the timeline's marker (the preview), or not (the saved file).
    """
    result = Checked()
    roles = list(design["roles"])
    if design.get("base") and base_of(design) is None:
        result.design_errors.append(f"There is no joint {design['base']['joint']!r} to start from")
    name_error = class_name_error(design["name"])
    if name_error:
        result.design_errors.append(name_error)
    if design["topology"] not in TOPOLOGIES:
        result.design_errors.append(f"Unknown topology {design['topology']!r}")
    else:
        count_error = topology_count_error(design["topology"], len(roles))
        if count_error:
            result.design_errors.append(count_error)
    if len(roles) < 2 or len(set(roles)) != len(roles) or not all(is_identifier(role) for role in roles):
        result.design_errors.append("Each beam needs its own role name (a Python name)")
    for index, beam in enumerate(design["beams"]):
        if beam.get("faces") not in roles or beam.get("faces") == roles[index]:
            result.design_errors.append(f"{roles[index]} must face another beam")
    result.made_by_steps = {step["fields"].get("name") for step in design["steps"] if makes(step["kind"])}

    # Parameters, in dependency order: one may use any other, but not in a cycle
    names = [p["name"] for p in design["parameters"]]
    pending = {}
    for parameter in design["parameters"]:
        key = f"param:{parameter['name']}"
        name = parameter["name"]
        if not is_identifier(name):
            result.errors[key] = "Not a Python name"
        elif name in RESERVED or name in roles:
            result.errors[key] = f"{name!r} is taken"
        elif names.count(name) > 1:
            result.errors[key] = "Two parameters have this name"
        else:
            try:
                expression = Expression(parameter["expression"], roles, names)
                low, high = parameter_range(parameter) if parameter["kind"] in ("length", "angle", "number") else (None, None)
                literal = expression.literal
                if isinstance(literal, (int, float)) and not isinstance(literal, bool):
                    problem = out_of_range(literal, low, high)
                    if problem:
                        raise ExpressionError(problem)
                pending[name] = (parameter, expression)
            except ExpressionError as error:
                message = str(error)
                if _unknown(message) in result.made_by_steps:
                    message = f"Uses {_unknown(message)!r}, which a step measures: parameters can't use steps' results"
                result.errors[key] = message
    while pending:
        progressed = False
        for name, (parameter, expression) in list(pending.items()):
            missing = [used for used in expression.parameters if used not in result.parameters]
            broken = [used for used in missing if used not in pending]
            if broken:
                result.errors[f"param:{name}"] = f"Uses {broken[0]!r}, which has a problem"
                del pending[name]
                progressed = True
            elif not missing:
                result.parameters[name] = (parameter, expression)
                del pending[name]
                progressed = True
        if not progressed:  # what is left uses itself, in a cycle
            for name in pending:
                result.errors[f"param:{name}"] = "Uses itself, through other parameters"
            break

    # Steps, in timeline order: a step may use what the steps before it made
    marker = design.get("marker")
    taken = set(names) | set(roles) | RESERVED
    anchor_roles = set()
    for index, step in enumerate(design["steps"]):
        if step.get("suppressed") or (until_marker and marker is not None and index >= marker):
            result.skipped.add(step["id"])
            continue
        try:
            fields = _check_step(step, roles, result, taken)
        except ExpressionError as error:
            result.errors[step["id"]] = str(error)
            continue
        if makes(step["kind"]):
            taken.add(step["fields"]["name"])
            result.outputs[step["fields"]["name"]] = makes(step["kind"])
        if step["kind"] in ANCHOR_KINDS:
            role = step["fields"]["anchor_role"]
            if role in anchor_roles:
                result.errors[step["id"]] = f"Role: another anchor is {role!r}; fasteners pick anchors by role"
                continue
            anchor_roles.add(role)
        result.steps.append((step, fields))
    return result


def _check_step(step, roles, result, taken):
    kind = step["kind"]
    if kind not in STEP_KINDS:
        raise ExpressionError(f"Unknown kind of step {kind!r}")
    values = step["fields"]
    expressions = {}
    names = list(result.parameters) + result.numbers()
    replaced = {key for field in STEP_KINDS[kind]["fields"] if values.get(field.key) for key in field.instead_of}
    for field in STEP_KINDS[kind]["fields"]:
        key, label, type_ = field.key, field.label, field.type
        value = values.get(key, field.default)  # a design older than the field has its default
        if value == "" and (field.instead_of or field.found or key in replaced or (field.only_with and not values.get(field.only_with))):
            continue  # it is drawn another way, or found from the other fields
        if type_ == "name":
            if not value or not is_identifier(value):
                raise ExpressionError(f"{label}: must be a Python name, e.g. butt_plane")
            if value in taken:
                raise ExpressionError(f"{label}: {value!r} is taken")
        elif type_ == "role":
            if value not in roles:
                raise ExpressionError(f"{label}: choose a beam")
        elif type_ == "tag":
            if not isinstance(value, str) or not is_identifier(value):
                raise ExpressionError(f"{label}: a name like front_face")
        elif type_ == "roles":
            if not isinstance(value, list) or not value:
                raise ExpressionError(f"{label}: choose one beam or more")
            unknown = [role for role in value if role not in roles]
            if unknown:
                raise ExpressionError(f"{label}: there is no beam {unknown[0]!r}")
        elif type_ == "tenon":
            its, fitted = STEP_KINDS[kind]["label"].lower(), FITS[kind][1]
            there, name = {step["id"]: step["fields"]["beam"] for step, _ in result.steps if step["kind"] == fitted}, STEP_KINDS[fitted]["label"].lower()
            if there.get(value) == values["beam"]:
                raise ExpressionError(f"The {name} is on {values['beam']} itself: its {its} goes in another beam")
            if value not in there:
                raise ExpressionError(f"{label}: choose a {name} made before this step, or on its own")
        elif type_ == "side":
            side, other = relative(value or "")
            if side not in LONG_SIDES:
                raise ExpressionError(f"{label}: choose a side")
            _check_relative(values["beam"], other, label, roles)
        elif type_ in REFERENCE_TYPES:
            check_reference(value, type_, label, roles, result.outputs)
        elif type_ == "expression":
            try:
                expressions[key] = Expression(value, roles, names)
            except ExpressionError as error:
                raise ExpressionError(f"{label}: {_unusable(error, result)}") from None
        elif type_ == "corners":
            if str(value or "").strip():
                try:
                    expressions[key] = Expression(value, roles, names, corners=field.count)
                except ExpressionError as error:
                    raise ExpressionError(f"{label}: {_unusable(error, result)}") from None
        elif type_ == "choice" and value not in dict(field.options):
            raise ExpressionError(f"{label}: choose one of {', '.join(dict(field.options))}")
    _check_kind(kind, values)
    condition = (step.get("condition") or "").strip()
    if condition:
        try:
            expressions["condition"] = Expression(condition, roles, names)
        except ExpressionError as error:
            raise ExpressionError(f"Only if: {_unusable(error, result)}") from None
    return expressions


def runs_along(plane, beam) -> bool:
    """Whether `plane` is one of the four long sides of `beam` itself, or an outer side: they never cross it."""
    role, side = side_of(plane or "") or (None, "")
    side, _ = relative(side)
    return side == "outer" or (role == beam and side in LONG_SIDES)


def _check_kind(kind, values):
    """What a kind of step needs besides each field being right."""
    if kind == "double_cut" and values.get("plane_a") == values.get("plane_b") and str(values.get("turn_a", "0")).strip() == str(values.get("turn_b", "0")).strip():
        raise ExpressionError("The two planes are the same: choose another one, or turn them differently")
    elif kind == "halfway" and values.get("a") == values.get("b"):
        raise ExpressionError("The two directions are the same: choose two different ones")
    elif kind == "plane_3p" and len({values.get("a"), values.get("b"), values.get("c")}) < 3:
        raise ExpressionError("Choose three different points")
    elif kind == "distance" and values.get("start") == values.get("end"):
        raise ExpressionError("Choose two different things to measure between")
    elif kind == "room" and values.get("beam") == values.get("other"):
        raise ExpressionError("The pocket makes room for another beam: choose two different ones")
    elif kind == "tenon" and values.get("beam") == values.get("into"):
        raise ExpressionError("The tenon and the mortise go on two different beams")
    elif kind in ("dovetail", "step_joint", "ridge_lap") and values.get("beam") == values.get("into"):
        raise ExpressionError("Choose two different beams")
    if kind in FITS and not values.get(FITS[kind][0]):
        for field in own_fields(kind):
            if field.section == "Size" and field.type == "expression" and not str(values.get(field.key) or "").strip():
                raise ExpressionError(f"{field.label}: it is on its own, so it needs a size")
    if kind in DOWN_TO:
        beside = values.get(DOWN_TO[kind])
        if beside and not values.get("way") and not (kind == "lap" and values.get("start")):
            raise ExpressionError("Take away: choose which side of the plane goes")
        if beside and values.get("other") == values["beam"]:
            raise ExpressionError("The lap is with another beam: choose two different ones")
        walls = (("wall_a", "First wall"), ("wall_b", "Second wall")) if beside else (("plane", "From plane"),) if kind == "lap" else ()
        for key, label in walls:
            if runs_along(values.get(key), values["beam"]):
                raise ExpressionError(f"The lap's edge has to cross {values['beam']}, and its own side runs along it: choose a side of the other beam for {label}")
    if kind in ("step_joint", "single_step", "notch") and values.get("shape") == "double" and str(values.get("tenon") or "0").strip() != "0":
        raise ExpressionError("A small tenon goes with one step or one heel, not with both")


def reference_type(value, outputs):
    """What a reference names: "plane", "point", "number", "axis" (a direction), "normal"
    (the moved plane's own), "nearest", or None if nothing."""
    if value in (OWN_NORMAL, AGAINST_NORMAL):
        return "normal"
    if value == NEAREST:
        return "nearest"
    if value == JOINT:
        return "point"
    if value in WORLD_DIRECTIONS:
        return "axis"
    if value.startswith("@"):
        return outputs.get(value[1:])
    side = side_of(value)
    if side is None:
        return None
    key, _ = relative(side[1])
    if key in SIDES:
        return "plane"
    if key in BEAM_POINTS:
        return "point"
    if key == AXIS:
        return "axis"
    return None


#: What each type of reference field accepts
ACCEPTS = {
    "plane": ("plane",),
    "point": ("point",),
    "pivot": ("point", "nearest"),
    "place": ("plane", "point"),
    "direction": ("axis", "plane", "normal"),  # a plane: its normal
    "axis": ("axis", "plane"),
}

_WANTED = {
    "plane": "a side or plane",
    "point": "a point",
    "pivot": "a point",
    "place": "a plane or point",
    "direction": "a direction",
    "axis": "a direction (a beam's axis, a world axis, or a side's or plane's normal)",
}


def _check_relative(role, other, label, roles):
    """Raises an ExpressionError if a side of `role` can't be relative to `other`."""
    if other is not None and (other not in roles or other == role):
        raise ExpressionError(f"{label}: choose the beam {role}'s side is relative to")


def check_reference(value, type_, label, roles, outputs):
    """Raises an ExpressionError if `value` can't be used in a reference field of `type_`."""
    if not value:
        raise ExpressionError(f"{label}: choose {_WANTED[type_]}")
    side = side_of(value)
    if side is not None and side[0] not in roles:
        raise ExpressionError(f"{label}: there is no beam {side[0]!r}")
    if side is not None:
        _check_relative(side[0], relative(side[1])[1], label, roles)
    if value.startswith("@") and value[1:] not in outputs:
        raise ExpressionError(f"{label}: {value[1:]!r} is not made before this step, or has a problem")
    found = reference_type(value, outputs)
    if found is None:
        raise ExpressionError(f"{label}: unknown {value!r}")
    if found not in ACCEPTS[type_]:
        if found == "normal":
            raise ExpressionError(f"{label}: a plane can't turn around its own normal; choose an axis")
        raise ExpressionError(f"{label}: {value} is a {'direction' if found == 'axis' else found}; choose {_WANTED[type_]}")


def _unknown(message):
    match = re.match(r"Unknown name '(\w+)'", message)
    return match.group(1) if match else None


def _unusable(error, result):
    """An expression's error, saying so when it names something that has a problem."""
    message = str(error)
    name = _unknown(message)
    if name and f"param:{name}" in result.errors:
        return f"uses {name!r}, which has a problem"
    if name and name in result.made_by_steps:
        return f"uses {name!r}, which is measured after this step, or has a problem"
    return message


def references(design: dict, step_id=None) -> list:
    """What a step's reference fields may name: ``[(value, label, type), ...]`` with type
    "plane", "point", "axis" or "number" - the joint, the beams' axes, axis ends and sides,
    and what the steps before it make (all of them if `step_id` is None)."""
    options = [(JOINT, "The joint (where the axes meet)", "point")]
    sides = {key: label for key, label in SIDES.items() if key != "outer" or len(design["roles"]) == 2}  # outer: away from the other one
    for role in design["roles"]:
        options.append((f"{role}.{AXIS}", f"{role}: Axis, toward the joint", "axis"))
        for key, label in BEAM_POINTS.items():
            options.append((f"{role}.{key}", f"{role}: {label}", "point"))
        for side, label in sides.items():
            options.append((f"{role}.{side}", f"{role}: {label}", "plane"))
        for other in design["roles"]:
            keys = [seen_from(design, role, side, other) for side in LONG_SIDES]
            options += [(f"{role}.{key}", f"{role}: {SIDES[relative(key)[0]]} to {other}", "plane") for key in keys if ">" in key]
    for step in design["steps"]:
        if step["id"] == step_id:
            break
        what = makes(step["kind"])
        if what and step["fields"].get("name"):
            options.append((f"@{step['fields']['name']}", step["label"], what))
    return options


def rename_references(design: dict, old: str, new: str):
    """After a step's result was renamed from `old` to `new`: the steps naming it follow, and
    the expressions using it (a measurement)."""
    pattern = re.compile(rf"(?<![\w.]){re.escape(old)}(?!\w)")
    for step in design["steps"]:
        step["condition"] = pattern.sub(new, step.get("condition", ""))
        for field in STEP_KINDS.get(step["kind"], {}).get("fields", []):
            value = step["fields"].get(field.key)
            if value == f"@{old}":
                step["fields"][field.key] = f"@{new}"
            elif field.type in ("expression", "corners") and isinstance(value, str):
                step["fields"][field.key] = pattern.sub(new, value)


def rename_parameter(design: dict, old: str, new: str):
    """After a parameter's name changed from `old` to `new`: the expressions using it follow."""
    pattern = re.compile(rf"(?<![\w.]){re.escape(old)}(?!\w)")

    def renamed(text):
        return pattern.sub(new, text) if isinstance(text, str) else text

    for parameter in design["parameters"]:
        parameter["expression"] = renamed(parameter["expression"])
    for step in design["steps"]:
        step["condition"] = renamed(step.get("condition", ""))
        for field in STEP_KINDS.get(step["kind"], {}).get("fields", []):
            if field.type in ("expression", "corners"):
                step["fields"][field.key] = renamed(step["fields"].get(field.key))


def rename_role(design: dict, old: str, new: str):
    """Renames a beam's role, in the roles and everywhere a step or expression names it."""
    design["roles"] = [new if role == old else role for role in design["roles"]]
    for beam in design["beams"]:
        if beam.get("faces") == old:
            beam["faces"] = new
    pattern = re.compile(rf"(?<![\w.]){re.escape(old)}(?=\.)")

    def renamed(text):
        return pattern.sub(new, text) if isinstance(text, str) else text

    def renamed_side(text):
        key, other = relative(text) if isinstance(text, str) else (text, None)
        return f"{key}>{new}" if other == old else text

    for parameter in design["parameters"]:
        parameter["expression"] = renamed(parameter["expression"])
    for step in design["steps"]:
        step["condition"] = renamed(step.get("condition", ""))
        for field in STEP_KINDS.get(step["kind"], {}).get("fields", []):
            value = step["fields"].get(field.key)
            if field.type == "role" and value == old:
                step["fields"][field.key] = new
            elif field.type == "roles" and isinstance(value, list):
                step["fields"][field.key] = [new if role == old else role for role in value]
            elif field.type in (*REFERENCE_TYPES, "side"):
                step["fields"][field.key] = renamed_side(renamed(value))
            elif field.type in ("expression", "corners"):
                step["fields"][field.key] = renamed(value)


def remove_role(design: dict, index: int) -> str:
    """Removes a beam; the beams facing it face their default instead. Returns its role."""
    if len(design["roles"]) <= 2:
        raise ValueError("A joint has at least two beams")
    role = design["roles"].pop(index)
    design["beams"].pop(index)
    for step in design["steps"]:
        for field in STEP_KINDS.get(step["kind"], {}).get("fields", []):
            value = step["fields"].get(field.key)
            if field.type == "roles" and isinstance(value, list) and role in value:
                step["fields"][field.key] = [other for other in value if other != role]
    for other, beam in enumerate(design["beams"]):
        if beam.get("faces") == role:
            beam["faces"] = default_faces(design["roles"], other)
    return role


def side_index(joint, role, side):
    """The index (0-5, as ``ref_sides``) of a beam's side in a running joint, or None."""
    try:
        beam = getattr(joint, role)
        if side in ("joint_end", "far_end"):
            end, _ = beam.endpoint_closest_to_point(joint.location)
            at_start = end == "start"
            return (4 if at_start else 5) if side == "joint_end" else (5 if at_start else 4)
        if side == "outer":
            from compas_timber.connections import LapJoint  # only a running joint gets here

            (other,) = [one for one in joint.elements if one is not beam]
            return LapJoint._get_beam_ref_side_index(beam, other, flip=True)
        side, other = relative(side)
        if other is None:
            base = getattr(joint, f"{role}_ref_side_index")
        else:
            from compas_timber.connections.utilities import beam_ref_side_incidence

            incidence = beam_ref_side_incidence(getattr(joint, other), beam, ignore_ends=True)
            base = min(incidence, key=incidence.get)
    except Exception:
        return None
    return (base + {"ref": 0, "front": 1, "opp": 2, "back": -1}[side]) % 4


__all__ = [
    "AGAINST_NORMAL",
    "ANGLE",
    "AXIS",
    "BEAM_POINTS",
    "CATEGORIES",
    "EXTENSION_KINDS",
    "FEATURE_KINDS",
    "JOINT",
    "LONG_SIDES",
    "NEAREST",
    "OWN_NORMAL",
    "PAIR",
    "PARAMETER_KINDS",
    "REFERENCE_KINDS",
    "SIDES",
    "STEP_KINDS",
    "TOPOLOGIES",
    "VERSION",
    "WORLD_DIRECTIONS",
    "Checked",
    "Field",
    "check",
    "default_design",
    "new_parameter",
    "new_step",
    "normalized",
    "out_of_range",
    "parameter_range",
    "references",
]
