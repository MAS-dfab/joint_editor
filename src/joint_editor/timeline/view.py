"""What the panels and the viewport show of a design, computed in the Worker.

A pure function of (design, Fixture, selected step), as a Run is of (source,
Fixture) (ADR-0002) and for the same reason: it runs the joint, so it can take
the process down with it. The beams themselves are not here - they are drawn
by the Run of the module, like those of any other joint. This adds what only
the timeline knows: how each step came out, the planes and points the steps
made, and what the selected one removes.
"""

from __future__ import annotations

import contextlib
import copy
import pickle
from dataclasses import dataclass
from dataclasses import field
from typing import TYPE_CHECKING
from typing import Any

from compas.geometry import Plane
from compas.geometry import Point
from compas_timber.connections.utilities import beam_ref_side_incidence_with_vector

from joint_editor.situation import with_beams
from joint_editor.timeline import display
from joint_editor.timeline.catalogue import BEAM_POINTS
from joint_editor.timeline.catalogue import CATEGORIES
from joint_editor.timeline.catalogue import FEATURE_KINDS
from joint_editor.timeline.catalogue import FITS
from joint_editor.timeline.catalogue import JOINT
from joint_editor.timeline.catalogue import REFERENCE_TYPES
from joint_editor.timeline.catalogue import THERE
from joint_editor.timeline.catalogue import closing_sides
from joint_editor.timeline.catalogue import makes
from joint_editor.timeline.catalogue import name_of
from joint_editor.timeline.catalogue import relative
from joint_editor.timeline.codegen import generate
from joint_editor.timeline.design import ACCEPTS
from joint_editor.timeline.design import AXIS
from joint_editor.timeline.design import LONG_SIDES
from joint_editor.timeline.design import PAIR
from joint_editor.timeline.design import PARAMETER_KINDS
from joint_editor.timeline.design import SIDES
from joint_editor.timeline.design import STEP_KINDS
from joint_editor.timeline.design import TOPOLOGIES
from joint_editor.timeline.design import base_of
from joint_editor.timeline.design import beam_met
from joint_editor.timeline.design import goes_down_to
from joint_editor.timeline.design import lap_between
from joint_editor.timeline.design import own_fields
from joint_editor.timeline.design import references
from joint_editor.timeline.design import seen_from
from joint_editor.timeline.design import side_index
from joint_editor.timeline.design import side_of
from joint_editor.timeline.design import what_it_fits
from joint_editor.timeline.expressions import FUNCTIONS
from joint_editor.timeline.expressions import MEASUREMENTS
from joint_editor.timeline.library import PROCESSINGS
from joint_editor.timeline.library import explain
from joint_editor.timeline.runtime import run
from joint_editor.timeline.templates import opened

if TYPE_CHECKING:
    from compas.data import Data
    from compas_timber.connections import Joint

    from joint_editor.fixture import Fixture


@dataclass(frozen=True)
class TimelineMark:
    """Something drawn for the timeline, already in viewer units.

    `ref` is what a step would call it (`@butt_plane`), so that clicking it
    while picking a field's value names it.
    """

    geometry: Data
    color: str
    opacity: float
    ref: str | None = None


