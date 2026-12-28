import json
import sys

from pyhapax import codec

USAGE = """Convert Hapax projects between binary and JSON.

hapax2json decode PROJECT_FOLDER JSON_FILE
    Decode a binary project to JSON. Replace the output file if present.
hapax2json encode JSON_FILE PROJECT_FOLDER
    Write binary files to the project folder, creating the folder if needed.
    Replace matching files in an existing folder.
hapax2json upgrade JSON_FILE UPGRADED_JSON_FILE
    Update a JSON project for the latest supported hapaxOS version.
    Replace the output file if present.
hapax2json diff PROJECT_FOLDER OTHER_PROJECT_FOLDER
    List missing files and changed values between two binary projects.
hapax2json verify-roundtrip PROJECT_FOLDER
    Check whether converting to JSON and back preserves every byte."""


def print_project_diff(left_folder, right_folder):
    left_files, right_files = (
        codec.decode_project(folder)['files'] for folder in (left_folder, right_folder)
    )
    for name in codec.PROJECT_FILENAMES:
        if name in left_files and name in right_files:
            for path, previous_value, new_value in codec.iter_differences(left_files[name], right_files[name]):
                print('%s %s: %s -> %s' % (name, path, json.dumps(previous_value), json.dumps(new_value)))
        elif name in left_files or name in right_files:
            print('%s: only in %s' % (name, left_folder if name in left_files else right_folder))


def print_warning(message):
    print('warning: %s' % message, file=sys.stderr)


def run_upgrade_command(json_path, latest_json_path):
    project = codec.read_project_json(json_path)
    codec.encode_project_files(project, print_warning)
    codec.write_project_json(latest_json_path, codec.upgrade_and_normalize_project(project))


def main():
    if sys.argv[1:] in (['--help'], ['-h']):
        print(USAGE)
        return 0
    argument_counts = {'decode': 2, 'encode': 2, 'upgrade': 2, 'diff': 2, 'verify-roundtrip': 1}
    if len(sys.argv) < 2:
        sys.exit(USAGE)
    command = sys.argv[1]
    args = sys.argv[2:]
    if len(args) != argument_counts.get(command):
        sys.exit(USAGE)
    try:
        if command == 'decode':
            codec.write_project_json(args[1], codec.decode_project(args[0]))
        elif command == 'encode':
            codec.write_project_files(args[1], codec.read_project_json(args[0]), print_warning)
        elif command == 'upgrade':
            run_upgrade_command(*args)
        elif command == 'diff':
            print_project_diff(*args)
        else:
            failures = 0
            for path, same in codec.verify_project_round_trip(args[0]).items():
                failures += not same
                print('%s: %s' % (path, 'same' if same else 'DIFFERENT'))
            return 1 if failures else 0
    except codec.HapaxError as error:
        sys.exit('hapax2json %s: %s' % (command, codec.format_error(error)))
    except OSError as error:
        sys.exit('hapax2json %s: %s: %s' % (command, error.filename, error.strerror))
    return 0


if __name__ == '__main__':
    sys.exit(main())
