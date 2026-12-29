"""The kinds of step a joint's timeline is made of, by category, and their fields.

A step is plain data: its kind, and a value for each field of that kind. The values that
name geometry ("references") are strings:

- a beam's side: ``"cross_beam.ref"``, ``"main_beam.joint_end"`` (see `SIDES`),
- a point of a beam's axis: ``"main_beam.joint_point"``, ``"main_beam.far_point"``,
- the joint's location: ``"joint"``,
- a beam's axis, as a direction toward the joint: ``"main_beam.axis"``,
- a world axis: ``"world.z"``,
- what an earlier step made (a plane, a point or a number): ``"@name"``.

Directions may also be a side's or a plane's normal (named as the side or plane), and for a
plane being moved, its own normal (``"normal"``, ``"-normal"``).
"""
from __future__ import annotations

from typing import NamedTuple

#: The categories of step, in the order they are offered: key -> (label, help)
CATEGORIES = {
    "geometry": ("Geometry", "Planes and points to build on: they change nothing by themselves."),
    "measure": ("Measure", "Numbers taken from the beams and the geometry; later steps use them by name."),
    "beams": ("Beams", "Changes to the beams' blanks, made before the processings."),
    "processing": ("Processings", "What is cut, milled and drilled: the BTLx processings."),
    "fasteners": (
        "Fastener anchors",
        "Where a fastener may attach. The joint publishes them (fastener_anchors); a fastener system - screws, dowels, a plate - binds to them.",
    ),
}

#: A beam's sides a reference can name: key -> label. The first four are its long sides,
#: relative to its reference side (compas_timber's ``<role>_ref_side_index``); the last two
#: are its end faces. The outer side is one of the long ones too: compas_timber's lap joints
#: tell it from how the beams cross, whichever way each was drawn, where front and back swap.
SIDES = {
    "ref": "Reference side",
    "front": "Front side",
    "opp": "Opposite side",
    "back": "Back side",
    "outer": "Outer side",
    "joint_end": "End at the joint",
    "far_end": "Far end",
}
LONG_SIDES = ("ref", "front", "opp", "back")


def relative(key):
    """A long side and the beam it is relative to: ``"ref>post"`` is ``("ref", "post")``. Without one, None: it is
    relative to the beam its own beam faces, the only other one where there are two."""
    side, _, other = key.partition(">")
    return side, other or None


def closing_sides(topology):
    """The two of a beam's sides that the other beam runs between: the walls of a lap or a pocket. In an X the reference
    sides face each other, in the others they face along the other beam."""
    return ("front", "back") if topology == "X" else ("ref", "opp")

#: The points of a beam's axis a reference can name: key -> label
BEAM_POINTS = {"joint_point": "Axis end at the joint", "far_point": "Axis far end"}

#: The joint's location (where the first two beams' axes meet), as a point reference
JOINT = "joint"
#: A rotation's pivot: the point of the plane nearest the joint
NEAREST = "nearest"
#: A beam's axis, toward the joint: ``"<role>.axis"``
AXIS = "axis"
#: A moved plane's own normal, and against it (into a beam, for a side)
OWN_NORMAL = "normal"
AGAINST_NORMAL = "-normal"
#: The world's axes
WORLD_DIRECTIONS = {"world.x": "World X", "world.y": "World Y", "world.z": "World Z"}


class Field(NamedTuple):
    """A field of a kind of step.

    Types:

    - ``name``: a Python name, the property the step makes,
    - ``role``: a beam,
    - ``side``: a long side of the step's beam,
    - ``plane``: a side, or a plane made before,
    - ``point``: the joint, a point of a beam's axis, or a point made before,
    - ``pivot``: a point, or `NEAREST`,
    - ``place``: a plane or a point,
    - ``direction``: an axis (as below), or the moved plane's own normal,
    - ``axis``: a beam's axis, a world axis, or a side's or plane's normal,
    - ``corners``: points, ``(x, y), (x, y), (x, y)``, `count` of them, each number an expression (a point can have four); or empty,
    - ``tenon``: the id of the tenon made before that it fits (see `FITS`), or empty: it is on its own,
    - ``expression``, ``bool``, ``choice`` (one of `options`).

    A field with `instead_of` is another way to draw the step, for the few joints that need it: the page shows it only
    where a joint uses it, and then not the fields it stands in for. One `only_with` another is shown where that one is.
    A `found` one may be left empty: the step then finds it from its other fields.
    """

    key: str
    label: str
    type: str
    default: object = None
    section: str = ""
    unit: str = ""
    help: str = ""
    options: tuple = ()
    count: int = 3
    instead_of: tuple = ()
    only_with: str = ""
    found: bool = False


