"""Which timeline the bridge is showing: the open module's design, and what is selected in it.

The module's text and the design in its Fixture file are the only copies of
the joint (ADR-0024). Every message from the editor brings the one, the bridge
reads the other, and `follow` compares them; an edit in the panels answers with
the text to put in place, and leaves the design to be kept in `design`. What is
held here is only what the files have no room for: the selected step and beam,
the designs Undo goes back to, which design each text was written from, and
which modules are looked at as code.

No geometry and no threads: the bridge (`joint_editor.server`) runs what this
says to run, and draws it.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from dataclasses import field
from typing import Any

from joint_editor.timeline.catalogue import STEP_KINDS
from joint_editor.timeline.codegen import generate
from joint_editor.timeline.edits import EDITS
from joint_editor.timeline.edits import EditError
from joint_editor.timeline.edits import edited
from joint_editor.timeline.source import carried
from joint_editor.timeline.source import design_in
from joint_editor.timeline.source import untouched

# How many edits Undo goes back.
HISTORY = 100

# How many texts the design is remembered of. A slider drag is one Undo, but dozens of texts.
WRITTEN = 1000

# What a module is to the panels: a timeline, one changed by hand since, or code that never had one.
TIMELINE = "timeline"
LOCKED = "locked"
CODE = "code"


@dataclass
class _History:
    """The designs of one module before and after the one it has now."""

    undo: list[dict] = field(default_factory=list)
    redo: list[dict] = field(default_factory=list)
    # The key of the last edit, if it merges with the next: a slider drag is one step back.
    merging: str | None = None


class TimelineSession:
    """The timeline of whichever module the editor is on."""

    def __init__(self) -> None:
        self.mode = CODE
        self.design: dict | None = None
        self.selected: str | None = None
        # Which of its two processings, where the selected step is one in each beam.
        self.part = 0
        # How far the timeline is shown: the number of processings of the joint started from and of steps, and the card
        # it is `at`; None is all of it. Only looked at: nothing of it is in the design.
        self.shown: dict[str, Any] | None = None
        # The role of the beam clicked in the view: the one a new step is for.
        self.beam: str | None = None
        # Which modules are shown as code though they may be timelines (ADR-0022).
        self._as_code: set[str | None] = set()
        self._module: str | None = None
        self._source: str | None = None
        self._stored: dict | None = None
        # The design each text was written from, by module and text: undone in the
        # editor, the text goes back alone, and the Fixture file has a later design.
        self._written: dict[tuple[str, str], dict] = {}
        self._histories: dict[str, _History] = {}

    @property
    def active(self) -> bool:
        """Whether the open module is a timeline the panels can edit, and is shown as one."""
        return self.mode == TIMELINE and not self.as_code

    @property
    def as_code(self) -> bool:
        """Whether the open module is looked at as code: its code is worked on, as if it had no timeline."""
        return self._module in self._as_code

    @property
    def history(self) -> _History:
        """The open module's history."""
        return self._histories.setdefault(self._module or "", _History())

    def follow(self, module_path: str, source: str, stored: dict | None) -> bool:
        """Take `source` as what the module at `module_path` now says, and `stored` as its Fixture file's design.

        Answers whether `design` should be stored instead, `source` being what an earlier one wrote.
        """
        if module_path == self._module and source == self._source and stored == self._stored:
            return False
        # Only then is it an undo; with another design in the file, somebody put that there.
        text_only = module_path == self._module and stored == self._stored
        if module_path != self._module:
            self.design, self.selected, self.beam, self.shown = None, None, None, None
        self._module, self._source, self._stored = module_path, source, stored

        # A module from before ADR-0024 has its own; put back by an undo, it is the one that wrote the text.
        design = design_in(source) or stored
        if design is None:
            # Mid-keystroke the whole file is unreadable, its design included: that is a hand
            # edit like any other, and the design it had is still the one to go back to.
            self.mode = LOCKED if self.design is not None and "JOINT_DESIGN" in source else CODE
            return False
        key = (module_path, source)
        matches = untouched(source, design)
        earlier = self._written.get(key) if text_only and not matches else None
        if earlier is not None:
            matches, design, self._stored = True, earlier, earlier
        if matches:
            self._written[key] = design
            if len(self._written) > WRITTEN:
                del self._written[next(iter(self._written))]
        self.design = design
        self.mode = TIMELINE if matches else LOCKED
        if not any(step["id"] == self.selected for step in design["steps"]):
            self.selected = None
        if self.shown is not None and self.shown["steps"] > len(design["steps"]):
            self.shown = None
        if self.beam not in design["roles"]:
            self.beam = None
        return earlier is not None

    def run_source(self, source: str) -> str:
        """What to Run for `source`: itself, or only as much of it as is shown."""
        if not self.active or self.design is None or self.shown is None:
            return source
        return generate(self.drawn, until_marker=True).source

    @property
    def drawn(self) -> dict | None:
        """The design, with how far it is shown."""
        if self.design is None:
            return None
        shown = self.shown or {"made": None, "steps": None}
        return {**self.design, "made": shown["made"], "marker": shown["steps"]}

    def edit(self, action: str, data: dict[str, Any]) -> str | None:
        """The module's text after an action in the panels; `None` if it changes nothing.

        The text can be the one there was, where only `design` changed.

        Raises
        ------
        EditError
            If the design does not allow the action.
        """
        if self.design is None or not (self.active or action in ("to_code", "back_to_timeline")):
            return None
        history = self.history
        if action in ("to_code", "back_to_timeline"):
            return self._switch(action, drop=bool(data.get("drop")))
        if action in ("undo", "redo"):
            designs, target = (history.undo, history.redo) if action == "undo" else (history.redo, history.undo)
            if not designs:
                return None
            target.append(self.design)
            history.merging = None
            self.design = designs.pop()
            return generate(self.design).source

        after, added = edited(self.design, action, data, self.selected)
        source = generate(after).source
        try:
            ast.parse(source)
        except (SyntaxError, ValueError):
            message = "that does not make valid Python, so it was not done"
            raise EditError(message) from None
        merge = data.get("merge")
        if after != self.design:
            if merge is None or merge != history.merging or not history.undo:
                history.undo.append(self.design)
                del history.undo[:-HISTORY]
            history.redo.clear()
        history.merging = merge
        if added:
            self.selected, self.part, self.shown = added, 0, None
        if after == self.design:
            return None
        self.design = after
        return source

    def _switch(self, action: str, *, drop: bool) -> str | None:
        """Go from no-code to code, or back (ADR-0022): with the numbers changed in the code, or `drop` all changes."""
        if action == "to_code":
            self._as_code.add(self._module)
            return None
        before = self.design
        if before is None or self.mode == TIMELINE:
            self._as_code.discard(self._module)
            return None
        after = before if drop else carried(self._source or "", before)
        if after is None:
            message = "Only changed numbers can go back to no-code mode, and there is more than that in your code."
            raise EditError(message)
        if after != before:
            self.history.undo.append(before)
            self.history.redo.clear()
            self.history.merging = None
        self._as_code.discard(self._module)
        self.design = after
        return generate(after).source

    def viewed(self) -> str | None:
        """What to show of the design: the selected step, or the one processing of a pair, as `view` names it."""
        step = next((one for one in (self.design or {}).get("steps", ()) if one["id"] == self.selected), None)
        if step is not None and STEP_KINDS.get(step["kind"], {}).get("parts"):
            return f"{self.selected}:{self.part}"
        return self.selected

    def lines(self) -> tuple[int, int] | None:
        """The selected step's lines in the module, 1-based and inclusive."""
        if not self.active or self.design is None or self.selected is None:
            return None
        return generate(self.design).lines.get(self.selected)

    def state(self) -> dict[str, Any]:
        """The panels' half of the state: what the design is, as opposed to what it came to (`view`)."""
        history = self.history
        return {
            "mode": self.mode,
            "asCode": self.as_code,
            "design": self.design if self.active else None,
            "topology": self.design["topology"] if self.design else None,
            "selected": self.selected,
            "part": self.part,
            "at": self.shown and self.shown["at"],
            "beam": self.beam if self.active else None,
            "canUndo": self.active and bool(history.undo),
            "canRedo": self.active and bool(history.redo),
        }


def handles(action: str) -> bool:
    """Whether `action` is one that changes the design, and so `TimelineSession.edit`'s."""
    return action in EDITS or action in ("undo", "redo", "to_code", "back_to_timeline")
