import os
import json
import warnings
import numpy as np
from gcoordinator.settings                   import get_default_settings, load_settings
from gcoordinator.settings                   import load_current_settings, warn_obsolete_settings
from gcoordinator.machines                   import get_machine, override_dir
from gcoordinator.machines.orca              import MachineProfileError
from gcoordinator.path_generator             import Path
from gcoordinator.path_generator             import flatten_path_list
from gcoordinator.utils.coords               import get_distances_between_coords
from gcoordinator.kinematics.kin_bed_rotate  import BedRotate
from gcoordinator.kinematics.kin_cartesian   import Cartesian
from gcoordinator.kinematics.kin_bed_tilt_bc import BedTiltBC
from gcoordinator.kinematics.kin_nozzle_tilt import NozzleTilt
from gcoordinator.settings                   import template_settings

class GCode:
    """
    Represents a G-code generator for 3D printing.

    Attributes:
        full_object (list): A list of `Path` objects representing the paths to be printed.
        settings_path (str): The path to the settings pickle file.
        default_settings (dict): A dictionary containing the default settings.
        gcode (file object): The file object for the generated G-code.
        start_gcode_path (str): The path to the file containing the start G-code.
        start_gcode_txt (str): The text of the start G-code.
        end_gcode_path (str): The path to the file containing the end G-code.
        end_gcode_txt (str): The text of the end G-code.
        machine (MachineProfile): The printer.

    Methods:
        __init__(self, full_object:list, machine:str=None) -> None: Initializes a new `GCode` object with the given `full_object`.
        save(self, file_path:str) -> None: Saves the generated G-code to a file at the specified file path.
        generate_gcode(self) -> None: Generates G-code instructions for the full object.
        print_path(self, path:Path) -> None: Generates G-code instructions for printing a given path.
        travel_from_path_to_path(self, curr_path:Path, next_path:Path) -> None: Generates G-code instructions for traveling from the end of `curr_path` to the start of `next_path`.
        travel_to_first_point(self, first_path:Path) -> None: Generates G-code instructions for traveling to the first point of the first path in the full object.
        set_initial_settings(self) -> str: Generates G-code commands to set the initial printer settings.
        apply_path_settings(self, path) -> None: Generate G-code commands to apply the settings of the given `path` object.
        start_gcode(self, file_path) -> None: Sets the path to the start G-code file.
        end_gcode(self, file_path) -> None: Sets the file path for the end G-code script.
        apply_defaults_to_instances(self, full_object, default_settings) -> None: Applies the default settings to the given `full_object`.
    """

    def __init__(self, full_object: list, machine: str = None) -> None:
        """
        Initializes a new `GCode` object with the given `full_object`.

        Args:
            full_object (list): A list of `Path` objects representing the paths to be printed.
            machine (str): The printer, by its OrcaSlicer name
                (e.g. "Bambu Lab A1 mini 0.4 nozzle"; see gcoordinator.list_machines())
                or the name of a custom machine. Its start/end G-code and nozzle
                diameter are used, and objects are placed at the bed center unless
                the settings give an origin. May be omitted if the settings file
                names the printer in Hardware.machine.

        Returns:
            None

        Raises:
            MachineProfileError: no printer is specified, or it is unknown.
        """
        self.full_object = flatten_path_list(full_object) # list of Path objects

        self.settings_path = '.temp_config.json'
        self.settings, settings_from_file = load_current_settings()
        if settings_from_file:
            warn_obsolete_settings(self.settings)

        machine_name = self._select_machine_name(machine, self.settings)
        if not machine_name:
            raise MachineProfileError(
                "no printer specified. Name it, e.g. "
                "gc.GCode(full_object, machine=\"Bambu Lab A1 mini 0.4 nozzle\"), "
                "or set \"Hardware\": {\"machine\": \"...\"} in the settings file. "
                "Find the name with gc.list_machines(search=\"...\"). A printer OrcaSlicer "
                "does not know can be defined with machine.json, start_gcode.txt and "
                f"end_gcode.txt in {override_dir('<machine name>')}."
            )
        self.machine = get_machine(machine_name)

        # the printer gives the nozzle diameter and, unless the settings have one, the origin;
        # Path attributes override both
        self.default_settings = self.machine.apply_to(get_default_settings(self.settings))
        self.apply_defaults_to_instances(self.full_object, self.default_settings)

        self.gcode            = None              # gcode file object
        self.start_gcode_path = 'start_gcode.txt'
        self.start_gcode_txt  = ''
        self.end_gcode_path   = 'end_gcode.txt'
        self.end_gcode_txt    = ''
        self._start_gcode_explicit = False
        self._end_gcode_explicit   = False

    @staticmethod
    def _select_machine_name(machine, settings):
        """The `machine` argument wins over settings.json's Hardware.machine."""
        from_settings = (settings.get('Hardware') or {}).get('machine') or None
        if machine and from_settings and machine != from_settings:
            warnings.warn(
                f"machine={machine!r} overrides the machine {from_settings!r} in the settings file",
                stacklevel=3,
            )
        return machine or from_settings

    def save(self, file_path:str) -> None:
        """
        Saves the generated G-code to a file at the specified file path.

        Args:
            file_path (str): The path to the file where the G-code will be saved.

        Returns:
            None.
        """
        self.start_gcode_txt, self.end_gcode_txt, skip_heating = self._prepare_start_end_gcode()

        self.gcode = open(file_path, 'w', encoding='utf-8')
        self.gcode.write(self.start_gcode_txt)

        self.set_initial_settings(skip_heating=skip_heating)
        self.generate_gcode()

        self.gcode.write(self.end_gcode_txt)

        self.gcode.close()
        if os.path.exists(".temp_config.json"):
            # remove the temporary config file
            os.remove(".temp_config.json")
        else:
            print(".temp_config.json does not exist")

    def _prepare_start_end_gcode(self):
        """
        Returns (start_gcode, end_gcode, skip_heating).

        Files given with start_gcode()/end_gcode() are written as they are.
        Otherwise the machine profile's G-code is rendered.
        When the start G-code comes from a machine profile and already heats the
        bed/nozzle, the heating commands of set_initial_settings() are skipped.
        """
        use_machine_start = not self._start_gcode_explicit
        use_machine_end   = not self._end_gcode_explicit

        if use_machine_start or use_machine_end:
            start_rendered, end_rendered = self.machine.render(self.default_settings, self.print_info())
        name = self.machine.name

        skip_heating = False
        if use_machine_start:
            start = (f';===== start gcode: {name} ({self.machine.start_source}) =====\n'
                     f'{start_rendered}\n'
                     f';===== end of start gcode =====\n')
            skip_heating = self.machine.start_heats(start_rendered)
        else:
            with open(self.start_gcode_path, 'r') as f:
                start = f.read()

        if use_machine_end:
            end = (f'\n;===== end gcode: {name} ({self.machine.end_source}) =====\n'
                   f'{end_rendered}\n')
        else:
            with open(self.end_gcode_path, 'r') as f:
                end = f.read()
        return start, end, skip_heating

    def print_info(self) -> dict:
        """
        Values of the object that start/end G-code templates may use, in machine
        coordinates: the first layer's bounding box, the maximum Z and the layer count.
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
        return {
            'first_layer_print_min': [round(float(x[first].min()), 3), round(float(y[first].min()), 3)],
            'first_layer_print_max': [round(float(x[first].max()), 3), round(float(y[first].max()), 3)],
            'max_layer_z': round(max_z, 5),
            'total_layer_count': max(1, int(round(max_z / layer_height))),
        }

    def generate_gcode(self) -> None:
        """
        Generates G-code instructions for the full object by iterating over its paths and calling
        the `apply_path_settings` and `print_path` methods for each path.

        Returns:
            None
        """
        self.travel_to_first_point(self.full_object[0])
        for i in range(len(self.full_object)):
            curr_path = self.full_object[i]
            self.apply_path_settings(curr_path)
            self.print_path(curr_path)
            if i < len(self.full_object)-1:
                next_path = self.full_object[i+1]
                self.travel_from_path_to_path(curr_path, next_path)
            else:
                pass

    def print_path(self, path:Path) -> None:
        """
        Generates G-code instructions for printing a given path.

        Args:
            path (Path): The path to print.

        Returns:
            None

        Raises:
            None
        """
        
        if path.kinematics == 'Cartesian':
            txt = Cartesian.generate_gcode_of_path(path)

        elif path.kinematics == 'NozzleTilt':
            NozzleTilt.load_settings()
            txt = NozzleTilt.generate_gcode_of_path(path)
        
        elif path.kinematics == 'BedTiltBC':
            BedTiltBC.load_settings()
            txt = BedTiltBC.generate_gcode_of_path(path)
        
        elif path.kinematics == 'BedRotate':
            BedRotate.load_settings()
            txt = BedRotate.generate_gcode_of_path(path)
            

        self.gcode.write(txt)

    def travel_from_path_to_path(self, curr_path:Path, next_path:Path) -> None:
        """
        Generates G-code instructions for traveling from the end of `curr_path` to the start of `next_path`.

        Args:
            curr_path (Path): The path to travel from.
            next_path (Path): The path to travel to.

        Returns:
            None

        Raises:
            None
        """
        txt = ''
        txt += f'G91\n'

        if curr_path.retraction:
            txt += f'G1 E{-curr_path.retraction_distance}\n'
        
        if curr_path.z_hop:
            txt += f'G0 Z{curr_path.z_hop_distance}\n'
        
        # travel to the start of the next path
        if curr_path.travel_path is not None:
            tp = curr_path.travel_path
            waypoints = np.column_stack([np.atleast_1d(tp[0]), np.atleast_1d(tp[1]), np.atleast_1d(tp[2])])
            prev_x, prev_y, prev_z = curr_path.x[-1], curr_path.y[-1], curr_path.z[-1]
            for wp in waypoints:
                dx = wp[0] - prev_x
                dy = wp[1] - prev_y
                dz = wp[2] - prev_z
                txt += f'G0 F{next_path.travel_speed} X{dx:.5f} Y{dy:.5f} Z{dz:.5f}\n'
                prev_x, prev_y, prev_z = wp[0], wp[1], wp[2]
            dx = next_path.x[0] - prev_x
            dy = next_path.y[0] - prev_y
            dz = next_path.z[0] - prev_z
            txt += f'G0 F{next_path.travel_speed} X{dx:.5f} Y{dy:.5f} Z{dz:.5f}\n'
        else:
            travel_x = next_path.x[0] - curr_path.x[-1]
            travel_y = next_path.y[0] - curr_path.y[-1]
            travel_z = next_path.z[0] - curr_path.z[-1]
            txt += f'G0 F{next_path.travel_speed} '
            txt += f'X{travel_x:.5f} '
            txt += f'Y{travel_y:.5f} '
            txt += f'Z{travel_z:.5f}\n'

        if curr_path.z_hop:
            txt += f'G0 Z{-curr_path.z_hop_distance}\n'
        
        if curr_path.retraction:
            txt += f'G1 E{curr_path.unretraction_distance}\n'
        
        # In some 3D printers, such as Bambulab, when absolute coordinates are specified with the G90 command, 
        # the E value is also specified as an absolute amount at the same time, 
        # so the M83 command is used to specify the extrusion amount as relative. 
        # Will be rewritten to program using M82 absolute extrusion.
        txt += f'G90 \nM83 \n'
        self.gcode.write(txt)

    def travel_to_first_point(self, first_path:Path) -> None:
        """
        Generates G-code instructions for traveling to the first point of the first path in the full object.

        Args:
            first_path (Path): The first path in the full object.

        Returns:
            None

        Raises:
            None
        """
        txt = ''
        txt += f'G1 F{first_path.travel_speed} '
        txt += f'X{first_path.x[0]+first_path.x_origin} '
        txt += f'Y{first_path.y[0]+first_path.y_origin} '
        txt += f'Z{first_path.z[0]}\n'
        self.gcode.write(txt)

    def set_initial_settings(self, skip_heating: bool = False) -> str:
        """
        Generates G-code commands to set the initial printer settings, such as bed and nozzle temperature, extrusion mode,
        and fan speed, based on the values defined in the `print_settings` module.

        Args:
            skip_heating (bool): Omit the bed/nozzle heating commands, because the
                start G-code already heats to the same temperatures.

        Returns:
            str: A string containing the G-code commands to set the initial printer settings.
        """
        txt = '\n'
        if not skip_heating:
            txt += f'M140 S{self.default_settings["bed_temperature"]} \n'
            txt += f'M190 S{self.default_settings["bed_temperature"]} \n'
            txt += f'M104 S{self.default_settings["nozzle_temperature"]} \n'
            txt += f'M109 S{self.default_settings["nozzle_temperature"]} \n'
        txt += f'M106 S{self.default_settings["fan_speed"]} \n'
        txt += f'M83 ;relative extrusion mode \n'
        self.gcode.write(txt)
    
    def apply_path_settings(self, path):
        """
        Generate G-code commands to apply the settings of the given `path` object.
        The method returns a string containing the G-code commands that should be
        sent to the printer to apply the settings of the path.
        
        :param path: a `Path` object containing the settings to apply.
        :type path: Path
        :return: a string containing the G-code commands to apply the settings.
        :rtype: str
        """
        txt = ''
        if path.nozzle_temperature != self.default_settings['nozzle_temperature']:
            txt += f'M104 S{path.nozzle_temperature} \n'
        if path.bed_temperature != self.default_settings['bed_temperature']:
            txt += f'M140 S{path.bed_temperature} \n'
        if path.fan_speed != self.default_settings['fan_speed']:
            txt += f'M106 S{path.fan_speed} \n'
        self.gcode.write(txt)

    def start_gcode(self, file_path):
        """
        Sets the path to the start G-code file.
    
        Args:
            file_path (str): The path to the start G-code file.

        Returns:
            None
        """
        self.start_gcode_path = file_path
        self._start_gcode_explicit = True
        

    def end_gcode(self, file_path):
        """
        Sets the file path for the end G-code script.

        Args:
            file_path (str): The file path for the end G-code script.

        Returns:
            None
        """
        self.end_gcode_path = file_path
        self._end_gcode_explicit = True

    def extrusion_calculator(self, path):
        """
        Calculates the extrusion required for a given path.

        Args:
            path (Path): The path for which to calculate the extrusion.

        Returns:
            numpy.ndarray: An array of extrusion values, one for each segment of the path.

        Raises:
            None.
        """
        coords = path.coords
        distances = get_distances_between_coords(coords)
        extrusion = np.zeros(len(distances))
        for i, distance in enumerate(distances):
            # Calculate the extrusion for each distance
            # for more details, see formula 3 in the following paper:
            # https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7600913/
            numerator    = 4 * path.nozzle_diameter * path.layer_height * distance
            denominator  = np.pi * path.filament_diameter**2
            extrusion[i] = numerator / denominator * path.extrusion_multiplier
        
        return extrusion
    
    
    def apply_defaults_to_instances(self, full_object, default_settings):
            """
            Applies default settings to instances of a given object.

            Args:
                full_object (list): A list of instances of the object to apply default settings to.
                default_settings (dict): A dictionary of default settings to apply to the instances.

            Returns:
                None
            """
            for path in full_object:
                for key, value in default_settings.items():
                    if getattr(path, key) is None:
                        setattr(path, key, value)

