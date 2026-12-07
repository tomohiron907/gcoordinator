import json
import warnings

# Settings that now come from the printer (GCode(..., machine=...)) and are
# ignored when found in a settings file.
OBSOLETE_SETTINGS = (
    ("Print", "nozzle", "nozzle_diameter"),
    ("Hardware", "bed_size"),
    ("Hardware", "kinematics"),
    ("Kinematics",),
)


def obsolete_settings(settings):
    """Dotted names of the OBSOLETE_SETTINGS present in `settings`."""
    found = []
    for path in OBSOLETE_SETTINGS:
        node = settings
        for key in path:
            if not isinstance(node, dict) or key not in node:
                break
            node = node[key]
        else:
            found.append(".".join(path))
    return found


def warn_obsolete_settings(settings):
    found = obsolete_settings(settings)
    if found:
        warnings.warn(
            "ignored settings: " + ", ".join(found) + ". The bed size and the nozzle "
            "diameter come from the printer (GCode(..., machine=...)); you can remove "
            "these entries from the settings file.",
            stacklevel=3,
        )


def get_default_settings(settings):
    """
    This function loads the default settings for a 3D printer from a JSON file and retunrs them as a dictionary.

    The following constants are defined:
    - 'nozzle_diameter'      : always None here; it comes from the printer
    - 'layer_height'         : the height of each printed layer in millimeters
    - 'filament_diameter'    : the diameter of the filament used by the printer in millimeters
    - 'print_speed'          : the speed at which the printer extrudes filament during printing in millimeters per minute
    - 'travel_speed'         : the speed at which the printer moves between printing locations in millimeters per minute
    - 'x_origin'             : the X coordinate of the printer's origin in millimeters
                               (None if the settings have no origin: the printer's bed center is used)
    - 'y_origin'             : the Y coordinate of the printer's origin in millimeters
    - 'fan_speed'            : the speed of the printer's fan in percent of maximum speed
    - 'nozzle_temperature'   : the temperature of the printer's nozzle in degrees Celsius
    - 'bed_temperature'      : the temperature of the printer's bed in degrees Celsius
    - 'retraction'           : a boolean indicating whether the printer should retract filament during travel moves
    - 'retraction_distance'  : the distance by which the printer should retract filament during travel moves in millimeters
    - 'unretraction_distance': the distance by which the printer should unretract filament after travel moves in millimeters
    - 'z_hop'                : a boolean indicating whether the printer should raise the nozzle during travel moves
    - 'z_hop_distance'       : the height by which the printer should raise the nozzle during travel moves in millimeters
    - 'extrusion_multiplier' : a scaling factor for the amount of filament extruded by the printer

    """

    origin = settings['Print'].get('origin') or {}
    default_settings = {
        'nozzle_diameter'      : None,
        'layer_height'         : settings['Print']['layer']['layer_height'],
        'filament_diameter'    : settings['Print']['nozzle']['filament_diameter'],
        'print_speed'          : settings['Print']['speed']['print_speed'],
        'travel_speed'         : settings['Print']['speed']['travel_speed'],
        'x_origin'             : origin.get('x'),
        'y_origin'             : origin.get('y'),
        'fan_speed'            : settings['Print']['fan_speed']['fan_speed'],
        'nozzle_temperature'   : settings['Print']['temperature']['nozzle_temperature'],
        'bed_temperature'      : settings['Print']['temperature']['bed_temperature'],
        'retraction'           : settings['Print']['travel_option']['retraction'],
        'retraction_distance'  : settings['Print']['travel_option']['retraction_distance'],
        'unretraction_distance': settings['Print']['travel_option']['unretraction_distance'],
        'z_hop'                : settings['Print']['travel_option']['z_hop'],
        'z_hop_distance'       : settings['Print']['travel_option']['z_hop_distance'],
        'extrusion_multiplier' : settings['Print']['extrusion_option']['extrusion_multiplier']
    }

    return default_settings




TEMP_CONFIG_PATH = '.temp_config.json'


def load_current_settings():
    """
    Returns the settings in effect: those loaded with load_settings() (or written
    by the G-coordinator GUI), otherwise the built-in template settings.

    Returns:
        tuple[dict, bool]: (settings, loaded_from_file)
    """
    try:
        with open(TEMP_CONFIG_PATH, 'r') as f:
            return json.load(f), True
    except (OSError, json.JSONDecodeError):
        return template_settings, False


def load_settings(config_path):
    """
    Loads the settings from a JSON config file.
    The format of the JSON file is as follows:
    https://gcoordinator.readthedocs.io/en/latest/tutorials/tutorial_4.html

    Args:
        config_path (str): The path to the JSON config file.

    Returns:
        None

    Raises:
        json.JSONDecodeError: If the config file has an invalid JSON format.

    """
    try:
        with open(config_path, 'r') as config_file:
            settings_dict = json.load(config_file)
        settings_name = '.temp_config.json'
        with open(settings_name, 'w') as temp_config:
            json.dump(settings_dict, temp_config, indent=4)

    except json.JSONDecodeError:
        print("Error: Invalid JSON format in the config file. Using default settings.")
    



# Print settings. The printer itself (start/end G-code, bed size, nozzle
# diameter) is chosen with GCode(..., machine=...) or Hardware.machine.
# Without "origin", objects are placed at the center of the printer's bed.
template_settings = {
    "Print": {
        "nozzle": {
            "filament_diameter": 1.75
        },
        "layer": {
            "layer_height": 0.2
        },
        "speed": {
            "print_speed": 5000,
            "travel_speed": 10000
        },
        "fan_speed": {
            "fan_speed": 255
        },
        "temperature": {
            "nozzle_temperature": 200,
            "bed_temperature": 50
        },
        "travel_option": {
            "retraction": False,
            "retraction_distance": 2.0,
            "unretraction_distance": 2.0,
            "z_hop": False,
            "z_hop_distance": 3
        },
        "extrusion_option": {
            "extrusion_multiplier": 1.0
        }
    },
    "Hardware": {
        "machine": None
    }
}
