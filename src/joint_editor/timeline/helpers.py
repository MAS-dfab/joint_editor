"""Methods a generated joint gets as they are, where its steps need them.

For laps down to a plane, for the multi-step lap, and for Anja's rotational lap.
"""
from __future__ import annotations

#: What a joint with a lap down to a plane gets as a method
LAP_DOWN_TO = '''
    def _lap_down_to(self, floor, start, wall_a, wall_b, beam, side_index):
        """The wood of `beam` between `start` and `floor`, and between two walls. Its own sides close the ends."""
        if wall_a.normal.cross(wall_b.normal).length > 1e-6:
            raise ValueError("The two walls of a lap have to be parallel")
        meets = "The floor of a lap has to stay clear of the side the lap starts from: this one meets it"
        if abs(floor.normal.dot(start.normal)) < 1e-6:
            raise ValueError(meets)
        ends = [Plane.from_frame(beam.front_side(side_index)), Plane.from_frame(beam.back_side(side_index))]
        corners = [intersection_plane_plane_plane(floor, wall, end) for wall in (wall_a, wall_b) for end in ends]
        heights = [start.normal.dot(Point(*corner) - start.point) for corner in corners]
        if min(heights) * max(heights) < 1e-6:
            raise ValueError(meets)
        volume = polyhedron_from_box_planes(floor, start, wall_a, wall_b, *ends)
        if floor.normal.cross(beam.ref_sides[side_index].normal).length < 1e-6:
            return LapProxy.from_volume_and_beam(volume, beam, ref_side_index=side_index)
        # a Lap can't have a floor that is tilted against the beam's side: a Pocket can
        return Pocket.from_volume_and_element(volume, beam, ref_side_index=side_index)
'''

#: What it gets too, where the plane's normal says which side of it goes
LAP_BESIDE = '''
    def _lap_beside(self, floor, wall_a, wall_b, beam, opposite=False, start=None):
        """The wood of `beam` on the side of `floor` its normal points to, or on the `opposite` one, between two walls.

        It is milled from the side of `beam` that faces that way, and starts there unless `start` is given.
        """
        if all(floor.normal.cross(wall.normal).length < 1e-6 for wall in (wall_a, wall_b)):
            raise ValueError("The plane of a lap has to cross its walls: this one runs along them")
        incidence = beam_ref_side_incidence_with_vector(beam, -floor.normal if opposite else floor.normal, ignore_ends=True)
        side_index = min(incidence, key=incidence.get)
        start = start or Plane.from_frame(beam.ref_sides[side_index])
        lap = self._lap_down_to(floor, start, wall_a, wall_b, beam, side_index)
        if isinstance(lap, LapProxy) and abs(floor.normal.dot(wall_a.normal)) > 1e-6:
            # compas_timber works out other angles for a Lap whose walls lean: a Pocket has the right ones
            return Pocket.from_volume_and_element(lap.volume.transformed(beam.modeltransformation), beam, ref_side_index=side_index)
        return lap
'''

#: What it gets too, where that is milled as a pocket
POCKET_BESIDE = '''
    def _pocket_beside(self, floor, wall_a, wall_b, beam, **options):
        """The wood that `_lap_beside` takes, as a Pocket."""
        feature = self._lap_beside(floor, wall_a, wall_b, beam, **options)
        if isinstance(feature, LapProxy):
            volume = feature.volume.transformed(beam.modeltransformation)
            return Pocket.from_volume_and_element(volume, beam, ref_side_index=feature.ref_side_index)
        return feature
'''

#: What a joint with a pocket drawn on the crossing gets as a method
ON_CROSSING = '''
    def _box_on_crossing(self, face, depth, first, corner, last):
        """The box under `face` with walls from `corner` to `first` and to `last`, and two opposite them.

        Each is ``(x, y)`` from the crossing: x along {cross}, y across it, both to where {main} goes.
        """
        up, towards = face.normal, self.{main}.centerline.direction
        xaxis = self.{cross}.centerline.direction.unitized()
        yaxis = up.cross(xaxis).unitized()
        xaxis = xaxis if xaxis.dot(towards) >= 0 else xaxis * -1
        yaxis = yaxis if yaxis.dot(towards) >= 0 else yaxis * -1
        centre = Plane.from_frame(face).closest_point(self.location)
        first, corner, last = (centre + xaxis * x + yaxis * y for x, y in (first, corner, last))
        one, two = first - corner, last - corner
        if one.cross(two).length <= 0.01 * one.length * two.length:
            raise ValueError("The three corners of the pocket are almost on one line. If they follow the angle of the beams, try beams that cross at a slant")
        far = first + (last - corner)
        walls = []
        for start, end, inside in ((corner, first, last), (last, far, first), (corner, last, first), (first, far, last)):
            normal = (end - start).cross(up).unitized()
            normal = normal if normal.dot(inside - start) < 0 else normal * -1
            wall = Plane(start, normal)
            # not exactly 45 degrees: compas_timber can't tell the walls from the ends there
            wall.rotate(math.radians(0.0001), up, point=start)
            walls.append(wall)
        return polyhedron_from_box_planes(Plane.from_frame(face), Plane(centre - up * depth, -up), *walls)
'''

