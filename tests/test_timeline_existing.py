from __future__ import annotations

import importlib.util
import math
from dataclasses import replace

import pytest
from compas.geometry import Line
from compas.geometry import Point
from compas_timber import connections
from compas_timber.elements import Beam
from compas_timber.model import TimberModel

from joint_editor.fixture import BeamSpec
from joint_editor.fixture import Fixture
from joint_editor.fixture_file import own_fixtures
from joint_editor.fixture_file import read_timeline
from joint_editor.loop import diagnostics_from_result
from joint_editor.run import run
from joint_editor.starter import scaffold_like
from joint_editor.starter import scaffold_timeline
from joint_editor.stock import stock_fixture
from joint_editor.stock import stock_fixtures
from joint_editor.timeline.catalogue import END_KINDS
from joint_editor.timeline.catalogue import EXTENSION_KINDS
from joint_editor.timeline.catalogue import FEATURE_KINDS
from joint_editor.timeline.codegen import generate
from joint_editor.timeline.design import new_step
from joint_editor.timeline.edits import EditError
from joint_editor.timeline.edits import edited
from joint_editor.timeline.library import LIBRARY
from joint_editor.timeline.offers import offers
from joint_editor.timeline.runtime import load_class
from joint_editor.timeline.templates import opened
from joint_editor.timeline.templates import template
from joint_editor.timeline.view import _Scene
from joint_editor.timeline.view import view


def fixture_of(joint, tmp_path):
    base = LIBRARY[joint]
    path, fixture = scaffold_timeline(tmp_path / "opened.py", f"existing:{joint}")
    own = own_fixtures(fixture)
    return path, (own[0].fixture if own else stock_fixture(f"TOPO_{base.topology}"))


def with_a_hole(design):
    step = new_step("drilling", design)
    step["fields"].update(length="400", diameter="12")
    design["steps"].append(step)
    return step


