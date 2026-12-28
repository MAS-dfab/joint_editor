"""The timeline and the Fixture sets, from the design in a file to what the bridge answers (ADR-0019, ADR-0020)."""

from __future__ import annotations

import contextlib
import copy
import json
import math
import time
from dataclasses import replace

import numpy as np
import pytest
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Rotation
from compas_brep import Brep

from joint_editor import fixture_file
from joint_editor import server
from joint_editor.cli import main
from joint_editor.fixture import BeamSpec
from joint_editor.fixture import Fixture
from joint_editor.run import run
from joint_editor.server import Bridge
from joint_editor.situation import arrange
from joint_editor.situation import situation
from joint_editor.stock import choose_fixture
from joint_editor.stock import fixtures_for
from joint_editor.stock import stock_fixtures
from joint_editor.timeline.codegen import ORIGIN
from joint_editor.timeline.codegen import generate
from joint_editor.timeline.design import new_step
from joint_editor.timeline.design import normalized
from joint_editor.timeline.display import mesh_of
from joint_editor.timeline.edits import EditError
from joint_editor.timeline.session import TimelineSession
from joint_editor.timeline.source import FORMER_ORIGIN
from joint_editor.timeline.source import carried
from joint_editor.timeline.source import design_in
from joint_editor.timeline.source import untouched
from joint_editor.timeline.templates import BEAMS
from joint_editor.timeline.templates import RETIRED
from joint_editor.timeline.templates import TEMPLATES
from joint_editor.timeline.templates import template
from joint_editor.timeline.view import _Scene
from joint_editor.timeline.view import view

PATH = "joint.py"


def _design(template="t_butt"):
    return RETIRED[template]() if template in RETIRED else TEMPLATES[template][2]()


def _source(template="t_butt"):
    return generate(_design(template)).source


# --- Fixture sets ------------------------------------------------------------


@pytest.mark.parametrize("topology", ["TOPO_T", "TOPO_L", "TOPO_X"])
def test_every_stock_topology_comes_with_several_fixtures(topology):
    assert len(stock_fixtures(topology)) >= 4


@pytest.mark.parametrize(("angle", "slope"), [(90, 0), (60, 0), (45, 30)])
def test_beams_are_put_at_the_angle_and_slope_they_are_asked_for(angle, slope):
    beams = arrange(stock_fixtures("TOPO_T")[0].fixture.beams, angle=angle, slope=slope)

    meeting = situation(beams)
    assert (meeting.angle, meeting.slope) == (pytest.approx(angle), pytest.approx(slope))


def test_own_fixtures_come_before_the_stock_ones_and_keep_the_rest_of_the_file(tmp_path):
    path = tmp_path / "joint.fixture.json"
    beams = stock_fixtures("TOPO_T")[0].fixture.beams
    fixture_file.add_fixture(path, "Roof", beams)
    data = json.loads(path.read_text())
    path.write_text(json.dumps({**data, "params": {"gap": 3}}))

    assert fixture_file.add_fixture(path, "Roof", beams) == "Roof 2"
    fixture_file.rename_fixture(path, "Roof 2", "Floor")

    offered = fixtures_for(_source(), path)
    assert [one.name for one in offered[:2]] == ["Roof", "Floor"]
    assert offered[0].fixture.params == {"gap": 3}
    assert not offered[2].own


def test_a_file_of_fixtures_only_is_a_fixture_by_its_first(tmp_path):
    path = tmp_path / "joint.fixture.json"
    fixture_file.add_fixture(path, "Roof", stock_fixtures("TOPO_T")[0].fixture.beams)

    assert len(Fixture.from_json(path).beams) == 2


def test_removing_the_last_fixture_removes_the_file(tmp_path):
    path = tmp_path / "joint.fixture.json"
    fixture_file.add_fixture(path, "Roof", stock_fixtures("TOPO_T")[0].fixture.beams)

    fixture_file.remove_fixture(path, "Roof")

    assert not path.exists()


# --- A file that generates and reads back -------------------------------------


@pytest.mark.parametrize("template", [*TEMPLATES, *RETIRED])
def test_a_template_reads_back_untouched_and_runs(template):
    source = _source(template)
    design = _design(template)

    assert untouched(source, design)
    topology = design["topology"]
    fixture = Fixture(beams=BEAMS[template][1]) if template in BEAMS else stock_fixtures(f"TOPO_{topology}")[0].fixture
    result = run(source, fixture, filename=PATH)
    assert result.load_failure is None
    # A finding about this one template, not about the timeline: see ADR-0020.
    if template != "pegged_tenon":
        assert all(step["status"] == "ok" for step in _statuses(design, fixture))


