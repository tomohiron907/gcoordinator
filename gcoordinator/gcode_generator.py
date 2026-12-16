import warnings

import numpy as np

from gcoordinator.path_generator import flatten
from gcoordinator.settings import resolve_settings


def _feed(speed_mm_s):
    """G-code feedrate (mm/min) for a speed in mm/s."""
    return f"{speed_mm_s * 60:.10g}"


def _fan(percent):
    """M106 S value (0-255) for a fan speed in percent."""
    return int(round(percent * 255 / 100))


class GCode:
    """
    G-code of a printed object for one printer.

        gcode = gc.GCode(paths, machine="Bambu Lab A1 mini 0.4 nozzle")
        gcode.save("object.gcode")

    Attributes:
        paths (list): the Paths to print, in order (the user's Paths, not modified).
        resolved (ResolvedSettings): the settings in effect (resolved.show() lists them).
        machine (MachineProfile): the printer.

    Methods:
        to_string(): the G-code.
        save(file_path): write the G-code.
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
        self.start_gcode = start_gcode
        self.end_gcode = end_gcode

    # -- public -------------------------------------------------------------

    def to_string(self) -> str:
        """The G-code."""
        settings = [self.path_settings(p) for p in self.paths]
        self._check_volumetric_speed(settings)
        start, end, skip_heating = self._start_end_gcode(settings[0])
        out = [start, self._initial_settings(settings[0], skip_heating),
               self._travel_to_first_point(self.paths[0], settings[0])]
        for i, (path, s) in enumerate(zip(self.paths, settings)):
            if i > 0:
                out.append(self._setting_changes(s, settings[i - 1]))
            out.append(self._print_path(path, s))
            if i < len(self.paths) - 1:
                out.append(self._travel(path, s, self.paths[i + 1]))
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
        needed = tuple(w for w, text in (("start", self.start_gcode), ("end", self.end_gcode))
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
            start = self.start_gcode
        if 'end' in rendered:
            end = (f'\n;===== end gcode: {name} ({self.machine.end_source}) =====\n'
                   f'{rendered["end"]}\n')
        else:
            end = self.end_gcode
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

    def _travel_to_first_point(self, path, s) -> str:
        """The move to the first point of the first path."""
        v = self.resolved.values
        return (f'G1 F{_feed(s["travel_speed"])} '
                f'X{path.x[0] + v["x_origin"]} '
                f'Y{path.y[0] + v["y_origin"]} '
                f'Z{path.z[0]}\n')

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

    def _print_path(self, path, s) -> str:
        """The printing moves of a path."""
        v = self.resolved.values
        feeds = (np.broadcast_to(s["print_speed"], len(path.x))[:-1] * 60).tolist()
        xs = (path.x[1:] + v["x_origin"]).tolist()
        ys = (path.y[1:] + v["y_origin"]).tolist()
        zs = path.z[1:].tolist()
        es = self._extrusion(path, s).tolist()
        return "".join(f'G1 F{f:.10g} X{x:.5f} Y{y:.5f} Z{z:.5f} E{e:.5f}\n'
                       for f, x, y, z, e in zip(feeds, xs, ys, zs, es))

    def _travel(self, path, s, next_path) -> str:
        """
        The travel from the end of path to the start of next_path. Its settings
        (retraction, z_hop, travel_path, travel_speed) are those of path.
        """
        feed = _feed(s["travel_speed"])
        txt = 'G91\n'
        if s["retraction"]:
            txt += f'G1 E{-s["retraction_distance"]}\n'
        if s["z_hop"]:
            txt += f'G0 Z{s["z_hop_distance"]}\n'

        tp = s["travel_path"]
        waypoints = list(np.column_stack(tp)) if tp is not None else []
        prev = (path.x[-1], path.y[-1], path.z[-1])
        for wp in waypoints + [(next_path.x[0], next_path.y[0], next_path.z[0])]:
            dx, dy, dz = wp[0] - prev[0], wp[1] - prev[1], wp[2] - prev[2]
            txt += f'G0 F{feed} X{dx:.5f} Y{dy:.5f} Z{dz:.5f}\n'
            prev = wp

        if s["z_hop"]:
            txt += f'G0 Z{-s["z_hop_distance"]}\n'
        if s["retraction"]:
            txt += f'G1 E{s["unretraction_distance"]}\n'
        # Some printers (e.g. Bambu Lab) also switch E to absolute with G90, so set M83 again
        txt += 'G90 \nM83 \n'
        return txt
