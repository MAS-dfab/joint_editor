"""What each action in the timeline's panels does to a design.

Pure, and free of geometry: a design and a message in, the next design out.
The bridge writes the result to the developer's file (`session`), so an
action that cannot be done raises `EditError` with the reason in words, and
nothing is written.
"""

from __future__ import annotations

import copy
import keyword
import re
from typing import Any

from joint_editor.timeline import catalogue
from joint_editor.timeline.catalogue import relative
from joint_editor.timeline.design import LONG_SIDES
from joint_editor.timeline.design import PAIR
from joint_editor.timeline.design import PARAMETER_KINDS
from joint_editor.timeline.design import REFERENCE_KINDS
from joint_editor.timeline.design import TOPOLOGIES
from joint_editor.timeline.design import fitting
from joint_editor.timeline.design import goes_down_to
from joint_editor.timeline.design import lap_down_to
from joint_editor.timeline.design import lap_left_open
from joint_editor.timeline.design import new_beam
from joint_editor.timeline.design import new_parameter
from joint_editor.timeline.design import new_step
from joint_editor.timeline.design import remove_role
from joint_editor.timeline.design import rename_parameter
from joint_editor.timeline.design import rename_references
from joint_editor.timeline.design import rename_role
from joint_editor.timeline.design import runs_along
from joint_editor.timeline.design import seen_from
from joint_editor.timeline.design import side_of
from joint_editor.timeline.library import setting

# The topologies of two beams, L and T, and what each is called with a third beam.
WITH_MORE_BEAMS = {"L": "Y"}
WITH_TWO_BEAMS = {"Y": "L"}


class EditError(ValueError):
    """An action the design does not allow, said in words the developer can act on."""


def _name(value: object) -> str:
    """`value` as a name the code can use: it becomes a class, an argument or a property."""
    name = str(value).strip()
    if not name.isidentifier() or keyword.iskeyword(name):
        message = f"{name!r} can't be a name in Python: use letters, digits and _, and no digit first"
        raise EditError(message)
    return name


def _index(design: dict, step_id: str) -> int:
    for index, step in enumerate(design["steps"]):
        if step["id"] == step_id:
            return index
    message = f"no step {step_id!r}"
    raise EditError(message)


def _set_design(design: dict, data: dict, _selected: str | None) -> None:
    field, value = data["field"], data["value"]
    if field == "roles":
        for old, new in zip(list(design["roles"]), [_name(role) for role in value], strict=True):
            if old != new:
                if new in design["roles"]:
                    message = f"{new!r} is another beam's role"
                    raise EditError(message)
                rename_role(design, old, new)
    elif field == "faces":
        index, role = value
        if role not in design["roles"] or role == design["roles"][index]:
            message = "a beam faces another beam"
            raise EditError(message)
        design["beams"][index]["faces"] = role
    elif field == "topology" and value not in TOPOLOGIES:
        message = f"unknown topology {value!r}"
        raise EditError(message)
    elif field in ("name", "description", "topology"):
        design[field] = _name(value) if field == "name" else value
    else:
        message = f"unknown field {field!r}"
        raise EditError(message)


def _add_parameter(design: dict, data: dict, _selected: str | None) -> None:
    design["parameters"].append(new_parameter(design, data.get("kind", "length")))


def _set_parameter(design: dict, data: dict, _selected: str | None) -> None:
    parameter, field, value = design["parameters"][data["index"]], data["field"], data["value"]
    if field == "name":
        name = _name(value)
        rename_parameter(design, parameter["name"], name)
        parameter["name"] = name
    elif field == "kind" and value in PARAMETER_KINDS:
        parameter["kind"] = value
    elif field in ("expression", "description"):
        parameter[field] = str(value)
        if field == "expression":  # as in Python, the value says what it is
            text = parameter[field].strip()
            if text in ("True", "False"):
                parameter["kind"] = "bool"
            elif parameter["kind"] == "bool" and text.replace(".", "", 1).lstrip("-").isdigit():
                parameter["kind"] = "number"
    elif field in ("min", "max"):
        parameter[field] = str(value).strip()
    elif field == "range":
        parameter["min"], parameter["max"] = (str(bound).strip() for bound in value)
    elif field == "exposed":
        parameter["exposed"] = bool(value)
    else:
        message = f"unknown field {field!r}"
        raise EditError(message)