@dataclass(frozen=True)
class TimelineView:
    """The panels' state, as plain data, and what to draw."""

    state: dict[str, Any]
    marks: tuple[TimelineMark, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Pick:
    """What is under the pointer, as a step's field would name it; all empty when nothing fits."""

    ref: str | None = None
    label: str = ""
    geometry: Data | None = None


def on_fixture(design: dict, fixture: Fixture) -> dict:
    """`design` with its beams where `fixture` has them.

    By Role Binding where the Fixture has any, in order otherwise - the same
    beam for each role as the module's Run uses (`params.guess_role_bindings`).
    A beam added since that Run is not in `fixture` yet.
    """
    design = copy.deepcopy(design)
    beams = with_beams(fixture.beams, len(design["roles"]))
    for index, (role, beam) in enumerate(zip(design["roles"], design["beams"], strict=True)):
        spec = beams[fixture.role_bindings.get(role, index)]
        beam.update(
            start=list(spec.centerline.start),
            end=list(spec.centerline.end),
            width=spec.width,
            height=spec.height,
            normal=None if spec.z_vector is None else list(spec.z_vector),
        )
    return design


def view(design: dict, fixture: Fixture, selected: str | None) -> TimelineView:
    """Run `design`'s joint on `fixture`, all of it, and describe it; steps after the marker are not drawn."""
    marker = design.get("marker")
    whole = {key: value for key, value in design.items() if key not in ("made", "marker")}
    return _scene(whole, fixture).view(selected, marker)


def point_at(design: dict, fixture: Fixture, ref: str) -> Data | None:
    """What the reference `ref` names, as geometry to highlight."""
    scene = _scene(design, fixture)
    found = scene.geometry(ref)
    return scene.opened.geometry(ref) if found is None and scene.opened is not None else found


def pick(design: dict, fixture: Fixture, request: dict[str, Any]) -> Pick:
    """What a click or a hover names, for the field being picked.

    `request["hits"]` is what is under the pointer, nearest first: a `beam`'s
    index or a drawn mark's `ref`, and the `point` hit, in viewer units.
    """
    return _scene(design, fixture).pick(request)


#: The planes compas_timber's joints name themselves: attribute -> what the card says
_NAMED_PLANES = {"butt_plane": "butt plane", "back_plane": "back plane", "cutting_planes": "miter plane"}
_SIDE_WORDS = {"joint_end": "end", "far_end": "far end"}
_OPPOSITE = {"ref": "opp", "opp": "ref", "front": "back", "back": "front"}


def _side_words(key: str) -> str:
    return _SIDE_WORDS.get(key, f"{key} side")


def _in_words(ref: str) -> str:
    """A plane a step names, as its card has it: `lap_floor`, or `main_beam outer side`."""
    named = side_of(ref)
    return ref[1:] if named is None else f"{named[0]} {_side_words(named[1])}"


def _is_box(step: dict) -> bool:
    """Whether it is a lap or pocket down to a plane. Its panel names its six planes: sides, or planes with a card already."""
    return bool(goes_down_to(step))


def _as_plane(found: Any) -> Plane:
    return found if isinstance(found, Plane) else Plane.from_frame(found)


def _same_plane(one: Plane, other: Plane) -> bool:
    """Whether they are one and the same, whichever way they face; to a thousandth of a millimetre."""
    across = one.normal.unitized().cross(other.normal.unitized()).length
    return across < 1e-6 and abs(other.normal.unitized().dot(one.point - other.point)) < 1e-3  # noqa: PLR2004


def _same_planes(some: list[Plane], others: list[Plane]) -> bool:
    return len(some) == len(others) and all(any(_same_plane(one, other) for other in others) for one in some)


#: The scene shown last, and what it was made from: choosing a step or pointing at something changes neither.
_LAST: dict[bytes, _Scene] = {}


def _scene(design: dict, fixture: Fixture) -> _Scene:
    """The scene of `design` on `fixture`: the last one again, if neither changed."""
    made_from = pickle.dumps((design, fixture))
    if made_from not in _LAST:
        scene = _Scene(design, fixture)
        _LAST.clear()
        _LAST[made_from] = scene
    return _LAST[made_from]


class _Scene:
    """One design, run once on one Fixture."""

    def __init__(self, design: dict, fixture: Fixture) -> None:
        self.fixture = fixture
        self.design = on_fixture(design, fixture)
        self.generated = generate(self.design)
        self.preview = run(self.generated, self.design)
        self._removed: dict[int, list] = {}
        self._blamed = False
        self.part: int | None = None
        self.marker: int | None = None
        self._plane_cards: tuple[list[dict], dict[str, str]] | None = None
        self._opened: _Scene | None = None
        self.joint: Joint | None = self.preview.joint
        self.location: Point | None
        try:
            self.location = None if self.joint is None else self.joint.location
        except Exception:  # noqa: BLE001 - beams that do not meet have no location, and nothing to draw around it
            self.location = None
        sections = [(spec["width"], spec["height"]) for spec in self.design["beams"]]
        self.size = 1.8 * max(max(section) for section in sections)
        self.thickness = min(min(section) for section in sections)

    @property
    def opened(self) -> _Scene | None:
        """The joint started from as the steps it opens into (`templates.opened`), or None: what its cards tell.

        compas_timber still makes the joint; that the steps make the same one is tested.
        """
        if self._opened is None and base_of(self.design) is not None:
            steps = opened({**self.design, "steps": []})
            if steps["steps"]:
                self._opened = _Scene(steps, self.fixture)
        ran = self._opened is not None and set(self._opened.preview.status.values()) == {"ok"}
        return self._opened if ran else None

    # ---- the panels -------------------------------------------------------------------------

    def view(self, selected: str | None, marker: int | None = None) -> TimelineView:
        """The whole of it: the panels' state, and the marks. ``"s3:1"`` selects one of the two processings of a pair."""
        self.part, self.marker = None, marker
        if selected and not selected.startswith(("base:", "planes:")):
            selected, _, part = selected.partition(":")
            self.part = int(part) if part else None
        preview, design = self.preview, self.design
        self._blame_features()
        planes, made_from = self._planes_used()
        state = {
            "status": preview.status,
            "errors": preview.errors,
            "values": {name: _formatted(value) for name, value in preview.values.items()},
            "stepValues": {
                step_id: {key: _formatted(value) for key, value in fields.items()}
                for step_id, fields in preview.step_values.items()
            },
            "results": {step_id: _formatted(value) for step_id, value in preview.results.items()},
            "points": {
                step_id: ", ".join(f"{value:.1f}" for value in point) for step_id, point in preview.points.items()
            },
            "error": preview.error,
            "topology": preview.topology,
            "topologyWarning": preview.topology_warning,
            "references": {
                step["id"]: [list(reference) for reference in references(design, step["id"])]
                for step in design["steps"]
            },
            "uses": self._uses(),
            "dimensions": self._dimensions(selected) + self._opened_dimensions(selected),
            "machining": self._machining(selected),
            "box": self._box(selected) or self._own_or_theirs(selected),
            "lap": self._lap(selected),
            "fits": self._fits(selected),
            "base": self._base(),
            "planes": [{key: value for key, value in card.items() if key not in ("planes", "step")} for card in planes],
            "madeFrom": made_from,
            "anchors": {
                step_id: {
                    "kind": getattr(anchor.kind, "name", str(anchor.kind)),
                    "role": anchor.role,
                    "beams": [beam.name for beam in anchor.elements],
                }
                for step_id, anchor in preview.anchors.items()
            },
            "vocabulary": vocabulary(),
        }
        return TimelineView(state=state, marks=tuple(self._marks(selected)))

    def _blame_features(self) -> None:
        """Mark the steps whose processings could not be cut, which is only tried once a beam is made."""
        if self._blamed:
            return
        self._blamed = True
        step_of = {id(feature): step_id for step_id, made in self.preview.features.items() for _, feature in made}
        for role, beam in zip(self.design["roles"], self.preview.beams, strict=True):
            for feature, message in display.failed_features(beam):
                step_id = step_of.get(id(feature))
                if step_id is not None:
                    self.preview.status[step_id] = "error"
                    self.preview.errors[step_id] = f"The feature can't be made on {role}: {message}"

    def _uses(self) -> dict[str, list[str]]:
        """What each step uses by name: parameters, measurements, earlier planes and points."""
        found = {}
        for step, expressions in self.generated.checked.steps:
            names = [value[1:] for value in step["fields"].values() if isinstance(value, str) and value.startswith("@")]
            fitted = what_it_fits(step, self.design["steps"])
            names += [fitted["label"]] if fitted else []
            for expression in expressions.values():
                names.extend(sorted(expression.parameters))
            found[step["id"]] = list(dict.fromkeys(names))
        return found

    def _base(self) -> dict | None:
        """The joint of compas_timber this one starts from: its numbers, and its processings one by one."""
        base = base_of(self.design)
        if base is None:
            return None
        given = self.design["base"].get("values", {})
        settings = []
        for one in base.settings:
            value = given.get(one.name, self.preview.base_values.get(one.name, one.default))
            shown = value if value is None or isinstance(value, (bool, str, list)) else round(float(value), 2)
            settings.append({**one.data(), "value": shown, "given": one.name in given})
        processings = [
            {
                "id": f"base:{index}",
                "beam": beam.name,
                "kind": display.feature_kind(feature),
                "label": PROCESSINGS.get(display.feature_kind(feature), display.feature_kind(feature)),
            }
            for index, (beam, feature) in enumerate(self.preview.features.get("base", []))
        ]
        return {
            "joint": base.joint,
            "title": base.title,
            "help": base.help,
            "needs": base.needs,
            "settings": settings,
            "processings": processings,
            "error": (base.needs or self.preview.errors["base"]) if "base" in self.preview.errors else None,
        }

    # ---- the planes the processings are made from -------------------------------------------

    def _planes_used(self) -> tuple[list[dict], dict[str, str]]:
        """A card for the planes of each processing, where no card before has the same ones, and what each processing uses.

        They are those compas_timber was given (`runtime._Tracer`). A card stands before the processing
        ``"<step or base>:<its place there>"``.
        """
        if self._plane_cards is not None:
            return self._plane_cards
        preview, (cards, uses) = self.preview, self._opened_cards()
        seen = [
            ([preview.planes[step["id"]]], step["fields"]["name"])
            for step in self.design["steps"]
            if step["id"] in preview.planes
        ]
        paired = {step["id"] for step in self.design["steps"] if STEP_KINDS[step["kind"]].get("parts")}
        steps = {step["id"]: step for step in self.design["steps"] if not _is_box(step)}
        for owner in steps if cards else ("base", *steps):
            for index, (beam, feature) in enumerate(preview.features.get(owner, ())):
                _, given = preview.made_from.get(id(feature), (None, ()))
                planes: list[Plane] = []
                for plane in given:
                    if not any(_same_plane(plane, other) for other in planes):
                        planes.append(plane)
                if not planes:
                    continue
                place = f"{owner}:{index if owner == 'base' or owner in paired else 0}"
                name = next((name for others, name in seen if _same_planes(planes, others)), None)
                if name is None:
                    count = {1: "plane", 2: "two planes", 6: "six planes"}.get(len(planes), f"{len(planes)} planes")
                    role, label = self._planes_name(planes, beam, steps.get(owner))
                    # one or two are named
                    name = " ".join(filter(None, (role, label))) if len(planes) <= 2 else count  # noqa: PLR2004
                    card = {"id": f"planes:{owner}:{index}", "before": place, "title": count, "label": label}
                    cards.append({**card, "kind": "plane", "beam": role, "uses": [], "about": "", "planes": planes})
                    seen.append((planes, name))
                uses.setdefault(place, name)
        self._plane_cards = cards, uses
        return self._plane_cards

    def _opened_cards(self) -> tuple[list[dict], dict[str, str]]:
        """The same for the joint started from, if it can be opened: also a card for each step that cuts nothing."""
        cards: list[dict] = []
        uses: dict[str, str] = {}
        if self.opened is None:
            return cards, uses
        steps = self.opened
        (planes, made_from), names = steps._planes_used(), steps._uses()  # noqa: SLF001
        for step in steps.design["steps"]:
            place, fields = f"base:{len(uses)}", step["fields"]
            if step["kind"] in FEATURE_KINDS:
                its = [card for card in planes if card["before"] == f"{step['id']}:0"]
                cards += [{**card, "id": f"planes:{place}", "before": place} for card in its]
                uses[place] = made_from.get(f"{step['id']}:0") or _in_words(fields["floor"])
                continue
            named = [ref for ref in (fields.get(key) for key in ("plane", "base", "start", "end")) if ref]
            words, result = [_in_words(ref) for ref in named], steps.preview.results.get(step["id"])
            beam, name = fields.get("beam"), fields.get("name")
            label, about = {
                "extend": (
                    f"up to {words[0]}",
                    f"{beam} is made longer, up to {words[0]}, so that there is wood to cut.",
                ),
                "distance": (
                    f"{name} = {_formatted(result)} mm",
                    f"How far the beams overlap: from {words[0]} to {words[-1]}.",
                ),
                "move": (
                    name,
                    f"{words[0]}, moved into the beam by {fields.get('distance')}. The laps go down to it.",
                ),
            }[step["kind"]]
            shown = [steps._resolve(ref) for ref in named]  # noqa: SLF001
            if makes(step["kind"]) == "plane":
                shown = [steps.preview.planes[step["id"]]]
            card = {"id": f"planes:base:{step['id']}", "before": place, "step": step["id"], "kind": step["kind"]}
            card.update(title=step["label"], beam=beam, label=label, about=about, uses=names[step["id"]], planes=shown)
            cards.append(card)
        return cards, uses

    def _planes_name(self, planes: list[Plane], beam: Any, step: dict | None) -> tuple[str | None, str]:
        """The beam they lie on, if they do, and what to call them."""
        if len(planes) > 2:  # noqa: PLR2004 - a volume
            return None, "around the crossing" if len(planes) == 6 else ""  # noqa: PLR2004
        named = [self._name_in(step, plane) or self._plane_name(plane, beam) for plane in planes]
        role = named[0][0] if len({role for role, _ in named}) == 1 else None
        return role, " and ".join(label if role else " ".join(filter(None, (on, label))) for on, label in named)

    def _words(self, role: str, key: str) -> str:
        """What a side is called: with the beam it is relative to, where there are several it could be."""
        side, other = relative(key)
        if side not in LONG_SIDES or len(self.design["roles"]) == PAIR:
            return _side_words(side)
        return f"{side} → {other or self.design['beams'][self.design['roles'].index(role)]['faces']}"

    def _name_in(self, step: dict | None, plane: Plane) -> tuple[str, str] | None:
        """The side `step` itself names, if `plane` is that one: sides of several beams can lie in one plane."""
        for ref in step["fields"].values() if step else ():
            named = side_of(ref) if isinstance(ref, str) else None
            found = self._resolve(ref) if named else None
            if isinstance(found, Plane) and _same_plane(plane, found):
                return named[0], self._words(*named)
        return None

    def _plane_name(self, plane: Plane, beam: Any) -> tuple[str | None, str]:
        """The beam a plane lies on, if on one, and its name: compas_timber's own, or the side of a beam it is."""
        for attribute, name in _NAMED_PLANES.items():
            with contextlib.suppress(Exception):  # it works them out, and not on every pair of beams
                found = getattr(self.joint, attribute)
                found = found if isinstance(found, (list, tuple)) else [found]
                if any(_same_plane(plane, _as_plane(one)) for one in found):
                    return None, name
        # the other beam's side first: what the joint is cut to
        beams = sorted(zip(self.design["roles"], self.preview.beams, strict=True), key=lambda one: one[1] is beam)
        for indices in (range(4), range(4, 6)):
            for role, other in beams:
                for index in indices:
                    if _same_plane(plane, _as_plane(other.ref_sides[index])):
                        key = next((key for key in SIDES if side_index(self.joint, role, key) == index), None)
                        # a joint of compas_timber that names no beams has no first side either: BTLx's own number
                        return role, self._words(role, key) if key else f"RS{index + 1}"
        return None, "between the beams"

    def _features_of(self, selected: str | None) -> list:
        """The processings of a step, or the one of the joint started from that ``base:<number>`` says."""
        if not selected:
            return []
        if not selected.startswith("base:"):
            made = self.preview.features.get(selected, [])
            return made if self.part is None else made[self.part : self.part + 1]
        index, made = int(selected[5:]), self.preview.features.get("base", [])
        return made[index : index + 1]

    def _machining(self, selected: str | None) -> list[dict]:
        """The selected step's BTLx processings, value by value, as a machine gets them."""
        rows = []
        for beam, feature in self._features_of(selected):
            try:
                values = feature.params.as_dict()
            except Exception:  # noqa: BLE001, S112 - a processing that cannot say its values is left out
                continue
            kind = display.feature_kind(feature)
            shown = [
                [name, _machine_value(value), explain(kind, name)]
                for name, value in _in_numbers(values)
                if name != "MachiningLimits"
            ]
            row = {"beam": beam.name, "kind": kind, "label": PROCESSINGS.get(kind, kind), "values": shown}
            rows.append({**row, "cuts": bool(self._wood(feature, beam))})
        return rows

    def _box(self, selected: str | None) -> list[dict]:
        """The six planes of the selected lap, if it goes down to a floor: what each does, and what it is called."""
        steps = self.design["steps"]
        if selected and selected.startswith("base:") and self.opened is not None:
            cut = [step for step in self.opened.design["steps"] if step["kind"] in FEATURE_KINDS]
            steps, selected = cut, cut[int(selected[5:])]["id"]
        step = next((one for one in steps if one["id"] == selected and _is_box(one)), None)
        if step is None:
            return []
        beam, between = step["fields"]["beam"], lap_between(self.design, step["fields"])
        found = self._top_found(step) if step["fields"].get("way") else None
        ends = closing_sides(self.design["topology"])
        if found is not None:
            ends = [side for side in LONG_SIDES if side not in (found, _OPPOSITE[found])]

        def own(side: str) -> str:
            return f"{beam}.{seen_from(self.design, beam, side, between['other'])}"

        top = step["fields"]["start"] or (found and own(found))
        rows = {
            "floor": [goes_down_to(step)],
            "top": [top] if top else [],
            "walls": [between["wall_a"], between["wall_b"]],
            "ends": [own(side) for side in ends],
        }
        others = [one for one in steps if one is not step and _is_box(one)]
        shared = [one["label"] for one in others if goes_down_to(one) == goes_down_to(step)]
        notes = {"floor": f"shared with {', '.join(shared)}" if shared else ""}
        return [
            {"what": what, "planes": [[ref, self._ref_words(ref)] for ref in refs], "note": notes.get(what, "")}
            for what, refs in rows.items()
        ]

    def _ref_words(self, ref: str) -> str:
        named = side_of(ref)
        return _in_words(ref) if named is None else f"{named[0]} {self._words(*named)}"

    def _top_found(self, step: dict) -> str | None:
        """The side of its own beam a lap beside a plane starts from: the one that faces the way it takes."""
        beam, floor = step["fields"]["beam"], self._resolve(goes_down_to(step))
        if beam not in self.design["roles"] or not isinstance(floor, Plane):
            return None
        way = -floor.normal if step["fields"].get("way") == "opposite" else floor.normal
        incidence = beam_ref_side_incidence_with_vector(getattr(self.joint, beam), way, ignore_ends=True)
        return self._side_at(beam, min(incidence, key=incidence.get), lap_between(self.design, step["fields"])["other"])

    def _side_at(self, beam: str, index: int, other: str) -> str | None:
        """The long side of `beam` with that index, relative to the beam `other`."""
        keys = {side: seen_from(self.design, beam, side, other) for side in LONG_SIDES}
        return next((side for side, key in keys.items() if side_index(self.joint, beam, key) == index), None)

    def _lap(self, selected: str | None) -> dict | None:
        """The beam the selected lap is with, and which side of its plane it takes: chosen, or as its planes say."""
        step = next((one for one in self.design["steps"] if one["id"] == selected and _is_box(one)), None)
        if step is None:
            return None
        fields = step["fields"]
        way, floor, start = fields.get("way", ""), self._resolve(goes_down_to(step)), self._resolve(fields["start"])
        if not way and isinstance(floor, Plane) and isinstance(start, Plane):
            up = floor.normal.dot(start.closest_point(self.location) - floor.closest_point(self.location))
            way = "along" if up > 0 else "opposite"
        return {"other": lap_between(self.design, fields)["other"], "way": way}

    def _fits(self, selected: str | None) -> dict | None:
        """What the selected mortise or notch fits, and what each of its fields comes to: its own value, or that one's."""
        step = next((one for one in self.design["steps"] if one["id"] == selected and one["kind"] in FITS), None)
        if step is None:
            return None
        kind, fields, fitted = step["kind"], step["fields"], what_it_fits(step, self.design["steps"])
        _, made = next(iter(self.preview.features.get(selected, [])), (None, None))
        spec = self.design["beams"][self.design["roles"].index(fields["beam"])]
        other = fitted["fields"]["beam"] if fitted else relative(fields["side"])[1] or spec["faces"]
        here, there = (self.preview.step_values.get(one and one["id"], {}) for one in (step, fitted))
        values = {}
        for one in own_fields(kind):
            theirs = THERE.get(f"{kind}.{one.key}", one.key)
            if one.type == "choice":
                value = fields[one.key] or (fitted or step)["fields"].get(theirs, "")
            elif one.type == "side":
                side = None if made is None else self._side_at(fields["beam"], made.ref_side_index, other)
                value = seen_from(self.design, fields["beam"], side, other) if side else ""
            elif one.type == "plane":  # what leans on it
                value = fields[one.key] or self._leaning(other, fields["beam"], made)
            else:
                value = here.get(one.key, there.get(theirs, getattr(made, name_of(kind, one.key), 0)))
            values[one.key] = _formatted(value)
        return {"with": fitted["label"] if fitted else "", "values": values}

    def _leaning(self, role: str, over: str, notch: Any) -> str:
        """The side of the beam `role` that leans over the side of `over` that `notch` is in."""
        if notch is None:
            return ""
        normal = getattr(self.joint, over).ref_sides[notch.ref_side_index].normal
        incidence = beam_ref_side_incidence_with_vector(getattr(self.joint, role), normal, ignore_ends=True)
        side = self._side_at(role, max(incidence, key=incidence.get), over)
        return f"{role}.{seen_from(self.design, role, side, over)}" if side else ""

    def _own_or_theirs(self, selected: str | None) -> list[dict]:
        """The place and sizes of the selected mortise or notch, where it fits something, and which are its own."""
        fits = self._fits(selected)
        if not fits or not fits["with"]:
            return []
        step = next(one for one in self.design["steps"] if one["id"] == selected)
        rows, moved = [], False
        for one in own_fields(step["kind"]):
            value, own = fits["values"][one.key], bool(step["fields"][one.key])
            if (one.section == "Place" and not own) or (one.key == "heel_depth" and fits["values"]["shape"] != "double"):
                continue
            moved = moved or one.section == "Place"
            ref = {"side": f"{step['fields']['beam']}.{value}", "plane": value}.get(one.type, "")
            text = self._ref_words(ref) if ref else dict(one.options).get(value, value)
            text = f"{text}{one.unit}" if one.unit == "°" else f"{text} {one.unit}".strip()
            rows.append({"what": one.label.lower(), "planes": [[ref, text]], "note": "its own" if own else ""})
        place = {"what": "place", "planes": [["", f"where {fits['with']} comes in"]], "note": ""}
        return rows if moved else [place, *rows]

    def _shown_steps(self) -> list[dict]:
        steps = self.design["steps"][: self.marker]
        return [step for step in steps if not step.get("suppressed")]

    # ---- the viewport -----------------------------------------------------------------------

    def _marks(self, selected: str | None) -> list[TimelineMark]:
        preview, marks = self.preview, []
        for step in self._shown_steps():
            step_id, chosen = step["id"], step["id"] == selected
            made = f"@{step['fields'].get('name')}"
            if step_id in preview.planes:
                color = display.SELECTED_COLOR if chosen else display.PLANE_COLOR
                plane = preview.planes[step_id]
                square = display.plane_mesh(plane, self.size, around=self.location)
                arrow = display.plane_arrow(plane, self.size, around=self.location)
                marks.append(TimelineMark(square, color, 0.45 if chosen else 0.15, made))
                marks.append(TimelineMark(arrow, color, 1.0, made))
            if step_id in preview.points:
                color = display.SELECTED_COLOR if chosen else display.POINT_COLOR
                ball = display.point_mesh(preview.points[step_id], 0.12 * self.thickness)
                marks.append(TimelineMark(ball, color, 0.9, made))
            if step_id in preview.anchors:
                color = display.SELECTED_COLOR if chosen else display.ANCHOR_COLOR
                for geometry, what in display.anchor_glyphs(preview.anchors[step_id], 0.5 * self.thickness):
                    marks.append(TimelineMark(geometry, color, 0.45 if what == "face" else 1.0))
            if chosen:
                marks.extend(self._removed_by(step_id))
                marks.extend(self._named_by(step))
        if selected and selected.startswith("base:"):
            marks.extend(self._removed_by(selected))
        for card in self._planes_used()[0]:
            if card["id"] == selected:
                see_through = 0.45 if len(card["planes"]) == 1 else 0.12
                for plane in card["planes"]:
                    square = display.plane_mesh(plane, self.size, around=self.location)
                    arrow = display.plane_arrow(plane, self.size, around=self.location)
                    marks.append(TimelineMark(square, display.SELECTED_COLOR, see_through))
                    marks.append(TimelineMark(arrow, display.SELECTED_COLOR, 1.0))
        return marks

    def _removed_by(self, step_id: str) -> list[TimelineMark]:
        marks = []
        for beam, feature in self._features_of(step_id):
            meshes = self._wood(feature, beam)
            if not meshes and (plane := display.feature_mesh(feature, beam)) is not None:
                meshes = [plane]  # a cut where the beam ends already: show where it is
            elif display.feature_kind(feature) == "JackRafterCut":
                marks.append(TimelineMark(display.cut_plane(feature, beam), display.REMOVED_COLOR, 0.18))
            # copies: what is drawn again needs a guid of its own, as the drawing before it is taken away by guid
            marks.extend(TimelineMark(mesh.copy(), display.REMOVED_COLOR, 0.55) for mesh in meshes)
        return marks

    def _wood(self, feature: Any, beam: Any) -> list:
        """The wood `feature` takes, worked out once: it is drawn, and the panel says if there is none."""
        if id(feature) not in self._removed:
            self._removed[id(feature)] = display.removed_meshes(feature, beam)
        return self._removed[id(feature)]

    def _named_by(self, step: dict) -> list[TimelineMark]:
        """The points the selected step's fields name."""
        named = []
        for spec in STEP_KINDS.get(step["kind"], {"fields": []})["fields"]:
            value = step["fields"].get(spec.key)
            if not isinstance(value, str) or not value:
                continue
            # Only points: a side or an axis is shown while the pointer is on its field, and would cover the wood taken.
            if spec.type in REFERENCE_TYPES and (value == JOINT or value.endswith(tuple(BEAM_POINTS))):
                named.append(value)
        found = [(ref, self.geometry(ref)) for ref in dict.fromkeys(named)]
        return [TimelineMark(geometry, display.SIDE_COLOR, 0.6, ref) for ref, geometry in found if geometry is not None]

    # ---- references -------------------------------------------------------------------------

    def _resolve(self, ref: str | None) -> Plane | Point | None:  # noqa: PLR0911 - one answer per kind of reference
        """What `ref` names, in millimetres, if that is a plane or a point."""
        if self.joint is None or self.location is None or not ref:
            return None
        if ref == JOINT:
            return self.location
        if ref.startswith("@"):
            for step in self.design["steps"]:
                if makes(step["kind"]) and step["fields"].get("name") == ref[1:]:
                    return self.preview.planes.get(step["id"]) or self.preview.points.get(step["id"])
            return None
        named = side_of(ref)
        if named is None or named[0] not in self.design["roles"]:
            return None
        role, key = named
        if key in BEAM_POINTS:
            return self._beam_point(role, key)
        if relative(key)[0] in SIDES:
            index = side_index(self.joint, role, key)
            return None if index is None else Plane.from_frame(getattr(self.joint, role).ref_sides[index])
        return None

    def _beam_point(self, role: str, key: str) -> Point:
        beam = getattr(self.joint, role)
        near, _ = beam.endpoint_closest_to_point(self.location)
        at_start = (near == "start") == (key == "joint_point")
        return beam.centerline.start if at_start else beam.centerline.end

    def geometry(self, ref: str) -> Data | None:
        """What `ref` names, drawn: a side or plane as a surface, a point as a ball, an axis as a line."""
        if self.joint is None or self.location is None:
            return None
        named = side_of(ref)
        if named is not None and named[0] in self.design["roles"]:
            beam = getattr(self.joint, named[0])
            if named[1] == AXIS:
                return display.axis_arrow(self.joint, beam)
            if relative(named[1])[0] in SIDES:
                index = side_index(self.joint, *named)
                return None if index is None else display.side_mesh(beam, index)
        found = self._resolve(ref)
        if isinstance(found, Plane):
            return display.plane_mesh(found, self.size, around=self.location)
        return None if found is None else display.point_mesh(found, 0.15 * self.thickness)

    # ---- picking ----------------------------------------------------------------------------

    def pick(self, request: dict[str, Any]) -> Pick:
        """The nearest of the request's hits that the field can hold."""
        if self.joint is None or self.location is None:
            return Pick()
        for hit in request.get("hits") or ():
            ref = self._picked(hit, request)
            if ref is not None:
                whole = f"{request['beam']}.{ref}" if request.get("type") == "side" else ref
                return Pick(ref=ref, label=self._label(ref, request), geometry=self.geometry(whole))
        return Pick()

    def _picked(self, hit: dict[str, Any], request: dict[str, Any]) -> str | None:
        kind, index = request.get("type", ""), hit.get("beam")
        at = Point(*[value / display.SCALE for value in hit["point"]])
        if kind == "side":
            return self._picked_side(hit, request, at)
        if index is None:
            ref = hit.get("ref")
        else:
            role = self.design["roles"][index]
            if kind in ("direction", "axis") and request.get("shift"):
                ref = f"{role}.{AXIS}"
            elif kind in ("point", "pivot"):
                ref = self._nearest_point(role, at)
            else:
                side = self._nearest_side(role, at, self._keys(role, tuple(SIDES), request))
                ref = f"{role}.{side}" if side else None
        offered = references(self.design, request.get("stepId"))
        return ref if ref in {value for value, _, what in offered if what in ACCEPTS.get(kind, ())} else None

    def _picked_side(self, hit: dict[str, Any], request: dict[str, Any], at: Point) -> str | None:
        """A long side of the field's own beam: clicked on the beam, or on what is drawn over it."""
        if hit.get("beam") is not None:
            role = self.design["roles"][hit["beam"]]
            return self._nearest_side(role, at, self._keys(role, LONG_SIDES, request)) if role == request.get("beam") else None
        named = side_of(hit["ref"]) if hit.get("ref") else None
        return named[1] if named and named[0] == request.get("beam") and relative(named[1])[0] in LONG_SIDES else None

    def _keys(self, role: str, sides: tuple[str, ...], request: dict[str, Any]) -> tuple[str, ...]:
        """The sides of a beam that can be picked: relative to the beam the field has, or to the step's own."""
        step = next((one for one in self.design["steps"] if one["id"] == request.get("stepId")), None)
        if step is None or len(self.design["roles"]) == PAIR:
            return sides
        value, own = str(step["fields"].get(request.get("field"), "")), step["fields"].get("beam")
        named = (own, value) if request.get("type") == "side" else side_of(value)
        if named is not None and named[0] == role:
            other = relative(named[1])[1]
        else:
            other = own if own not in (None, role) else beam_met(self.design, role)
        return tuple(seen_from(self.design, role, side, other) if side in LONG_SIDES else side for side in sides)

    def _nearest_side(self, role: str, at: Point, keys: tuple[str, ...]) -> str | None:
        gaps = {}
        for key in keys:
            index = side_index(self.joint, role, key)
            if index is not None:
                plane = Plane.from_frame(getattr(self.joint, role).ref_sides[index])
                gaps[key] = abs(plane.normal.dot(at - plane.point))
        return min(gaps, key=gaps.__getitem__) if gaps else None

    def _nearest_point(self, role: str, at: Point) -> str:
        points = {JOINT: self.location, **{f"{role}.{key}": self._beam_point(role, key) for key in BEAM_POINTS}}
        return min(points, key=lambda ref: at.distance_to_point(points[ref]))

    def _label(self, ref: str, request: dict[str, Any]) -> str:
        if request.get("type") == "side":
            return f"{request.get('beam')}: {self._words(request['beam'], ref)}"
        return next((label for value, label, _ in references(self.design, request.get("stepId")) if value == ref), ref)

    # ---- dimensions -------------------------------------------------------------------------

    def _dimensions(self, selected: str | None) -> list[dict]:
        """Each measured distance, with its two ends in viewer units."""
        found = []
        for step in self._shown_steps():
            if step["kind"] != "distance" or step["id"] not in self.preview.results:
                continue
            start, end = self._resolve(step["fields"].get("start")), self._resolve(step["fields"].get("end"))
            if start is None or end is None:
                continue
            if isinstance(start, Plane):
                start = start.closest_point(self.location if isinstance(end, Plane) else end)
            if isinstance(end, Plane):
                end = end.closest_point(start)
            name = step["fields"].get("name") or step["label"]
            found.append(
                {
                    "id": step["id"],
                    "a": [value * display.SCALE for value in start],
                    "b": [value * display.SCALE for value in end],
                    "text": f"{name} = {_formatted(self.preview.results[step['id']])} mm",
                    "selected": step["id"] == selected,
                }
            )
        return found

    def _opened_dimensions(self, selected: str | None) -> list[dict]:
        """The distance measured by the selected card of the joint started from, if it is one."""
        step = next((card.get("step") for card in self._planes_used()[0] if card["id"] == selected), None)
        measured = [] if step is None or self.opened is None else self.opened._dimensions(step)  # noqa: SLF001
        return [one for one in measured if one["id"] == step]


def _formatted(value: Any) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def _in_numbers(values: dict[str, Any]) -> list[tuple[str, Any]]:
    """A processing's values; an outline or a surface, which is one value in BTLx, by the numbers it is made of."""
    shown = []
    for name, value in values.items():
        if hasattr(value, "polyline"):
            shown += [("Corners", len(value.polyline) - 1), ("Depth", value.depth)]
        elif hasattr(value, "segments"):  # an outline with curves
            shown += [("Corners", len(value.segments)), ("Depth", value.depth)]
        elif hasattr(value, "count_u"):
            shown.append(("ControlPoints", f"{value.count_u} x {value.count_v}"))
        else:
            shown.append((name, value))
    return shown


def _machine_value(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def vocabulary() -> dict[str, Any]:
    """What the panels need to draw their forms: the kinds of step and parameter, the sides, the topologies."""
    return {
        "stepKinds": {
            kind: {
                "label": spec["label"],
                "help": spec["help"],
                "category": spec["category"],
                "makes": spec.get("makes"),
                "parts": list(spec.get("parts", ())),
                "fits": FITS.get(kind, ("", ""))[1],
                "fields": [
                    {
                        "key": one.key,
                        "label": one.label,
                        "name": name_of(kind, one.key),
                        "type": one.type,
                        "section": one.section,
                        "unit": one.unit,
                        "help": one.help,
                        "options": [list(option) for option in one.options],
                        "instead_of": list(one.instead_of),
                        "only_with": one.only_with,
                        "found": one.found,
                    }
                    for one in spec["fields"]
                ],
            }
            for kind, spec in STEP_KINDS.items()
        },
        "parameterKinds": PARAMETER_KINDS,
        "sides": {key: SIDES[key] for key in LONG_SIDES},
        "categories": {key: {"label": label, "help": text} for key, (label, text) in CATEGORIES.items()},
        "order": {
            "categories": list(CATEGORIES),
            "stepKinds": [kind for kind, spec in STEP_KINDS.items() if not spec.get("hidden")],
            "topologies": list(TOPOLOGIES),
            "sides": list(LONG_SIDES),
        },
        "topologies": {key: label for key, (label, _, _) in TOPOLOGIES.items()},
        "measurements": {key: text for key, (text, _) in MEASUREMENTS.items()},
        "functions": {key: text for key, (_, text) in FUNCTIONS.items()},
    }
