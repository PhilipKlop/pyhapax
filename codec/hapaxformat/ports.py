from ...definitions.catalog import (
    find_code_for_name,
    get_name_for_code,
    is_integer,
)
from ..errors import FormatError
from .numbers import encode_field_value
from .ranges import warn_if_outside_panel_range

MAXIMUM_CABLE = 256


def process_port(codec, field_definition, port_fields):
    din, usb = (
        codec.resolve_names(field_definition['din_ports']),
        codec.resolve_names(field_definition['usb_ports']),
    )
    if codec.io.reading:
        port_type = codec.io.read_number('I', field_definition)
        port_fields.update(build_port_entry(port_type, codec.io.read_number('B', field_definition), din, usb))
        return
    port, value_key = port_fields.get('port'), 'cable'
    codec.register_known_fields(port_fields, 'port')
    if port in din:
        port_type, value = 0, din.index(port)
    elif port in usb.values():
        cable = port_fields.get('cable')
        if not is_integer(cable):
            raise FormatError('cable_not_whole', field='cable', value=cable)
        if not 1 <= cable <= MAXIMUM_CABLE:
            raise FormatError('value_does_not_fit', field='cable', value=cable, range={'from': 1, 'to': MAXIMUM_CABLE})
        port_type, value = find_code_for_name(port, usb), cable - 1
        codec.register_known_fields(port_fields, 'cable')
    elif is_integer(port):
        port_type, value = port, port_fields.get('value')
        codec.register_known_fields(port_fields, 'value')
        value_key = 'value'
    else:
        raise FormatError('not_a_port', field='port', value=port, ports=list(din) + list(usb.values()))
    named_port = {
        field_key: port_fields[field_key] for field_key in ('port', 'cable') if field_key in port_fields
    }
    warn_if_outside_panel_range(codec, field_definition, named_port, port_fields)
    if 'storable_range' in field_definition or 'earlier_definitions' in field_definition:
        codec.validate_storable_range(dict(field_definition, key='port'), named_port, port_fields)
    codec.io.write_number('I', port_type, dict(field_definition, key='port'))
    codec.io.write_number('B', value, dict(field_definition, key=value_key))


def process_input(codec, field_definition, field_value):
    names = codec.resolve_names(field_definition['names'])
    if codec.io.reading:
        input_type = codec.io.read_number('I', field_definition)
        if input_type == field_definition['port_type']:
            port = {}
            process_port(codec, field_definition, port)
            return port
        return get_name_for_code(input_type, names)
    if isinstance(field_value, dict):
        codec.io.write_number('I', field_definition['port_type'], field_definition)
        process_port(codec, field_definition, field_value)
        codec.queue_object_for_validation(field_value)
        return field_value
    code = encode_field_value(field_value, dict(field_definition, key=field_definition.get('key')), names)
    if code == field_definition['port_type']:
        raise FormatError('port_input_not_object', field=field_definition.get('key'), value=field_value)
    codec.io.write_number('I', code, field_definition)
    return field_value


def process_lane_input(codec, field_definition, field_value):
    first, notes = field_definition['first'], field_definition['notes']
    if codec.io.reading:
        stored = codec.io.read_number('H', field_definition)
        if stored == 0:
            return field_definition['linked']
        if first <= stored < first + notes:
            return stored - first
        return {'stored': stored}
    if field_value == field_definition['linked']:
        stored = 0
    elif isinstance(field_value, dict) and set(field_value) == {'stored'}:
        stored = field_value['stored']
    elif is_integer(field_value) and 0 <= field_value < notes:
        stored = first + field_value
    else:
        raise FormatError('not_lane_input', field=field_definition.get('key'), value=field_value)
    codec.io.write_number('H', stored, field_definition)
    return field_value


def build_port_entry(port_type, value, din, usb):
    if port_type == 0 and value < len(din):
        return {'port': din[value]}
    if str(port_type) in usb:
        return {'port': usb[str(port_type)], 'cable': value + 1}
    return {'port': port_type, 'value': value}
