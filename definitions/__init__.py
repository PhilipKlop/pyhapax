from . import catalog
from .catalog import (
    calculate_pads_per_sixteenth_note as calculate_pads_per_sixteenth_note,
)

FORMAT_DEFINITION = catalog.get_default_format_definition()


def get_table(name):
    return catalog.get_table(FORMAT_DEFINITION, name)


TIMING_AND_DISPLAY_UNITS = FORMAT_DEFINITION['files']['units']
RELEASE = FORMAT_DEFINITION['releases'][catalog.get_latest_firmware_release(FORMAT_DEFINITION)]
NAME_REQUIREMENTS = FORMAT_DEFINITION['files']['name_requirements']
INITIAL_EXPRESSION_CURVES = {
    curve['key']: curve['initial_value']
    for curve in catalog.find_field_definition(FORMAT_DEFINITION, 'mpe_note', ('curves',))['fields']
}

PATTERN_COLORS = tuple(tuple(levels) for levels in FORMAT_DEFINITION['tables']['PATTERN_COLOR_LEVELS'])
MEMORY_POOLS = FORMAT_DEFINITION['files']['memory_pools']