#: The types of field that name geometry
REFERENCE_TYPES = ("plane", "point", "pivot", "place", "direction", "axis")

_KEEP = (("rest", "The rest of the beam, away from the joint"), ("normal", "As the planes' normals say"))


def _name(section="Result"):
    return Field("name", "Name in the code", "name", section=section, help="The property the joint gets; later steps use it by this name")


def _beside(plane):
    """Which side of the plane in the field `plane` goes, and the other planes of a lap or pocket drawn from it."""
    found = {"only_with": plane, "found": True}
    return (
        Field(
            "way",
            "Take away",
            "choice",
            "",
            section="Size",
            help="Which side of the plane goes: the one its normal (the arrow in the view) points to, or the opposite one",
            options=(("along", "↑ along normal"), ("opposite", "↓ opposite")),
            **found,
        ),
        Field("start", "Top", "plane", "", section="Six planes", help="All wood between this and the plane goes", **found),
        Field("wall_a", "First wall", "plane", "", section="Six planes", help="One edge of the lap", **found),
        Field("wall_b", "Second wall", "plane", "", section="Six planes", help="Its other edge, parallel to the first", **found),
    )


def _placed(*moves):
    """Where a mortise or notch is: from what it fits, moved, or on its own where the other beam comes to a side."""
    help_ = "On its own: from where the other beam comes in. With what it fits: from there"
    names = {
        "along": ("Along the beam", "mm", help_),
        "across": ("Across the beam", "mm", help_),
        "rotation": ("Turned", "°", "About its own middle"),
    }
    return (
        Field("side", "In side", "side", "", section="Place", found=True),
        *(Field(key, names[key][0], "expression", "", section="Place", unit=names[key][1], help=names[key][2], found=True) for key in moves),
    )


def _role():
    return Field("anchor_role", "Role", "tag", section="Anchor", help="What a fastener picks it by, e.g. front_face: fastener_anchors.with_role(...)")


def _beams():
    return Field("beams", "Beams it involves", "roles", section="Beams", help="A fastener bound here drills or recesses these beams")


#: The kinds of step: key -> label, category, help, the names of its `parts` where it is a processing in each of
#: two beams (in `beam`, then in `into`: two nodes that share their parameters), what it makes (None, "plane", "point",
#: "number"), its fields, and whether it is `hidden`: not in the add menu, while joints that have it still work
#: What a dovetail is made with: on its own card, and on the one with its mortise from before they were apart
_DOVETAIL = (
    Field("plane", "Shoulder", "plane", section="Where", help="Where the dovetail starts: usually the other beam's side"),
    Field("length", "Length", "expression", section="Size", unit="mm", help="How far it reaches down from the side it slides in from"),
    Field("width", "Width", "expression", section="Size", unit="mm", help="At its narrow end"),
    Field("height", "Goes in by", "expression", section="Size", unit="mm"),
    Field("cone_angle", "Narrows by", "expression", "10", section="More", unit="°", help="How much it narrows along its length"),
    Field("flank_angle", "Sides slope by", "expression", "15", section="More", unit="°", help="The angle of the dovetail cutter"),
    Field("offset", "Offset across", "expression", "0", section="More", unit="mm"),
    Field("rotation", "Rotation", "expression", "0", section="More", unit="°"),
    Field("radius", "Corner radius", "expression", "10", section="More", unit="mm"),
    Field("side", "Slides in from side", "side", "front", section="More"),
)

_STEP_SHAPES = (("step", "The front (step)"), ("heel", "The back (heel)"), ("tapered", "The back, tapered"), ("double", "Both"))
_STEP = (
    Field("shape", "Pushes at", "choice", "step", section="Size", options=_STEP_SHAPES),
    Field("depth", "Depth", "expression", section="Size", unit="mm", help="How deep the notch is"),
    Field("heel_depth", "Heel depth", "expression", section="More", unit="mm", help="Only where it pushes at both: how deep the heel is"),
    Field("tenon", "Small tenon", "expression", "0", section="More", unit="mm", help="How far a small tenon stands out, against slipping sideways; 0 for none"),
)


