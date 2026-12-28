from ..definitions import PATTERN_COLORS as PATTERN_COLORS
from ..definitions import TIMING_AND_DISPLAY_UNITS

PATTERN_COLOR_NAMES = (
    'yellow',
    'indianred',
    'royalblue',
    'lime',
    'mediumpurple',
    'gold',
    'palevioletred',
    'aqua',
    'greenyellow',
    'wheat',
    'lightskyblue',
    'springgreen',
    'plum',
    'darkkhaki',
    'mediumaquamarine',
    'mediumturquoise',
)
MAX_LED_LEVEL = TIMING_AND_DISPLAY_UNITS['max_led_level']
LED_GAMMA = 2.2


def convert_led_level_to_srgb(level):
    return round(255 * (level / MAX_LED_LEVEL) ** (1 / LED_GAMMA))
