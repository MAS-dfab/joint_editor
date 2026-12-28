"""The joints of `compas_timber` a design can start from, and what their numbers mean.

A design with a ``base`` (``{"joint": "TTenonMortiseJoint", "values": {"width": 30.0}}``) makes a
subclass of that joint: the base's own processings are made first, the design's steps after them.
``values`` holds only what was set; the rest is the joint's to work out from its beams.

The ranges are of Anja Kunic's Joint Explorer (compas_timber, branch rotational-joints, MIT): where a
slider ends, not what the joint allows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from joint_editor.fixture import BeamSpec

Value = float | bool | str | list


@dataclass(frozen=True)
class Setting:
    """One number, switch or choice of a joint: `name` as its constructor has it.

    `default` is what the constructor's own is; None where the joint works it out from the beams.
    """

    name: str
    label: str
    help: str
    kind: str = "length"  # "length", "angle", "number", "bool", "choice" or "profile": the points of a closed outline
    low: float | None = None
    high: float | None = None
    default: Value | None = None
    options: tuple[str, ...] = ()

    def data(self) -> dict[str, Any]:
        """As the page gets it."""
        return {
            "name": self.name,
            "label": self.label,
            "help": self.help,
            "kind": self.kind,
            "min": self.low,
            "max": self.high,
            "default": self.default,
            "options": list(self.options),
        }

    def clean(self, value: object) -> Value:
        """`value` as this setting's type, or a ValueError that says what it should be."""
        if self.kind == "bool":
            return bool(value)
        if self.kind == "choice":
            if value not in self.options:
                message = f"{self.label}: choose one of {', '.join(self.options)}"
                raise ValueError(message)
            return str(value)
        if self.kind == "profile":
            try:
                return [[float(x), float(y)] for x, y in value]
            except (TypeError, ValueError):
                message = f"{self.label}: a profile is a list of points, each an x and a y"
                raise ValueError(message) from None
        try:
            return float(str(value).replace(",", "."))
        except ValueError:
            message = f"{self.label}: {value!r} is not a number"
            raise ValueError(message) from None


@dataclass(frozen=True)
class Existing:
    """A joint of `compas_timber`, as the list offers it.

    `beams` are the ones it is first shown on, where a Stock Fixture does not suit it: ``(name, beams)``.
    """

    joint: str
    title: str
    topology: str
    help: str
    settings: tuple[Setting, ...] = ()
    names_beams: bool = True  # has main_beam and cross_beam
    names_sides: bool = True  # has main_beam_ref_side_index and cross_beam_ref_side_index
    beams: tuple[str, tuple[BeamSpec, ...]] | None = None
    needs: str = ""  # what the beams have to be like, where it can't be made on any that meet so
    starts: tuple[tuple[str, Value], ...] = ()  # settings the editor starts with, where not as the constructor does


def _beams(name: str, main: tuple, cross: tuple, z_vector: tuple | None = None) -> tuple[str, tuple[BeamSpec, ...]]:
    return name, (
        BeamSpec(centerline=_line(main), width=80, height=80, z_vector=z_vector),
        BeamSpec(centerline=_line(cross), width=80, height=80),
    )


def _line(ends: tuple) -> Any:
    from compas.geometry import Line  # noqa: PLC0415 - the list itself needs no geometry
    from compas.geometry import Point  # noqa: PLC0415

    return Line(Point(*ends[0]), Point(*ends[1]))