def made_outside(path, fixture, tmp_path):
    """The class as a script would use it: imported from its file, on fresh beams."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls = next(c for n, c in vars(module).items() if isinstance(c, type) and c.__module__ == path.stem)
    model, beams = TimberModel(), [one.to_beam() for one in fixture.beams]
    for beam in beams:
        model.add_element(beam)
    joint = cls.create(model, *beams)
    return joint, beams, model.process_joinery()


@pytest.mark.parametrize("joint", LIBRARY)
def test_what_the_list_says_is_what_the_joint_has(joint):
    base, cls = LIBRARY[joint], getattr(connections, joint)
    assert connections.JointTopology.get_name(cls.SUPPORTED_TOPOLOGY) == f"TOPO_{base.topology}"
    assert all(hasattr(cls, name) == base.names_beams for name in ("main_beam", "cross_beam"))
    sides = ("main_beam_ref_side_index", "cross_beam_ref_side_index")
    assert all(hasattr(cls, name) == base.names_sides for name in sides)


@pytest.mark.parametrize("joint", LIBRARY)
def test_opens_with_every_processing_and_the_wood_it_takes(joint, tmp_path):
    _, fixture = fixture_of(joint, tmp_path)
    design = template(f"existing:{joint}")
    seen = view(design, fixture, None)
    assert seen.state["error"] is None
    base = seen.state["base"]
    assert base["error"] is None
    assert base["processings"]
    for one in base["processings"]:
        chosen = view(design, fixture, one["id"])
        (row,) = chosen.state["machining"]
        unexplained = [name for name, _, text in row["values"] if not text]
        assert unexplained == [], (one["kind"], unexplained)
        assert chosen.marks, one


@pytest.mark.parametrize("joint", LIBRARY)
def test_every_setting_can_be_set(joint, tmp_path):
    _, fixture = fixture_of(joint, tmp_path)
    design = template(f"existing:{joint}")
    for one in view(design, fixture, None).state["base"]["settings"]:
        value = one["value"]
        if value is None:
            value = one["options"][0] if one["options"] else one["min"] or 1
        after, _ = edited(design, "set_base_value", {"name": one["name"], "value": value})
        seen = view(after, fixture, None)
        assert seen.state["error"] is None, one["name"]
        now = next(s for s in seen.state["base"]["settings"] if s["name"] == one["name"])
        assert now["given"]


@pytest.mark.parametrize("joint", LIBRARY)
def test_starting_from_it_adds_after_its_own_processings(joint, tmp_path):
    path, fixture = fixture_of(joint, tmp_path)
    design = template(f"existing:{joint}")
    before = view(design, fixture, None).state["base"]["processings"]
    step = with_a_hole(design)
    seen = view(design, fixture, step["id"])
    assert seen.state["status"][step["id"]] == "ok", seen.state["errors"]
    assert seen.state["base"]["processings"] == before
    assert [row["kind"] for row in seen.state["machining"]] == ["Drilling"]

    from joint_editor.timeline.codegen import generate  # noqa: PLC0415

    path.write_text(generate(design).source, encoding="utf-8")
    made, beams, errors = made_outside(path, fixture, tmp_path)
    assert isinstance(made, getattr(connections, joint))
    assert not errors
    assert "Drilling" in [feature.PROCESSING_NAME for feature in beams[1].features]
    assert sum(len(beam.features) for beam in beams) == len(before) + 1


@pytest.mark.parametrize("joint", LIBRARY)
def test_runs_with_its_beams_given_by_name(joint, tmp_path):
    path, fixture = fixture_of(joint, tmp_path)
    named = replace(fixture, role_bindings={"main_beam": 0, "cross_beam": 1})
    result = run(path.read_text(encoding="utf-8"), named, filename=str(path))
    assert not diagnostics_from_result(result)


def test_a_profile_from_rhino_is_copied_into_the_joint(tmp_path):
    path, fixture = fixture_of("RotationalLapJoint", tmp_path)
    design = template("existing:RotationalLapJoint")
    chevron = [[1, 0], [0.866, 0.5], [1, 1], [0.134, 1], [0, 0.5], [0.134, 0]]
    design, _ = edited(design, "set_base_value", {"name": "section", "value": chevron})
    assert len(view(design, fixture, None).state["base"]["processings"]) == 7  # each wall in two halves

    from joint_editor.timeline.codegen import generate  # noqa: PLC0415

    path.write_text(generate(design).source, encoding="utf-8")
    made, _, errors = made_outside(path, fixture, tmp_path)
    assert not errors
    assert made.section == chevron
    with pytest.raises(EditError, match="list of points"):
        edited(design, "set_base_value", {"name": "section", "value": "chevron"})


def test_a_number_can_be_set_and_left_to_the_joint_again():
    design = template("existing:TTenonMortiseJoint")
    after, _ = edited(design, "set_base_value", {"name": "width", "value": "25"})
    assert after["base"]["values"] == {"width": 25.0}
    after, _ = edited(after, "set_base_value", {"name": "width", "value": None})
    assert after["base"]["values"] == {}
    with pytest.raises(EditError, match="not a number"):
        edited(design, "set_base_value", {"name": "width", "value": "wide"})


def test_a_set_number_and_a_parameter_of_ones_own_are_saved_with_the_joint(tmp_path):
    path, fixture = fixture_of("TTenonMortiseJoint", tmp_path)
    design = template("existing:TTenonMortiseJoint")
    design["base"]["values"]["width"] = 25.0
    design, _ = edited(design, "add_parameter", {"kind": "length"})
    design["parameters"][0].update(name="pin", expression="14")
    with_a_hole(design)["fields"]["diameter"] = "pin"

    from joint_editor.timeline.codegen import generate  # noqa: PLC0415

    path.write_text(generate(design).source, encoding="utf-8")
    made, _, errors = made_outside(path, fixture, tmp_path)
    assert not errors
    data = made.__data__
    assert (data["width"], data["pin"]) == (25.0, 14.0)
    again = type(made).__from_data__(data)
    assert (again.width, again.pin) == (25.0, 14.0)


def test_a_copy_takes_the_numbers_and_the_beams(tmp_path):
    path, fixture = scaffold_timeline(tmp_path / "seen.py", "existing:TStepJoint")
    copied, its_fixture = scaffold_like(tmp_path / "my_step.py", path)
    design = read_timeline(its_fixture)
    assert (design["name"], design["base"]["joint"]) == ("MyStepJoint", "TStepJoint")
    assert "class MyStepJoint(TStepJoint)" in copied.read_text()
    assert [one.name for one in own_fixtures(its_fixture)] == [one.name for one in own_fixtures(fixture)]


KINDS = (*FEATURE_KINDS, *EXTENSION_KINDS)


@pytest.mark.parametrize("topology", ["L", "T", "X"])
def test_a_processing_can_be_put_on_the_other_beam(topology):
    for kind in FEATURE_KINDS:
        if topology == "T" and kind in ("tenon", "dovetail", "step_joint", "drilling"):
            continue  # only the beam that ends there can have it, or be drilled
        if topology == "X" and kind in END_KINDS:
            continue
        for first, then in (("main_beam", "cross_beam"), ("cross_beam", "main_beam")):
            design, added = edited(template(f"scratch:{topology}"), "add_step", {"kind": kind, "beam": first})
            started = edited(template(f"scratch:{topology}"), "add_step", {"kind": kind, "beam": then})[0]
            turned, _ = edited(design, "set_step", {"id": added, "field": "beam", "value": then})
            assert turned["steps"][0]["fields"] == started["steps"][0]["fields"], (kind, first)


def test_a_changed_lap_can_be_put_on_the_other_beam():
    design, added = edited(template("scratch:X"), "add_step", {"kind": "lap", "beam": "cross_beam"})
    design, _ = edited(design, "set_step", {"id": added, "field": "depth", "value": "cross_beam.side_depth / 3"})
    design, _ = edited(design, "set_step", {"id": added, "field": "beam", "value": "main_beam"})
    assert design["steps"][0]["fields"]["depth"] == "main_beam.side_depth / 3"
    assert view(design, stock_fixture("TOPO_X"), added).state["status"][added] == "ok"
    design, _ = edited(design, "set_step", {"id": added, "field": "plane", "value": "main_beam.ref"})
    assert "has to cross main_beam" in view(design, stock_fixture("TOPO_X"), added).state["errors"][added]


@pytest.mark.parametrize("topology", ["L", "T", "X"])
@pytest.mark.parametrize("beam", ["main_beam", "cross_beam"])
def test_what_is_offered_takes_wood_as_soon_as_it_is_added(topology, beam):
    design = template(f"scratch:{topology}")
    for named in stock_fixtures(f"TOPO_{topology}"):
        found = offers(design, named.fixture, beam)
        assert set(found) == set(KINDS)  # nothing is left out, however the beams meet
        for kind in FEATURE_KINDS:
            if found[kind]:
                continue
            after, added = edited(design, "add_step", {"kind": kind, "beam": beam})
            state = view(after, named.fixture, added).state
            assert state["status"][added] == "ok", (kind, named.name, state["errors"])
            assert all(row["cuts"] for row in state["machining"]), (kind, named.name)


def test_what_finds_no_place_says_why():
    x, t = stock_fixture("TOPO_X"), stock_fixture("TOPO_T")
    assert offers(template("scratch:X"), x, "main_beam")["cut"] == "needs a beam that ends here"
    found = offers(template("scratch:T"), t, "cross_beam")
    assert found["tenon"] == found["dovetail"] == "needs a beam that ends here: main_beam does"
    assert "leans along the other one" in offers(template("scratch:T"), t, "main_beam")["step_joint"]


def test_a_longer_beam_has_a_place_for_a_hole():
    design, fixture = template("scratch:T"), stock_fixture("TOPO_T")
    assert "nothing to drill" in offers(design, fixture, "main_beam")["drilling"]
    design, _ = edited(design, "add_step", {"kind": "extend_by", "beam": "main_beam"})
    assert offers(design, fixture, "main_beam")["drilling"] == ""


def test_the_joint_it_extends_makes_a_place_for_a_hole_too():
    design = {**template("scratch:T"), "base": {"joint": "TLapJoint", "values": {}}}
    assert offers(design, stock_fixture("TOPO_T"), "main_beam")["drilling"] == ""


def test_a_tenon_leaves_the_rest_of_its_beam():
    for topology in ("L", "T"):
        design, _ = edited(template(f"scratch:{topology}"), "add_step", {"kind": "tenon", "beam": "main_beam"})
        for named in stock_fixtures(f"TOPO_{topology}"):
            beam = _Scene(design, named.fixture).preview.beams[0]
            assert beam.geometry.volume > 0.7 * beam.blank.volume, (topology, named.name)


def test_a_lap_on_its_own_side_works_again_on_the_other_beam():
    design, added = edited(template("scratch:X"), "add_step", {"kind": "lap", "beam": "main_beam"})
    design, _ = edited(design, "set_step", {"id": added, "field": "plane", "value": "main_beam.ref"})
    for beam in ("cross_beam", "main_beam"):
        design, _ = edited(design, "set_step", {"id": added, "field": "beam", "value": beam})
        assert view(design, stock_fixture("TOPO_X"), added).state["status"][added] == "ok"


#: What each joint is made from, as its cards say: compas_timber's own planes, a beam's sides, or a volume's six.
PLANES = {
    "LButtJoint": ["butt plane", "back plane"],
    "LMiterJoint": ["miter plane"],
    "XLapJoint": ["overlap = 80 mm", "lap_floor"],
    "TTenonMortiseJoint": ["ref side"],
    "TBirdsmouthJoint": ["RS2 and RS3"],
    "XNotchJoint": ["around the crossing"],
}


@pytest.mark.parametrize("joint", PLANES)
def test_the_planes_a_processing_is_made_from_have_a_card_before_it(joint, tmp_path):
    _, fixture = fixture_of(joint, tmp_path)
    design = template(f"existing:{joint}")

    state = view(design, fixture, None).state

    assert [card["label"] for card in state["planes"]] == PLANES[joint]
    assert state["planes"][0]["before"] == "base:0"
    assert set(state["madeFrom"]) == {one["id"] for one in state["base"]["processings"]}
    assert len(view(design, fixture, state["planes"][0]["id"]).marks) > len(view(design, fixture, None).marks)


def test_a_joint_is_shown_as_far_as_the_bar(tmp_path):
    _, fixture = fixture_of("LMiterJoint", tmp_path)
    design = template("existing:LMiterJoint")

    def shown(made):
        result = run(generate({**design, "made": made, "marker": 0}, until_marker=True).source, fixture)
        assert not diagnostics_from_result(result)
        return [sorted(beam.mesh.vertices_attributes("xyz")) for beam in result.beams]

    finished = shown(2)
    assert [one == other for one, other in zip(shown(1), finished, strict=True)] == [True, False]
    assert [one == other for one, other in zip(shown(0), finished, strict=True)] == [False, False]


def test_the_free_surface_is_in_no_menu_but_a_joint_that_has_it_still_shows_it():
    vocabulary = view(template("scratch:T"), stock_fixture("TOPO_T"), None).state["vocabulary"]
    assert "surface" not in vocabulary["order"]["stepKinds"]
    assert vocabulary["stepKinds"]["surface"]["label"] == "Free surface"


def test_a_plane_card_is_called_as_its_step_calls_it_where_sides_of_several_beams_lie_in_one_plane():
    design = template("scratch:T") | {"topology": "Y", "roles": ["post", "frame_a", "frame_b"]}
    design["beams"] = [{"faces": "frame_a"}, {"faces": "frame_b"}, {"faces": "post"}]
    for beam, plane in (("frame_a", "post.opp"), ("frame_b", "frame_a.ref"), ("post", "frame_b.ref")):
        step = new_step("cut", design, beam=beam)
        step["fields"].update(beam=beam, plane=plane)
        design["steps"].append(step)
    corner = Point(0, 0, 0)
    beams = tuple(BeamSpec(Line(corner, Point(*end)), 80, 80) for end in ((0, 0, 600), (0, 600, 0), (600, 0, 0)))

    planes = view(design, Fixture(beams=beams), None).state["planes"]

    assert [(card["beam"], card["label"]) for card in planes] == [
        ("post", "opp → frame_a"),
        ("frame_a", "ref → frame_b"),
        ("frame_b", "ref → post"),
    ]


def test_each_of_three_beams_in_a_corner_can_have_a_cut_a_lap_and_a_tenon():
    design = template("scratch:T") | {"topology": "Y", "roles": ["post", "frame_a", "frame_b"]}
    design["beams"] = [{"faces": "frame_a"}, {"faces": "frame_b"}, {"faces": "post"}]
    beams = tuple(BeamSpec(Line(Point(0, 0, 0), Point(*end)), 80, 80) for end in ((0, 0, 600), (0, 600, 0), (600, 0, 0)))

    for beam in design["roles"]:
        offered = offers(design, Fixture(beams=beams), beam)
        assert [offered[kind] for kind in ("cut", "lap", "tenon")] == ["", "", ""], beam


def _leaning():
    beams = (BeamSpec(Line(Point(350, 600, 0), Point(0, 0, 0)), 60, 100), BeamSpec(Line(Point(-600, 0, 0), Point(600, 0, 0)), 60, 100))
    return Fixture(beams=beams)


@pytest.mark.parametrize(
    ("first", "second", "named", "size", "sized"),
    [
        ("single_tenon", "mortise", "tenon", "depth", "height"),
        ("single_dovetail", "dovetail_mortise", "fits", "depth", "height"),
        ("single_step", "notch", "fits", "depth", "depth"),
    ],
)
def test_what_fits_another_follows_it_has_values_of_its_own_or_is_on_its_own(first, second, named, size, sized):
    fixture = _leaning()

    def made(design):
        preview = _Scene(design, fixture).preview
        assert not preview.errors
        assert not preview.error
        (feature,) = preview.beams[1].features
        return feature.params.as_dict(), preview.beams[1].geometry.volume

    design, one = edited(template("scratch:T"), "add_step", {"kind": first, "beam": "main_beam"})
    design, two = edited(design, "add_step", {"kind": second, "beam": "cross_beam"})
    as_the_first = made(design)
    assert view(design, fixture, two).state["fits"]["with"] == design["steps"][0]["label"]

    alone, _ = edited(design, "set_step", {"id": two, "field": named, "value": ""})
    alone_values, volume = made(alone)
    assert volume == pytest.approx(as_the_first[1])  # it stays where it was, as big
    alone, _ = edited(alone, "remove_step", {"id": one})
    assert made(alone)[0] == alone_values

    own, _ = edited(design, "set_step", {"id": two, "field": size, "value": "12"})
    own, _ = edited(own, "set_step", {"id": one, "field": sized, "value": "17"})  # the others still follow
    assert view(own, fixture, two).state["fits"]["values"][size] == "12"
    assert [row["what"] for row in view(own, fixture, two).state["box"] if row["note"] == "its own"] == [size.replace("_", " ")]
    back, _ = edited(own, "set_step", {"id": two, "field": size, "value": ""})
    assert view(back, fixture, two).state["fits"]["values"][size] == "17"

    moved, _ = edited(design, "set_step", {"id": two, "field": "along", "value": "40"})
    assert made(moved)[0] != as_the_first[0]
    assert made(moved)[1] == pytest.approx(as_the_first[1])


@pytest.mark.parametrize(("pair", "first", "second"), [("dovetail", "single_dovetail", "dovetail_mortise"), ("step_joint", "single_step", "notch")])
def test_two_cards_make_what_the_pair_on_one_card_does(pair, first, second):
    def made(*steps):
        design = template("scratch:T")
        for kind, beam in steps:
            design, _ = edited(design, "add_step", {"kind": kind, "beam": beam})
        preview = _Scene(design, _leaning()).preview
        assert not preview.errors
        return [beam.geometry.volume for beam in preview.beams], [beam.features[0].params.as_dict() for beam in preview.beams]

    volumes, values = made((pair, "main_beam"))
    apart, their_values = made((first, "main_beam"), (second, "cross_beam"))
    assert apart == pytest.approx(volumes)
    assert their_values == values


def test_a_notch_with_a_plane_and_height_of_its_own_needs_no_beam_that_leans():
    fixture = stock_fixture("TOPO_T")
    design, notch = edited(template("scratch:T"), "add_step", {"kind": "notch", "beam": "cross_beam"})
    assert "leans along" in _Scene(design, fixture).preview.errors[notch]
    design, _ = edited(design, "remove_step", {"id": notch})
    design, plane = edited(design, "add_step", {"kind": "rotate"})
    name = next(step for step in design["steps"] if step["id"] == plane)["fields"]["name"]
    design, notch = edited(design, "add_step", {"kind": "notch", "beam": "cross_beam"})
    turned = [(plane, "base", "cross_beam.ref"), (plane, "angle", "30"), (plane, "axis", "world.z")]
    for step, field, value in (*turned, (notch, "plane", f"@{name}"), (notch, "strut_height", "80")):
        design, _ = edited(design, "set_step", {"id": step, "field": field, "value": value})
    preview = _Scene(design, fixture).preview
    assert not preview.errors
    assert preview.beams[1].geometry.volume < preview.beams[1].blank.volume


def test_a_notch_says_that_what_leans_across_the_beam_finds_no_place():
    beams = (BeamSpec(Line(Point(0, 600, 350), Point(0, 0, 0)), 60, 100), BeamSpec(Line(Point(-600, 0, 0), Point(600, 0, 0)), 60, 100))
    design, _ = edited(template("scratch:T"), "add_step", {"kind": "single_step", "beam": "main_beam"})
    design, notch = edited(design, "add_step", {"kind": "notch", "beam": "cross_beam"})
    assert "not across it" in _Scene(design, Fixture(beams=beams)).preview.errors[notch]


def test_a_mortise_on_its_own_needs_its_sizes():
    design, mortise = edited(template("scratch:T"), "add_step", {"kind": "mortise", "beam": "cross_beam"})
    design, _ = edited(design, "set_step", {"id": mortise, "field": "width", "value": ""})
    assert "needs a size" in _Scene(design, stock_fixture("TOPO_T")).preview.errors[mortise]


def test_a_tenon_through_two_beams_has_a_mortise_in_each():
    design = template("scratch:T") | {"topology": "Y", "roles": ["post", "frame_a", "frame_b"]}
    design["beams"] = [{"faces": "frame_a"}, {"faces": "frame_b"}, {"faces": "post"}]
    beams = tuple(BeamSpec(Line(Point(0, 0, 0), Point(*end)), 80, 80) for end in ((0, 0, 600), (0, 600, 0), (600, 0, 0)))
    fixture = Fixture(beams=beams)
    assert offers(design, fixture, "frame_a")["mortise"] == ""  # it can be on its own

    design, tenon = edited(design, "add_step", {"kind": "single_tenon", "beam": "post"})
    design, _ = edited(design, "set_step", {"id": tenon, "field": "height", "value": "frame_b.side_depth"})
    for beam in ("frame_b", "frame_a"):
        assert offers(design, fixture, beam)["mortise"] == ""
        design, _ = edited(design, "add_step", {"kind": "mortise", "beam": beam})
    preview = _Scene(design, fixture).preview

    assert not preview.errors
    assert not preview.error
    made = [[type(feature).__name__ for feature in beam.features] for beam in preview.beams]
    assert made == [["Tenon"], ["Mortise"], ["Mortise"]]
    top = 40  # both mortises are as deep as the tenon is long, from the frames' upper side
    assert [mortise.depth for beam in preview.beams[1:] for mortise in beam.features] == [80, 80]
    for beam in preview.beams[1:]:
        side = beam.ref_sides[beam.features[0].ref_side_index]
        assert side.normal.z == pytest.approx(1)
        assert side.point.z == pytest.approx(top)


def test_a_side_is_relative_to_another_beam_wherever_a_corner_is():
    design = template("scratch:T") | {"topology": "Y", "roles": ["post", "frame_a", "frame_b"]}
    design["beams"] = [{"faces": "frame_a"}, {"faces": "frame_b"}, {"faces": "post"}]
    design, lap = edited(design, "add_step", {"kind": "lap", "beam": "frame_a"})
    fields = design["steps"][0]["fields"]
    assert (fields["side"], fields["plane"]) == ("ref>post", "post.ref")  # relative to each other from the start

    for up in (1, -1):  # as at the lower and the upper corners of a box
        ends = ((0, 0, 600 * up), (0, 600, 0), (600, 0, 0))
        beams = tuple(BeamSpec(Line(Point(0, 0, 0), Point(*end)), 80, 80) for end in ends)
        preview = _Scene(design, Fixture(beams=beams)).preview
        assert not preview.errors
        frame = preview.beams[1]
        assert frame.ref_sides[frame.features[0].ref_side_index].normal.z == pytest.approx(up)

    # each keeps what it is relative to when the step goes to another beam, or a beam gets another name
    moved, _ = edited(design, "set_step", {"id": lap, "field": "plane", "value": "post.opp"})
    moved, _ = edited(moved, "set_step", {"id": lap, "field": "beam", "value": "frame_b"})
    assert (moved["steps"][0]["fields"]["side"], moved["steps"][0]["fields"]["plane"]) == ("ref>frame_a", "post.opp>frame_b")
    renamed, _ = edited(design, "set_design", {"field": "roles", "value": ["column", "frame_a", "frame_b"]})
    assert (renamed["steps"][0]["fields"]["side"], renamed["steps"][0]["fields"]["plane"]) == ("ref>column", "column.ref")


def test_two_laps_share_a_plane_and_each_takes_a_side_of_it():
    design = template("scratch:T") | {"topology": "Y", "roles": ["post", "frame_a", "frame_b"]}
    design["beams"] = [{"faces": "frame_a"}, {"faces": "frame_b"}, {"faces": "post"}]
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "frame_a"})
    design["steps"][-1]["fields"].update(name="lap_floor", base="frame_a.ref>post", distance="30")
    design, first = edited(design, "add_step", {"kind": "lap", "beam": "frame_a"})
    design, _ = edited(design, "set_step", {"id": first, "field": "floor", "value": "@lap_floor"})
    design, _ = edited(design, "set_step", {"id": first, "field": "way", "value": "opposite"})
    design, second = edited(design, "add_step", {"kind": "lap", "beam": "frame_b"})  # it goes with the first

    laps = [step["fields"] for step in design["steps"][1:]]
    assert [(lap["beam"], lap["other"], lap["floor"], lap["way"]) for lap in laps] == [
        ("frame_a", "frame_b", "@lap_floor", "opposite"),
        ("frame_b", "frame_a", "@lap_floor", "along"),
    ]
    for up in (1, -1):
        axes = (((0, 0, 0), (0, 0, 600 * up)), ((0, -60, 0), (0, 600, 0)), ((-60, 0, 0), (600, 0, 0)))
        fixture = Fixture(beams=tuple(BeamSpec(Line(Point(*start), Point(*end)), 80, 100) for start, end in axes))
        state = view(design, fixture, second).state
        assert not state["errors"]
        assert state["lap"] == {"other": "frame_a", "way": "along"}
        assert next(row for row in state["box"] if row["what"] == "floor")["note"] == "shared with Lap 1"
        _, frame_a, frame_b = _Scene(design, fixture).preview.beams
        assert [frame.ref_sides[frame.features[0].ref_side_index].normal.z for frame in (frame_a, frame_b)] == pytest.approx([-up, up])
        assert [frame.features[0].depth for frame in (frame_a, frame_b)] == pytest.approx([70, 30])

    # any of the planes can be another one, and the lap finds its own again
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "frame_a"}, first)
    design["steps"][2]["fields"].update(name="wall", base="frame_a.ref", distance="50")
    changed, _ = edited(design, "set_step", {"id": second, "field": "wall_a", "value": "@wall"})
    state = view(changed, fixture, second).state
    assert next(row for row in state["box"] if row["what"] == "walls")["planes"][0] == ["@wall", "wall"]
    assert _Scene(changed, fixture).preview.beams[2].features[0].length == pytest.approx(30)
    back, _ = edited(changed, "set_step", {"id": second, "field": "wall_a", "value": ""})
    assert generate(back).source == generate(design).source


@pytest.mark.parametrize(
    ("kinds", "slope", "tilt", "made"),
    [
        (("lap", "lap"), 0, 0, ["Lap", "Lap"]),
        (("lap", "lap"), 15, 0, ["Pocket", "Pocket"]),
        (("lap", "lap"), 0, 10, ["Pocket", "Pocket"]),
        (("room", "room"), 0, 0, ["Pocket", "Pocket"]),
        (("room", "room"), 15, 10, ["Pocket", "Pocket"]),
        (("lap", "room"), 0, 0, ["Lap", "Pocket"]),
    ],
)
def test_laps_and_pockets_beside_a_plane_fit_as_the_machine_cuts_them(kinds, slope, tilt, made):
    """compas_timber draws a Lap's planes, so what its numbers cut is worked out here."""
    design = template("scratch:T")
    design, _ = edited(design, "add_step", {"kind": "extend", "beam": "main_beam"})
    design["steps"][-1]["fields"]["plane"] = "cross_beam.opp"
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "main_beam"})
    design["steps"][-1]["fields"].update(name="middle", base="main_beam.front", distance="30")
    design, _ = edited(design, "add_step", {"kind": "rotate", "beam": "main_beam"})
    design["steps"][-1]["fields"].update(name="lap_floor", base="@middle", angle=str(tilt), axis="main_beam.axis")
    design, lap = edited(design, "add_step", {"kind": kinds[0], "beam": "main_beam"})
    field = {"lap": "floor", "room": "plane"}[kinds[0]]
    design, _ = edited(design, "set_step", {"id": lap, "field": field, "value": "@lap_floor"})
    design, _ = edited(design, "add_step", {"kind": kinds[1], "beam": "cross_beam"})
    assert [step["fields"]["way"] for step in design["steps"][-2:]] == ["along", "opposite"]
    rise = 600 * math.tan(math.radians(slope))
    axes = (Line(Point(0, 600, rise), Point(0, 0, 0)), Line(Point(-600, 0, 0), Point(600, 0, 0)))
    beams = tuple(BeamSpec(axis, 60, 80) for axis in axes)
    preview = _Scene(design, Fixture(beams=beams)).preview

    assert not preview.errors
    cut_as, left, taken = [], [], []
    for beam in preview.beams:
        (feature,) = beam.features
        feature = feature.unproxified() if hasattr(feature, "unproxified") else feature
        cut_as.append(type(feature).__name__)
        whole = beam.compute_elementgeometry(include_features=False)
        cut = feature.apply(whole, beam)
        left.append(cut.transformed(beam.modeltransformation))
        taken.append((whole - cut)[0].transformed(beam.modeltransformation))
    assert cut_as == made
    # where both beams were, each point is left in one of them: never in both, never in none
    for one, other in (left, taken):
        assert sum(abs(both.volume) for both in one & other) == pytest.approx(0, abs=1)