STEP_KINDS = {
    # ---- Geometry -------------------------------------------------------------------------
    "plane": {
        "label": "Plane on a side",
        "category": "geometry",
        "makes": "plane",
        "help": "A plane on a beam's side (or another plane): moved along its normal, tilted around the side's length, or flipped.",
        "fields": [
            _name(),
            Field("base", "Start from", "plane", section="Plane", help="A beam's side, or a plane made before this step"),
            Field("offset", "Move along its normal", "expression", "0", section="Move", unit="mm"),
            Field("tilt", "Tilt around the side's length", "expression", "0", section="Move", unit="°"),
            Field("flip", "Flip: its normal points the other way", "bool", False, section="Move"),
        ],
    },
    "move": {
        "label": "Move plane",
        "category": "geometry",
        "makes": "plane",
        "help": "A plane moved by a distance: along its normal (e.g. a mill depth into a side), a beam's axis, or any direction.",
        "fields": [
            Field("base", "Start from", "plane", section="Plane", help="A beam's side, or a plane made before this step"),
            Field("distance", "Move by", "expression", "0", section="Plane", unit="mm"),
            Field("along", "Direction", "direction", AGAINST_NORMAL, section="More", help="Which way it is moved; along a beam is toward the joint"),
            Field("flip", "Flip: it faces the other way", "bool", False, section="More"),
            _name("More"),
        ],
    },
    "rotate": {
        "label": "Rotate plane",
        "category": "geometry",
        "makes": "plane",
        "help": "A plane turned by an angle around an axis, through a point.",
        "fields": [
            _name(),
            Field("base", "Plane", "plane", section="Plane"),
            Field("angle", "Turn by", "expression", "0", section="Turn", unit="°"),
            Field("axis", "Around", "axis", section="Turn", help="A beam's axis points toward the joint; turning follows the right-hand rule"),
            Field("pivot", "Through", "pivot", NEAREST, section="Turn"),
            Field("flip", "Flip: its normal points the other way", "bool", False, section="Options"),
        ],
    },
    "plane_at": {
        "label": "Plane at a point",
        "category": "geometry",
        "makes": "plane",
        "help": "A plane through a point, facing a direction: e.g. square to a beam's axis, at a point along it.",
        "fields": [
            _name(),
            Field("point", "Through", "point", section="Plane"),
            Field("normal", "Facing", "axis", section="Plane", help="The plane's normal"),
            Field("flip", "Flip: its normal points the other way", "bool", False, section="Options"),
        ],
    },
    "plane_3p": {
        "label": "Plane through 3 points",
        "category": "geometry",
        "makes": "plane",
        "help": "The plane through three points; its normal follows them counterclockwise (right-hand rule).",
        "fields": [
            _name(),
            Field("a", "First point", "point", section="Points"),
            Field("b", "Second point", "point", section="Points"),
            Field("c", "Third point", "point", section="Points"),
            Field("flip", "Flip: its normal points the other way", "bool", False, section="Options"),
        ],
    },
    "halfway": {
        "label": "Halfway plane",
        "category": "geometry",
        "makes": "plane",
        "help": "A plane through a point, halfway between two directions: e.g. a miter, between two beams' axes. Its normal is the first direction minus the second.",
        "fields": [
            _name(),
            Field("point", "Through", "point", JOINT, section="Plane"),
            Field("a", "Between", "axis", section="Plane"),
            Field("b", "And", "axis", section="Plane"),
            Field("flip", "Flip: its normal points the other way", "bool", False, section="Options"),
        ],
    },
    "point": {
        "label": "Point",
        "category": "geometry",
        "makes": "point",
        "help": "A point: the joint, an end of a beam's axis or another point, moved by a distance along a direction.",
        "fields": [
            _name(),
            Field("base", "Start from", "point", JOINT, section="Point"),
            Field("distance", "Move by", "expression", "0", section="Move", unit="mm"),
            Field("along", "Along", "axis", section="Move", help="A beam's axis points toward the joint"),
        ],
    },
    "intersection": {
        "label": "Line meets plane",
        "category": "geometry",
        "makes": "point",
        "help": "The point where a line meets a plane: e.g. where a beam's axis meets the other beam's side.",
        "fields": [
            _name(),
            Field("through", "Line through", "point", section="Line"),
            Field("along", "Along", "axis", section="Line"),
            Field("plane", "Meets", "plane", section="Plane"),
        ],
    },
    "project": {
        "label": "Point on plane",
        "category": "geometry",
        "makes": "point",
        "help": "A point projected on a plane: the plane's point nearest to it.",
        "fields": [
            _name(),
            Field("point", "Point", "point", section="Point"),
            Field("plane", "On", "plane", section="Point"),
        ],
    },
    # ---- Measure --------------------------------------------------------------------------
    "distance": {
        "label": "Distance",
        "category": "measure",
        "makes": "number",
        "help": "The distance between two points, a point and a plane, or two parallel planes (from the first one's point nearest the joint).",
        "fields": [
            _name(),
            Field("start", "From", "place", section="Measure"),
            Field("end", "To", "place", section="Measure"),
        ],
    },
    "angle": {
        "label": "Angle",
        "category": "measure",
        "makes": "number",
        "help": "The angle between two directions, in degrees (0 to 180).",
        "fields": [
            _name(),
            Field("a", "Between", "axis", section="Measure"),
            Field("b", "And", "axis", section="Measure"),
        ],
    },
    # ---- Beams ----------------------------------------------------------------------------
    "extend": {
        "label": "Extend to plane",
        "category": "beams",
        "help": "Lengthens a beam's blank up to a plane, so that a cut there has wood to cut.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane", "Up to", "plane", section="Where"),
        ],
    },
    "extend_by": {
        "label": "Extend by",
        "category": "beams",
        "help": "Lengthens a beam's blank by a length, at the joint or at its far end.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("end", "At", "choice", "joint", section="Where", options=(("joint", "The end at the joint"), ("far", "The far end"))),
            Field("length", "By", "expression", section="Where", unit="mm"),
        ],
    },
    # ---- Processings ----------------------------------------------------------------------
    "cut": {
        "label": "Cut",
        "category": "processing",
        "help": "Cuts a beam with a plane (a Jack Rafter Cut).",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane", "Cut with", "plane", section="Where"),
            Field(
                "keep",
                "Keep",
                "choice",
                "rest",
                section="Where",
                options=(("rest", "The rest of the beam, away from the joint"), ("normal", "The side the plane's normal points away from")),
            ),
            Field("side", "Reference side (BTLx)", "side", "ref", section="Options"),
        ],
    },
    "double_cut": {
        "label": "Double cut",
        "category": "processing",
        "help": "Cuts a beam's end with two planes at once (a Double Cut), to a point. A birdsmouth in the other beam takes it.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane_a", "First plane", "plane", section="Where"),
            Field("plane_b", "Second plane", "plane", section="Where"),
            Field("reach", "Reaches past them by", "expression", "0", section="Size", unit="mm"),
            Field("turn_a", "First turned by", "expression", "0", section="Size", unit="°"),
            Field("turn_b", "Second turned by", "expression", "0", section="Size", unit="°"),
            Field("keep", "Keep", "choice", "rest", section="More", options=_KEEP),
        ],
    },
    "lap": {
        "label": "Lap",
        "category": "processing",
        "help": "A lap (notch) into a beam's side, as wide as the other beam: down to a depth, or to a plane made before.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("other", "With beam", "role", "", section="Apply on", help="The lap is as wide as this beam", only_with="floor", found=True),
            Field("depth", "Depth", "expression", section="Size", unit="mm"),
            Field(
                "floor",
                "Plane",
                "plane",
                "",
                section="Size",
                help="Instead of a depth: the plane the lap goes down to. A lap in the other beam on the other side of the same plane fits this one",
                instead_of=("depth", "side", "plane", "width"),
            ),
            *_beside("floor"),
            Field("side", "Into side", "side", "ref", section="More"),
            Field("plane", "From plane", "plane", section="More", help="One edge of the lap; it is as wide as Width, back against the plane's normal"),
            Field("width", "Width", "expression", section="More", unit="mm"),
        ],
    },
    "room": {
        "label": "Pocket",
        "category": "processing",
        "help": "A pocket in a beam where the other beam sits, milled from one of its sides. It follows the other beam.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("other", "Room for", "role", section="Apply on"),
            Field("side", "Starting face", "side", "ref", section="Apply on"),
            Field("depth", "Depth", "expression", section="Size", unit="mm", help="How deep it goes in from the starting face"),
            Field(
                "plane",
                "Plane",
                "plane",
                "",
                section="Size",
                help="Instead of a depth: the plane the pocket goes down to. A pocket or lap in the other beam on the other side of the same plane fits this one",
                instead_of=("side", "depth", "corners", "floor", "inclination", "slope", "undercut"),
            ),
            *_beside("plane"),
            Field(
                "corners",
                "Corners",
                "corners",
                "",
                section="More",
                help="Three corners of its own instead of the other beam's width: (x, y), (x, y), (x, y), measured from the crossing. x goes along cross_beam, y across it, both to where main_beam goes. The fourth follows.",
                instead_of=("floor", "inclination", "slope"),
            ),
            Field(
                "floor",
                "Floor through",
                "corners",
                "",
                section="More",
                count=2,
                help="Instead of a depth: two points the floor goes through, (x, y) as in a swept surface of a free surface.",
                instead_of=("corners", "depth", "inclination", "slope"),
            ),
            Field("inclination", "Inclination", "expression", "0", section="More", unit="\u00b0", help="Tips the floor: deeper towards one end"),
            Field("slope", "Slope", "expression", "0", section="More", unit="\u00b0", help="Tips the floor sideways"),
            Field("undercut", "Allow undercuts (conical tool)", "bool", False, section="More"),
        ],
    },
    "slot": {
        "label": "Slot",
        "category": "processing",
        "help": "A slot sawn into a beam's end, centred on a plane along the beam (compas_timber takes planes parallel to the beam's reference side).",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane", "Slot plane", "plane", section="Where", help="Runs along the beam and through its end face"),
            Field(
                "offset", "Into the beam by", "expression", "0", section="Where", unit="mm", help="Moves the plane against its normal: half the beam centres the slot on a side"
            ),
            Field("depth", "Depth", "expression", section="Size", unit="mm", help="How far into the beam, from its end"),
            Field("thickness", "Thickness", "expression", section="Size", unit="mm"),
        ],
    },
    "drilling": {
        "label": "Hole",
        "category": "processing",
        "help": "A hole drilled into a beam: along a direction, centred on a point.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("through", "Through", "point", section="Where", help="The middle of the hole's line"),
            Field("along", "Along", "axis", section="Where"),
            Field("length", "Length", "expression", section="Size", unit="mm"),
            Field("diameter", "Diameter", "expression", section="Size", unit="mm"),
        ],
    },
    "single_tenon": {
        "label": "Tenon",
        "category": "processing",
        "help": "A tenon on a beam's end, from a shoulder plane. Each beam it goes into needs a mortise.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane", "Shoulder", "plane", section="Where", help="Where the tenon starts: usually the other beam's side"),
            Field("height", "Goes in by", "expression", section="Size", unit="mm", help="How far the tenon stands out past the shoulder; through a beam, or through two, if it is long enough"),
            Field("length", "Length", "expression", section="Size", unit="mm", help="Its long side, seen from the end of the beam"),
            Field("width", "Width", "expression", section="Size", unit="mm", help="Its short side, seen from the end of the beam"),
            Field("offset", "Offset across", "expression", "0", section="Options", unit="mm"),
            Field("rotation", "Rotation", "expression", "0", section="Options", unit="°"),
            Field("shape", "Shape", "choice", "round", section="Options", options=(("round", "Round"), ("square", "Square"), ("automatic", "Automatic"))),
            Field("lengthen", "Lengthen the beam as far as it needs", "bool", False, section="Options", help="Wood for the tenon, where the beam ends before the other one's side"),
        ],
    },
    "mortise": {
        "label": "Mortise",
        "category": "processing",
        "help": "The place for a tenon in a beam it goes into: where the tenon is, and as big. A tenon through two beams has one in each. Or on its own.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("tenon", "Fits", "tenon", "", section="Fits", help="The tenon it is for: its place and sizes come from there", found=True),
            *_placed("along", "across", "rotation"),
            Field("length", "Length", "expression", "", section="Size", unit="mm", help="Its long side", found=True),
            Field("width", "Width", "expression", "", section="Size", unit="mm", help="Its short side", found=True),
            Field("depth", "Depth", "expression", "", section="Size", unit="mm", help="How deep it goes in", found=True),
            Field("shape", "Shape", "choice", "", section="Size", options=(("round", "Round"), ("square", "Square"), ("automatic", "Automatic")), found=True),
        ],
    },
    # Both on one card, as joints from before they were apart have it
    "tenon": {
        "label": "Tenon & mortise",
        "parts": ("Tenon", "Mortise"),
        "category": "processing",
        "hidden": True,
        "help": "A tenon on one beam's end, from a shoulder plane, and the mortise it fits in the other beam.",
        "fields": [
            Field("beam", "Tenon on", "role", section="Apply on"),
            Field("into", "Mortise in", "role", section="Apply on"),
            Field("plane", "Shoulder", "plane", section="Where", help="Where the tenon starts: usually the other beam's side"),
            Field("height", "Goes in by", "expression", section="Size", unit="mm", help="How far the tenon stands out past the shoulder, into the other beam"),
            Field("length", "Length", "expression", section="Size", unit="mm", help="Its long side, seen from the end of the beam"),
            Field("width", "Width", "expression", section="Size", unit="mm", help="Its short side, seen from the end of the beam"),
            Field("offset", "Offset across", "expression", "0", section="Options", unit="mm"),
            Field("rotation", "Rotation", "expression", "0", section="Options", unit="°"),
            Field("shape", "Shape", "choice", "round", section="Options", options=(("round", "Round"), ("square", "Square"), ("automatic", "Automatic"))),
            Field("lengthen", "Lengthen the beam as far as it needs", "bool", False, section="Options", help="Wood for the tenon, where the beam ends before the other one's side"),
        ],
    },
    "single_dovetail": {
        "label": "Dovetail",
        "category": "processing",
        "help": "A tenon on a beam's end that widens as it goes in. The beam it slides into needs a dovetail mortise.",
        "fields": [Field("beam", "Apply on", "role", section="Apply on"), *_DOVETAIL],
    },
    "dovetail_mortise": {
        "label": "Dovetail mortise",
        "category": "processing",
        "help": "The place for a dovetail, open to one edge of the beam, where it slides in: where the dovetail is, and as big. Or on its own.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("fits", "Fits", "tenon", "", section="Fits", help="The dovetail it is for: its place and sizes come from there", found=True),
            *_placed("along", "rotation"),
            Field("length", "Length", "expression", "", section="Size", unit="mm", help="From where the dovetail starts, down to its round end", found=True),
            Field("width", "Width", "expression", "", section="Size", unit="mm", help="At its narrow end", found=True),
            Field("depth", "Depth", "expression", "", section="Size", unit="mm", help="How deep it goes in", found=True),
            Field("cone_angle", "Narrows by", "expression", "", section="Size", unit="°", help="How much it narrows along its length", found=True),
            Field("flank_angle", "Sides slope by", "expression", "", section="Size", unit="°", help="The angle of the dovetail cutter", found=True),
            Field("radius", "Corner radius", "expression", "", section="Size", unit="mm", found=True),
        ],
    },
    # Both on one card, as joints from before they were apart have it
    "dovetail": {
        "label": "Dovetail & mortise",
        "parts": ("Dovetail tenon", "Dovetail mortise"),
        "category": "processing",
        "hidden": True,
        "help": "A tenon that widens as it goes in, and the mortise it slides into from one side: it can't be pulled straight out.",
        "fields": [
            Field("beam", "Dovetail on", "role", section="Apply on"),
            Field("into", "Mortise in", "role", section="Apply on"),
            *_DOVETAIL,
        ],
    },
    "single_step": {
        "label": "Step",
        "category": "processing",
        "help": "A step on the end of a beam that meets the other at a slant. The beam it pushes against needs a notch.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("plane", "Against", "plane", section="Where", help="What it pushes against: usually the other beam's side"),
            *_STEP,
        ],
    },
    "notch": {
        "label": "Notch",
        "category": "processing",
        "help": "The place for a step, in the beam it pushes against: where the step is, and as deep. Or on its own.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("fits", "Fits", "tenon", "", section="Fits", help="The step it is for: its place and sizes come from there", found=True),
            *_placed("along"),
            Field("plane", "Leans along", "plane", "", section="Place", help="The underside of what leans on it. Empty: the other beam's", found=True),
            Field("strut_height", "Its height", "expression", "", section="Place", unit="mm", help="Of what leans on it, square to it. Empty: the other beam's", found=True),
            Field("shape", "Pushes at", "choice", "", section="Size", options=_STEP_SHAPES, found=True),
            Field("depth", "Depth", "expression", "", section="Size", unit="mm", help="How deep the notch is", found=True),
            Field("heel_depth", "Heel depth", "expression", "", section="Size", unit="mm", help="Only where it pushes at both: how deep the heel is", found=True),
            Field("tenon", "Small mortise", "expression", "", section="Size", unit="mm", help="How deep the place for the step's small tenon is; 0 for none", found=True),
        ],
    },
    # Both on one card, as joints from before they were apart have it
    "step_joint": {
        "label": "Step & notch",
        "parts": ("Step", "Notch"),
        "category": "processing",
        "hidden": True,
        "help": "A step on the end of a beam that meets the other at a slant, and the notch it pushes against in the other beam.",
        "fields": [
            Field("beam", "Step on", "role", section="Apply on"),
            Field("into", "Notch in", "role", section="Apply on"),
            *_STEP,
        ],
    },
    "birdsmouth": {
        "label": "Birdsmouth",
        "category": "processing",
        "help": "A V-shaped notch in a beam's side, in which an edge of the other beam sits.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("side", "Into side", "side", "ref", section="Apply on"),
            Field("depth", "Depth", "expression", section="Size", unit="mm", help="From the side to the bottom of the V"),
            Field("lean_a", "First face leans", "expression", section="Size", unit="°", help="0 lies flat, along the side; 90 stands straight"),
            Field("lean_b", "Second face leans", "expression", section="Size", unit="°", help="0 lies flat, along the side; 90 stands straight"),
            Field("along", "Move along the beam", "expression", "0", section="More", unit="mm"),
            Field("turn", "Turned", "expression", "0", section="More", unit="°", help="Turns the V on the side; at 0 it runs straight across the beam"),
        ],
    },
    "ridge_lap": {
        "label": "French ridge lap",
        "category": "processing",
        "parts": ("French ridge lap", "French ridge lap"),
        "help": "Both beams' ends get the same sloped lap, so that they lock at a corner. The beams need the same size.",
        "fields": [
            Field("beam", "First beam", "role", section="Apply on"),
            Field("into", "Second beam", "role", section="Apply on"),
            Field("hole", "Hole for a pin", "expression", "0", section="Size", unit="mm", help="Its diameter; 0 for none"),
            Field("flip", "The other way up", "bool", False, section="More"),
        ],
    },
    "scarf": {
        "label": "Scarf",
        "category": "processing",
        "help": "A long, sloped step on a beam's end, to join it lengthwise to a beam cut the same way.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("side", "Seen from side", "side", "ref", section="Apply on"),
            Field("length", "Length", "expression", section="Size", unit="mm"),
            Field("depth", "Depth at the near side", "expression", section="Size", unit="mm"),
            Field("depth_far", "Depth at the far side", "expression", section="Size", unit="mm"),
            Field("holes", "Holes", "choice", "0", section="More", options=(("0", "None"), ("1", "One"), ("2", "Two"))),
            Field("hole", "Hole diameter", "expression", "16", section="More", unit="mm"),
        ],
    },
    "contour": {
        "label": "Free contour",
        "category": "processing",
        "help": "A recess with any outline, milled into a beam's side. The outline here has as many corners as you want.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("side", "Into side", "side", "ref", section="Apply on"),
            Field("length", "Length", "expression", section="Size", unit="mm", help="Along the beam"),
            Field("width", "Width", "expression", section="Size", unit="mm", help="Across the beam"),
            Field("depth", "Depth", "expression", section="Size", unit="mm"),
            Field("corners", "Corners", "expression", "6", section="Size", help="3 or more; many make it round"),
            Field(
                "swept",
                "Swept line",
                "corners",
                "",
                section="More",
                help="Another outline: a line turned about a point until it is out of the beam. (x, y) of its two ends, then of the point. x goes along this beam from the crossing, to the right as you look along the other beam; y goes up out of the side where the other beam comes in. Into the front or back side. Two more numbers say how much x and y change for each mm main_beam moves along x on its way across, on beams at a slant; without them it moves along.",
                instead_of=("length", "width", "corners", "turn", "along", "across"),
            ),
            Field("turn", "Turned", "expression", "0", section="More", unit="°"),
            Field("along", "Move along the beam", "expression", "0", section="More", unit="mm"),
            Field("across", "Move across the beam", "expression", "0", section="More", unit="mm"),
        ],
    },
    "surface": {
        "label": "Free surface",
        "category": "processing",
        "hidden": True,
        "help": "A curved surface milled into a beam's side, from one of its edges to the other: a hollow, deepest in its middle.",
        "fields": [
            Field("beam", "Apply on", "role", section="Apply on"),
            Field("side", "Into side", "side", "ref", section="Apply on"),
            Field("length", "Length", "expression", section="Size", unit="mm", help="Along the beam"),
            Field("depth", "Depth in the middle", "expression", section="Size", unit="mm"),
            Field("depth_ends", "Depth at its ends", "expression", "0", section="Size", unit="mm"),
            Field(
                "swept",
                "Swept point",
                "corners",
                "",
                section="More",
                count=2,
                help="Another surface: the arc of a point turned about another one until it is out of the other beam. (x, y) of the point, then of the one it turns about. x goes along the other beam from the crossing, to the right as you look along this one; y goes up out of its side where this beam comes in. Two more numbers say how much x and y change for each mm main_beam moves along x on its way across, on beams at a slant; without them it moves along.",
                instead_of=("length", "depth", "depth_ends", "twist", "along"),
            ),
            Field(
                "half",
                "Half",
                "choice",
                "",
                section="More",
                options=(("", "The whole width"), ("front", "The front half"), ("back", "The back half")),
                help="Which half of the other beam's width a swept surface is as wide as",
                only_with="swept",
            ),
            Field("twist", "Twist", "expression", "0", section="More", unit="mm", help="How much deeper one edge of the beam is than the other in the middle"),
            Field("along", "Move along the beam", "expression", "0", section="More", unit="mm"),
        ],
    },
    "face_anchor": {
        "label": "Face anchor",
        "category": "fasteners",
        "help": "A face a fastener may sit on, e.g. a plate: a frame on a plane, centred at a point, its x-axis (the plate's width) along a direction. compas_timber's FACE anchor.",
        "fields": [
            _role(),
            Field("plane", "On", "plane", section="Where", help="The face: its normal points out of the wood"),
            Field("center", "Centred at", "point", JOINT, section="Where", help="Moved onto the plane"),
            Field("xaxis", "X along", "axis", section="Where", help="The frame's x-axis (a plate's width), laid into the plane"),
            _beams(),
        ],
    },
    "axis_anchor": {
        "label": "Axis anchor",
        "category": "fasteners",
        "help": "A line a fastener goes in along, e.g. a screw or a dowel: it enters the wood where a line meets a plane; the frame's z points out of the wood. compas_timber's AXIS anchor.",
        "fields": [
            _role(),
            Field("through", "Line through", "point", JOINT, section="Where"),
            Field("along", "Pointing out along", "axis", section="Where", help="The direction out of the wood: the fastener goes in the other way"),
            Field("surface", "Enters at", "plane", section="Where", help="The face it goes in through"),
            Field("xaxis", "X along", "axis", section="Where", help="Turns a pattern of screws around the axis"),
            _beams(),
        ],
    },
    "point_anchor": {
        "label": "Point anchor",
        "category": "fasteners",
        "help": "A point a fastener is centred on, e.g. a ball node. compas_timber's POINT anchor.",
        "fields": [
            _role(),
            Field("point", "At", "point", JOINT, section="Where"),
            _beams(),
        ],
    },
}