def _upright(fixture):
    return replace(fixture, beams=tuple(replace(beam, width=60, height=120) for beam in fixture.beams))


def test_the_beams_of_a_rotational_lap_fill_each_other():
    fixture = _upright(stock_fixtures("TOPO_X")[0].fixture)
    main, cross = _Scene(_design("rotational_lap"), fixture).preview.beams
    # what Anja's XRotationalLapJoint leaves of the same beams, with its floor at the same height
    assert main.geometry.volume == pytest.approx(6884823, abs=20)
    assert cross.geometry.volume == pytest.approx(7083171, abs=20)


def _crossing(angle):
    """Two beams in one plane that cross at `angle`, of the same size."""
    x, y = 500 * math.cos(math.radians(angle)), 500 * math.sin(math.radians(angle))
    lines = Line(Point(-x, -y, 0), Point(x, y, 0)), Line(Point(-500, 0, 0), Point(503, 0, 0))
    return Fixture(beams=[BeamSpec(line, 60, 120) for line in lines])


def _mesh_volume(beam):
    mesh = mesh_of(beam.geometry)
    faces = np.array([[mesh.vertex_coordinates(vertex) for vertex in mesh.face_vertices(face)] for face in mesh.faces()])
    return np.einsum("ij,ij->", faces[:, 0], np.cross(faces[:, 1], faces[:, 2])) / 6


def _inside(beam, points):
    """Which of the points lie in the beam: a ray from there leaves its surface an odd number of times.

    Overlaps of shapes with curved faces are not reliable enough to tell a touch from a clash.
    """
    mesh = mesh_of(beam.geometry)
    faces = np.array([[mesh.vertex_coordinates(vertex) for vertex in mesh.face_vertices(face)] for face in mesh.faces()])
    ray = np.array([0.3713, 0.2917, 0.8814])
    first, second = faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
    normal = np.cross(ray, second)
    size = (first * normal).sum(1)
    hit = abs(size) > 1e-12
    corner, first, second, normal, size = faces[hit, 0], first[hit], second[hit], normal[hit], size[hit]
    away = points[:, None] - corner[None]
    u = (away * normal).sum(2) / size
    turned = np.cross(away, first)
    v = (turned @ ray) / size
    ahead = (turned * second).sum(2) / size > 0
    return ((u >= 0) & (v >= 0) & (u + v <= 1) & ahead).sum(1) % 2 == 1


@pytest.mark.parametrize(
    ("joint", "angle"),
    [*(("rotational_lap", angle) for angle in (45, 60, 120, 135)), *(("rotational_chevron", angle) for angle in (60, 90, 120))],
)
def test_a_rotational_lap_closes_and_turns_out(joint, angle):
    preview = _Scene(_design(joint), _crossing(angle)).preview
    main, cross = preview.beams

    # by what is drawn on the page, so with no triangle too many; the kernel's own volume is off by some faces that curve
    lost = sum(beam.blank.volume - _mesh_volume(beam) for beam in (main, cross))
    assert lost == pytest.approx(60 * 60 * 120 / math.sin(math.radians(angle)), rel=0.005)

    joint = preview.joint
    section, across, _ = joint._lap_section(main, cross, joint.cross_beam_ref_side_index)
    axis = np.array(list(section.point + section.xaxis * joint.rotation_radius))
    width = 60 / math.sin(math.radians(angle))
    spread = np.random.default_rng(1).uniform([-width, -30, -120], [width, 30, 0], (4000, 3))
    points = np.array(list(section.point)) + spread @ np.array([list(section.xaxis), list(across), list(section.yaxis)])
    points = points[_inside(cross, points)]

    def clash(turn):
        """How many points of cross_beam are in main_beam once that is turned."""
        turned = np.array(Rotation.from_axis_and_angle(list(across), turn))[:3, :3]
        return _inside(main, axis + (points - axis) @ turned).sum()

    # one way it comes out without touching, the other way it runs into the wood
    assert len(points) > 1000
    assert max(clash(turn) for turn in (0, 0.05, 0.2, 0.5)) <= 3
    assert clash(-0.2) > 50