def test_a_pocket_goes_back_from_a_plane_to_a_depth():
    design = template("scratch:T")
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "main_beam"})
    design, pocket = edited(design, "add_step", {"kind": "room", "beam": "cross_beam"})
    beside, _ = edited(design, "set_step", {"id": pocket, "field": "plane", "value": "@plane_1"})
    assert "_pocket_beside" in generate(beside).source
    back, _ = edited(beside, "set_step", {"id": pocket, "field": "plane", "value": ""})
    assert generate(back).source == generate(design).source


def test_a_lap_down_to_a_plane_names_its_planes_and_goes_back_to_a_depth():
    design = template("t_butt")
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "main_beam"})
    design["steps"][-1]["fields"].update(name="lap_floor", base="main_beam.outer", distance="30")
    design, lap = edited(design, "add_step", {"kind": "lap", "beam": "cross_beam"})
    with_depth = generate(design).source

    drawn, _ = edited(design, "set_step", {"id": lap, "field": "floor", "value": "@lap_floor"})
    state = view(drawn, stock_fixture("TOPO_T"), lap).state

    assert state["status"][lap] == "ok", state["errors"]
    assert {row["what"]: [name for _, name in row["planes"]] for row in state["box"]} == {
        "floor": ["lap_floor"],
        "top": ["cross_beam front side"],
        "walls": ["main_beam ref side", "main_beam opp side"],
        "ends": ["cross_beam ref side", "cross_beam opp side"],
    }
    assert not [card for card in state["planes"] if card["before"] == f"{lap}:0"]
    (row,) = state["machining"]
    assert dict(value[:2] for value in row["values"])["Depth"] == "30"
    back, _ = edited(drawn, "set_step", {"id": lap, "field": "floor", "value": ""})
    assert generate(back).source == with_depth