_SHAPES = ("automatic", "square", "round", "rounded", "radius")
_MOVED = (
    Setting(
        "start_y", "Up or down", "Moves it across the end of the main beam, away from the middle.", "length", -100, 100
    ),
    Setting("start_depth", "Along the cross beam", "Moves it along the cross beam.", "length", 0, 100),
    Setting("rotation", "Turned", "Turns it on the end of the main beam.", "angle", -60, 60),
)
_TENON = (
    Setting("length", "Length", "How long the tenon is along the cross beam.", "length", 1, 400),
    Setting("width", "Thickness", "How thick the tenon is.", "length", 1, 200),
    Setting("height", "Goes in by", "How far the tenon reaches into the cross beam.", "length", 1, 200),
    *_MOVED,
    Setting(
        "tenon_shape",
        "Corners",
        "Round corners can be milled in one go; square ones are chiselled after.",
        "choice",
        options=_SHAPES,
    ),
    Setting("shape_radius", "Corner radius", "Only for corners set to radius.", "length", 0, 100),
)
#: Rectangular, as one draws a tenon; compas_timber's own are round.
_SQUARE = (("tenon_shape", "square"),)
_DOVETAIL = (
    Setting("length", "Length", "How far it reaches from the open side, where it is slid in.", "length", 1, 300),
    Setting("width", "Width", "How wide it is at its closed, narrow end.", "length", 1, 150),
    Setting(
        "cone_angle", "Taper", "How much wider it gets towards the open side, so that it wedges tight.", "angle", 1, 20
    ),
    Setting("tool_angle", "Flank angle", "How steep its sides are: the angle of the dovetail cutter.", "angle", 5, 25),
    Setting(
        "tool_height", "Goes in by", "How deep it sits in the cross beam: the height of the cutter.", "length", 1, 80
    ),
    Setting("start_y", "Along the cross beam", "Moves it along the cross beam.", "length", -100, 100),
    Setting("start_depth", "Further in", "Moves its closed end further from the open side.", "length", 0, 100),
    Setting("rotation", "Turned", "Turns it on the end of the main beam.", "angle", -60, 60),
    Setting("dovetail_shape", "Corners", "The shape of its closed end.", "choice", options=_SHAPES),
    Setting("tool_diameter", "Cutter diameter", "Of the dovetail cutter.", "length", 1, 100),
)
_LAP = (
    Setting(
        "cut_plane_bias",
        "Depth of the lap",
        "How the depth is shared: 0.5 takes the same from both, more takes more from the cross beam.",
        "number",
        0.05,
        0.95,
        0.5,
    ),
    Setting("flip_lap_side", "From the other side", "Swaps which beam lies on top.", "bool", default=False),
)
_MILL = Setting(
    "mill_depth", "Let in by", "How deep the end of the main beam sits in the cross beam.", "length", 0, 60, 0.0
)

