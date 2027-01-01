# API Reference

| Object | Members |
| --- | --- |
| [Project](#project) | [Opening and saving](#opening-and-saving) · [Settings](#project-settings) · [Track order](#track-order) |
| [Track](#track) | [Name and mutes](#track-name-and-mutes) · [Pattern selection](#pattern-selection) · [Routing](#routing) · [Playback](#track-playback) · [STEP](#step) · [LIVE](#live) · [Copying](#copying-a-track) |
| [Pattern](#pattern) | [Length](#pattern-length) · [Loop](#loop) · [Playback](#pattern-playback) · [Follow actions](#follow-actions) · [Copying and clearing](#copying-and-clearing-patterns) |
| [Note](#note) · [Hit](#hit) | [Adding and removing events](#adding-and-removing-events) · [Position](#timedevent) · [Duration and velocity](#duration-and-velocity) · [MpeNote](#mpenote) · [DrumLane](#drumlane) |
| [EventSelection](#eventselection) | [Transforms](#transforms) · [Copying events](#copying-events) |
| [Effect](#effect) | [Slots](#effect) · [Parameters and locks](#parameters-and-locks) · [Labels and codes](#labels-and-codes) |
| [AutomationLane](#automationlane) | [Destinations](#destinations) · [Pattern settings](#automation-settings) · [AutomationPoint](#automationpoint) |
| [ProjectLfo](#projectlfo) · [MatrixRow](#matrixrow) | [Modulation targets](#modulation-targets) · [Assignments and instrument defaults](#assignments-and-instrument-defaults) |
| [Section](#section) · [Song](#song) | [Pattern selections and mutes](#section) · [SongEntry](#songentry) |
| [Validation](#validation) | [Checking a project](#checking-a-project) · [Panel ranges](#values-outside-the-panel-range) · [Warnings](#warnings) · [Exceptions](#exceptions) |
| [pyhapax.codec](#pyhapaxcodec) | [Project documents](#project-documents) · [Individual files](#individual-files) · [Firmware versions](#firmware-versions) · [Comparisons](#comparisons) |

[Time units](#time-units) · [Pitch names](#pitch-names) · [Setting values](#setting-values)

## Project

### Opening and Saving

| Call | Returns | Behaviour |
| --- | --- | --- |
| `Project.create()` | `Project` | Creates 16 POLY tracks with the Hapax defaults. `Project()` does the same. |
| `Project.open(folder, pattern_trigger="RESTART")` | `Project` | Reads the binary files in a project folder. |
| `Project.from_dict(document)` | `Project` | Reads a [project document](#project-documents) and keeps the stored trigger modes. |
| `project.to_dict()` | `dict` | Validates the project and returns an independent copy suitable for JSON. |
| `project.encode_project_files(report_warning=None)` | `dict[str, bytes]` | Encodes all five files and maps each filename to the resulting bytes. |
| `project.save(folder, report_warning=None)` | `None` | Creates missing directories and writes all five files in the latest supported format. Only matching files are replaced. |
| `project.validate(report_warning=None)` | Tuple of `ValidationIssue` objects | Reports [errors and warnings](#validation) without writing files. |

`open()` and `from_dict()` upgrade older projects and supply defaults for missing files. In `open()`, `pattern_trigger` controls how [empty patterns in older projects](PROJECT-JSON.md#projects-from-older-releases) start. `"RESTART"` starts at the beginning. `"FREE"` continues from the track’s playback position. [`codec.decode_project()`](#project-documents) preserves the original versions and leaves missing files out.

Both folder arguments accept a string or a path object. The project name comes from the last directory in the save path. The name must contain 1–16 characters drawn from A–Z, 0–9, spaces, `_`, `-` and `+`. The last character cannot be a space.

### Project Settings

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `bpm` | 0.1–520.0 in steps of 0.1 | Sets the tempo in beats per minute. The panel normally stops at 280 BPM. |
| `time_signature` | `(numerator, denominator)`, e.g. `(7, 8)`. The numerator is 1–255. The denominator is a power of two from 1 to 256. | Changes the [beat and bar lengths](#time-units) and resizes empty patterns that use automatic length. |
| `key` | `"C"`, `"C#"`, `"D"`, `"Eb"`, `"E"`, `"F"`, `"F#"`, `"G"`, `"Ab"`, `"A"`, `"Bb"`, `"B"` | Sets the root of the project scale. |
| `scale` | A name from `pyhapax.PROJECT_SCALES`, such as `"MAJ MAJOR"` | Selects the intervals of the project scale. |
| `scale_mode` | `"OFF"`, `"STICK DOWN"`, `"STICK UP"`, `"FILTER"` | Leaves out-of-scale notes unchanged, moves them down or up into the scale, or suppresses them. |
| `quantize` | `"OFF"`, `"1/64"`, `"1/32"`, `"1/24"`, `"1/16"` | Sets the project grid (pQUANT) and changes `quantize` on all 16 tracks. Set individual track grids afterwards. |
| `pattern_sync` | A [sync setting](#pattern-sync), such as `"1 BAR"` | Determines when a pending pattern change takes effect. |
| `pattern_mode` | `"PERFORM"`, `"PLAY SONG"`, `"LOOP SONG"` | Enables manual pattern selection, plays the song once or repeats the song. |
| `track_order` | 16 track indices (0–15) or `Track` objects from this project | Changes the order on the panel. Repeating an index displays the same track more than once. |

#### Pattern Sync

| Label | Timing reference |
| --- | --- |
| `"1/16"`, `"1/4"`, `"1/2"` | A division of a whole note |
| `"1 BAR"`, `"2 BAR"`, `"3 BAR"`, `"4 BAR"`, `"8 BAR"`, `"16 BAR"`, `"32 BAR"` | A fixed number of bars |
| `"PTRN"` | The current pattern |
| `"TRACK 1"` through `"TRACK 16"` | The selected reference track |

### Track Order

`project.tracks` contains all 16 tracks in index order. `project.track_order` returns a tuple of indices in panel order. Changing the panel order leaves track indices and section references intact.

```python
from pyhapax import Project

project = Project.create()
project.track_order = list(reversed(range(16)))
first_on_panel = project.tracks[project.track_order[0]]
assert first_on_panel.number == 16
assert project.tracks[0].number == 1
```

`project.get_track_by_name(name)` returns the track with that exact custom name. All `get_*_by_name` methods raise `NameLookupError` if the name matches zero or multiple objects.

### Time Units

| Duration | Ticks | Constant or read-only property |
| --- | ---: | --- |
| Sixteenth note | 48 | `TICKS_PER_SIXTEENTH_NOTE` |
| Quarter note | 192 | `TICKS_PER_QUARTER_NOTE` |
| Whole note | 768 | `TICKS_PER_WHOLE_NOTE` |
| Beat | 768 ÷ denominator | `project.ticks_per_beat` |

A beat lasts 192 ticks in 4/4 and 96 ticks in 7/8. `project.sixteenth_notes_per_bar` gives 16 and 14 respectively. For bars of 256 sixteenth notes or more, the Hapax keeps the remainder after division by 256 and uses 1 when the remainder is zero.

Each time argument takes one unit. Beats and sixteenth notes can be fractional if the result is a whole number of ticks. For instance, `Fraction(1, 3)` of a beat in 4/4 lasts 64 ticks. Positions count from zero.

| Quantity | Ticks | Sixteenth notes | Beats |
| --- | --- | --- | --- |
| Position | `position_in_ticks` | `position_in_sixteenth_notes` | `position_in_beats` |
| Duration | `length_in_ticks` | `length_in_sixteenth_notes` | `length_in_beats` |
| Start | `start_in_ticks` | `start_in_sixteenth_notes` | `start_in_beats` |
| End | `end_in_ticks` | `end_in_sixteenth_notes` | `end_in_beats` |
| Grid | `resolution_in_ticks` | `resolution_in_sixteenth_notes` | `resolution_in_beats` |

### Pitch Names

`pyhapax.parse_note_number(pitch)` returns a MIDI number from 0 to 127. The argument accepts a number in that range or a note name. On the Hapax, `"C5"` is 60. Both `"D#5"` and `"Eb5"` give 63.

`pyhapax.format_note_name(63)` returns `"Eb5"`, the spelling the Hapax displays.

### Setting Values

`pyhapax.get_setting_values(setting)` returns a tuple of choices. An unknown setting raises `NameLookupError`. The read-only mapping `pyhapax.SETTING_VALUES` lists all setting names and their choices. The tables below use this mapping for longer lists.

```python
from pyhapax import get_setting_values

assert get_setting_values("project.quantize") == ("OFF", "1/64", "1/32", "1/24", "1/16")
assert "TRACK 16" in get_setting_values("project.pattern_sync")
```

The tables give values for editing music. Some projects contain [values outside the panel range](#values-outside-the-panel-range) that pyhapax can also read and save.

## Track

`project.tracks[0]` is track 1. Each track has a read-only `project`, `index` (0–15), `number` (1–16) and `type`. `TRACK_COUNT` and `PATTERNS_PER_TRACK` are both 16.

`track.set_type(track_type)` changes which events play. The other event lists remain editable. `pyhapax.TRACK_TYPES` lists the four choices. The method accepts a string such as `"DRUM"` or the corresponding constant `pyhapax.DRUM`.

| Track type | Events that play |
| --- | --- |
| `POLY` | `pattern.notes` |
| `DRUM` | `pattern.hits` |
| `MPE` | `pattern.mpe_notes` with pitch bend, pressure and timbre over MIDI. [CV and gate outputs](#routing) play the notes without expression. |
| `AFTR` | `pattern.mpe_notes` with pressure only. |

### Track Name and Mutes

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `name` | A string such as `"BASS"` or `None` | Sets the name shown on the Hapax. With `None`, `display_name` returns the default name, such as `"TRACK 2"`. |
| `muted` | `True` or `False` | Mutes all patterns on the track. |
| `pattern_muted` | `True` or `False` | Mutes the current pattern. The Hapax clears this flag on load. |
| `instrument_definition` | A filename such as `"SYNTHX.TXT"` or `None` | Records which instrument definition the track uses. `None` clears the filename. |

The Hapax name editor accepts 1–16 characters for track and section names. The available characters are A–Z, 0–9, spaces, `_`, `-` and `+`. pyhapax also accepts [longer names and lowercase letters](PROJECT-JSON.md#project).

### Pattern Selection

`track.patterns` contains the 16 numbered patterns. `track.current_pattern` returns the selected `Pattern`.

| Method | Accepted argument | Behaviour |
| --- | --- | --- |
| `track.select_pattern(pattern)` | Index 0–15 or a `Pattern` on this track | Applies the pattern’s parameter locks, resets `step_page` to zero and limits the default note length to the pattern length. |
| `track.select_snapshot()` | No arguments | Selects SNAPSHOT at index 16. Saving preserves the selection. Reading `current_pattern` raises `InvalidValueError` until a numbered pattern is selected. |

### Routing

`track.set_midi_input(port, channel=None, *, cable=None)`

`track.set_midi_output(port, channel=None, *, cable=None)`

| Argument | Input | Output |
| --- | --- | --- |
| `port` | `"A"`, `"B"`, `"USB HOST"`, `"USB DEVICE"` | `"A"`, `"B"`, `"C"`, `"D"`, `"USB HOST"`, `"USB DEVICE"` |
| `channel` | 1–16 or `"ALL"`. The default is `"ALL"`. | 1–16. Omitting the channel keeps the previous channel. |
| `cable` | 1–16 for USB only. The default is 1. | 1–16 for USB only. The default is 1. |

Input also accepts `"NONE"`, `"ALL"` and `"CV/GATE"` without a channel or cable. MPE input accepts a MIDI port or `"NONE"`. MPE uses a zone, so both MIDI methods require `channel=None` on MPE tracks.

| Method | Accepted arguments | Behaviour |
| --- | --- | --- |
| `track.set_mpe_zone(zone, member_channels)` | `"LOWER"` or `"UPPER"` and 1–15 member channels | Changes the zone for all MPE tracks that share the output port and cable. |
| `track.set_cv_output(output_type, number)` | `"CV"`, `"GATE"` or `"CV/GATE"` and an output number from 1 to 4 | Selects the hardware output and remembers the MIDI channel. For MPE, select this output before changing the track type. |

In a new project, track 1 sends on channel 1, track 2 on channel 2, and so on. Switching to CV and back to MIDI preserves the channel.

```python
from pyhapax import Project

track = Project.create().tracks[1]
track.set_cv_output("CV/GATE", 1)
assert track.channel is None
track.set_midi_output("B")
assert track.channel == 2
```

Switching a track to MPE keeps the selected output. With CV, GATE or CV/GATE, the Hapax plays the notes without pitch bend, pressure or timbre and sends no MIDI. Calling `set_cv_output()` on a track already in MPE mode raises `InvalidValueError`.

`track.input` returns the input mode or a routing dictionary. For MIDI, `track.output` includes the port and channel, plus `mpe_zone` for MPE. For CV or gate, the dictionary contains the output type and number. `track.channel` returns the MIDI channel or `None` for MPE and hardware CV or gate outputs.

### Track Playback

| Property | [Values for editing](#values-outside-the-panel-range) | Behaviour |
| --- | --- | --- |
| `elasticity` | 0.01–200% in steps of 0.01 | Sets the track speed relative to the project tempo. Use `50` for half speed or `200` for double speed. |
| `quantize` | `"OFF"`, `"1/64"`, `"1/32"`, `"1/24"`, `"1/16"` | Sets the playback grid for this track. [`pattern.quantize()`](#transforms) moves the events themselves. |
| `quantize_strength` | 0–100% | At `0`, notes keep their original timing. At `100`, notes play on the grid. |
| `program_change_pre_send` | `True` or `False` | Sends the next program change before the pattern starts. |
| `tr16_transpose` | `"OFF"`, `"TRANSPOSE"`, `"MATCH CHORD"` | Selects how track 16 transposes other tracks. Only track 16 has this property. |
| `follow_tr16_transpose` | `True` or `False` | Makes a track follow track 16. Only tracks 1–15 have this property. |

### STEP

`add_note()` and `add_hit()` use the following defaults for omitted arguments. Changing a default leaves existing events unchanged.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `new_note_length_in_ticks` | 1–65,535 | Supplies the duration in ticks. |
| `new_note_velocity` | 0–127 | Supplies the attack velocity. |
| `new_note_chance` | 0–100 | Sets the probability of playback in percent. |
| `new_note_math` | A [MATH condition](PROJECT-JSON.md#math) | Determines on which passes the event plays. |
| `new_note_roll` | A [roll rate](#duration-and-velocity) | Sets the repeat rate within the event. |

The following settings affect entry on the panel. `add_note()` and `add_hit()` use the position supplied by the caller.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `new_note_utime_in_ticks` | −25 to 24 | Offsets notes entered in STEP mode. A negative offset on the first step wraps to the end of the pattern. |
| `mono_edit` | `True` or `False` | On a POLY track, entering a note replaces other notes in the same step column. |
| `step_resolution` | `"/16"`, `"/8"`, `"/4"`, `"/2"`, `"X1"`, `"3/2"`, `"X2"`, `"X3"`, `"X4"`, `"X6"`, `"X8"`, `"X12"`, `"X16"`, `"X48"` | Sets the time per pad and resets `step_page` to zero. At `"X1"` each pad spans a sixteenth note. |
| `step_page` | 0–8,190 | Selects the visible page, counting from zero. |

### LIVE

| Property | [Values for editing](#values-outside-the-panel-range) | Behaviour |
| --- | --- | --- |
| `live_page` | `"LIVE SCALE"`, `"LIVE CHORD"` | Selects the keyboard layout. |
| `live_key` | A note name or MIDI number | Sets the root of the LIVE keyboard. Reading returns a note name. |
| `live_scale` | A name in `LIVE_SCALES`, such as `"CHROMATIC"` | Selects the keyboard scale when `follow_project_scale` is off. |
| `follow_project_scale` | `True` or `False` | Uses the project scale for the keyboard. |
| `live_play` | `"--"`, `"HOLD"`, `"RE-LATCH"` | Controls how notes sustain after pad release. |
| `live_jump` | 0–8, 12 or 16 | Sets the interval in semitones between adjacent pad rows. |
| `live_view` | `"KEY"`, `"NOTES IN PATTERN"`, `"CHROMAT + SCALE"` | Selects which pitches the keyboard displays. |
| `live_first_lane` | `0` or `8` | Shows drum lanes 1–8 or 9–16 on the pads. |
| `live_velocity` | 0–127 | Sets the attack velocity for live notes. |
| `live_pressure` | 0–127 | Sets the initial pressure for MPE and AFTR notes. |
| `live_timbre` | 0–127 | Sets the initial timbre for MPE notes. |
| `held_notes` | Up to 16 `(channel, pitch, velocity)` tuples, such as `(1, "C5", 100)` | Sets the notes that sustain after pad release in HOLD mode. The panel allows entry of eight notes. |
| `chord_modifiers` | Up to eight modifier numbers. `None` leaves a slot empty. | Sets the LIVE CHORD modifiers in latch order. For example, `[2]` raises the chord by one octave. |

For `held_notes`, channels range from 1 to 16 and velocities from 0 to 127. A [pitch](#pitch-names) can be a name or a MIDI number. Both list properties return copies. Assign the edited list back to the property to apply changes.

`SETTING_VALUES["track.chord_modifiers"]` lists the modifier numbers. `codec.get_table("CHORD_MODIFIERS")` maps each number, written as a string, to the name on the panel.

```python
from pyhapax import Project, codec

track = Project.create().tracks[0]
modifiers = codec.get_table("CHORD_MODIFIERS")
assert modifiers["770"] == "SUS4"
track.chord_modifiers = [770]
```

### Copying a Track

`target.copy_from(source)` replaces the target track’s settings, patterns, effects, automation and instrument defaults. The target starts muted and keeps the same index, panel position and section references. Copies between track 16 and another track preserve the target’s track-specific transpose setting.

Only the source’s active event type replaces events on the target. Copying a POLY track leaves hidden drum hits and MPE notes on the target. A drum mapping that puts a hit outside MIDI range or an external reference that prevents effect replacement raises `CopyError`.

**Copying a whole track redirects every FX destination to the copy**, including lanes that controlled another track. The copied chain must contain the same effect type and ID with the required parameter. Otherwise `copy_from()` raises `CopyError` before changing the target. [Copying a pattern](#copying-and-clearing-patterns) keeps references to a third track.

## Pattern

`project.tracks[1].patterns[0]` is pattern 1 on track 2. A `Pattern` refers to a fixed slot, even after another pattern replaces the contents. The read-only properties `track`, `project`, `index` and `number` identify the slot and the owning track and project.

### Pattern Length

`pattern.resize(*, length_in_sixteenth_notes=None, length_in_beats=None, length_in_bars=None)`

Exactly one argument must specify a duration equal to 1–1,023 whole sixteenth notes. For example, `pattern.resize(length_in_bars=2)` gives 32 sixteenth notes in 4/4. Assigning `pattern.length_in_sixteenth_notes = 32` gives the same length. Both operations set `length_set_by_hand` to `True`. The read-only properties `length_in_ticks` and `length_in_bars` give the equivalent durations.

`pattern.reset_length()` restores automatic sizing and sets the length to one bar. When the meter changes, empty automatic patterns resize to one bar. Patterns with events, automation points, locks, program or bank selections, follow actions or a manual length keep their length.

Shortening a pattern hides later events and preserves note durations. If the loop starts at or beyond the new end, the loop resets to the full pattern. Otherwise the stored loop end stays in place. Resizing the current pattern resets `track.step_page` to zero and caps the default note length at the pattern length.

### Loop

`pattern.set_loop(start_in_ticks=None, end_in_ticks=None, *, start_in_sixteenth_notes=None, end_in_sixteenth_notes=None, start_in_beats=None, end_in_beats=None)`

| Boundary | Accepted values | Default |
| --- | --- | --- |
| Start | A sixteenth-note boundary inside the pattern | Tick 0 |
| End | A sixteenth-note boundary after the start. The end may extend beyond the pattern. | The end follows the pattern length. |

`pattern.set_loop()` restores full-pattern playback. `loop_start_in_ticks` and `loop_end_in_ticks` report the stored boundaries. An end of `None` follows the pattern length. Playback stops at the earlier of the stored end and the pattern end.

For example, `pattern.set_loop(start_in_beats=4, end_in_beats=8)` repeats the second bar of a two-bar pattern in 4/4. If you shorten the pattern to one bar, the loop start falls outside the pattern and playback returns to the first bar.

### Pattern Playback

| Property | [Values for editing](#values-outside-the-panel-range) | Behaviour |
| --- | --- | --- |
| `run_mode` | `"--"`, `"REVERSE"`, `"PING PONG"`, `"RANDOM BAR"`, `"RANDOM BEAT"`, `"RANDOM 1/16"` | Changes playback order while preserving event positions. `"--"` plays forward. |
| `trigger_mode` | `"FREE"`, `"RESTART"` | Starts at the current track position or at the beginning of the pattern. |
| `root_note` | A note name or MIDI number | Sets the pitch of the bottom pad row. Reading returns a note name. |
| `program_change` | 1–128 or `None` | Selects the instrument preset when the pattern starts. Program numbers start at 1. |
| `bank_msb` | 0–127 or `None` | Sets the Bank Select MSB (MIDI CC 0). |
| `bank_lsb` | 0–127 or `None` | Sets the Bank Select LSB (MIDI CC 32). |
| `program_change_send_mode` | `"CHANGED"`, `"ALWAYS"` | Sends a program change only when the program changes or at every pattern start. |
| `color` | 1–16 | Sets the pattern pad colour. |

`None` clears the individual program or bank selection. For example, `pattern.bank_lsb = 0` selects bank LSB 0, while `pattern.bank_lsb = None` clears the LSB.

`color_name` returns a name from `PATTERN_COLOR_NAMES`. `color_rgb` returns three LED levels from 0 to 63. `color_srgb` returns three sRGB components from 0 to 255.

### Follow Actions

Both action properties accept `"--"`, `"STOP"`, `"PREVIOUS"`, `"NEXT"`, `"ANY"`, `"OTHER"`, `"FIRST"`, `"LAST"` and `"RSTR"`.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `follow_action_1` | An action name | Sets the primary action, such as `"NEXT"` to launch the next pattern. |
| `follow_action_2` | An action name | Sets the alternative action, such as `"STOP"` to stop playback on this track. |
| `follow_action_1_probability_in_percent` | 0–100 | At `75`, the first action has a 75% chance and the second has a 25% chance. |
| `follow_length_in_sixteenth_notes` | 0–1,023 | Sets the interval between actions. Zero triggers the action at the pattern end. |

### Copying and Clearing Patterns

| Call | Returns | Behaviour |
| --- | --- | --- |
| `target.copy_from(source)` | `None` | Replaces the target’s settings, all three event lists and automation. Parameter locks transfer only within a track. |
| `pattern.duplicate_to(pattern)` | Destination `Pattern` | Copies to an index or pattern on the same track. |
| `project.copy_pattern_row(source_index, target_index)` | `None` | Copies between two indices from 0 to 15 across all 16 tracks. |
| `pattern.clear(*parts)` | `None` | Clears the named groups, or all groups when called without arguments. Pattern and lane settings remain intact. |

`clear()` accepts `"notes"`, `"hits"`, `"mpe_notes"`, `"automation"` and `"locks"`. Clearing automation removes points. Whole-pattern copies and clears also affect locked lanes. Copying into the current slot resets the STEP page and caps the default note length.

Across tracks, automation follows matching destinations. New lanes start without defaults or custom rows. Unmatched target lanes lose their points in the copied pattern. FX lanes aimed at the source track change to the target track. Lanes aimed at a third track keep that track index. Both require a matching effect ID and type. Each copied hit must produce a valid MIDI pitch on the target lane.

## Adding and Removing Events

| Call | Returns | Required argument |
| --- | --- | --- |
| `pattern.add_note(pitch, …)` | `Note` on POLY tracks, `MpeNote` on MPE and AFTR tracks | A [pitch](#pitch-names) |
| `pattern.add_hit(lane, …)` | `Hit` on DRUM tracks | A `DrumLane` on the track, a unique lane name or an index from 0 to 15 |
| `pattern.remove_note(note)` | `None` | The specific note to remove |
| `pattern.remove_hit(hit)` | `None` | The specific hit to remove |

**Adding a note replaces any note at the same tick and pitch.** Adding a drum hit replaces any hit at the same tick on the same lane, regardless of transposition. An MPE note replacement also replaces the expression curves. To change just the velocity of an existing note, assign `note.velocity`.

Both add methods require one [position](#timedevent) as a keyword argument. The remaining arguments are optional and keyword-only.

| Keyword | Accepted values | Default |
| --- | --- | --- |
| One [length argument](#duration-and-velocity) | A duration in ticks, sixteenth notes or beats | `track.new_note_length_in_ticks` |
| `velocity` | 0–127 | `track.new_note_velocity` |
| `chance` | 0–100 | `track.new_note_chance` |
| `math` | A [MATH condition](PROJECT-JSON.md#math) | `track.new_note_math` |
| `roll` | A [roll rate](#duration-and-velocity) | `track.new_note_roll` |
| `infinite` (notes only) | `True` or `False` | `False` |
| `note_off_velocity` (notes only) | 0–127 | 0 |
| `transpose` (hits only) | A semitone offset that keeps the resulting pitch in 0–127 | 0 |

`pattern.notes`, `pattern.hits` and `pattern.mpe_notes` return tuples of editable objects. They include events hidden by a change in track type or pattern length. Each tuple keeps the original membership and order. Read the property again after adding, removing or moving events.

### TimedEvent

Notes, hits and automation points inherit `TimedEvent`. The read-only `pattern` identifies the owner. The three properties below read and change the same position relative to the pattern start.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `position_in_ticks` | 0–65,535 | Places the event at the specified tick. |
| `position_in_sixteenth_notes` | A whole or fractional count equivalent to 0–65,535 whole ticks | Each sixteenth note advances the position by 48 ticks. |
| `position_in_beats` | A whole or fractional count equivalent to 0–65,535 whole ticks | The time signature determines the [beat length](#time-units). |

Moving a note onto another note of the same pitch replaces the other note. Changing a pitch can cause the same replacement. For hits, the lane determines which hit gets replaced. Changing a hit’s transposition leaves the other hits alone. A note or hit at the pattern end or later stays hidden until the pattern grows.

```python
from pyhapax import Project

pattern = Project.create().tracks[0].patterns[0]
pattern.resize(length_in_bars=1)
note = pattern.add_note("C5", position_in_beats=4)
assert note.position_in_ticks == pattern.length_in_ticks
assert len(pattern.select_events()) == 0
pattern.resize(length_in_bars=2)
assert len(pattern.select_events()) == 1
```

### Duration and Velocity

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `length_in_ticks` | 0–65,535 for POLY and DRUM, 1–65,535 for MPE and AFTR | Sets the duration without moving the start. |
| `length_in_sixteenth_notes` | Whole or fractional sixteenth notes | For example, `1.5` gives a dotted sixteenth note (72 ticks). |
| `length_in_beats` | Whole or fractional beats | For example, `0.5` gives an eighth note in 4/4. |
| `velocity` | 0–127 | Sets the attack velocity. |
| `chance` | 0–100 | Sets the probability of playback in percent. |
| `muted` | `True` or `False` | Silences the event when enabled. |
| `math` | A [MATH condition](PROJECT-JSON.md#math) such as `"FILL"` | Determines when the event plays. `"FILL"` plays the event only during a fill. |
| `roll` | `"OFF"`, `"1/8"`, `"1/12"`, `"1/16"`, `"1/24"`, `"1/32"`, `"1/48"`, `"1/64"`, `"1/96"`, `"1/128"`, `"1/256"` | Repeats the note or hit at the selected rate. |

All three length properties change the same duration. Fractional lengths must resolve to a whole number of ticks within the range for the track type.

Zero-length POLY notes and drum hits sound for a few milliseconds. The Hapax limits playback to one loop for POLY and DRUM and one pattern for MPE and AFTR. Validation [warns](#warnings) about zero lengths and durations above 24,576 ticks.

## Note

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `pitch` | A [pitch](#pitch-names) | Reading returns the MIDI number. The read-only `name` gives the Hapax spelling. |
| `infinite` | `True` or `False` | Sustains the note until STOP when enabled. |
| `note_off_velocity` | 0–127 | Sets the release velocity sent with Note Off. |

### MpeNote

`MpeNote` extends `Note` with expression curves. `note.curves` returns a copy of the curves as a dictionary of `(position_in_ticks, value)` lists. Each position counts from the **start of the note** and ranges from 0 to 65,535 ticks.

| Curve name | Accepted values | Track types |
| --- | --- | --- |
| `"pressure"` | 0–127 | MPE and AFTR |
| `"timbre"` | 0–127 | MPE |
| `"pitchbend"` | 0–16,383 with 8,192 at the centre | MPE |

`EXPRESSION_CURVE_NAMES` lists all three names. Switching to AFTR preserves the other curves. Shortening a note preserves points at and beyond the new end. The Hapax skips those points during playback.

`note.set_expression_curve(name, points, *, unit="ticks")` replaces the curve with `(position, value)` pairs in strictly increasing position order. `unit` accepts `"ticks"`, `"sixteenth_notes"` or `"beats"`.

`note.set_expression_point(name, value, *, position_in_ticks=None, position_in_sixteenth_notes=None, position_in_beats=None)` inserts a point or replaces the value at that position.

`note.remove_expression_point(name, position_in_ticks=None, *, position_in_sixteenth_notes=None, position_in_beats=None)` removes one point. A missing point raises `DomainError`.

```python
from pyhapax import MpeNote, Project

track = Project.create().tracks[0]
track.set_type("MPE")
note = track.current_pattern.add_note("C5", position_in_ticks=192, length_in_ticks=96)
assert isinstance(note, MpeNote)
note.set_expression_curve("pressure", [(0, 40), (48, 110)])
assert note.position_in_ticks + note.curves["pressure"][1][0] == 240
```

## Hit

The read-only `hit.pitch` gives the MIDI note the hit plays. For example, a lane set to note 36 with a hit transposed up two semitones plays note 38. `hit.lane.note` gives the pitch before transposition. The read-only `hit.original_velocity` keeps the velocity at entry even after `hit.velocity` changes.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `lane` | A `DrumLane` from this track, a lane name or an index from 0 to 15 | Moves the hit to another lane and keeps the transpose offset. Reading returns a `DrumLane`. |
| `transpose` | A whole number of semitones, positive or negative | Transposes this hit alone. The resulting MIDI note must stay within 0–127. |

### DrumLane

`track.drum_lanes` contains `DRUM_LANE_COUNT` (16) lanes. `track.get_lane_by_name(name)` returns the unique match. Each lane exposes a read-only `track` and `index`.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `name` | A string such as `"KICK"` or `"SNARE"` | Sets the lane name shown on the Hapax. |
| `note` | A [note name or MIDI number](#pitch-names), such as `"C3"` or `36` | Sets the note sent by every hit on this lane before transposition. |
| `input` | A note name, MIDI number or `"LINKED"` | Selects the incoming note that triggers the lane. `"LINKED"` follows the output note. |
| `output_channel` | 1–16 or `None` | Sends hits on the chosen MIDI channel. `None` uses the track channel. Both choices clear the CV/GATE output. |
| `cv_gate_output` | `None`, `"CV 1"`–`"CV 4"`, `"GATE 1"`–`"GATE 4"`, `"CV/G 1"`–`"CV/G 4"` | Routes hits to the selected output. `None` clears the selection. |

Reading `lane.note` gives the MIDI number and `lane.note_name` gives the note name. Changing `lane.note` fails if any transposed hit on the lane would fall outside MIDI range. Reading `lane.output_channel` gives the channel the lane uses.

Renaming a lane changes the name used by `add_hit()` and `get_lane_by_name()`. Existing hits stay on the lane. Importing an instrument definition on the Hapax keeps the first 15 characters of each lane name. pyhapax accepts longer names in projects.

```python
from pyhapax import Project

track = Project.create().tracks[0]
track.set_type("DRUM")
kick = track.get_lane_by_name("KICK")
kick.name = "BASS DRUM"
kick.note = 36
hit = track.patterns[0].add_hit("BASS DRUM", position_in_beats=0, transpose=2)
assert hit.lane.note == 36
assert hit.pitch == 38
```

## EventSelection

`pattern.select_events()` returns the active track type’s events inside the pattern. All filters are keyword-only and must match together.

| Filter | Accepted values | Behaviour |
| --- | --- | --- |
| `pitch` | A note name, MIDI number or `None` | Matches the sounding pitch, including hit transposition. |
| `lane` | A lane, name, index or `None` | Restricts a DRUM selection to one lane. |
| `min_velocity` | 0–127, default 0 | Includes events at or above the minimum. |
| `max_velocity` | 0–127, default 127 | Includes events at or below the maximum. |
| `start_in_ticks` | A [start position](#time-units) inside the pattern, default 0 | Includes events starting at this position. |
| `end_in_ticks` | An [end position](#time-units) after the start, up to the pattern end | Excludes events starting at this position. The default is the pattern end. |

The start and end also accept the corresponding sixteenth-note or beat keywords. `EventSelection(pattern, events, *, origin_in_ticks=0)` constructs a selection directly from events in the pattern’s active list.

Selections support indexing, slicing and iteration. Selections keep their members even when an edit moves an event outside the original filters. A group transform removes replaced events from that selection. Editing a replaced event through an older reference raises `DetachedObjectError`. `selection.pattern` and `selection.project` identify the source. `selection.length_in_ticks` gives the full pattern length.

`selection.set_muted(muted)` sets every selected mute flag to `True` or `False`. `selection.remove()` deletes the selected events. Group edits raise `DetachedObjectError` while the track type differs from the original selection.

### Transforms

**A transform can replace events outside the selection.** A moved note takes precedence over a note of the same pitch at the destination tick. Drum hits follow the same rule by lane. When several notes move to the same tick and pitch, the last of those notes in the pattern before the transform survives. The same applies to hits on one lane.

```python
from pyhapax import Project

pattern = Project.create().tracks[0].patterns[0]
pattern.add_note("C5", position_in_ticks=45, velocity=60)
pattern.add_note("C5", position_in_ticks=50, velocity=90)
pattern.quantize(resolution_in_sixteenth_notes=1)
assert [(note.position_in_ticks, note.velocity) for note in pattern.notes] == [(48, 90)]
```

Both `Pattern` and `EventSelection` provide the following methods. They modify events in place, leave automation unchanged and return `None`. Pattern methods operate on the active event type.

| Method | Accepted argument | Behaviour |
| --- | --- | --- |
| `transpose(semitones)` | A signed integer | Shifts pitches or hit offsets. If any pitch would leave 0–127, the entire operation fails. |
| `scale_velocities(factor)` | A factor of 0 or greater | Multiplies velocities and rounds to the nearest integer, up to 127. Use `0.5` to halve velocities. |
| `shift(…)` | One signed [position argument](#time-units) | Moves each start by the specified offset. |
| `quantize(…)` | One [resolution argument](#time-units) from one tick to the pattern length | Moves each start to the nearest grid line. Ties move forward. |
| `reverse()` | No arguments | Reverses the timing of notes and hits. A note covering the first beat moves to the last beat. Expression curves keep their timing within each note. |

`shift()` and `quantize()` accept ticks as the first positional argument. Other units require keywords. Shifts, quantization and reversal wrap at the full pattern boundary and skip hidden events. Pattern transposition and velocity scaling include hidden events.

### Copying Events

`selection.copy_to(pattern, *, position_in_ticks=None, position_in_sixteenth_notes=None, position_in_beats=None, pitch=None, lane=None)`

Each copy replaces any note of the same pitch or hit on the same lane at the destination tick. The result is an `EventSelection` of independent copies, including expression curves. The target can belong to another project and must use the same track type.

| Argument | Accepted values | Behaviour |
| --- | --- | --- |
| Position | One [position argument](#time-units) or none | Aligns the start of the selection window with the destination position. Omitting the position preserves original ticks. |
| `pitch` | A pitch for notes | Sets the lowest copied pitch and preserves intervals. |
| `lane` | A destination lane for hits | Sets the lowest copied lane and preserves lane spacing. |

The copy fails before insertion if any resulting position, pitch or lane is out of range. In this example the first note starts 12 ticks into the selection, so the copy starts at tick 204.

```python
from pyhapax import Project

source, target = Project.create().tracks[0].patterns[:2]
source.add_note("C3", position_in_ticks=60)
selection = source.select_events(start_in_ticks=48, end_in_ticks=144)
copies = selection.copy_to(target, position_in_ticks=192)
assert copies[0].position_in_ticks == 204
```

## Effect

`track.effects` contains occupied slots in chain order. MATRIX always occupies slot 0. Empty slots have no entry in the tuple, so `effect.slot` can differ from the tuple index. `effect.track` identifies the owner. `effect.name` and `effect.type` both give the type name.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `track.add_effect(effect_type)` | `Effect` | Adds a type from `EFFECT_TYPES` other than MATRIX to the first free slot from 1 to 7. |
| `track.get_effect_by_name(name)` | `Effect` | Finds a unique type name. If the chain contains two effects of that type, use `effect.slot` to distinguish them. |
| `effect.move_to(slot)` | `None` | Moves the effect to slot 1–7 and shifts intervening effects. Automation follows the effect. |
| `effect.duplicate()` | `Effect` | Copies the effect to the first free slot on the same track. |
| `effect.copy_to(track, *, slot=None)` | `Effect` | Copies to an empty slot on the destination track, using the first free slot by default. |
| `track.remove_effect(effect, *, remove_references=False)` | `None` | Removes the effect if no references remain. `remove_references=True` also removes dependent routes and lanes. |

**Removing references** deletes automation lanes targeting the effect, including lanes on other tracks. The method also clears corresponding ASSIGN slots and instrument defaults and disconnects modulation routes.

**Copying** gives the new effect an independent ID, parameters and pattern locks. Automation and assignments stay with the original. The target track can belong to another project. Copying an LFO or ENV that targets an effect on the source track requires a matching effect ID and type on the destination track.

### Parameters and Locks

`effect.parameter_names` lists the available names. A `pattern` argument accepts an index from 0 to 15 or a `Pattern` on the same track. A `value` accepts an integer or a [panel label](#labels-and-codes).

| Call | Returns | Behaviour |
| --- | --- | --- |
| `effect.get_parameter(name, *, pattern=None)` | `int` | Reads the base value. With a pattern, a lock takes precedence over the base value. |
| `effect.set_parameter(name, value)` | `None` | Sets the base value and keeps existing locks. |
| `effect.lock_parameter(pattern, name, value)` | `None` | Sets or replaces the value for one pattern. |
| `effect.unlock_parameter(pattern, name)` | `None` | Makes the pattern follow the base value again. |
| `effect.is_parameter_active(name, *, pattern=None)` | `bool` | Evaluates dependencies such as SYNC, including locks when a pattern is supplied. |
| `effect.add_automation_lane(name)` | `AutomationLane` | Adds a lane for this parameter on the effect’s track. |

`effect.muted` accepts `True` or `False`. Assignment changes the selected pattern’s ON/OFF lock if present. Otherwise assignment changes the base ON/OFF value.

```python
from pyhapax import Project

arp = Project.create().tracks[0].add_effect("ARP")
arp.set_parameter("RATE", "1/16")
arp.lock_parameter(1, "RATE", "1/32")
assert arp.get_parameter("RATE") == 7
assert arp.get_parameter("RATE", pattern=1) == 9
```

### Labels and Codes

For a parameter with named choices, the value can be the label shown on the Hapax. For example, `output.set_parameter("CHANNEL", "16")` selects MIDI channel 16 on an OUTPUT effect. Passing the number `16` instead raises `InvalidValueError` because the OUTPUT effect uses numbers 0–15 for channels 1–16.

`effect.get_parameter_values(name)` returns a `range` of stored integers for base values and locks. [FX automation](PROJECT-JSON.md#effect-automation) has separate limits.

`effect.format_parameter_value(name, value, *, panel_only=False)` returns a string. When several codes share a label, the default includes the code in brackets if needed to identify the original value. `panel_only=True` gives the panel text alone.

`effect.parse_parameter_value(name, value)` returns the integer for a string. A plain label selects the first matching code. A bracketed code selects the exact value.

| Effect and parameter | Input | Result |
| --- | --- | --- |
| ARPOLY SPEED I | `"1/1"` | The first matching code is 576. |
| ARPOLY SPEED I | `"1/1 [768]"` | The explicit code is 768. |

## AutomationLane

`track.automation_lanes` contains up to 64 lanes. A lane has one destination across all patterns. Each pattern has independent settings and points.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `track.add_automation_lane(destination_type, **fields)` | `AutomationLane` | Creates a lane for an unused [destination](#destinations). |
| `track.add_cc_automation_lane(number)` | `AutomationLane` | Creates a CC lane for controller 0–127. |
| `track.get_automation_lane_by_name(name)` | `AutomationLane` | Finds a unique lane by a name such as `"CC 74"` or `"ARP RATE"`. |
| `lane.set_destination(destination_type, **fields)` | `None` | Keeps the stored values. The change fails if the destination is in use or a default, row or point would be invalid. |
| `lane.copy_to(track)` | `AutomationLane` | Copies settings, rows and points for every pattern. The destination must be free. FX targets require a matching effect type and ID. |
| `track.remove_automation_lane(lane)` | `None` | Deletes the lane and all points across patterns. |

The read-only `track`, `name` and `destination` identify the lane. For an ARP rate lane, `name` is `"ARP RATE"` and `destination` is `"FX"`.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `default` | A [destination value](#destinations) or `None` | Sets the value sent where the lane has no point. `None` clears the default. |
| `row_values` | Eight [destination values](#destinations) or `None` | Assigns pad values from bottom to top. `None` restores automatic values. |

### Destinations

`DESTINATION_LABELS` lists the destination types. Pass the required keywords directly to the method that sets the destination. FX destinations accept parameter labels as well as stored values.

| Type | Required keywords | Accepted point values |
| --- | --- | --- |
| `"CC"` | `number` 0–127 | 0–127 |
| `"CC PAIR"` | `first_number` and `second_number`, each 0–127 | 0–16,383 |
| `"NRPN"` | `msb` and `lsb`, each 0–127, and `bits` 7 or 14 | 0–127 for 7 bits or 0–16,383 for 14 bits |
| `"AFTERTOUCH"` | None | 0–127 |
| `"PC"` | None | 0–127 |
| `"PITCHBEND"` | None | 0–16,383 |
| `"VELOCITY"` | None | 0–127 for playback. Higher values up to 65,535 play at 127. |
| `"CV IN"` | `number` 1–2 | 0–65,535 |
| `"CV OUT"` | `number` 1–4 | 0–65,535 |
| `"VOID"` | `number` 1–254 | 0–127 |
| `"FX"` | `effect` as an `Effect` and `parameter` as a name | [Limits by parameter](PROJECT-JSON.md#effect-automation) |

Playback limits FX values to the parameter range. A CHANCE LOT row can store 7 and produce a point at 5. A point above the parameter's panel maximum keeps the value in memory, and writing the project stores the panel maximum with a [warning](#warnings). For example, a point of 127 on ARP RATE is stored as 10.

An FX lane can target another track in the same project. The lane uses the source track’s patterns and changes the target track’s effect.

```python
from pyhapax import Project

source, target = Project.create().tracks[:2]
arp = target.add_effect("ARP")
lane = source.add_automation_lane("FX", effect=arp, parameter="RATE")
point = lane.add_point(0, position_in_beats=1, value="1/16")
assert point.pattern is source.patterns[0]
assert point.value == 7
```

### Automation Settings

`lane.get_settings(pattern)` returns a dictionary with the four settings below. `pattern` accepts an index from 0 to 15 or a pattern on the lane’s track.

`lane.set_settings(pattern, *, interpolate=None, muted=None, locked=None, max_rate=None)` changes only the supplied settings. `None` leaves a setting unchanged.

| Keyword | Accepted values | Behaviour |
| --- | --- | --- |
| `interpolate` | `True` or `False` | Gradually changes the value between points. With `False`, the value changes at each point. |
| `muted` | `True` or `False` | Silences the lane for this pattern. |
| `locked` | `True` or `False` | Blocks direct point edits with `DomainError`. Whole-pattern copies and clears still affect the lane. |
| `max_rate` | A rate from `SETTING_VALUES["automation.max_rate"]`, such as `"24PPQN"` | Limits how often the lane sends updates. `"24PPQN"` allows 24 updates per quarter note. |

### AutomationPoint

`lane.add_point(pattern, *, value, position_in_ticks=None, position_in_sixteenth_notes=None, position_in_beats=None)` returns a new `AutomationPoint`. Supply one [position](#timedevent) and a [destination value](#destinations). The point’s `value` property accepts the same inputs and returns an integer. The read-only `lane` and `pattern` identify the owner.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `lane.get_points(pattern)` | Tuple of `AutomationPoint` objects | Lists the points in stored order. |
| `lane.remove_point(point)` | `None` | Removes the specified point. |
| `lane.clear_points(pattern)` | `None` | Removes all points in one pattern and keeps the settings. |
| `lane.copy_points(source, target)` | `None` | Replaces the target pattern’s points. A source point at or beyond the target end raises `CopyError`. |

## ProjectLfo

`project.lfo_a` and `project.lfo_b` supply the two project LFOs.

| Property | [Values for editing](#values-outside-the-panel-range) | Behaviour |
| --- | --- | --- |
| `waveform` | `"SINE"`, `"TRI"`, `"RAMP"`, `"SQUARE"`, `"RAND"`, `"FLAT"` | Selects the modulation shape. |
| `sync` | `True` or `False` | Enables tempo synchronization. |
| `rate` | A division from `SETTING_VALUES["lfo.rate"]`, such as `"1BAR"` or `"1/4"` | Sets the cycle length when SYNC is on. `"1BAR"` gives one cycle per bar. |
| `free_rate` | 1–100% | Sets the speed independently of the project tempo when SYNC is off. |
| `phase` | −180° to 180° | Shifts the waveform by the chosen angle. A shift of `180` moves the waveform by half a cycle. |
| `level` | 0–100% | Sets the constant output level when `waveform` is `"FLAT"`. |

## MatrixRow

`track.matrix_rows` contains four rows. Each row has a read-only `track` and `index`. Reading `source` or `destination` returns a copy of the routing dictionary or `None`.

`row.set_source(source_type, **fields)` selects the input. Passing `None` disconnects the source.

| Source | Required keywords |
| --- | --- |
| `"LFO"` | `lfo="A"` or `lfo="B"` |
| `"CC"` | `number` 0–127 |
| `"CV IN"` | `number` 1–2 |
| `"AFTERTOUCH"`, `"PITCHBEND"`, `"KEYTRACKING"`, `"VELOCITY"`, `"FILL"` | None |

| Property | [Values for editing](#values-outside-the-panel-range) | Behaviour |
| --- | --- | --- |
| `depth` | −200% to 200% | Sets how strongly the source affects the destination. Use `50` for half strength or `-100` to invert the signal. |
| `offset` | 0–100% in steps of 0.1 | Shifts the modulation signal up by a fixed amount. |
| `polarity` | `"+"` or `"+-"` | `"+"` uses a unipolar signal. `"+-"` lets the signal swing above and below zero. |
| `consume` | `True` or `False` | Suppresses the original CC, AFTERTOUCH or PITCHBEND message at the output when enabled. |

### Modulation Targets

`row.set_destination(destination_type, **fields)` accepts the [destination fields](#destinations) except for `"CV IN"` and `"VOID"`. `SETTING_VALUES["matrix.destination"]` lists the choices.

`effect.set_destination(destination_type, **fields)` sets the target of an LFO or ENV effect. Either can target a parameter on the same effect. `effect.destination` returns a copy of the destination dictionary or `None`.

Both methods accept `None` to disconnect the target. FX targets for modulation and ASSIGN must belong to the same track. An FX target of an automation lane or an instrument default can belong to any track of the project.

### Assignments and Instrument Defaults

`track.set_assignment(index, destination_type, **fields)` maps one of eight ASSIGN slots (0–7). A destination of `None` clears that slot. `track.assignments` returns a copy of the eight slots in index order.

`track.set_instrument_default(destination_type, value, **fields)` adds or replaces a default. The effect of an FX default can be on another track, and the value must fit that effect’s parameter. A value of `None` removes the entry. `track.instrument_defaults` returns a copy of up to eight entries.

```python
from pyhapax import Project

track = Project.create().tracks[0]
arp = track.add_effect("ARP")
row = track.matrix_rows[0]
row.set_source("LFO", lfo="A")
row.set_destination("FX", effect=arp, parameter="RATE")
track.set_assignment(0, "FX", effect=arp, parameter="RATE")
track.set_instrument_default("FX", "1/16", effect=arp, parameter="RATE")
```

## Section

`project.sections` lists up to 256 sections. A section stores one pattern selection and mute flag per track. Editing the section affects every song entry that references the section.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `project.add_section(name)` | `Section` | Captures each track’s current pattern and `pattern_muted` flag. The track mute (`muted`) has no effect on the section. Each track needs a numbered pattern selected. |
| `project.get_section_by_name(name)` | `Section` | Finds a unique section name. |
| `project.get_section_by_number(section_number)` | `Section` | Finds the first section with the stored number, which can differ from the index in `project.sections`. |
| `section.duplicate(name)` | `Section` | Copies selections and mutes. Both sections refer to the same underlying patterns. |
| `section.select_pattern(track, pattern)` | `None` | Changes the selection for one track. Both arguments accept an object or an index from 0 to 15. |
| `section.mute_track(track, muted=True)` | `None` | Changes the section’s mute flag for the given track or index. |
| `section.unmute_track(track)` | `None` | Clears that mute flag. |
| `project.remove_section(section)` | `None` | Deletes the definition. A remaining song reference raises `DomainError`. |

Assign a string such as `"VERSE"` or `"CHORUS"` to `section.name` to rename the section throughout the song. The [name editor](#track-name-and-mutes) offers the same characters as for tracks. The read-only `project` and `number` identify the section. `section.patterns` returns a tuple of `Pattern` objects and `section.muted` returns a tuple of booleans. Both follow track index order.

## Song

`project.song` supports indexing, slicing and iteration. `song.project` gives the parent project. The panel offers 128 entries.

`song.append_section(section, *, duration_in_bars=None, duration_in_sixteenth_notes=None)` adds a section from this project at the end and returns a `SongEntry`.

`song.insert_section(index, section, *, duration_in_bars=None, duration_in_sixteenth_notes=None)` returns the new entry at the requested index. Index `len(song)` appends.

Both calls require exactly one [duration](#songentry).

| Call | Returns | Behaviour |
| --- | --- | --- |
| `song.duplicate_entry(index)` | `SongEntry` | Inserts a copy immediately after the original. The entries share a section and have independent durations. |
| `song.move_entry(index, target_index)` | `None` | Moves the entry to the specified final index. |
| `song.remove_entry(index)` | `None` | Deletes one entry and keeps the section. |
| `song.clear()` | `None` | Removes every entry and keeps all section definitions. |

### SongEntry

`entry.project` and `entry.section` are read-only. Changing either duration property updates the other.

| Property | Accepted values | Behaviour |
| --- | --- | --- |
| `duration_in_bars` | A bar count equivalent to 0–65,535 whole sixteenth notes | Converts bars using the current time signature. |
| `duration_in_sixteenth_notes` | 0–65,535 | Sets the duration directly in sixteenth notes. |

```python
from pyhapax import Project

project = Project.create()
verse = project.add_section("VERSE")
first = project.song.append_section(verse, duration_in_bars=4)
second = project.song.duplicate_entry(0)
second.duration_in_bars = 8
verse.mute_track(0)
assert first.section.muted[0] and second.section.muted[0]
assert first.duration_in_bars == 4
```

## Validation

### Checking a Project

`project.validate(report_warning=None)` returns a tuple of `ValidationIssue` objects without changing the project or writing files. Each issue has a `path` and a `message`. An empty tuple means the checks found no errors. [Warnings](#warnings) go to a separate callback.

Validation checks references across files, event values and [shared memory limits](PROJECT-JSON.md#shared-event-memory). When the events fit in memory, validation also reports the first binary format error per file. Correcting one error may reveal another in the same file.

`project.raw` gives direct access to the settings dictionary, including track and pattern settings. Event lists live in separate files. Object properties such as `note.raw` and `effect.raw` expose the corresponding records. Changes to these dictionaries bypass the setters. `deepcopy(note.raw)` creates an independent copy of a record. `project.to_dict()` validates and copies the whole project.

```python
from pyhapax import Project

project = Project.create()
project.tracks[0].raw["number"] = 3
issue = project.validate()[0]
assert issue.path == "project.dat tracks.0.number"
assert issue.message == "must be 0, got 3"
```

`project.save()` and `codec.write_project_files()` validate and encode all supplied data before creating directories or writing files. Adding and copying events also checks capacity. Replacing a pattern releases the space used by the previous contents.

### Values Outside the Panel Range

The Hapax can save values beyond the range of a panel control. For example, with `track.elasticity = 250` the track plays at twice the project tempo. pyhapax preserves the value `250` when saving.

| Setting | Panel or playback range | Full range accepted by pyhapax |
| --- | --- | --- |
| `track.elasticity` | Up to 200% | 0.01–655.35% |
| `track.quantize_strength` | 0–100% | 0–255% |
| `track.live_first_lane` | 0 or 8 | 0–8 |
| `pattern.program_change` | 1–128 | −128 to −1 and 1–128 |
| `pattern.bank_msb` | 0–127 | −128 to 127 |
| `pattern.bank_lsb` | 0–127 | 0–255 |
| `lfo.free_rate` | 1–100% | 0–255% |
| `lfo.phase` | −180° to 180° | −32,768° to 32,767° |
| `lfo.level` | 0–100% | 0–255% |
| `row.offset` | 0–100% | 0–6,553.5% |

The MATRIX depth control ranges from −200% to 200%. pyhapax also accepts percentages outside this range. Saving can round fractional values.

A loop end can extend up to tick 65,534. Beyond the pattern, the end can fall between sixteenth notes. Extending the pattern past that point makes the loop invalid. Set the end to a sixteenth-note boundary or call `pattern.set_loop()` to use the whole pattern.

### Warnings

`report_warning` accepts a callback that receives one string per warning. The default `None` suppresses warnings. A warning allows the write to proceed. Automation points above an effect parameter's panel maximum are the only values a write changes, and the warning names the value and the limit. Panel range warnings depend on which controls are active. For example, the free LFO rate applies only when SYNC is off and the waveform differs from FLAT.

```python
from pyhapax import Project

project = Project.create()
lane = project.tracks[0].add_automation_lane("VELOCITY")
point = lane.add_point(0, position_in_ticks=0, value=128)
warnings: list[str] = []
issues = project.validate(report_warning=warnings.append)
assert not issues and len(warnings) == 1
assert point.value == 128
```

The point retains 128. The Hapax sends velocity 127 during playback.

### Exceptions

`pyhapax.HapaxError` covers both `DomainError` and `CodecError`. Filesystem failures raise `OSError`.

| Exception | Base class | Cause |
| --- | --- | --- |
| `InvalidValueError` | `DomainError` | A value, argument or reference violates a project rule. |
| `NameLookupError` | `DomainError` | A name is missing or ambiguous, or a setting is unknown. |
| `DetachedObjectError` | `DomainError` | A reference points to a removed or replaced event, lane, effect, section or song entry. |
| `CopyError` | `DomainError` | A copy would overwrite an occupied effect slot, use an incompatible track type or break a reference. |
| `CapacityError` | `DomainError` | The operation would exceed an event pool or slot limit. |
| `codec.CodecError` | `HapaxError` | Conversion failed, for example because a folder contains no recognised files or the JSON is invalid. |
| `codec.FormatError` | `CodecError` | A binary structure or document schema is invalid. `location` gives the file and path when known. |

`codec.format_error(error, entry=None)` returns a diagnostic string. A file entry can supply additional context.

## pyhapax.codec

### Project Documents

A [project document](PROJECT-JSON.md#document-structure) is a dictionary with three keys, `format`, `format_version` and `files`. Each file entry contains `versions` and `content`. The `project` argument below takes this dictionary. `Project.to_dict()` supplies one from an editable project.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `codec.decode_project(folder)` | `dict` | Reads the recognised files present in the folder. The document retains older binary versions and values that may prevent encoding. |
| `codec.encode_project_files(project, report_warning=None)` | `dict[str, bytes]` | Validates and encodes the supplied files at their recorded versions. |
| `codec.write_project_files(folder, project, report_warning=None)` | `None` | Creates missing directories and replaces matching binary files. Other files stay untouched. |
| `codec.read_project_json(path)` | `dict` | Reads JSON and updates the JSON schema while preserving binary versions. |
| `codec.write_project_json(path, project)` | `None` | Replaces the destination with UTF-8 JSON. This operation skips binary validation. |
| `codec.format_json(json_value, indent=0)` | `str` | Formats a value as JSON text. |

```python
from pyhapax import Project, codec

document = Project.create().to_dict()
document["files"]["project.dat"]["content"]["bpm"] = 126.0
files = codec.encode_project_files(document)
assert isinstance(files["project.dat"], bytes)
assert Project.from_dict(document).bpm == 126
```

### Individual Files

`codec.PROJECT_FILENAMES` lists the recognised filenames. Single-file encoding can check references only against the supplied data. For example, FX automation depends on the track’s effect settings. Encoding an automation file alone reports a warning per FX lane when a callback is present. Encoding the complete document checks each effect and parameter.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `codec.list_project_paths(folder)` | List of paths | Lists existing project files in definition order. |
| `codec.decode_project_file(name, data)` | File entry | Decodes binary data using the named file’s layout. |
| `codec.encode_project_file(name, entry, report_warning=None)` | `bytes` | Encodes one file entry. |
| `codec.decode_project_folder(folder)` | Dictionary of file entries | Maps each recognised filename to the decoded entry. |
| `codec.build_project_document(files)` | Project document | Converts decoded entries to the JSON representation and adds the format and schema version. |
| `codec.create_default_files()` | Dictionary of file contents | Creates independent defaults keyed by filename, without version metadata. |
| `codec.get_table(name)` | Lookup table or `None` | Reads the named table from the format definitions. An unknown name gives `None`. |
| `codec.encode_destination(destination)` | List of eight integers | Encodes a destination dictionary as eight byte values. |

### Firmware Versions

The JSON schema version describes the document structure. The [binary object versions](PROJECT-JSON.md#versions) describe the layouts in each project file. Several firmware releases can write the same combination of versions.

| Call | Returns | Behaviour |
| --- | --- | --- |
| `codec.find_compatible_firmware_releases(document)` | List of releases | Matches all recorded object and effect versions. An empty list means no known release matches. |
| `codec.get_latest_object_versions()` | Version mapping | Lists the versions written by the latest supported release. |
| `codec.upgrade_json_schema(document)` | Project document | Updates the JSON representation and keeps the binary versions. |
| `codec.upgrade_project_versions(format_definition, project)` | Project document | Updates the binary object versions. `codec.FORMAT_DEFINITION` supplies the package definitions. |
| `codec.upgrade_and_normalize_project(project, settings=None)` | Project document | Upgrades the versions, applies the [Hapax load rules](PROJECT-JSON.md#projects-from-older-releases), then encodes and decodes the result. Missing files stay absent. |

### Comparisons

| Call | Returns | Behaviour |
| --- | --- | --- |
| `codec.verify_project_round_trip(folder)` | `dict[str, bool]` | Converts the files together through JSON and compares the resulting bytes with the originals. Each path maps to `True` for an exact match. Validation errors raise an exception. |
| `codec.does_file_round_trip_exactly(path)` | `bool` | Checks byte equality for one binary file. |
| `codec.iter_differences(left_value, right_value, path="")` | Iterator of `(path, previous_value, new_value)` tuples | Reports individual differences. Lists of unequal length produce one difference containing both complete lists. |
