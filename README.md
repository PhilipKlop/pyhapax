# `pyhapax`

pyhapax is a Python library for reading, creating and editing Squarp Instruments Hapax projects. You can generate patterns, edit notes and automation across multiple tracks, and arrange sections into a song.

The included `hapax2json` command-line tool converts projects between binary and JSON. The tool combines the binary files in a Hapax project folder into a single JSON document that you can inspect and edit.

Neither tool requires a connected Hapax.

## Installation

pyhapax requires Python 3.11 or later.

```sh
pip install pyhapax
```

## Creating a Project

`Project.create()` creates a project in memory. You can edit the tracks and patterns before writing the project to a folder with `save()`. This example adds a one-bar bassline to track 1.

```python
from pyhapax import Project

project = Project.create()
project.bpm = 128
bass = project.tracks[0]
bass.name = "BASS"
pattern = bass.current_pattern

phrase = [(0, "F2"), (3, "C3"), (6, "Eb3"), (8, "F2"), (11, "C3"), (14, "F3")]
for position, pitch in phrase:
    pattern.add_note(
        pitch,
        position_in_sixteenth_notes=position,
        length_in_sixteenth_notes=2,
    )

project.save("BASS LINE")
```

Track and pattern indices start at zero. Each pair in `phrase` specifies a position in sixteenth notes from the start of the pattern and a pitch.

## Editing a Project

`Project.open()` reads an existing project folder. This example finds the BASS track by name and transposes the current pattern down five semitones.

```python
from pyhapax import Project

project = Project.open("BASS LINE")
bass = project.get_track_by_name("BASS")
bass.current_pattern.transpose(-5)
project.save("BASS LINE")
```

`save()` creates the project folder if necessary and overwrites matching files in an existing folder.

## Converting Between Binary and JSON

`hapax2json decode` reads a Hapax project folder and writes a single JSON document.

```sh
hapax2json decode "BASS LINE" bass.json
```

For example, you can change the tempo in `bass.json` from `"bpm": 128.0` to `"bpm": 120.0`. Writing the edited project to a second folder lets you compare the two versions with `hapax2json diff`.

```sh
hapax2json encode bass.json "SLOW BASS"
hapax2json diff "BASS LINE" "SLOW BASS"
```

The tempo is the only difference.

```text
project.dat content.bpm: 128.0 -> 120.0
```

Like `save()`, `hapax2json encode` creates the project folder if necessary and overwrites matching binary files. The `hapax2json decode` and `hapax2json upgrade` commands replace an existing JSON file at the output path.

## Documentation

- Use the [API Reference](https://github.com/PhilipKlop/pyhapax/blob/main/API-REFERENCE.md) to find the method or property you need for an edit in Python and check how the edit affects the rest of the project.
- Use the [JSON Reference](https://github.com/PhilipKlop/pyhapax/blob/main/PROJECT-JSON.md) to find a setting in a decoded project, understand the current value and check which values you can enter.

## Compatibility

pyhapax reads projects saved with hapaxOS 1.0 through 3.22. `hapax2json decode` and `hapax2json encode` preserve the original binary format. `hapax2json verify-roundtrip FOLDER` checks whether converting a project to JSON and back preserves every byte.

`Project.open()` and `Project.from_dict()` upgrade older projects to the latest supported format. The command `hapax2json upgrade IN.json OUT.json` [upgrades a JSON document](https://github.com/PhilipKlop/pyhapax/blob/main/PROJECT-JSON.md#projects-from-older-releases).

You can inspect and correct invalid values after opening a project. Before writing, pyhapax [validates the project](https://github.com/PhilipKlop/pyhapax/blob/main/PROJECT-JSON.md#validation). For example, pyhapax refuses to save a project if an automation lane refers to a missing effect.

## License

pyhapax is an independent project released under the [MIT License](https://github.com/PhilipKlop/pyhapax/blob/main/LICENSE). Squarp Instruments does not endorse or support pyhapax.
