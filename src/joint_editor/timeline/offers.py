"""Which processings a beam can have where it is, and why not the others.

Every kind is offered however the beams meet. What differs is where one starts when it is added: on some beams there is
no place for it. That is found by trying each on the beams, not from a list.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from compas.geometry import closest_point_on_segment
from compas.geometry import distance_point_point

from joint_editor.timeline.catalogue import END_KINDS
from joint_editor.timeline.catalogue import EXTENSION_KINDS
from joint_editor.timeline.catalogue import FEATURE_KINDS
from joint_editor.timeline.catalogue import FITS
from joint_editor.timeline.edits import edited
from joint_editor.timeline.view import _Scene
from joint_editor.timeline.view import on_fixture

if TYPE_CHECKING:
    from joint_editor.fixture import Fixture

#: These say themselves which beams they need
_SAY_IT_THEMSELVES = (*FITS, "single_step", "step_joint", "ridge_lap")
_WHY = {
    "drilling": "ends where the beams meet, so there is nothing to drill through there yet: lengthen it first",
    "dovetail": "can't have one here: compas_timber can't work out its mortise on these beams. Try it on beams at 90° or 60°",
}
#: A beam with less left than this was cut in two, not shaped
_IN_TWO = 0.55


def offers(design: dict, fixture: Fixture, beam: str | None) -> dict[str, str]:
    """Every kind of step that shapes a beam -> why it can't start on `beam` (a role, or None for its usual one), or ``""``."""
    bare = copy.deepcopy(design)
    bare.pop("base", None)
    bare.update(steps=[], parameters=[], marker=None)
    ending = _ending(on_fixture(bare, fixture))
    found = {}
    for kind in (*FEATURE_KINDS, *EXTENSION_KINDS):
        # a mortise fits a tenon that is there
        found[kind] = why = _why_not(design if kind in FITS else bare, fixture, kind, beam, ending)
        # What was done to the beam already, by the joint it extends too, may have made a place for it: a longer beam can be drilled where the beams meet, one that ends there can't.
        if why and (design["steps"] or design.get("base")) and kind not in END_KINDS and not _why_not(design, fixture, kind, beam, ending):
            found[kind] = ""
    return found


def _ending(design: dict) -> list[str]:
    """The roles of the beams that end where they meet another."""
    beams = dict(zip(design["roles"], design["beams"], strict=True))
    ending = []
    for role, beam in beams.items():
        for other in (one for name, one in beams.items() if name != role):
            reach = max(beam["width"], beam["height"], other["width"], other["height"])
            axis = (other["start"], other["end"])
            if any(distance_point_point(end, closest_point_on_segment(end, axis)) <= reach for end in (beam["start"], beam["end"])):
                ending.append(role)
                break
    return ending


def _why_not(design: dict, fixture: Fixture, kind: str, beam: str | None, ending: list[str]) -> str:
    design, added = edited(design, "add_step", {"kind": kind, "beam": beam})
    step = next(one for one in design["steps"] if one["id"] == added)
    role = step["fields"].get("beam")
    if kind in END_KINDS and (beam or role) not in ending:
        return "needs a beam that ends here" + (f": {ending[0]} does" if ending else "")
    if kind in EXTENSION_KINDS:
        return ""
    preview = _Scene(design, fixture).preview
    error = preview.errors.get(added) or preview.error
    if not error:
        try:
            left = [beam.geometry.volume / beam.blank.volume for beam in preview.beams]
        except Exception as problem:  # noqa: BLE001 - whatever compas_timber could not cut
            error = str(problem)
    if error:
        if kind in _SAY_IT_THEMSELVES:
            return error
        why = _WHY.get(kind, "finds no place on these beams")
        return f"{role} {why}"
    if len(design["steps"]) == 1:
        if min(left) < _IN_TWO:
            return f"would cut {role} in two here"
        if min(left) > 1 - 1e-7:
            return f"takes no wood from {role} on these beams"
    return ""