LIBRARY: dict[str, Existing] = {
    one.joint: one
    for one in (
        Existing(
            "LButtJoint",
            "Butt",
            "L",
            "One beam runs through, the other stops against it.",
            (
                _MILL,
                Setting(
                    "modify_cross",
                    "Trim the other beam",
                    "Cuts the beam that runs through flush with the outside.",
                    "bool",
                    default=True,
                ),
            ),
        ),
        Existing(
            "LMiterJoint",
            "Miter",
            "L",
            "Both beams are cut on the line that halves the corner.",
            (Setting("cutoff", "Cut off the tip", "Takes the point off, for sharp corners.", "bool", default=False),),
            names_beams=False,
            names_sides=False,
        ),
        Existing(
            "LLapJoint",
            "Lap",
            "L",
            "Each beam gives up part of its thickness.",
            _LAP,
            names_beams=False,
            names_sides=False,
        ),
        Existing(
            "LFrenchRidgeLapJoint",
            "French ridge lap",
            "L",
            "A lap with sloping faces: the beams can't slide apart.",
            (
                Setting("flip_lap_side", "From the other side", "Swaps which beam lies on top.", "bool", default=False),
                Setting("drillhole_diam", "Hole", "The diameter of a hole through both; 0 for none.", "length", 0, 40),
            ),
            names_beams=False,
            names_sides=False,
        ),
        Existing(
            "LTenonMortiseJoint",
            "Tenon and mortise",
            "L",
            "A tenon on one beam sits in a mortise in the other.",
            _TENON,
            starts=_SQUARE,
        ),
        Existing("TButtJoint", "Butt", "T", "The end of one beam stands against the side of the other.", (_MILL,)),
        Existing("TLapJoint", "Lap", "T", "Each beam gives up part of its thickness.", _LAP, names_sides=False),
        Existing(
            "TBirdsmouthJoint",
            "Birdsmouth",
            "T",
            "A notch with two faces sits over the edge of the other beam.",
            (_MILL,),
            beams=_beams(
                "Leaning 35\u00b0",
                ((500, 0, 0), (500, 491.5, 344.1)),
                ((0, 0, 0), (1000, 0, 0)),
                (0, -0.573576, 0.819152),
            ),
            names_sides=False,
            needs="A birdsmouth needs a beam that leans over the other one, as a rafter does.",
        ),
        Existing(
            "TStepJoint",
            "Step",
            "T",
            "A strut pushes against a step in the other beam.",
            (
                Setting(
                    "step_shape",
                    "Shape",
                    "Where the strut pushes: at its front, its heel, or both.",
                    "choice",
                    default="step",
                    options=("step", "heel", "taperedheel", "double"),
                ),
                Setting("step_depth", "Depth of the step", "How deep the notch at the front is.", "length", 1, 60),
                Setting(
                    "heel_depth",
                    "Depth of the heel",
                    "How deep the notch at the back is. Not for the shape step.",
                    "length",
                    1,
                    60,
                ),
            ),
            beams=_beams("45\u00b0", ((500, 0, 0), (924.3, 424.3, 0)), ((0, 0, 0), (1000, 0, 0))),
            needs="A step needs two beams that meet at a slant and lie flat in one plane, as at 60\u00b0 or 45\u00b0.",
        ),
        Existing(
            "TTenonMortiseJoint",
            "Tenon and mortise",
            "T",
            "A tenon on the end of one beam sits in a mortise in the other.",
            _TENON,
            starts=_SQUARE,
        ),
        Existing(
            "TDovetailJoint",
            "Dovetail",
            "T",
            "A tenon that widens as it goes in: it is slid in from one side and can't be pulled out.",
            _DOVETAIL,
        ),
        Existing(
            "XLapJoint",
            "Lap",
            "X",
            "Two beams cross and each gives up part of its thickness.",
            _LAP,
            names_beams=False,
            names_sides=False,
        ),
        Existing(
            "RotationalLapJoint",
            "Rotational lap",
            "X",
            "One beam turns into the other, and a hook holds it there.",
            (
                Setting(
                    "section",
                    "Shape",
                    "The shape of the lap, seen from above: x towards the line it turns about, y across the cross beam.",
                    "profile",
                ),
                Setting(
                    "rotation_radius",
                    "Turning radius",
                    "From the middle of the main beam to the line it turns about.",
                    "length",
                    20,
                    400,
                ),
                Setting(
                    "taper_angle",
                    "Taper",
                    "How much the walls come closer together towards the floor, so that it wedges tight.",
                    "angle",
                    0,
                    10,
                    2.0,
                ),
                Setting(
                    "floor_angle",
                    "Slope of the floor",
                    "How much the floor slopes, away from that line.",
                    "angle",
                    0,
                    30,
                    15.0,
                ),
                Setting(
                    "cut_plane_bias",
                    "Depth of the floor",
                    "How deep the floor lies: 0.5 is in the middle.",
                    "number",
                    0.05,
                    0.95,
                    0.5,
                ),
                Setting(
                    "flip_axis",
                    "Turn in from the other side",
                    "Moves that line to the other side.",
                    "bool",
                    default=False,
                ),
                Setting(
                    "flip_lap_side",
                    "From the other face",
                    "The main beam comes in from the opposite face.",
                    "bool",
                    default=False,
                ),
            ),
            names_sides=False,
            needs="It needs two beams that cross at right angles and lie flat on each other.",
        ),
        Existing(
            "XNotchJoint",
            "Notch",
            "X",
            "Only one of the two crossing beams is cut.",
            (),
            beams=_beams("One above the other", ((500, -500, 40), (500, 500, 40)), ((0, 0, 0), (1000, 0, 0))),
            names_beams=False,
            names_sides=False,
        ),
    )
}


def setting(joint: str, name: str) -> Setting:
    """The setting `name` of the joint `joint`."""
    for one in LIBRARY[joint].settings:
        if one.name == name:
            return one
    message = f"{joint} has no setting {name!r}"
    raise ValueError(message)


def catalogue() -> list[dict[str, str]]:
    """The joints one can start from, for a list."""
    return [
        {"joint": one.joint, "title": one.title, "topology": one.topology, "help": one.help} for one in LIBRARY.values()
    ]


#: What each processing is called here; BTLx's name is shown with it.
PROCESSINGS = {
    "JackRafterCut": "Cut",
    "DoubleCut": "Double cut",
    "Lap": "Lap",
    "Pocket": "Pocket",
    "Slot": "Slot",
    "Drilling": "Hole",
    "Tenon": "Tenon",
    "Mortise": "Mortise",
    "DovetailTenon": "Dovetail",
    "DovetailMortise": "Dovetail mortise",
    "BirdsMouth": "Birdsmouth",
    "StepJoint": "Step",
    "StepJointNotch": "Notch",
    "FrenchRidgeLap": "Ridge lap",
    "SimpleScarf": "Scarf",
    "FreeContour": "Free contour",
    "FreeSurface": "Free surface",
    "LongitudinalCut": "Long cut",
}

