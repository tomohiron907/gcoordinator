import warnings

import numpy as np

from gcoordinator import _v0
from gcoordinator.infill import _points_in_polygon
from gcoordinator.path import flatten
from gcoordinator.settings import resolve_settings


def _feed(speed_mm_s):
    """G-code feedrate (mm/min) for a speed in mm/s."""
    return f"{speed_mm_s * 60:.10g}"


def _fan(percent):
    """M106 S value (0-255) for a fan speed in percent."""
    return int(round(percent * 255 / 100))


def _mm(value):
    """A coordinate in mm, to 1 µm."""
    text = f"{value:.3f}"
    return "0.000" if text == "-0.000" else text


class PrintableAreaError(ValueError):
    """The G-code would move the nozzle outside the printer's printable volume."""


class _Moves:
    """
    Writes G0 / G1 moves, leaving out the X, Y, Z and F values that are the
    same as the last ones written (they are modal in G-code). F is shared by
    G0 and G1, as in Marlin and Klipper. E (relative extrusion) is always written.
    """

    def __init__(self):
        self.last = {}

    def forget(self):
        """The position is unknown (e.g. after the start G-code): write every value next."""
        self.last = {}

    def move(self, command, f=None, x=None, y=None, z=None, e=None):
        words = [command]
        for key, text in (("F", f), ("X", x), ("Y", y), ("Z", z)):
            if text is not None and self.last.get(key) != text:
                words.append(key + text)
                self.last[key] = text
        if e is not None and (len(words) > 1 or e != "0.00000"):
            words.append("E" + e)
        if len(words) == 1:
            return ""          # nothing moves
        return " ".join(words) + "\n"