@pytest.mark.parametrize("angle", [60, 90, 120, 150])
def test_beams_in_one_plane_are_lapped_from_opposite_sides(angle):
    design = _design("x_half_lap")
    main, cross = _Scene(design, _crossing(angle)).preview.beams
    crossing = 60 * 60 * 120 / math.sin(math.radians(angle))
    assert sum(beam.blank.volume - beam.geometry.volume for beam in (main, cross)) == pytest.approx(crossing, rel=0.001)
    overlap = Brep.from_boolean_intersection(main.geometry, cross.geometry)
    assert sum(abs(part.volume) for part in overlap) < 10


def test_an_older_file_keeps_its_sides_and_its_code():
    older = {key: value for key, value in _design("x_half_lap").items() if key != "face_to_face"}
    assert "facing" not in generate(normalized(older)).source
    assert "facing" in generate(_design("x_half_lap")).source


def test_a_rotational_lap_says_what_it_needs():
    design = _design("rotational_lap")
    sloped = next(one.fixture for one in stock_fixtures("TOPO_X") if one.name == "Sloped 15°")
    assert any("lie flat" in text for text in _Scene(design, sloped).preview.errors.values())
    next(one for one in design["parameters"] if one["name"] == "floor_depth")["expression"] = "110"
    assert any("no room to turn" in text for text in _Scene(design, _upright(stock_fixtures("TOPO_X")[0].fixture)).preview.errors.values())


@pytest.mark.parametrize("angle", [30, 45, 60])
def test_the_beams_of_a_multi_step_lap_fill_each_other(angle):
    x, y = 300 * math.cos(math.radians(angle)), 300 * math.sin(math.radians(angle))
    lines = Line(Point(-x, -y, 0), Point(x + 1, y + 1, 0)), Line(Point(-300, 0, 0), Point(301, 0, 0))
    fixture = Fixture(beams=[BeamSpec(line, 100, 100) for line in lines])

    beams = _Scene(_design("multi_step_lap"), fixture).preview.beams

    crossing = 100 * 100 * 100 / math.sin(math.radians(angle))
    lost = sum(beam.blank.volume - beam.geometry.volume for beam in beams)
    assert lost == pytest.approx(crossing, rel=0.01)
    overlap = Brep.from_boolean_intersection(beams[0].geometry, beams[1].geometry)
    assert sum(abs(part.volume) for part in overlap) < 10


def _statuses(design, fixture):
    shown = view(design, fixture, None)
    return [{"status": status} for status in shown.state["status"].values()]


def test_reformatting_is_not_a_hand_edit_but_a_comment_is():
    source, design = _source(), _design()

    assert untouched(source.replace("\n\n\n", "\n\n"), design)
    assert not untouched(source + "# mine\n", design)


def _with_design(source, design):
    """`source` as it was written before ADR-0024: with its design at the end."""
    comment = "# The design this file was generated from: the Joint Editor shows it as a timeline."
    return f"{source.replace(ORIGIN, FORMER_ORIGIN)}\n\n{comment}\nJOINT_DESIGN = {design!r}\n"


def _with_drawn_beams(design, *beams):
    """The module of `design` as it was written before ADR-0023: with its beams, as (start, end), in its design."""
    source, design = generate(design).source, copy.deepcopy(design)
    for beam, (start, end) in zip(design["beams"], beams, strict=True):
        beam.update(start=start, end=end, width=80, height=160, normal=[0, 0, 1])
    return _with_design(source, {**design, "version": 1})


DRAWN_T = ([0, 900, 0], [0, 0, 0]), ([-600, 0, 0], [600, 0, 0])


def test_the_design_is_not_in_the_module_and_one_that_has_it_still_is_a_timeline():
    source = _source()
    assert "JOINT_DESIGN" not in source

    older = _with_drawn_beams(_design(), *DRAWN_T)
    design = design_in(older)
    assert design["beams"][0]["start"] == [0, 900, 0]
    assert untouched(older, design)
    assert not untouched(older.replace("def add_features", "def add_feature"), design)
    assert generate(design).source == source


def test_a_file_from_before_the_beams_had_types_still_is_a_timeline():
    source = _source()
    older = _with_design(source, _design())
    older = older.replace("from compas_timber.elements import Beam\n", "").replace(" -> Beam:", ":")
    older = older.replace(" -> list[Beam]:", ":")
    assert "-> " not in older[: older.index("JOINT_DESIGN = ")]
    design = design_in(older)

    assert untouched(older, design)
    assert carried(older.replace("def add_features", "def add_feature"), design) is None
    assert not untouched(older.replace("def add_features(self):", "def add_features(self) -> None:"), design)