#: What a joint with something swept about an axis gets as methods. After Anja's rotational lap (XRotationalLapJoint).
SWEEPING = '''
    def _lap_section(self, turning, holding, side):
        """The section where `turning` crosses `holding`, square to the sides of `holding`, and how far `turning` moves in it.

        x goes along `holding`, to the right as one looks along `turning`; y goes up out of the face `side` of `holding`.
        How far: along x, for each mm across `holding`. It is 0 where the beams cross at 90 degrees.
        """
        up, along = holding.ref_sides[side].normal, turning.centerline.direction.unitized()
        if abs(along.dot(up)) > 0.001:
            raise ValueError("main_beam turns flat into cross_beam, so it can't slope up or down across it. Try it on beams that lie flat: 90°, 60° or 45°")
        middle = Plane.from_frame(holding.ref_sides[side]).closest_point(self.location)
        across = holding.centerline.direction.cross(up).unitized()
        across = across if across.dot(along) > 0 else across * -1
        section = Frame(middle, across.cross(up), up)
        return section, across, along.dot(section.xaxis) / along.dot(across)

    def _swept_point(self, point, distance, moves):
        """Where a point ``(x, y)`` is `distance` from the middle of the beam, as `turning` moves there: along, or as its next
        two numbers say. Two more say how it moves for each mm away from the middle, to either side."""
        x, y, along, up, out_x, out_y = [*point, *(1, 0, 0, 0)[len(point) - 2 :]]
        return x + along * distance * moves + out_x * abs(distance), y + up * distance * moves + out_y * abs(distance)

    def _turn_up(self, point, centre, height):
        """How far (radians) `point` turns about `centre` until it is at `height`."""
        x, y = point[0] - centre[0], point[1] - centre[1]
        radius = math.hypot(x, y)
        turn = math.asin(max(-1, min(1, (height - centre[1]) / radius))) - math.asin(y / radius)
        return turn if x > 0 else -turn

    def _turned_about(self, section, point, centre, turn, reach=1):
        """`point` turned about `centre`, and `reach` times as far from it."""
        x, y = point[0] - centre[0], point[1] - centre[1]
        across = centre[0] + reach * (x * math.cos(turn) - y * math.sin(turn))
        up = centre[1] + reach * (x * math.sin(turn) + y * math.cos(turn))
        return section.point + section.xaxis * across + section.yaxis * up

    def _arc(self, section, point, centre, turn):
        """The control points and weights of the arc of `point`, turned about `centre`."""
        weight = math.cos(turn / 2)
        steps = ((0, 1), (turn / 2, 1 / weight), (turn, 1))
        return [self._turned_about(section, point, centre, *step) for step in steps], [1.0, weight, 1.0]
'''

SWEPT_CONTOUR = '''
    def _swept_contour(self, turning, holding, side, milled_from, depth, far, near, centre):
        """Takes out of `holding` what the line from `far` to `near` passes through, turned about `centre` until it is outside."""
        section, across, moves = self._lap_section(turning, holding, side)
        face = holding.ref_sides[milled_from]
        if abs(face.normal.dot(across)) < 0.999:
            raise ValueError("A swept outline goes into the front or the back side: choose one of them")
        start = across.dot(face.point - section.point)
        ends = []  # where it is on the side it is milled from, and `depth` behind it
        for distance in (start, start - math.copysign(depth, start)):
            line = [self._swept_point(point, distance, moves) for point in (far, near)]
            # both ends beside the centre and under the side, `far` the further one
            if not 0 < (line[1][0] - centre[0]) / (line[0][0] - centre[0] or 1) < 1 or max(line[0][1], line[1][1]) >= 0:
                raise ValueError("There is no room to turn it out like this. Make it less deep, or move the point it turns about further away")
            ends.append((Frame(section.point + across * distance, section.xaxis, section.yaxis), *line))
        # until 5 mm above the side, at both ends
        turn = max((self._turn_up(point, centre, 5) for _, *line in ends for point in line), key=abs)
        if math.dist(ends[0][1], ends[1][1]) + math.dist(ends[0][2], ends[1][2]) < 0.001:  # the same all the way: exact arcs
            here, far, near = ends[0]
            near_arc, weights = self._arc(here, near, centre, turn)
            far_arc, _ = self._arc(here, far, centre, turn)
            knots = [0.0, 1.0], [3, 3], 2
            curves = [
                Line(far_arc[0], near_arc[0]),
                NurbsCurve.from_parameters(near_arc, weights, *knots),
                Line(near_arc[2], far_arc[2]),
                NurbsCurve.from_parameters(far_arc[::-1], weights, *knots),
            ]
            return FreeContour.from_nurbs_curves_and_element(curves, holding, depth=depth, interior=True, ref_side_index=milled_from)
        steps = max(2, math.ceil(abs(math.degrees(turn)) / 3))
        step, outside = turn / steps, 1 / math.cos(turn / steps / 2)
        outlines = []
        for here, far, near in ends:
            points = [self._turned_about(here, near, centre, step * number) for number in range(steps + 1)]
            points.append(self._turned_about(here, far, centre, turn))
            # around the outer arc, not inside it: the other beam has to pass
            points += [self._turned_about(here, far, centre, step * (number + 0.5), outside) for number in reversed(range(steps))]
            points.append(self._turned_about(here, far, centre, 0))
            outlines.append(Polyline([*points, points[0]]))
        tool_position = FreeContour.parse_tool_position(outlines[0], face, True)
        to_face = Transformation.from_frame(face).inverse()
        contour = DualContour(*(outline.transformed(to_face) for outline in outlines), rounded=True)
        return FreeContour(contour, counter_sink=True, tool_position=tool_position, ref_side_index=milled_from)
'''

