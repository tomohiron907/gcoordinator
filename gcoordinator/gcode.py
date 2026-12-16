import warnings

import numpy as np

from gcoordinator import _v0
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

    Attributes:
        paths (list): the Paths to print, in order (the user's Paths, not modified).
        resolved (ResolvedSettings): the settings in effect (resolved.show() lists them).
        machine (MachineProfile): the printer.
    """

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

    def __getattr__(self, name):
        _v0.raise_if_removed("GCode", name)
        raise AttributeError(f"'GCode' object has no attribute '{name}'")

    # -- public -------------------------------------------------------------

    def to_string(self) -> str:
        """The G-code."""
        settings = [self.path_settings(p) for p in self.paths]
        self._check_volumetric_speed(settings)
        start, end, skip_heating = self._start_end_gcode(settings[0])
        moves = _Moves()
        out = [start, self._initial_settings(settings[0], skip_heating),
               self._travel_to_first_point(self.paths[0], settings[0], moves)]
        for i, (path, s) in enumerate(zip(self.paths, settings)):
            if i > 0:
                out.append(self._setting_changes(s, settings[i - 1]))
            out.append(self._print_path(path, s, moves))
            if i < len(self.paths) - 1:
                out.append(self._travel(path, s, self.paths[i + 1], moves))
        out.append(end)
        return "".join(out)

    def save(self, file_path: str) -> None:
        """Write the G-code to file_path."""
        text = self.to_string()
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(text)

    def path_settings(self, path) -> dict:
        """Every setting in effect for a path: its own settings, then the defaults."""
        values = dict(self.resolved.values, travel_path=None)
        values.update(path.settings)
        return values

    def print_info(self) -> dict:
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
            rendered = self.machine.render(values, self.print_info(),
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

    def _check_volumetric_speed(self, settings) -> None:
        """Warn when a path needs more flow than the filament preset allows."""
        limit = self.resolved.max_volumetric_speed
        if not limit:
            return
        nozzle = self.resolved.values["nozzle_diameter"]
        worst, worst_index = 0.0, None
        for i, s in enumerate(settings):
            # gcoordinator extrudes nozzle_diameter x layer_height per mm of path
            flow = (float(np.max(s["print_speed"])) * nozzle * s["layer_height"]
                    * float(np.max(s["extrusion_multiplier"])))
            if flow > worst:
                worst, worst_index = flow, i
        if worst > limit * 1.001:
            warnings.warn(
                f"path {worst_index} needs {worst:.1f} mm³/s, more than the filament's maximum "
                f"volumetric speed ({limit:g} mm³/s): lower print_speed, or the filament may not "
                "extrude completely",
                stacklevel=4,
            )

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
        return (4 * v["nozzle_diameter"] * s["layer_height"] * distances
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

    def _travel(self, path, s, next_path, moves) -> str:
        """
        The travel from the end of path to the start of next_path, through the
        points of travel_path, in absolute coordinates. Its settings
        (retraction, z_hop, travel_path, travel_speed) are those of path.
        """
        feed = _feed(s["travel_speed"])
        hop = s["z_hop_distance"] if s["z_hop"] else 0.0
        txt = ''
        if s["retraction"]:
            txt += f'G1 E{-s["retraction_distance"]}\n'
        if hop:
            txt += moves.move("G0", z=_mm(path.z[-1] + hop))

        tp = s["travel_path"]
        points = [tuple(p) for p in np.column_stack(tp)] if tp is not None else []
        points.append((next_path.x[0], next_path.y[0], next_path.z[0]))
        for px, py, pz in points:
            x, y = self._xy(px, py)
            txt += moves.move("G0", feed, x, y, _mm(pz + hop))

        if hop:
            txt += moves.move("G0", z=_mm(next_path.z[0]))
        if s["retraction"]:
            txt += f'G1 E{s["unretraction_distance"]}\n'
        return txt