def test_a_new_joint_on_the_timeline_is_untouched_with_its_steps_beside_it(tmp_path, capsys):
    path = tmp_path / "corner_joint.py"

    assert main(["new", str(path), "--timeline", "l_miter"]) == 0

    source = path.read_text(encoding="utf-8")
    fixture_path = tmp_path / "corner_joint.fixture.json"
    design = fixture_file.read_timeline(fixture_path)
    assert design["name"] == "CornerJoint"
    assert untouched(source, design)
    assert capsys.readouterr().out.splitlines() == [str(path), str(fixture_path)]
    assert main(["params", str(path), str(fixture_path)]) == 0

    # Neither is written over, and neither is written without the other.
    path.unlink()
    assert main(["new", str(path), "--timeline", "l_miter"]) == 1
    assert not path.exists()


def test_a_file_with_only_a_timeline_leaves_the_beams_to_the_stock_fixtures(tmp_path):
    path = tmp_path / "joint.fixture.json"
    fixture_file.set_timeline(path, _design())

    assert not any(one.own for one in fixtures_for(_source(), path))
    assert choose_fixture(_source(), path).fixture == stock_fixtures("TOPO_T")[0].fixture


def test_changing_the_fixtures_keeps_the_timeline(tmp_path):
    path = tmp_path / "joint.fixture.json"
    beams = stock_fixtures("TOPO_T")[0].fixture.beams
    fixture_file.set_timeline(path, _design())

    fixture_file.add_fixture(path, "Roof", beams)
    fixture_file.remove_fixture(path, "Roof")
    assert fixture_file.only_timeline(path)
    fixture_file.set_fixture(path, Fixture(beams=beams, params={"gap": 3}))

    assert fixture_file.own_fixtures(path)[0].fixture.params == {"gap": 3}
    assert fixture_file.read_timeline(path) == _design()


# --- Numbers changed by hand, carried back (ADR-0022) -----------------------------


def _by_hand(source, *changes):
    """`source` with its code changed."""
    for old, new in changes:
        assert old in source
        source = source.replace(old, new)
    return source


def test_numbers_changed_by_hand_are_carried_into_the_design():
    source = _by_hand(_source("notched_t_butt"), ("mill_depth=20", "mill_depth=35.5"))

    design = carried(source, _design("notched_t_butt"))

    assert design["parameters"][0]["expression"] == "35.5"
    assert "mill_depth=35.5" in generate(design).source


def test_several_numbers_are_carried_at_once_and_a_negative_one_too():
    design = _design()
    design["parameters"] = [
        {"name": name, "expression": value, "kind": "length", "exposed": True, "description": "", "min": "", "max": ""}
        for name, value in (("one", "5"), ("two", "5"), ("three", "-7"))
    ]
    source = _by_hand(generate(design).source, ("two=5", "two=-6"), ("three=-7", "three=8"))

    after = carried(source, design)

    assert [one["expression"] for one in after["parameters"]] == ["5", "-6", "8"]


@pytest.mark.parametrize(
    "change",
    [
        ("def add_features(self):", "def add_features(self):\n        extra = 1"),
        ("mill_depth=20", "mill_depth=20 + 1"),
        ("# ---- Joinery", "# mine\n    # ---- Joinery"),
        ("class ", "clas "),
    ],
)
def test_anything_but_a_number_stays_code(change):
    source = _by_hand(_source("notched_t_butt"), change)

    assert carried(source, _design("notched_t_butt")) is None


def test_a_number_outside_its_parameters_range_stays_code():
    design = _design("notched_t_butt")
    design["parameters"][0].update(min="5", max="40")
    source = _by_hand(generate(design).source, ("mill_depth=20", "mill_depth=90"))

    assert carried(source, design) is None


# --- The beam a new step is for ---------------------------------------------------


# Steps that need a field picked before they work on a T: main_beam ends short of the joint's
# point, where a drilling starts out, and the other does the same with no beam chosen.
UNFINISHED = {
    ("drilling", "main_beam"),
    ("slot", "main_beam"),
}


@pytest.mark.parametrize("beam", ["main_beam", "cross_beam"])
@pytest.mark.parametrize("kind", ["extend", "cut", "double_cut", "lap", "slot", "drilling", "tenon"])
def test_a_step_works_on_the_chosen_beam(kind, beam):
    design = _design()
    design["steps"] = []

    step = new_step(kind, design, beam=beam)
    design["steps"].append(step)

    assert step["fields"]["beam"] == beam
    if (kind, beam) in UNFINISHED:
        return
    shown = view(design, stock_fixtures("TOPO_T")[0].fixture, None)
    assert shown.state["errors"] == {}