_START_X = "How far along the beam it starts."
_START_Y = "How far across the face it starts."
#: What BTLx's values say, in a few words. One that differs per processing is under ``"<processing>.<value>"``.
VALUES = {
    "Orientation": "Which end of the beam it is seen from.",
    "ReferencePlaneID": "Which of the beam's four long faces it is measured on.",
    "StartX": _START_X,
    "StartY": _START_Y,
    "StartDepth": "How far under the face it starts.",
    "Angle": "Its direction on the face.",
    "Inclination": "How steeply it goes into the wood; 90 is straight in.",
    "Rotation": "How far it is turned on itself.",
    "Slope": "How much its floor slopes.",
    "LeadAngle": "The angle between its floor and its end.",
    "LeadAngleParallel": "Whether both ends run parallel.",
    "LeadInclination": "How much its end leans.",
    "LeadInclinationParallel": "Whether both ends lean the same way.",
    "Length": "How long it is.",
    "Width": "How wide it is.",
    "Depth": "How deep it goes.",
    "Diameter": "How wide the hole is.",
    "DepthLimited": "Yes: it stops in the wood. No: it goes right through.",
    "Shape": "The shape of its corners.",
    "ShapeRadius": "The radius of its corners.",
    "Tenon.Length": "How long the tenon is.",
    "Tenon.Width": "How thick the tenon is.",
    "Tenon.Height": "How far the tenon stands out.",
    "Mortise.Length": "How long the mortise is.",
    "Mortise.Width": "How wide the mortise is.",
    "Mortise.Depth": "How deep the mortise is.",
    "DovetailTenon.Height": "How far the dovetail stands out.",
    "ConeAngle": "How much it narrows along its length.",
    "FlankAngle": "How steep its sides are.",
    "Chamfer": "Whether its edge is broken.",
    "LengthLimitedTop": "Whether it ends before the upper edge.",
    "LengthLimitedBottom": "Whether it ends before the lower edge.",
    "StepDepth": "How deep the step is.",
    "HeelDepth": "How deep the heel is.",
    "StepShape": "Where it pushes: at the front, the heel, or both.",
    "StrutAngle": "The angle between the two beams.",
    "StrutHeight": "How high the strut is.",
    "StrutInclination": "The angle between the two beams.",
    "Tenon": "Whether there is also a small tenon.",
    "TenonWidth": "How wide that tenon is.",
    "TenonHeight": "How far that tenon stands out.",
    "Mortise": "Whether there is also a small mortise.",
    "MortiseWidth": "How wide that mortise is.",
    "MortiseHeight": "How deep that mortise is.",
    "NotchLimited": "Whether the notch is narrower than the beam.",
    "NotchWidth": "How wide the notch is.",
    "RefPosition": "The edge its slope is measured from.",
    "Thickness": "How thick it is.",
    "Corners": "How many corners its outline has.",
    "ControlPoints": "The points that pull the surface into its shape, along the beam and across it.",
    "UseFlankAngle": "Whether its sides slope.",
    "LimitationTop": "Whether it ends before the upper edge.",
    "WidthCounterPartLimited": "Whether it is only as wide as the other beam.",
    "WidthCounterPart": "How wide the other beam is.",
    "HeightCounterPartLimited": "Whether it is only as high as the other beam.",
    "HeightCounterPart": "How high the other beam is.",
    "TiltRefSide": "How much its floor leans.",
    "TiltEndSide": "How much its far wall leans.",
    "TiltOppSide": "How much its upper wall leans.",
    "TiltStartSide": "How much its near wall leans.",
    "InternalAngle": "The angle between two of its walls.",
    "Drillhole": "Whether there is a hole in its middle.",
    "DrillholeDiam": "How wide that hole is.",
    "Angle1": "The direction of its first face.",
    "Angle2": "The direction of its second face.",
    "Inclination1": "How much its first face leans.",
    "Inclination2": "How much its second face leans.",
}


def explain(processing: str, value: str) -> str:
    """What the BTLx value `value` of a `processing` says; empty if there is no text for it."""
    return VALUES.get(f"{processing}.{value}", VALUES.get(value, ""))