#: The kinds of anchor step: kind -> compas_timber's AnchorKind
ANCHOR_KINDS = {"face_anchor": "FACE", "axis_anchor": "AXIS", "point_anchor": "POINT"}

#: Steps that make something (a plane, point or number) later steps use; the others change the beams
REFERENCE_KINDS = tuple(kind for kind, spec in STEP_KINDS.items() if spec.get("makes"))
EXTENSION_KINDS = tuple(kind for kind, spec in STEP_KINDS.items() if spec["category"] == "beams")
FEATURE_KINDS = tuple(kind for kind, spec in STEP_KINDS.items() if spec["category"] == "processing")
#: Processings that lengthen their beam as far as they need: there is a ``lengthen_<kind>`` in the codegen
LENGTHENING_KINDS = (
    "double_cut",
    "single_tenon",
    "tenon",
    "single_dovetail",
    "dovetail",
    "single_step",
    "step_joint",
    "ridge_lap",
)
#: Steps that work on the end of a beam, so the beam has to end where it meets the other
END_KINDS = (
    "extend",
    "extend_by",
    "cut",
    "double_cut",
    "slot",
    "single_tenon",
    "tenon",
    "single_dovetail",
    "dovetail",
    "single_step",
    "step_joint",
    "ridge_lap",
    "scarf",
)
#: Processings that fit another one, or are on their own: kind -> (the field that names the other, the kind that is)
FITS = {"mortise": ("tenon", "single_tenon"), "dovetail_mortise": ("fits", "single_dovetail"), "notch": ("fits", "single_step")}
#: What a field of theirs is called in the other one, where that differs
THERE = {"mortise.depth": "height", "dovetail_mortise.depth": "height"}
#: Processings that can go down to a plane made before, on one side of it: kind -> the field that names the plane
DOWN_TO = {"lap": "floor", "room": "plane"}
#: Processings shaping an end that meets the other beam, in both: where beams make a T there is one way round
PAIR_KINDS = (
    "dovetail",
    "step_joint",
)