def _pocketed(topology, **fields):
    design = template(f"scratch:{topology}")
    design["steps"].append(step := new_step("room", design))
    step["fields"].update(fields)
    return design


@pytest.mark.parametrize("side", ["ref", "front", "opp", "back"])
@pytest.mark.parametrize("beam", ["main_beam", "cross_beam"])
@pytest.mark.parametrize("topology", ["L", "T", "X"])
def test_a_pocket_is_the_box_between_six_sides_of_the_beams(topology, beam, side):
    other = "cross_beam" if beam == "main_beam" else "main_beam"
    design = _pocketed(topology, beam=beam, other=other, side=side)
    assert "polyhedron_from_box_planes" in generate(design).source

    for named in stock_fixtures(f"TOPO_{topology}"):
        preview = _Scene(design, named.fixture).preview
        assert preview.errors == {}, named.name


def test_a_floor_that_tips_takes_as_much_wood_as_a_flat_one():
    """It tips about its middle, also between beams at a slant."""
    slant = next(named.fixture for named in stock_fixtures("TOPO_T") if named.name == "60°")
    flat, tipped = (
        _Scene(_pocketed("T", undercut=True, **angles), slant).preview.beams[1].geometry.volume
        for angles in ({}, {"inclination": "8", "slope": "-5"})
    )

    assert tipped == pytest.approx(flat, abs=10)


def test_a_joint_saved_with_options_a_pocket_had_still_opens():
    design = _pocketed("T", play="2", lean="0", turned="0", along="0", across="0")

    opened = normalized(json.loads(json.dumps(design)))

    assert view(opened, stock_fixtures("TOPO_T")[0].fixture, None).state["errors"] == {}
    assert "play" not in generate(opened).source


def test_a_beam_is_not_cut_with_its_own_plane():
    design = _design()
    design["steps"] += [new_step("plane", design)]  # on cross_beam
    design["steps"] += [new_step("move", design)]  # and one from that

    assert new_step("cut", design, beam="main_beam")["fields"]["plane"].startswith("@")
    assert new_step("cut", design, beam="cross_beam")["fields"]["plane"] == "main_beam.ref"


# --- The session ---------------------------------------------------------------


def _session(source=None, design=None):
    session = TimelineSession()
    session.follow(PATH, source or _source(), design or _design())
    return session


def _edit(session, action, **data):
    """An action in the panels, with the text and the design it makes kept as the bridge does."""
    source = session.edit(action, data)
    session.follow(PATH, source, session.design)
    return source


def test_a_module_that_never_had_a_timeline_is_code():
    session = TimelineSession()
    session.follow(PATH, "x = 1\n", None)

    assert session.mode == "code"


def test_a_hand_edit_locks_the_timeline_and_taking_it_back_unlocks_it():
    session = _session()

    session.follow(PATH, _source() + "# mine\n", _design())
    assert session.mode == "locked"
    assert session.edit("add_step", {"kind": "plane"}) is None

    session.follow(PATH, _source(), _design())
    assert session.active


def test_an_undo_in_the_editor_takes_the_design_back_with_it():
    session = _session()
    before, first = session.design, _source()
    after = _edit(session, "add_step", kind="plane")
    stored = session.design

    assert session.follow(PATH, first, stored)
    assert session.active
    assert session.design == before
    # And its redo, or the edit itself, where a message from before it came in late.
    assert session.follow(PATH, after, before)
    assert session.design == stored


def test_a_design_put_in_the_fixture_file_by_somebody_else_is_not_written_over():
    session = _session()
    other = _design()
    other["steps"].pop()

    assert not session.follow(PATH, _source(), other)
    assert session.mode == "locked"
    assert session.edit("back_to_timeline", {"drop": True}) == generate(other).source


def test_going_back_to_the_timeline_drops_the_hand_edits():
    session = _session(_source() + "# mine\n")

    assert session.edit("back_to_timeline", {"drop": True}) == _source()


def test_a_syntax_error_mid_keystroke_keeps_the_design_to_go_back_to():
    session = _session()

    session.follow(PATH, _source().replace("class ", "clas "), _design())

    assert session.mode == "locked"
    assert session.edit("back_to_timeline", {"drop": True}) == _source()