def test_a_lap_down_to_a_turned_plane_is_a_pocket_or_says_why_not():
    design = template("t_butt")
    design, _ = edited(design, "add_step", {"kind": "move", "beam": "main_beam"})
    design["steps"][-1]["fields"].update(name="lap_floor", base="main_beam.outer", distance="40")
    design, turn = edited(design, "add_step", {"kind": "rotate", "beam": "main_beam"})
    design["steps"][-1]["fields"].update(name="turned", base="@lap_floor", angle="10", axis="main_beam.axis")
    design, lap = edited(design, "add_step", {"kind": "lap", "beam": "cross_beam"})
    design, _ = edited(design, "set_step", {"id": lap, "field": "floor", "value": "@turned"})

    def state(step, field, value):
        changed, _ = edited(design, "set_step", {"id": step, "field": field, "value": value})
        return view(changed, stock_fixture("TOPO_T"), lap).state

    assert [row["kind"] for row in state(turn, "angle", "10")["machining"]] == ["Pocket"]
    assert [row["kind"] for row in state(turn, "angle", "0")["machining"]] == ["Lap"]
    assert "meets it" in state(turn, "angle", "60")["errors"][lap]
    assert "parallel" in state(lap, "wall_a", "@turned")["errors"][lap]


def test_a_copied_lap_opens_into_its_steps(tmp_path):
    path, _ = scaffold_timeline(tmp_path / "looked_at.py", "existing:TLapJoint")
    copied, its_fixture = scaffold_like(tmp_path / "my_lap.py", path)
    design = read_timeline(its_fixture)

    assert "base" not in design
    assert [step["label"] for step in design["steps"]] == [
        "Extend main beam", "Overlap", "Lap floor", "Lap in cross beam", "Lap in main beam", "Cut main beam",
    ]
    _, _, errors = made_outside(copied, stock_fixture("TOPO_T"), tmp_path)
    assert not errors
    assert offers(design, stock_fixture("TOPO_T"), "main_beam")["drilling"] == ""