def _remove_parameter(design: dict, data: dict, _selected: str | None) -> None:
    design["parameters"].pop(data["index"])


def _move_parameter(design: dict, data: dict, _selected: str | None) -> None:
    parameters, index = design["parameters"], data["index"]
    to = index + data["delta"]
    if 0 <= to < len(parameters):
        parameters.insert(to, parameters.pop(index))


def _add_step(design: dict, data: dict, selected: str | None) -> str:
    """Add a step after the selected one, or at the end; answers its id.

    It works on the beam `data` names, if it is a kind that works on one.
    """
    steps = design["steps"]
    if selected is not None and any(step["id"] == selected for step in steps):
        position = _index(design, selected) + 1
    else:
        position = len(steps)
    step = new_step(data["kind"], design, position, data.get("beam"))
    if step["kind"] in catalogue.DOWN_TO:
        half = lap_left_open(design, step["fields"]["beam"], steps[:position])
        if half is not None:  # the one that goes with the one there
            step["fields"].update(lap_down_to(design, step, goes_down_to(half), steps[:position]))
    steps.insert(position, step)
    return step["id"]


def _change_beam(design: dict, step: dict, field: str, value: str) -> None:
    """Turn a step round for another beam, so that it still fits: what it started with becomes what it starts with
    on that beam, and in what was changed since, the two beams change places.
    """
    fields, before, owner = step["fields"], step["fields"][field], step["fields"].get("beam")
    if before == value or before not in design["roles"]:
        return
    if field != "beam" and value != owner:
        return  # a third beam to go into: nothing to turn round
    position = _index(design, step["id"])
    beam = value if field == "beam" else before
    old = new_step(step["kind"], design, position, owner)["fields"]
    new = new_step(step["kind"], design, position, beam)["fields"]
    known = old.get("beam") == owner and new.get("beam") == beam and not goes_down_to(step)
    names = {before: value, value: before}
    either = re.compile(rf"\b({re.escape(before)}|{re.escape(value)})\b")
    for key, now in fields.items():
        if not isinstance(now, str) or key == "name":
            continue
        if known and (now == old.get(key) or (step["kind"] == "lap" and key == "plane" and runs_along(now, owner))):
            fields[key] = new[key]
        elif not now.startswith("@"):
            fields[key] = either.sub(lambda found: names[found[1]], _said_whole(design, step["kind"], key, now, owner))
    if len(design["roles"]) > PAIR:  # and back to the short way to say a side
        for key, now in fields.items():
            side, other = relative(now) if isinstance(now, str) else ("", None)
            role, _, side = side.rpartition(".")
            if other is not None and side in LONG_SIDES:
                fields[key] = (f"{role}." if role else "") + seen_from(design, role or beam, side, other)


def _said_whole(design: dict, kind: str, key: str, value: str, beam: str) -> str:
    """A side with the beam it is relative to, where there are several it could be; anything else as it is."""
    type_ = next((field.type for field in catalogue.STEP_KINDS[kind]["fields"] if field.key == key), "")
    role, side = (beam, value) if type_ == "side" else side_of(value) or (None, "") if type_ in catalogue.REFERENCE_TYPES else (None, "")
    if len(design["roles"]) == PAIR or role not in design["roles"] or side not in LONG_SIDES:
        return value
    return f"{value}>{design['beams'][design['roles'].index(role)]['faces']}"