SWEPT_WALL = '''
    def _swept_wall(self, turning, holding, side, point, centre, hook, half=None):
        """The surface `point` makes, turned about `centre` until it is out of `holding`, as wide as `holding` or its front or back `half`.

        It goes on past the wood it leaves: that of the `hook` down, until under `centre`; half an outer one flat outwards, on top."""
        section, across, moves = self._lap_section(turning, holding, side)
        wide = holding.get_dimensions_relative_to_side(side)[0] / 2 + 0.001
        start, end = -wide, wide
        if half:
            # a little past the middle, and not both walls to the same place: the geometry kernel loses one of them there
            start, end = -0.01 if hook else -0.02, wide
            if (holding.front_side(side).normal.dot(across) > 0) != (half == "front"):
                start, end = -end, -start
        rows = []
        for distance in (start, (start + end) / 2, end):
            x, y = self._swept_point(point, distance, moves)
            dx, dy = x - centre[0], y - centre[1]
            lowest = math.atan2(abs(dx), abs(dy))
            back = 0.9 * lowest if hook else min(5 / math.hypot(dx, dy), 0.5 * lowest)  # to cross the floor, not only touch it
            back = back if dx < 0 else -back
            here = Frame(section.point + across * distance, section.xaxis, section.yaxis)
            low = (centre[0] + dx * math.cos(back) - dy * math.sin(back), centre[1] + dx * math.sin(back) + dy * math.cos(back))
            points, weights = self._arc(here, low, centre, self._turn_up(low, centre, 0))
            if half and not hook:
                out = section.xaxis * math.copysign(wide, dx)
                top = points[-1] + section.yaxis * 5 + out * 0.05  # not straight up: the geometry kernel loses the wall then
                points += [(points[-1] + top) * 0.5, top, top + out * 0.5, top + out]
                weights += [1.0] * 4
            rows.append([(*(Point(*one) * weight), weight) for one, weight in zip(points, weights)])
        first, middle, last = rows
        # through the arc in the middle as well
        middle = [[2 * m - (a + b) / 2 for a, m, b in zip(*three)] for three in zip(first, middle, last)]
        rows = list(zip(first, middle, last))
        points = [[Point(x / weight, y / weight, z / weight) for x, y, z, weight in row] for row in rows]
        weights = [[one[3] for one in row] for row in rows]
        knots, repeats = ([0.0, 1.0], [3, 3]) if len(points) == 3 else ([0.0, 1.0, 2.0, 3.0], [3, 2, 2, 3])
        return NurbsSurface.from_parameters(points, weights, knots, [0.0, 1.0], repeats, [3, 3], 2, 2)
'''

SWEPT_FLOOR = '''
    def _down_to_floor(self, turning, holding, side, start, far, near):
        """What `turning` has over `holding`, from its face `start` down to the plane through `far` and `near`."""
        section, across, moves = self._lap_section(turning, holding, side)
        corners = []
        for point, distance in ((far, 0), (near, 0), (near, 10)):
            x, y = self._swept_point(point, distance, moves)
            corners.append(section.point + across * distance + section.xaxis * x + section.yaxis * y)
        face = turning.ref_sides[start]
        floor = Plane.from_three_points(*corners)
        floor = floor if floor.normal.dot(face.normal) < 0 else Plane(floor.point, floor.normal * -1)
        walls = [Plane.from_frame(frame) for frame in holding.ref_sides[:4] if abs(frame.normal.dot(face.normal)) < 0.5]
        ends = [Plane.from_frame(turning.ref_sides[(start + turn) % 4]) for turn in (1, 3)]
        return polyhedron_from_box_planes(Plane.from_frame(face), floor, *walls, *ends)
'''