@pytest.mark.parametrize(
    ("action", "data"),
    [
        ("set_design", {"field": "name", "value": "not a name"}),
        ("set_design", {"field": "roles", "value": ["main beam", "cross_beam"]}),
        ("set_parameter", {"index": 0, "field": "name", "value": "class"}),
    ],
)
def test_an_edit_that_would_break_the_file_is_refused(action, data):
    session = _session(_source("tenon_mortise"), _design("tenon_mortise"))

    with pytest.raises(EditError, match="can't be a name"):
        session.edit(action, data)

    assert session.design == _design("tenon_mortise")


@pytest.mark.parametrize("value", ["", "main_beam.", "1 +", ")", "'", "import os"])
def test_a_half_typed_expression_leaves_a_timeline_that_can_be_mended(value):
    session = _session(_source("tenon_mortise"), _design("tenon_mortise"))

    _edit(session, "set_parameter", index=0, field="expression", value=value)

    assert session.active


def test_a_slider_drag_is_one_step_to_undo():
    session = _session(_source("tenon_mortise"), _design("tenon_mortise"))
    for value in ("41", "42", "43"):
        _edit(session, "set_parameter", index=0, field="expression", value=value, merge="parameter 0")

    assert session.edit("undo", {}) == _source("tenon_mortise")


def test_code_mode_is_the_code_and_going_back_takes_its_numbers_along():
    before = _source("notched_t_butt")
    session = _session(before, _design("notched_t_butt"))
    session.edit("to_code", {})
    assert not session.active
    assert session.edit("add_step", {"kind": "plane"}) is None

    session.follow(PATH, _by_hand(before, ("mill_depth=20", "mill_depth=35")), session.design)
    _edit(session, "back_to_timeline")

    assert session.active
    assert session.design["parameters"][0]["expression"] == "35"
    assert session.edit("undo", {}) == before


def test_looking_at_the_code_and_going_back_leaves_the_file_alone():
    session = _session()

    session.edit("to_code", {})

    assert session.edit("back_to_timeline", {}) is None
    assert session.active


def test_code_mode_is_one_modules_own():
    session = _session()
    session.edit("to_code", {})

    session.follow("other.py", _source(), _design())
    assert session.active
    session.follow(PATH, _source(), _design())
    assert not session.active


# --- The bridge ------------------------------------------------------------------


class _Viewport:
    def __init__(self):
        self.pushed, self.marks = [], ()

    def push(self, result):
        self.pushed.append(result)

    def show_timeline(self, marks):
        self.marks = marks

    def beam_index(self, guid):
        return {"main": 0, "cross": 1}.get(guid)

    def forget_beams(self):
        pass

    expect_other_beams = forget_beams

    def show(self, **_):
        pass

    def hide_ref_sides(self):
        pass

    show_ref_sides = hide_ref_sides

    def color_by_role(self, on):
        self.by_role = on

    def point_at(self, geometry):
        self.pointed_at = geometry


class _Wire:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)

    def last(self, event):
        return next((one for one in reversed(self.sent) if one["event"] == event), None)


class _Editor:
    """A module on its timeline, with a real Worker behind the bridge, and an editor that applies what it is sent."""

    def __init__(self, bridge, folder):
        self.bridge, self.folder, self.wire = bridge, folder, bridge._wire
        self.path = folder / "joint.py"
        self.fixture_path = folder / "joint.fixture.json"
        self.open(_design())

    def open(self, design):
        self.source = generate(design).source
        fixture_file.set_timeline(self.fixture_path, design)

    @property
    def design(self):
        return fixture_file.read_timeline(self.fixture_path)

    def run(self):
        return self.bridge.handle_run(
            {
                "module_path": str(self.path),
                "module_source": self.source,
                "fixture_path": str(self.fixture_path),
                "fuse_seconds": 0,
            }
        )

    def act(self, action, **data):
        self.wire.sent.clear()
        answer = self.bridge.handle_timeline({"action": action, "data": data})
        rewrite = self.wire.last("rewrite")
        if rewrite:
            self.source = rewrite["source"]
        return answer

    @property
    def state(self):
        message = self.wire.last("timeline")
        return message and message["state"]

    def until(self, settled):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.state and settled(self.state):
                return self.state
            time.sleep(0.02)
        pytest.fail(f"never came: {self.state}")