class GCode:
    """
    G-code of a printed object for one printer::

        gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
        gcode.save("object.gcode")
        gcode.save("object.gcode.3mf")    # Bambu Lab printers: for Bambu Connect / Studio

    Attributes:
        paths (list): the Paths to print, in order (the user's Paths, not modified).
        resolved (ResolvedSettings): the settings in effect (resolved.show() lists them).
        machine (MachineProfile): the printer.
    """

    _recorder = None

    def __init__(self, paths, settings=None, *, machine: str = None, filament: str = None,
                 bed_type: str = None, start_gcode: str = None, end_gcode: str = None) -> None:
        """
        Args:
            paths: a Path or (nested) list of Paths, in printing order.
            settings: a Settings, a dict, a settings JSON file path, or None.
            machine (str, optional): the printer (gc.list_machines()); overrides settings.
            filament (str, optional): the filament (gc.list_filaments(machine)); overrides settings.
            bed_type (str, optional): the bed type (gc.list_bed_types()); overrides settings.
            start_gcode, end_gcode (str, optional): G-code text used as it is
                instead of the printer's start / end G-code.

        Raises:
            SettingsError: invalid settings, or no printer.
            MachineProfileError: unknown printer or filament.
        """
        self.resolved = resolve_settings(settings, machine=machine, filament=filament, bed_type=bed_type)
        self.machine = self.resolved.machine
        self.paths = flatten(paths)
        if not self.paths:
            raise ValueError("paths contains no Path")
        for name, text in (("start_gcode", start_gcode), ("end_gcode", end_gcode)):
            if text is not None and not isinstance(text, str):
                raise TypeError(f"{name} must be the G-code text (str), got {type(text).__name__}; "
                                "read a file with open(path).read()")
        self._start_gcode = start_gcode
        self._end_gcode = end_gcode
        if GCode._recorder is not None:          # python -m gcoordinator check
            GCode._recorder.append(self)

    def __getattr__(self, name):
        _v0.raise_if_removed("GCode", name)
        raise AttributeError(f"'GCode' object has no attribute '{name}'")

    # -- public -------------------------------------------------------------

    def to_string(self) -> str:
        """The G-code."""
        return self._render()[0]

    def save(self, file_path: str) -> None:
        """
        Write the G-code to file_path.

        A name ending in ".gcode.3mf" writes a Bambu Lab print file (Bambu Lab
        printers only): the G-code with layer and progress information for the
        printer's screen, packed with the printer, filament and a preview image,
        to send with Bambu Connect or to open in Bambu Studio.
        """
        name = str(file_path).lower()
        if name.endswith(".gcode.3mf"):
            from gcoordinator import _bambu
            _bambu.write_gcode_3mf(self, file_path)
            return
        if name.endswith(".3mf"):
            raise ValueError(f"a Bambu Lab print file must end in .gcode.3mf: {file_path!r} "
                             "(e.g. gcode.save('object.gcode.3mf'))")
        text = self.to_string()
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text)

    def report(self, *, thickness_tolerance: float = 0.5, max_bridge: float = 10.0) -> dict:
        """
        What the G-code would print, as a dict (JSON-ready), without writing it:
        size, layers, time, filament, and the problems found. Check it after
        building a GCode, e.g. assert the size is the one intended::

            r = gcode.report()
            print(r["size"], r["warnings"])

        The lines are measured against what is printed before them (in printing
        order, not by flat layers, so non-planar prints are checked too), see
        layer_thickness(). Warnings: "collision" (a line lower than material printed
        before it), "unsupported" (nothing under a line for more than max_bridge mm),
        "layer_too_thick" / "layer_too_thin" (a line farther from / closer to the
        material under it than its layer_height allows, by more than thickness_tolerance:
        0.5 = 50%), "volumetric_speed" (more flow than the filament allows).

        Keys: "schema" (1: the version of this format), "gcoordinator" (version),
        "machine", "filament", "paths", "points", "layers", "size" ([x, y, z] in
        mm), "bbox" ({"min", "max"}: [x, y, z], object coordinates), "time_s",
        "time" (text), "filament_mm", "filament_g", "errors" (G-code is not
        written: save() raises), "warnings" (it prints, maybe badly), and "ok"
        (no errors). Each error / warning is {"code", "message", "count",
        "path", "point"} (path / point: an index, or None) and, for the line
        thickness warnings, "length_mm", "thickness", "layer_height", "paths".
        """
        from gcoordinator import _report
        return _report.report(self, thickness_tolerance=thickness_tolerance, max_bridge=max_bridge)

    def layer_thickness(self) -> list:
        """
        For each Path (in self.paths order), an array with the thickness at each
        point: its height above the material printed before it under the nozzle,
        or above the bed. For flat layers it is the spacing of the layers. For
        non-planar layers, set it as the layer_height (the extrusion amount)::

            for path, t in zip(gcode.paths, gcode.layer_thickness()):
                path.layer_height = t
        """
        from gcoordinator import _report
        settings = [self.path_settings(p) for p in self.paths]
        return [m.thickness for m in _report.measure(self, settings)]

    def path_settings(self, path) -> dict:
        """Every setting in effect for a path: its own settings, then the defaults."""
        values = dict(self.resolved.values, travel_path=None)
        values.update(path.settings)
        return values

    def _print_info(self) -> dict:
        """
        Values of the object that start/end G-code templates may use, in machine
        coordinates: the first layer's bounding box, the maximum Z, the layer
        count, and the temperatures of the first path.
        """
        v = self.resolved.values
        x = np.concatenate([p.x for p in self.paths]) + v["x_origin"]
        y = np.concatenate([p.y for p in self.paths]) + v["y_origin"]
        z = np.concatenate([p.z for p in self.paths])
        layer_height = v["layer_height"]
        first = z <= z.min() + layer_height / 2
        max_z = float(z.max())
        first_path = self.path_settings(self.paths[0])
        return {
            'first_layer_print_min': [round(float(x[first].min()), 3), round(float(y[first].min()), 3)],
            'first_layer_print_max': [round(float(x[first].max()), 3), round(float(y[first].max()), 3)],
            'max_layer_z': round(max_z, 5),
            'total_layer_count': max(1, int(round(max_z / layer_height))),
            'first_nozzle_temperature': first_path["nozzle_temperature"],
            'first_bed_temperature': first_path["bed_temperature"],
        }

    # -- parts of the G-code --------------------------------------------------

    def _render(self, bambu=False):
        """
        (G-code text, stats). With bambu=True the moves are preceded by M73 progress
        and the layer markers Bambu Lab printers show (stats: see _stats()).
        """
        settings = [self.path_settings(p) for p in self.paths]
        self._check_printable_volume(settings)
        self._check_volumetric_speed(settings)
        stats = self._stats(settings)
        start, end, skip_heating = self._start_end_gcode(settings[0])
        moves = _Moves()
        out = [start, self._initial_settings(settings[0], skip_heating)]
        layer = stats["layers"][0]
        if bambu:
            out.append(self._layer_marker(0, stats))
        out.append(self._travel_to_first_point(self.paths[0], settings[0], moves))
        last = len(self.paths) - 1
        for i, (path, s) in enumerate(zip(self.paths, settings)):
            if i > 0:
                out.append(self._setting_changes(s, settings[i - 1]))
            out.append(self._print_path(path, s, moves))
            if i < last:
                if bambu and stats["layers"][i + 1] > layer:
                    layer = stats["layers"][i + 1]
                    out.append(self._layer_marker(i + 1, stats))
                out.append(self._travel(path, s, self.paths[i + 1], moves))
        out.append(end)
        return "".join(out), stats

    def _stats(self, settings) -> dict:
        """
        Per path: "layers" (layer number from 1: its highest point / layer_height),
        "extrusion" (mm of filament) and "time" (s, printing it and the travel
        after it, at constant speed); "layer_count".
        """
        lh = self.resolved.values["layer_height"]
        layers, extrusion, times = [], [], []
        for i, (path, s) in enumerate(zip(self.paths, settings)):
            layers.append(max(1, int(round(float(path.z.max()) / lh))))
            extrusion.append(float(self._extrusion(path, s).sum()))
            lengths = np.linalg.norm(np.diff(path.coords, axis=0), axis=1)
            t = float((lengths / np.broadcast_to(s["print_speed"], len(path.x))[:-1]).sum())
            if i < len(self.paths) - 1:
                travel = self._moves_of_path(i, settings)[-1]
                pts = np.column_stack(travel[1:])
                t += float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) / s["travel_speed"]
            times.append(t)
        return {"layers": layers, "extrusion": extrusion, "time": times,
                "layer_count": max(layers)}

    def _layer_marker(self, i, stats) -> str:
        """Bambu Lab layer change and progress before path i (the first of its layer)."""
        n, total = stats["layers"][i], stats["layer_count"]
        times = stats["time"]
        done, all_ = sum(times[:i]), sum(times)
        percent = int(100 * done / all_) if all_ else 0
        remaining = int(round((all_ - done) / 60))
        z = float(self.paths[i].z.max())
        return (f'; CHANGE_LAYER\n; Z_HEIGHT: {z:.5g}\n'
                f'; layer num/total_layer_count: {n}/{total}\n'
                f'M73 L{n}\nM991 S0 P{n - 1} ;notify layer change\n'
                f'M73 P{percent} R{remaining}\n')

    def _start_end_gcode(self, first):
        """
        Returns (start_gcode, end_gcode, skip_heating).

        Text given as start_gcode / end_gcode is used as it is; otherwise the
        printer's start/end G-code is rendered (only the ones used). When the
        printer's start G-code heats the bed/nozzle itself, the heating
        commands of _initial_settings() are skipped.
        """
        needed = tuple(w for w, text in (("start", self._start_gcode), ("end", self._end_gcode))
                       if text is None)
        rendered = {}
        if needed:
            values = dict(self.resolved.values, bed_type=self.resolved.bed_type)
            rendered = self.machine.render(values, self._print_info(),
                                           filament=self.resolved.filament, which=needed)
        name = self.machine.name

        skip_heating = False
        if 'start' in rendered:
            start = (f';===== start gcode: {name} ({self.machine.start_source}) =====\n'
                     f'{rendered["start"]}\n'
                     f';===== end of start gcode =====\n')
            skip_heating = self.machine.start_heats(rendered['start'])
        else:
            start = self._start_gcode
        if 'end' in rendered:
            end = (f'\n;===== end gcode: {name} ({self.machine.end_source}) =====\n'
                   f'{rendered["end"]}\n')
        else:
            end = self._end_gcode
        return start, end, skip_heating

    def _moves_of_path(self, i, settings):
        """
        [(what, x, y, z)] of the moves of path i, in G-code coordinates: its points,
        and the travel after it (the points it passes through, lifted by z_hop).
        """
        v = self.resolved.values
        path, s = self.paths[i], settings[i]
        moves = [("point", path.x, path.y, path.z)]
        if i == len(self.paths) - 1:
            return [(w, x + v["x_origin"], y + v["y_origin"], z) for w, x, y, z in moves]
        nxt = self.paths[i + 1]
        tx, ty, tz = self._travel_points(path, s, nxt)
        _, hop = self._retract_and_hop(path, s, tx, ty)
        tx, ty = np.concatenate([[path.x[-1]], tx]), np.concatenate([[path.y[-1]], ty])
        tz = np.concatenate([[path.z[-1]], tz]) + hop
        moves.append(("travel after it", tx, ty, tz))
        return [(w, x + v["x_origin"], y + v["y_origin"], z) for w, x, y, z in moves]

    def _check_printable_volume(self, settings) -> None:
        """
        Raise PrintableAreaError when a point of a path, or of the travel after
        it, is outside the printer's printable area, at or below Z 0, or above
        its printable height.
        """
        problem = self._printable_volume_problem(settings)
        if problem:
            raise PrintableAreaError(problem["message"])

    def _printable_volume_problem(self, settings):
        """
        None, or {"message", "count", "path", "point" (None for a travel), "position"
        (G-code X, Y, Z)} of the points outside the printable volume.
        """
        area = self.machine.printable_area_gcode()
        height = self.machine.printable_height
        polygon = np.array(area) if area else None
        if polygon is not None:
            lo, hi = polygon.min(axis=0), polygon.max(axis=0)
            rectangular = all(any(np.isclose(c, b) for b in (lo[k], hi[k]))
                              for p in polygon for k, c in enumerate(p))
        tol = 1e-6

        problems = []      # (path index, what, point index, reason)
        for i in range(len(self.paths)):
            for what, x, y, z in self._moves_of_path(i, settings):
                bad = z <= tol
                reason = np.where(bad, "Z is at or below the bed (Z must be > 0)", "")
                if height:
                    over = z > height + tol
                    reason = np.where(over & ~bad, f"Z is above the printable height ({height:g} mm)", reason)
                    bad = bad | over
                if polygon is not None:
                    out = (x < lo[0] - tol) | (x > hi[0] + tol) | (y < lo[1] - tol) | (y > hi[1] + tol)
                    if not rectangular:
                        out |= ~_points_in_polygon(polygon, np.column_stack([x, y]))
                    reason = np.where(out & ~bad, "X/Y is outside the printable area", reason)
                    bad = bad | out
                for j in np.flatnonzero(bad):
                    problems.append((i, what, int(j), str(reason[j]), x[j], y[j], z[j]))
        if not problems:
            return None

        # a printed point is more telling than the travel to it
        problems.sort(key=lambda p: (p[1] != "point", p[0], p[2]))
        i, what, j, reason, x, y, z = problems[0]
        v = self.resolved.values
        where = f"path {i}, point {j}" if what == "point" else f"the travel after path {i}"
        msg = (f"{where} is outside what the printer '{self.machine.name}' can reach: {reason}. "
               f"G-code position X{x:.3f} Y{y:.3f} Z{z:.3f} "
               f"(object coordinates x {x - v['x_origin']:.3f}, y {y - v['y_origin']:.3f}).")
        if polygon is not None:
            msg += (f" Printable area: X {lo[0]:g}..{hi[0]:g}, Y {lo[1]:g}..{hi[1]:g}"
                    + ("" if rectangular else " (not a rectangle)")
                    + f"; the object's (0, 0) is at X{v['x_origin']:g} Y{v['y_origin']:g} (origin).")
        if height:
            msg += f" Printable height: {height:g} mm."
        if len(problems) > 1:
            msg += f" {len(problems) - 1} more point(s) are outside too."
        msg += (" No G-code was written. Paths are relative to the bed center unless the settings "
                "give another origin; if the printer really reaches further, define it with a "
                "machine.json (see gc.machines.override_dir).")
        return {"message": msg, "count": len(problems), "path": i,
                "point": j if what == "point" else None,
                "position": [round(float(c), 3) for c in (x, y, z)]}

    def _check_volumetric_speed(self, settings) -> None:
        """Warn when a path needs more flow than the filament preset allows."""
        problem = self._volumetric_speed_problem(settings)
        if problem:
            warnings.warn(problem["message"], stacklevel=4)

    def _volumetric_speed_problem(self, settings):
        """None, or {"message", "path", "value" (mm³/s)} of the path needing the most flow over the limit."""
        limit = self.resolved.max_volumetric_speed
        if not limit:
            return None
        nozzle = self.resolved.values["nozzle_diameter"]
        worst, worst_index = 0.0, None
        for i, s in enumerate(settings):
            # gcoordinator extrudes nozzle_diameter x layer_height per mm of path
            flow = float(np.max(np.asarray(s["print_speed"]) * nozzle * np.asarray(s["layer_height"])
                                * np.asarray(s["extrusion_multiplier"])))
            if flow > worst:
                worst, worst_index = flow, i
        if worst > limit * 1.001:
            return {"message": f"path {worst_index} needs {worst:.1f} mm³/s, more than the filament's maximum "
                               f"volumetric speed ({limit:g} mm³/s): lower print_speed, or the filament may not "
                               "extrude completely",
                    "path": worst_index, "value": round(worst, 2)}
        return None

    def _initial_settings(self, first, skip_heating) -> str:
        """
        Heat to the first path's temperatures (unless the start G-code already
        did), set its fan speed and relative extrusion.
        """
        txt = '\n'
        if not skip_heating:
            txt += f'M140 S{first["bed_temperature"]} \n'
            txt += f'M190 S{first["bed_temperature"]} \n'
            txt += f'M104 S{first["nozzle_temperature"]} \n'
            txt += f'M109 S{first["nozzle_temperature"]} \n'
        txt += f'M106 S{_fan(first["fan_speed"])} \n'
        txt += 'M83 ;relative extrusion mode \n'
        return txt

    def _xy(self, x, y):
        """Machine coordinates (formatted) of a point of the object."""
        v = self.resolved.values
        return _mm(x + v["x_origin"]), _mm(y + v["y_origin"])

    def _travel_to_first_point(self, path, s, moves) -> str:
        """The move to the first point of the first path (the position is unknown before)."""
        moves.forget()
        x, y = self._xy(path.x[0], path.y[0])
        return moves.move("G0", _feed(s["travel_speed"]), x, y, _mm(path.z[0]))

    def _setting_changes(self, s, previous) -> str:
        """Temperature / fan commands for the values that differ from the previous path's."""
        txt = ''
        if s["nozzle_temperature"] != previous["nozzle_temperature"]:
            txt += f'M104 S{s["nozzle_temperature"]} \n'
        if s["bed_temperature"] != previous["bed_temperature"]:
            txt += f'M140 S{s["bed_temperature"]} \n'
        if s["fan_speed"] != previous["fan_speed"]:
            txt += f'M106 S{_fan(s["fan_speed"])} \n'
        return txt

    def _extrusion(self, path, s) -> np.ndarray:
        """
        Filament length (mm) of each segment: nozzle_diameter x layer_height x
        segment length x extrusion_multiplier, divided by the filament cross section.
        See formula 3 of https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7600913/
        """
        v = self.resolved.values
        distances = np.linalg.norm(np.diff(path.coords, axis=0), axis=1)
        multipliers = np.broadcast_to(s["extrusion_multiplier"], len(path.x))[:-1]
        heights = np.broadcast_to(s["layer_height"], len(path.x))[:-1]
        return (4 * v["nozzle_diameter"] * heights * distances
                / (np.pi * v["filament_diameter"] ** 2) * multipliers)

    def _print_path(self, path, s, moves) -> str:
        """The printing moves of a path."""
        v = self.resolved.values
        feeds = [f"{f:.10g}" for f in (np.broadcast_to(s["print_speed"], len(path.x))[:-1] * 60).tolist()]
        xs = [_mm(x) for x in (path.x[1:] + v["x_origin"]).tolist()]
        ys = [_mm(y) for y in (path.y[1:] + v["y_origin"]).tolist()]
        zs = [_mm(z) for z in path.z[1:].tolist()]
        es = [f"{e:.5f}" for e in self._extrusion(path, s).tolist()]
        return "".join(moves.move("G1", f, x, y, z, e) for f, x, y, z, e in zip(feeds, xs, ys, zs, es))

    @staticmethod
    def _travel_points(path, s, next_path):
        """(x, y, z) of the points a travel goes through after path: travel_path, then next_path's start."""
        tp = s["travel_path"]
        tx = [] if tp is None else list(tp.x)
        ty = [] if tp is None else list(tp.y)
        tz = [] if tp is None else list(tp.z)
        return (np.array(tx + [next_path.x[0]], dtype=float), np.array(ty + [next_path.y[0]], dtype=float),
                np.array(tz + [next_path.z[0]], dtype=float))

    @staticmethod
    def _retract_and_hop(path, s, tx, ty):
        """
        (retract, z hop height) of the travel after path through the points tx, ty:
        none for a travel shorter than retraction_minimum_travel (in X/Y), and
        no z hop on a travel_path (its heights are used as they are).
        """
        x = np.concatenate([[path.x[-1]], tx])
        y = np.concatenate([[path.y[-1]], ty])
        if float(np.hypot(np.diff(x), np.diff(y)).sum()) < s["retraction_minimum_travel"]:
            return False, 0.0
        hop = s["z_hop_distance"] if s["z_hop"] and s["travel_path"] is None else 0.0
        return bool(s["retraction"]), hop

    def _travel(self, path, s, next_path, moves) -> str:
        """
        The travel from the end of path to the start of next_path, through the
        points of travel_path, in absolute coordinates. Its settings
        (retraction, z_hop, travel_path, travel_speed) are those of path.
        """
        feed = _feed(s["travel_speed"])
        tx, ty, tz = self._travel_points(path, s, next_path)
        retract, hop = self._retract_and_hop(path, s, tx, ty)
        txt = ''
        if retract:
            txt += f'G1 E{-s["retraction_distance"]}\n'
        if hop:
            txt += moves.move("G0", z=_mm(path.z[-1] + hop))

        for px, py, pz in zip(tx.tolist(), ty.tolist(), tz.tolist()):
            x, y = self._xy(px, py)
            txt += moves.move("G0", feed, x, y, _mm(pz + hop))

        if hop:
            txt += moves.move("G0", z=_mm(next_path.z[0]))
        if retract:
            txt += f'G1 E{s["unretraction_distance"]}\n'
        return txt
