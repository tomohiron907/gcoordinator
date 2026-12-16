import warnings
from types import SimpleNamespace

import numpy as np

from gcoordinator.kinematics.kin_cartesian import Cartesian
from gcoordinator.path_generator import Path, flatten
from gcoordinator.settings import PATH_SETTINGS, resolve_settings
from gcoordinator.utils.coords import get_distances_between_coords


def _feed(speed_mm_s):
    """G-code feedrate (mm/min) for a speed in mm/s."""
    return f"{speed_mm_s * 60:.10g}"


def _fan(percent):
    """M106 S value (0-255) for a fan speed in percent."""
    return int(round(percent * 255 / 100))


class GCode:
    """
    G-code of a printed object for one printer.

    Attributes:
        full_object (list): copies of the Paths to print, with every setting resolved.
        resolved (ResolvedSettings): the settings in effect (resolved.show() lists them).
        machine (MachineProfile): the printer.
        default_settings (dict): the per Path defaults (resolved.values).

    Methods:
        save(file_path): write the G-code.
        start_gcode(file_path) / end_gcode(file_path): use a file instead of the
            printer's start/end G-code.
    """

    def __init__(self, full_object: list, settings=None, *, machine: str = None,
                 filament: str = None, bed_type: str = None) -> None:
        """
        Args:
            full_object (list): a Path or (nested) list of Paths, in printing order.
            settings: a Settings, a dict, a settings JSON file path, or None.
            machine (str, optional): the printer (gc.list_machines()); overrides settings.
            filament (str, optional): the filament (gc.list_filaments(machine)); overrides settings.
            bed_type (str, optional): the bed type (gc.list_bed_types()); overrides settings.

        Raises:
            SettingsError: invalid settings, or no printer.
            MachineProfileError: unknown printer or filament.

        The Paths given are not modified: settings are filled in on copies.
        """
        self.resolved = resolve_settings(settings, machine=machine, filament=filament, bed_type=bed_type)
        self.machine = self.resolved.machine
        self.default_settings = dict(self.resolved.values)

        # Path setting > settings > preset; the user's Paths are left untouched
        self.full_object = [_resolve_path(p, self.default_settings) for p in flatten(full_object)]
        if not self.full_object:
            raise ValueError("full_object contains no Path")

        self.gcode = None
        self.start_gcode_path = None
        self.end_gcode_path = None
        self.start_gcode_txt = ''
        self.end_gcode_txt = ''

    def save(self, file_path: str) -> None:
        """Write the G-code to file_path."""
        self.check_volumetric_speed()
        self.start_gcode_txt, self.end_gcode_txt, skip_heating = self._prepare_start_end_gcode()
        with open(file_path, 'w', encoding='utf-8') as f:
            self.gcode = f
            f.write(self.start_gcode_txt)
            self.set_initial_settings(skip_heating=skip_heating)
            self.generate_gcode()
            f.write(self.end_gcode_txt)
        self.gcode = None

    def _prepare_start_end_gcode(self):
        """
        Returns (start_gcode, end_gcode, skip_heating).

        Files given with start_gcode()/end_gcode() are written as they are;
        otherwise the printer's start/end G-code is rendered (only the ones used).
        When the printer's start G-code heats the bed/nozzle itself, the heating
        commands of set_initial_settings() are skipped.
        """
        needed = tuple(w for w, path in (("start", self.start_gcode_path), ("end", self.end_gcode_path))
                       if path is None)
        rendered = {}
        if needed:
            values = dict(self.default_settings, bed_type=self.resolved.bed_type)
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
            with open(self.start_gcode_path, 'r', encoding='utf-8') as f:
                start = f.read()

        if 'end' in rendered:
            end = (f'\n;===== end gcode: {name} ({self.machine.end_source}) =====\n'
                   f'{rendered["end"]}\n')
        else:
            with open(self.end_gcode_path, 'r', encoding='utf-8') as f:
                end = f.read()
        return start, end, skip_heating

    def print_info(self) -> dict:
        """
        Values of the object that start/end G-code templates may use, in machine
        coordinates: the first layer's bounding box, the maximum Z, the layer
        count, and the temperatures of the first path.
        """
        xs, ys, zs = [], [], []
        for path in self.full_object:
            xs.append(np.asarray(path.x, dtype=float) + path.x_origin)
            ys.append(np.asarray(path.y, dtype=float) + path.y_origin)
            zs.append(np.asarray(path.z, dtype=float))
        x, y, z = np.concatenate(xs), np.concatenate(ys), np.concatenate(zs)
        layer_height = self.default_settings['layer_height']
        first = z <= z.min() + layer_height / 2
        max_z = float(z.max())
        first_path = self.full_object[0]
        return {
            'first_layer_print_min': [round(float(x[first].min()), 3), round(float(y[first].min()), 3)],
            'first_layer_print_max': [round(float(x[first].max()), 3), round(float(y[first].max()), 3)],
            'max_layer_z': round(max_z, 5),
            'total_layer_count': max(1, int(round(max_z / layer_height))),
            'first_nozzle_temperature': first_path.nozzle_temperature,
            'first_bed_temperature': first_path.bed_temperature,
        }

    def check_volumetric_speed(self) -> None:
        """Warn when a path needs more flow than the filament preset allows."""
        limit = self.resolved.max_volumetric_speed
        if not limit:
            return
        worst, worst_index = 0.0, None
        for i, path in enumerate(self.full_object):
            speeds = path.segment_print_speed if path.segment_print_speed is not None else [path.print_speed]
            multipliers = (path.segment_extrusion_multiplier if path.segment_extrusion_multiplier is not None
                           else [path.extrusion_multiplier])
            # gcoordinator extrudes nozzle_diameter x layer_height per mm of path
            flow = (float(np.max(speeds)) * path.nozzle_diameter * path.layer_height
                    * float(np.max(multipliers)))
            if flow > worst:
                worst, worst_index = flow, i
        if worst > limit * 1.001:
            warnings.warn(
                f"path {worst_index} needs {worst:.1f} mm³/s, more than the filament's maximum "
                f"volumetric speed ({limit:g} mm³/s): lower print_speed, or the filament may not "
                "extrude completely",
                stacklevel=3,
            )

    def generate_gcode(self) -> None:
        """Write the moves of all paths and the travels between them."""
        self.travel_to_first_point(self.full_object[0])
        previous = None
        for i, curr_path in enumerate(self.full_object):
            self.apply_path_settings(curr_path, previous)
            self.print_path(curr_path)
            if i < len(self.full_object) - 1:
                self.travel_from_path_to_path(curr_path, self.full_object[i + 1])
            previous = curr_path

    def print_path(self, path: Path) -> None:
        """Write the printing moves of a path."""
        self.gcode.write(Cartesian.generate_gcode_of_path(path))

    def travel_from_path_to_path(self, curr_path: Path, next_path: Path) -> None:
        """Write the travel from the end of curr_path to the start of next_path."""
        feed = _feed(next_path.travel_speed)
        txt = 'G91\n'
        if curr_path.retraction:
            txt += f'G1 E{-curr_path.retraction_distance}\n'
        if curr_path.z_hop:
            txt += f'G0 Z{curr_path.z_hop_distance}\n'

        if curr_path.travel_path is not None:
            tp = curr_path.travel_path
            waypoints = np.column_stack([np.atleast_1d(tp[0]), np.atleast_1d(tp[1]), np.atleast_1d(tp[2])])
        else:
            waypoints = np.empty((0, 3))
        prev = (curr_path.x[-1], curr_path.y[-1], curr_path.z[-1])
        for wp in list(waypoints) + [(next_path.x[0], next_path.y[0], next_path.z[0])]:
            dx, dy, dz = wp[0] - prev[0], wp[1] - prev[1], wp[2] - prev[2]
            txt += f'G0 F{feed} X{dx:.5f} Y{dy:.5f} Z{dz:.5f}\n'
            prev = wp

        if curr_path.z_hop:
            txt += f'G0 Z{-curr_path.z_hop_distance}\n'
        if curr_path.retraction:
            txt += f'G1 E{curr_path.unretraction_distance}\n'
        # Some printers (e.g. Bambu Lab) also switch E to absolute with G90, so set M83 again
        txt += 'G90 \nM83 \n'
        self.gcode.write(txt)

    def travel_to_first_point(self, first_path: Path) -> None:
        """Write the move to the first point of the first path."""
        self.gcode.write(
            f'G1 F{_feed(first_path.travel_speed)} '
            f'X{first_path.x[0] + first_path.x_origin} '
            f'Y{first_path.y[0] + first_path.y_origin} '
            f'Z{first_path.z[0]}\n'
        )

    def set_initial_settings(self, skip_heating: bool = False) -> None:
        """
        Heat to the first path's temperatures (unless the start G-code already
        did), set its fan speed and relative extrusion.
        """
        first = self.full_object[0]
        txt = '\n'
        if not skip_heating:
            txt += f'M140 S{first.bed_temperature} \n'
            txt += f'M190 S{first.bed_temperature} \n'
            txt += f'M104 S{first.nozzle_temperature} \n'
            txt += f'M109 S{first.nozzle_temperature} \n'
        txt += f'M106 S{_fan(first.fan_speed)} \n'
        txt += 'M83 ;relative extrusion mode \n'
        self.gcode.write(txt)

    def apply_path_settings(self, path, previous=None) -> None:
        """
        Write the temperature / fan commands for a path whose values differ
        from the previous path's (the first path's are set by set_initial_settings()).
        """
        if previous is None:
            return
        txt = ''
        if path.nozzle_temperature != previous.nozzle_temperature:
            txt += f'M104 S{path.nozzle_temperature} \n'
        if path.bed_temperature != previous.bed_temperature:
            txt += f'M140 S{path.bed_temperature} \n'
        if path.fan_speed != previous.fan_speed:
            txt += f'M106 S{_fan(path.fan_speed)} \n'
        self.gcode.write(txt)

    def start_gcode(self, file_path) -> None:
        """Use this file, as it is, instead of the printer's start G-code."""
        self.start_gcode_path = file_path

    def end_gcode(self, file_path) -> None:
        """Use this file, as it is, instead of the printer's end G-code."""
        self.end_gcode_path = file_path

    def extrusion_calculator(self, path):
        """Extrusion (mm of filament) of each segment of a path."""
        distances = get_distances_between_coords(path.coords)
        return (4 * path.nozzle_diameter * path.layer_height * distances
                / (np.pi * path.filament_diameter ** 2) * path.extrusion_multiplier)


def _resolve_path(path, defaults):
    """The coordinates and every setting in effect of a path (Path setting > defaults)."""
    values = dict(defaults, travel_path=None)
    values.update(path.settings)
    for key in ("print_speed", "extrusion_multiplier"):
        per_point = np.ndim(values[key]) > 0
        values["segment_" + key] = values[key] if per_point else None
        if per_point:
            values[key] = defaults[key]
    return SimpleNamespace(x=path.x, y=path.y, z=path.z, coords=path.coords, **values)
