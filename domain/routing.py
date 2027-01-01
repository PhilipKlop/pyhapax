from ..definitions import get_table
from .errors import InvalidValueError
from .settings import Setting
from .values import IntegerRange, OrText

DIN_PORTS = get_table('DIN_PORTS')
MIDI_OUTPUT = get_table('OUTPUT_TYPES')[0]
USB_PORTS = tuple(get_table('USB_PORTS').values())


class TrackOutput:
    _location = 'project.dat tracks[].output'

    channel = Setting(must_be=IntegerRange(1, 16), label='MIDI channel')


INPUT_CHANNEL = OrText('ALL', IntegerRange(1, 16))
USB_CABLE = IntegerRange(1, 16)


def select_port(port, cable, *, is_input=False):
    if port in USB_PORTS:
        return {'port': port, 'cable': USB_CABLE.accept('USB cable', 1 if cable is None else cable)}
    ports = DIN_PORTS[:2] if is_input else DIN_PORTS
    if port not in ports:
        direction = 'input' if is_input else 'output'
        choices = ', '.join((*ports, *USB_PORTS))
        raise InvalidValueError(f'Unknown MIDI {direction} port {port!r}. Choose from {choices}')
    if cable is not None:
        raise InvalidValueError(f'Omit cable for DIN port {port}. Cable numbers apply only to USB ports')
    return {'port': port}


def identify_port(output):
    return output.get('port'), output.get('cable')


def update_mpe_zones(project):
    active_ports = {}
    for track in project.tracks:
        output = track.raw['output']
        if track.type == 'MPE' and output['type'] == 'MIDI':
            active_ports[identify_port(output)] = output
    zones = project.raw['outputs']
    zones[:] = [zone for zone in zones if identify_port(zone) in active_ports]
    configured = {identify_port(zone): zone for zone in zones}
    for port, output in active_ports.items():
        if port not in configured:
            zone = {key: output[key] for key in ('port', 'cable', 'zone', 'member_channels') if key in output}
            zones.append(zone)
            configured[port] = zone
    for track in project.tracks:
        output = track.raw['output']
        zone = configured.get(identify_port(output))
        if zone:
            output.update(zone=zone['zone'], member_channels=zone['member_channels'])


def set_midi_output(track, port, channel=None, *, cable=None):
    selected = select_port(port, cable)
    if track.type == 'MPE' and channel is not None:
        raise InvalidValueError('Omit channel for MPE output. Use set_mpe_zone() to select a zone and member channels')
    previous = track.raw['output']
    if channel is None:
        channel = previous['channel']
    else:
        TrackOutput.channel.accept(channel)
    track.raw['output'] = dict(
        selected,
        type='MIDI',
        channel=channel,
        zone=previous['zone'],
        member_channels=previous['member_channels'] or 15,
    )
    update_mpe_zones(track.project)


def set_midi_input(track, port, channel=None, *, cable=None):
    if port in ('NONE', 'ALL', 'CV/GATE'):
        if track.type == 'MPE' and port != 'NONE':
            raise InvalidValueError(f'MPE tracks cannot use {port} as input. Select a MIDI port or NONE')
        if channel is not None or cable is not None:
            raise InvalidValueError(f'Omit channel and cable for input {port}')
        source = port
    else:
        source = select_port(port, cable, is_input=True)
    inputs = track.raw['input']
    if track.type == 'MPE':
        if channel is not None:
            raise InvalidValueError(
                f'Track {track.number} is an MPE track. channel applies only to POLY, DRUM and AFTR tracks'
            )
        inputs['mpe'] = source
    else:
        if isinstance(source, dict):
            inputs['channel'] = INPUT_CHANNEL.accept('MIDI channel', 'ALL' if channel is None else channel)
        inputs['poly'] = source