def _made_otherwise(design: dict, step: dict, field: str, value: str) -> None:
    """Turn a lap with a depth into one down to a plane, a mortise that fits a tenon into one on its own, and back,
    with what else that needs."""
    kind, fields = step["kind"], step["fields"]
    if field == catalogue.DOWN_TO.get(kind) and bool(value) != bool(goes_down_to(step)):
        position = _index(design, step["id"])
        if value:
            fields.update(lap_down_to(design, step, value, design["steps"][:position]))
        else:
            fields.update(new_step(kind, design, position, fields["beam"])["fields"])
    if field == catalogue.FITS.get(kind, ("",))[0] and bool(value) != bool(fields[field]):
        fields.update(fitting(design, step, value))


def _set_step(design: dict, data: dict, _selected: str | None) -> None:
    step, field, value = design["steps"][_index(design, data["id"])], data["field"], data["value"]
    if field == "label":
        step["label"] = str(value).strip() or catalogue.STEP_KINDS[step["kind"]]["label"]
    elif field == "condition":
        step["condition"] = str(value)
    elif field == "suppressed":
        step["suppressed"] = bool(value)
    elif field in step["fields"]:
        if field == "name" and step["kind"] in REFERENCE_KINDS:
            value = _name(value)
            rename_references(design, step["fields"]["name"], value)
        if field in ("beam", "into", "other") and value in design["roles"]:
            _change_beam(design, step, field, value)
        _made_otherwise(design, step, field, value)
        if step["kind"] in catalogue.DOWN_TO and field == "way":
            step["fields"]["start"] = ""  # it starts from the beam's side that faces that way
        if step["kind"] in catalogue.DOWN_TO and field == "other":
            step["fields"].update(wall_a="", wall_b="")  # the sides of that beam
        step["fields"][field] = value
    else:
        message = f"unknown field {field!r}"
        raise EditError(message)


def _remove_step(design: dict, data: dict, _selected: str | None) -> None:
    design["steps"].pop(_index(design, data["id"]))


def _move_step(design: dict, data: dict, _selected: str | None) -> None:
    steps = design["steps"]
    step = steps.pop(_index(design, data["id"]))
    steps.insert(max(0, min(len(steps), data["to"])), step)


def _add_beam(design: dict, _data: dict, _selected: str | None) -> None:
    role, spec = new_beam(design)
    design["roles"].append(role)
    design["beams"].append(spec)
    if len(design["roles"]) == PAIR + 1:
        design["topology"] = WITH_MORE_BEAMS.get(design["topology"], "K")


def _remove_beam(design: dict, data: dict, _selected: str | None) -> None:
    remove_role(design, int(data["index"]))
    if len(design["roles"]) == PAIR:
        design["topology"] = WITH_TWO_BEAMS.get(design["topology"], "T")


def _set_base_value(design: dict, data: dict, _selected: str | None) -> None:
    """Set one of the numbers of the joint started from; None leaves it to the joint again."""
    base = design.get("base")
    if not base:
        message = "this joint does not start from another one"
        raise EditError(message)
    one, value = setting(base["joint"], data["name"]), data.get("value")
    values = base.setdefault("values", {})
    if value is None or value == "":
        values.pop(one.name, None)
    else:
        values[one.name] = one.clean(value)


EDITS = {
    "set_base_value": _set_base_value,
    "set_design": _set_design,
    "add_parameter": _add_parameter,
    "set_parameter": _set_parameter,
    "remove_parameter": _remove_parameter,
    "move_parameter": _move_parameter,
    "add_step": _add_step,
    "set_step": _set_step,
    "remove_step": _remove_step,
    "move_step": _move_step,
    "add_beam": _add_beam,
    "remove_beam": _remove_beam,
}


def edited(
    design: dict, action: str, data: dict[str, Any], selected: str | None = None
) -> tuple[dict, str | None]:
    """`design` after `action`, and the id of the step it added, if it added one.

    Raises
    ------
    EditError
        If the design does not allow it. `design` itself is never changed.
    """
    after = copy.deepcopy(design)
    try:
        added = EDITS[action](after, data, selected)
    except EditError:
        raise
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else f"{action}: {exc!r}"
        raise EditError(message) from exc
    return after, added