#: (angle, main_beam drawn away from the joint, cross_beam drawn forwards, where on cross_beam, sections)
SQUARE, UNEQUAL = ((80, 80), (80, 80)), ((60, 100), (80, 140))
CROSSINGS = [
    (90, True, True, 0, SQUARE),
    (60, True, False, 0, UNEQUAL),
    (45, False, True, 1, UNEQUAL),
    (120, False, False, 1, SQUARE),
]


@pytest.mark.parametrize("flip", [False, True])
@pytest.mark.parametrize("topology", ["L", "T", "X"])
def test_an_opened_lap_takes_the_same_wood_as_compas_timber(topology, flip):
    values = {"cut_plane_bias": 0.3, "flip_lap_side": flip}
    design = template(f"existing:{topology}LapJoint")
    design["base"]["values"] = values
    steps = load_class(generate(opened(design)))

    def crossing(angle, away, forwards, end, sections):
        x = {"L": 1000 * end, "T": 250 + 500 * end, "X": 250 + 500 * end}[topology]
        dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        dx = -dx if topology == "L" and end else dx
        before = 400 if topology == "X" else 0
        main = [Point(x - before * dx, -before * dy, 0), Point(x + 650 * dx, 650 * dy, 0)]
        cross = [Point(0, 0, 0), Point(1000, 0, 0)]
        lines = [Line(*(main if away else main[::-1])), Line(*(cross if forwards else cross[::-1]))]
        return [Beam.from_centerline(line, *section) for line, section in zip(lines, sections, strict=True)]

    def cut(cls, beams, **settings):
        model = TimberModel()
        for beam in beams:
            model.add_element(beam)
        cls.create(model, *beams, **settings)
        assert not model.process_joinery()
        return [(beam.blank.volume, beam.geometry.volume, beam.geometry.centroid) for beam in beams]

    for case in CROSSINGS:
        theirs = cut(getattr(connections, f"{topology}LapJoint"), crossing(*case), **values)
        ours = cut(steps, crossing(*case))
        for (blank, volume, centre), (_, our_volume, our_centre) in zip(theirs, ours, strict=True):
            assert volume < blank - 1000, case
            assert our_volume == pytest.approx(volume, rel=1e-4), case
            assert our_centre.distance_to_point(centre) < 0.1, case