@pytest.fixture
def editor(monkeypatch, tmp_path):
    monkeypatch.setattr(server.Viewport, "connect", lambda **_: _Viewport())
    bridge = Bridge(_Wire(), host="", port=0)
    yield _Editor(bridge, tmp_path)
    bridge.close()


def _checked(state):
    return all(one["status"] != "pending" for one in state["fixtures"]["list"])


def test_a_timeline_is_drawn_and_tried_on_every_fixture(editor):
    assert editor.run()["pushed"]

    state = editor.until(_checked)
    assert state["mode"] == "timeline"
    assert set(state["view"]["status"].values()) == {"ok"}
    assert [one["status"] for one in state["fixtures"]["list"]] == ["ok"] * 4
    assert editor.bridge._viewport.by_role


def test_an_edit_in_the_panels_rewrites_the_file_into_a_timeline_again(editor):
    editor.run()

    answer = editor.act("add_step", kind="plane")

    assert answer["notice"] is None
    design = editor.design
    assert untouched(editor.source, design)
    assert len(design["steps"]) == len(_design()["steps"]) + 1
    assert editor.wire.last("highlight")["lines"] is not None


def test_an_undo_in_the_editor_puts_the_earlier_steps_back_in_the_fixture_file(editor):
    editor.run()
    before = editor.source
    editor.act("add_step", kind="plane")
    assert editor.design != _design()

    editor.source = before
    editor.run()

    assert editor.state["mode"] == "timeline"
    assert editor.design == _design()


def test_the_timeline_is_shown_up_to_one_of_its_cards_and_the_file_stays(editor):
    editor.run()
    first = editor.design["steps"][0]["id"]

    editor.act("slide", at=f"{first}:0", made=0, steps=1, id=first, part=0)

    state = editor.until(lambda state: state["at"] == f"{first}:0" and state["view"])
    assert state["selected"] == first
    assert editor.wire.last("rewrite") is None
    assert editor.design == _design()

    editor.act("slide", id=None)
    assert editor.until(lambda state: state["at"] is None and state["view"])


def test_a_broken_fixture_file_is_reported_and_left_alone(editor):
    editor.fixture_path.write_text("{")

    assert "fixture" in editor.run()["diagnostics"][0]["message"]
    editor.act("add_step", kind="plane")

    assert editor.fixture_path.read_text() == "{"
    assert editor.source == _source()


def test_moving_to_another_fixture_leaves_the_file_alone(editor):
    editor.run()
    other = editor.until(_checked)["fixtures"]["list"][1]["id"]

    editor.act("fixture", id=other)

    state = editor.until(lambda state: state["fixtures"]["chosen"] == other)
    assert state["fixtures"]["form"]["angle"] == pytest.approx(60)
    assert editor.wire.last("rewrite") is None
    assert fixture_file.only_timeline(editor.fixture_path)


def test_a_stock_fixture_is_duplicated_to_be_changed(editor):
    editor.run()

    assert "duplicate" in editor.act("fixture_set", field="angle", value=70)["notice"]

    editor.act("fixture_copy")
    editor.until(lambda state: (state["fixtures"]["chosen"] or "").startswith("own:"))
    editor.act("fixture_set", field="angle", value=70)
    state = editor.until(lambda state: state["fixtures"]["form"]["angle"] == pytest.approx(70))
    editor.act("fixture_set", field="width", value=90, index=1)
    state = editor.until(lambda state: state["fixtures"]["form"]["beams"][1]["width"] == 90)
    assert state["fixtures"]["form"]["angle"] == pytest.approx(70)


def test_hand_edited_code_still_runs_with_the_timeline_locked(editor):
    editor.source += "# mine\n"

    assert editor.run()["pushed"]

    assert editor.state["mode"] == "locked"
    assert editor.state["design"] is None
    assert not editor.bridge._viewport.by_role
    assert editor.until(_checked)

    assert "no-code mode" in editor.act("back_to_timeline")["notice"]
    assert editor.source.endswith("# mine\n")

    editor.act("back_to_timeline", drop=True)
    assert editor.source == _source()


def test_an_action_the_design_does_not_allow_says_why(editor):
    editor.run()

    answer = editor.act("set_design", field="topology", value="Q")

    assert "topology" in answer["notice"]
    assert editor.source == _source()