#: What a field is called in the code where its key says something else: BTLx's own name, as compas_timber writes it.
#: ``"<kind>.<key>"``, or the key alone for every kind.
NAMES = {
    "side": "ref_side_index",
    "lap.width": "length",
    "single_tenon.offset": "start_y",
    "tenon.offset": "start_y",
    "single_dovetail.offset": "start_y",
    "single_dovetail.radius": "shape_radius",
    "dovetail_mortise.radius": "shape_radius",
    "dovetail.offset": "start_y",
    "dovetail.radius": "shape_radius",
    "single_step.shape": "step_shape",
    "single_step.depth": "step_depth",
    "single_step.tenon": "tenon_height",
    "notch.shape": "step_shape",
    "notch.depth": "step_depth",
    "notch.tenon": "mortise_height",
    "step_joint.shape": "step_shape",
    "step_joint.depth": "step_depth",
    "step_joint.tenon": "tenon_height",
    "ridge_lap.hole": "drillhole_diam",
    "scarf.depth": "depth_ref_side",
    "scarf.depth_far": "depth_opp_side",
    "scarf.holes": "num_drill_hole",
    "scarf.hole": "drill_hole_diam",
}


def name_of(kind, key):
    """What the field `key` of a kind of step is called in the code."""
    return NAMES.get(f"{kind}.{key}") or NAMES.get(key) or key


def makes(kind):
    """What a kind of step makes: "plane", "point", "number", or None."""
    return STEP_KINDS.get(kind, {}).get("makes")