def test_a_joint_of_three_beams_is_drawn_on_its_own(editor):
    # No topology of three beams has a Stock Fixture: it gets those of two, and a mirror of the first beam.
    editor.run()
    editor.act("add_beam")

    state = editor.until(lambda state: state["design"] and len(state["design"]["roles"]) == 3 and _checked(state))

    assert [one["status"] for one in state["fixtures"]["list"]] == ["ok"] * 4
    assert editor.run()["pushed"]
    assert editor.state["mode"] == "timeline"
    assert _third_beam(editor) == ([500, 0, 0], [500, -600, 0])
    assert fixture_file.only_timeline(editor.fixture_path)

    # Code of its own does not take the third beam away.
    editor.source += "# mine\n"
    assert editor.run()["pushed"]
    assert editor.state["mode"] == "locked"
    assert len(editor.bridge._viewport.pushed[-1].beams) == 3


def _third_beam(editor):
    line = editor.bridge._current.beams[2].centerline
    return list(line.start), list(line.end)


def test_a_beam_added_goes_into_the_modules_own_fixtures_and_undo_brings_a_removed_one_back(editor):
    path = editor.folder / "joint.fixture.json"
    fixture_file.add_fixture(path, "Roof", stock_fixtures("TOPO_T")[0].fixture.beams)

    def own():
        return fixture_file.own_fixtures(path)[0].fixture.beams

    editor.run()
    editor.act("add_beam")
    assert len(own()) == 3
    fixture_file.set_beams(path, "Roof", (*own()[:2], own()[0]))
    placed = own()

    editor.act("remove_beam", index=1)
    assert own() == (placed[0], placed[2])
    editor.act("undo")
    assert own() == placed
    editor.act("undo")
    assert own() == placed[:2]


def test_the_beams_of_an_older_file_move_to_its_fixture_file_with_the_first_edit(editor):
    path = editor.fixture_path
    path.unlink()
    editor.source = _with_drawn_beams(_design(), *DRAWN_T)
    editor.run()
    assert editor.state["mode"] == "timeline"
    editor.act("fixture", id="stock:As drawn")
    assert not path.exists()

    editor.act("add_step", kind="plane")

    assert "JOINT_DESIGN" not in editor.source
    assert editor.design["beams"] == [{"faces": "cross_beam"}, {"faces": "main_beam"}]
    (drawn,) = fixture_file.own_fixtures(path)
    assert [(list(b.centerline.start), list(b.centerline.end)) for b in drawn.fixture.beams] == [*DRAWN_T]
    assert editor.run()["pushed"]
    assert editor.state["fixtures"]["chosen"] == "own:As drawn"

    # Undone in the editor, the text has them again: they are the same ones, not two more.
    editor.source = _with_drawn_beams(_design(), *DRAWN_T)
    editor.run()
    assert [one["name"] for one in editor.state["fixtures"]["list"]].count("As drawn") == 1
    editor.act("add_step", kind="plane")
    assert len(fixture_file.own_fixtures(path)) == 1


def test_an_older_file_of_three_beams_is_drawn_on_them(editor):
    editor.run()
    editor.act("add_beam")
    third = ([0, 0, 0], [0, -700, 300])
    editor.source = _with_drawn_beams(editor.design, *DRAWN_T, third)
    for _ in range(100):  # Windows won't delete it while the bridge is reading it
        with contextlib.suppress(PermissionError):
            editor.fixture_path.unlink()
            break
        time.sleep(0.1)

    assert editor.run()["pushed"]
    assert editor.state["fixtures"]["chosen"] == "stock:As drawn"
    assert _third_beam(editor) == third


def test_code_mode_is_the_codes_and_its_numbers_come_back(editor):
    editor.open(_design("notched_t_butt"))
    editor.run()

    editor.act("to_code")
    assert editor.wire.last("show_code")["path"] == str(editor.path)
    assert editor.until(lambda state: state["asCode"])["design"] is None

    editor.source = _by_hand(editor.source, ("mill_depth=20", "mill_depth=35"))
    editor.run()
    assert editor.state["mode"] == "locked"
    assert editor.act("back_to_timeline")["notice"] is None

    assert "mill_depth=35" in editor.source
    assert untouched(editor.source, editor.design)
    assert editor.until(lambda state: state["design"])["design"]["parameters"][0]["expression"] == "35"


def test_a_step_added_goes_on_the_beam_clicked_in_the_view(editor):
    editor.run()

    editor.act("beam", guid="cross")
    assert editor.state["beam"] == "cross_beam"
    editor.act("beam", guid="not a beam")
    assert editor.state["beam"] == "cross_beam"
    editor.act("beam", guid=None)
    assert editor.state["beam"] is None
