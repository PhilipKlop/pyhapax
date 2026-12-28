# Hapax Project JSON Reference

Use `hapax2json decode` to turn a Hapax project folder into one JSON document. Edit the values under `content`, then run `hapax2json encode` to write the binary files. The [tempo example](README.md#converting-between-binary-and-json) shows both commands.

Use `hapax2json diff FOLDER_A FOLDER_B` to compare two binary projects. The command lists missing files and changed values. When lists differ in length, the output includes both lists in full. A successful comparison returns exit status 0 even when the projects differ.

| Find | Sections |
| --- | --- |
| Your first edit | [Document structure](#document-structure) · [Field conventions](#fields) · [Event lists](#event-lists) |
| Project settings | [Project](#project) · [Song and sections](#song-and-sections) · [Track](#track) · [Pattern](#pattern) |
| Performance data | [Notes and hits](#notes-and-hits) · [Drum lanes](#drum-lanes) · [Automation](#automation) · [Math](#math) |
| Routing and effects | [Ports and channels](#ports-outputs-and-inputs) · [Destinations](#destinations) · [Effects](#effects) · [Pattern locks](#pattern-locks) · [Project LFOs](#project-lfos) |
| Troubleshooting | [Validation](#validation) · [Shared event memory](#shared-event-memory) · [Unusual values](#preserving-unusual-values) · [Older projects](#projects-from-older-releases) |
| Lookup tables | [Scales](#scales) · [Object versions](#versions) · [Effect parameters](#effect-parameters) |

## Document Structure

Open [NIGHT DRIVE 2026](examples/NIGHT%20DRIVE%202026.json) for a complete example or start with the [blank project](definitions/new-project.json). The outermost object has three keys.

| Key | Meaning |
| --- | --- |
| `format` | Always `"hapaxOS project"` |
| `format_version` | Version of the JSON structure. The current reader accepts `1`. |
| `files` | A dictionary keyed by binary filename |

Each file has a `content` object for the project data and a `versions` object for the [binary object versions](#versions). Leave `versions` unchanged when editing existing settings. Several firmware releases can share the same binary layout. The JSON schema has a separate version.

| Under `files` | Where to look |
| --- | --- |
| `project.dat` | Tempo, tracks, pattern settings, effects, sections and the song |
| `notes.dat` | POLY notes |
| `drums.dat` | DRUM hits and their lane indices |
| `mpe.dat` | MPE and AFTR notes with expression curves |
| `autom.dat` | Automation lanes and points |

Projects saved with hapaxOS 1.0–1.04 omit `mpe.dat`. Partial documents are valid. `encode` writes only the files present, so an existing destination folder may retain files from an earlier project.

### Find a Setting

Start at `files["project.dat"].content`. In the example project, `bpm` is `130.0`, `tracks[1].name` is `"ACID"` and `tracks[1].patterns[0].length_in_sixteenth_notes` is `128`. To edit the notes in that pattern, find the corresponding [event list](#event-lists) in `notes.dat`.

## Fields

The tables describe the [latest supported release](README.md#compatibility) unless an older version is named. For new edits, use the values available on the panel.

A byte can store a velocity of 200, but MIDI only supports 0–127. The decoder preserves 200 so you can inspect the original value. Choose a valid velocity before [encoding the project](#validation).

| Convention | Representation |
| --- | --- |
| Timing | 48 ticks per sixteenth note, 192 per quarter note. Positions start at zero. Zoom changes the grid on the panel. |
| Pitch | `C0`–`G10` for MIDI 0–127, with `C5` for middle C. Use `C`, `C#`, `D`, `Eb`, `E`, `F`, `F#`, `G`, `Ab`, `A`, `Bb` or `B` followed by the octave. |
| Switches | `true` or `false` |
| Zero-based indices | Tracks, patterns, drum lanes and effect slots. Track index 1 means track 2 on the panel. |
| One-based numbers | MIDI channels, USB cables, CV inputs and outputs, colours |
| Unset values | `null` for an optional value such as a track name or program change |
| Fixed slots | A dictionary keyed by index strings such as `"0"`. Empty slots have no key. See [pattern locks](#pattern-locks). |

The encoder also accepts switches written as 0 or 1 and padded pitches such as `"C 5"`. Some switches occupy a full byte. The encoder preserves other numeric codes where the device can read them and warns when they fall outside the panel range. Use booleans for new switches. Panel labels use a single space for a line break and `b` for a flat sign.

### Event Lists

Note and drum files omit tracks and patterns with no events. **Look up the `track` and `pattern` fields before editing an event.** The first array entry can describe track 2. In `NIGHT DRIVE 2026`, track 1 contains drums, so the first entry in `notes.dat` has `"track": 1`.

The encoder accepts only one entry per track in each event file. Within a track, each pattern number can appear only once. Put all events for that pattern in the same list.

When a track appears twice in version `3` of `autom.dat`, the Hapax combines the lanes in file order. To make the document writable, append the second entry’s lanes to the first and remove the second entry. Keep separate lanes even when they share a destination. Earlier file versions use only the last entry.

The following excerpt shows the first note in the first ACID pattern. The outer object represents `files["notes.dat"].content`.

```json
{
  "tracks": [{
    "track": 1,
    "patterns": [{
      "pattern": 0,
      "notes": [{
        "position_in_ticks": 0, "muted": false, "infinite": false, "pitch": "F3",
        "velocity": 120, "note_off_velocity": 0, "chance": 100,
        "math": "OFF", "roll": "OFF", "length_in_ticks": 24
      }]
    }]
  }]
}
```

The note starts at tick zero and lasts 24 ticks, a thirty-second note. To delay the note by a sixty-fourth note, change `position_in_ticks` to 12. The note now ends at tick 36, leaving 12 ticks before the next note at tick 48. Keep events in chronological order.

### Project

`files["project.dat"].content` contains the following settings.

| Field | Values | Meaning |
|---|---|---|
| `bpm` | 0.1–520.0 in steps of 0.1 | Tempo in beats per minute. The panel limit is 280.0 unless DEBUG ENABLED is on. |
| `scale_mode` | `OFF`, `STICK DOWN`, `STICK UP`, `FILTER` | How pSCALE handles notes outside the project scale |
| `key` | `C`, `C#`, `D`, `Eb`, `E`, `F`, `F#`, `G`, `Ab`, `A`, `Bb`, `B` | Root key for pSCALE |
| `scale` | [Scales](#scales) | Combined COLOR and SCALE selection for pSCALE |
| `time_signature` | Numerator 1–255, denominator a power of two from 1 to 256 | Project time signature (pSIGN), for example `4/4` or `7/8` |
| `quantize` | `OFF`, `1/64`, `1/32`, `1/24`, `1/16` | Project quantization (pQUANT). Project versions `4`–`7` use `--` for `OFF`. |
| `pattern_sync` | `1/16`, `1/4`, `1/2`, `1 BAR`, `2 BAR`, `3 BAR`, `4 BAR`, `8 BAR`, `16 BAR`, `32 BAR`, `PTRN`, `TRACK 1` to `TRACK 16` | SYNC in Pattern mode, when a change of pattern takes effect |
| `pattern_mode` | `PERFORM`, `PLAY SONG`, `LOOP SONG` | Manual pattern selection, song playback or repeated song playback |
| `tracks` | 16 tracks | [Track settings](#track) in track number order |
| `track_order` | 16 indices from 0 to 15 | Track index at each panel position. Indices can repeat |
| `sections` | up to 256 | [Pattern selections and mute states](#song-and-sections) for all 16 tracks |
| `song` | list of entries | Playback order. Each entry specifies a `section` and a `duration_in_sixteenth_notes` from 0 to 65,535. |
| `lfo_a`, `lfo_b` | two LFOs | [Modulation sources](#project-lfos) for MATRIX rows |
| `track_lists` | 16 lists | Default values for ASSIGN controls from each track's instrument definition. Each entry pairs a `destination` with an initial `value`. |
| `pattern_muted` | 16 switches | `true` for a track whose current pattern was muted. hapaxOS loads every pattern unmuted |
| `outputs` | a list of ports | The MPE zone of each port that MPE tracks send to ([Ports, Outputs and Inputs](#ports-outputs-and-inputs)) |

Track and section names can contain Latin-1 text without zero bytes. The panel lets you enter 1–16 characters from A–Z, 0–9, spaces, `_`, `-` and `+`.

### Song and Sections

A section selects a pattern and a mute state for each track. A song entry selects a section and sets the duration. For example, the first song entry in NIGHT DRIVE 2026 plays section 0 for eight bars in 4/4.

```json
{"section": 0, "duration_in_sixteenth_notes": 128}
```

Each song entry must refer to an existing section by `number`. If you change a section number, update every song entry that refers to the section. For track index `i`, `patterns[i]` selects a pattern from 0 to 15 and `muted[i]` silences the track when `true`. An unmuted track can have an empty pattern. Index 16 selects the SNAPSHOT copy only in `current_pattern`. A section must select a numbered pattern for every track.

### Track

Use `tracks[i]` for track settings. The `number` field matches `i`. `track_order` controls how the tracks appear on the panel.

| Field | Values | Meaning |
|---|---|---|
| `track_type` | `POLY`, `MPE`, `AFTR`, `DRUM` | Determines which [event file](#document-structure) stores the track's notes or hits |
| `output`, `input` | objects | [Ports, Outputs and Inputs](#ports-outputs-and-inputs) |
| `live_key` | a pitch | Root pitch for the LIVE keyboard |
| `live_scale` | the names in [Scales](#scales) | Scale for the LIVE keyboard when `follow_project_scale` is off |
| `live_play` | `--`, `HOLD`, `RE-LATCH` | How the LIVE keyboard sustains notes after you release the pads |
| `live_jump` | 0 to 8, 12, 16 | JUMP on the LIVE page, the semitones from one row of pads to the next |
| `live_view` | `KEY`, `NOTES IN PATTERN`, `CHROMAT + SCALE` | Which pitches the LIVE page displays |
| `live_velocity` | 0 to 127 | The velocity of notes played on the LIVE page |
| `live_pressure` | 0 to 127 | Initial pressure for MPE and AFTR notes played live |
| `live_timbre` | 0 to 127 | Initial timbre for MPE notes played live |
| `live_page` | `LIVE SCALE`, `LIVE CHORD` | Selected LIVE keyboard layout |
| `new_note_utime_in_ticks` | −25 to 24 | Timing offset for new notes. A negative offset on the first step places the note at the end of the pattern |
| `new_note_length_in_ticks`, `new_note_velocity` | [Note ranges](#notes-and-hits) | Default duration (1 to 65,535 ticks) and velocity for new notes |
| `new_note_chance`, `new_note_math`, `new_note_roll` | [Note ranges](#notes-and-hits) | Default probability, playback condition and repeat rate for new notes |
| `elasticity` | 0.01–655.35 in steps of 0.01 | Playback speed as a percentage of the project tempo. Values above 200 play at 200% |
| `number` | 0 to 15 | Index in `tracks` |
| `current_pattern` | 0 to 16 | Indices 0 to 15 select numbered patterns 1 to 16. Index 16 selects the SNAPSHOT copy. |
| `name` | a name, or `null` | The track's name. With `null` the Hapax shows `TRACK` and the number |
| `step_resolution` | `/16`, `/8`, `/4`, `/2`, `X1`, `3/2`, `X2`, `X3`, `X4`, `X6`, `X8`, `X12`, `X16`, `X48` | Time per pad in STEP mode. At `X1` each pad represents one sixteenth note. |
| `step_page` | 0–8190 | Page visible in STEP mode |
| `muted` | boolean | `true` mutes the track |
| `instrument_definition` | a file name, or `null` | The instrument definition loaded on the track |
| `follow_project_scale` | boolean | Use the project scale for this track |
| `mono_edit` | boolean | With [MONO EDIT](https://squarp.net/hapax/manual/modestep/) enabled, entering a note on a POLY track replaces other notes in the same step column. |
| `patterns` | 16 patterns | [Playback settings](#pattern) in pattern number order |
| `effects` | object | [Effect chain](#effects), assignments and track quantization |
| `drum_lanes` | object | [Lane settings](#drum-lanes) for DRUM hits |
| `held_notes` | up to 16 | Notes that continue playing after you release the pads in HOLD mode. Each has a `channel`, a `pitch` and a `velocity`. |
| `program_change_pre_send` | boolean | Send program changes before the next pattern starts so the instrument can load the preset. [PRE-SEND](https://squarp.net/hapax/manual/modepattern/) applies to the whole track. |
| `chord_modifiers` | up to 8 numbers | LIVE CHORD modifiers in latch order. See `CHORD_MODIFIERS` in the [lookup tables](definitions/tables.json). For example, 2 means OCTAVE +1. `null` marks an empty slot. Trailing empty slots are omitted. |

### Pattern

Use `tracks[i].patterns[j]` for pattern settings. Each track stores 16 patterns. Pattern length uses sixteenth notes, while loop boundaries and event positions use ticks.

| Field | Values | Meaning |
|---|---|---|
| `number` | 0 to 15 | Index in the track's `patterns` array |
| `run_mode` | `--`, `REVERSE`, `PING PONG`, `RANDOM BAR`, `RANDOM BEAT`, `RANDOM 1/16` | RUN. `--` plays forward |
| `trigger_mode` | `FREE`, `RESTART` | `RESTART` starts at the beginning. `FREE` starts at the track's current playback position. |
| `root_note` | a pitch | The note of the bottom row of pads |
| `length_in_sixteenth_notes` | 1 to 1,023 | LENGTH in sixteenth notes. One bar in 4/4 contains 16 sixteenth notes |
| `length_set_by_hand` | boolean | When the time signature changes, an empty pattern keeps the chosen length if true and resets to one bar if false |
| `loop_start_in_ticks`, `loop_end_in_ticks` | ticks or `null` for the end | Use 0 and `null` respectively for a pattern without a loop. The start must be inside the pattern and the end must follow the start. Playback stops at the earlier of the stored loop end and the pattern end. pyhapax requires both playback boundaries to be multiples of 48 ticks because other offsets can lose notes. |
| `program_change` | 1 to 128, or `null` | Program to select when the pattern starts. Negative numbers preserve codes outside the panel range. |
| `bank_msb`, `bank_lsb` | 0 to 127, or `null` | MSB and LSB, the bank sent with the program change |
| `program_change_send_mode` | `CHANGED`, `ALWAYS` | `CHANGED` sends a new program only when the program differs from the last one sent. `ALWAYS` sends the program every time the pattern starts. |
| `color` | 1 to 16 | Colour of the pattern pad |
| `follow_action_1`, `follow_action_2` | `--`, `STOP`, `PREVIOUS`, `NEXT`, `ANY`, `OTHER`, `FIRST`, `LAST`, `RSTR` | FOLLOW 1 and FOLLOW 2, what plays after the pattern |
| `follow_action_1_probability_in_percent` | 0 to 100 | The chance of FOLLOW 1 in percent. FOLLOW 2 has the rest |
| `follow_length_in_sixteenth_notes` | 0 to 1,023 | FOLLOW LEN in sixteenth notes. At 0, the follow action happens at the end of the pattern |

### Notes and Hits

POLY and MPE/AFTR patterns store a `notes` list. DRUM patterns store a `hits` list. Both use the [event list structure](#event-lists). A note specifies a pitch directly. A hit selects a [drum lane](#drum-lanes) and optionally transposes the output pitch.

| Field | Values | Meaning |
|---|---|---|
| `position_in_ticks` | 0 to 65,535 ticks | Start relative to the pattern, including the uTIME offset |
| `pitch` | a pitch | Pitch of a note in [Hapax notation](#fields). Drum hits use `lane` instead. |
| `lane` | 0 to 15 | Index of the [drum lane](#drum-lanes) that plays the hit |
| `transpose` | −127 to 127 | TRSP of a hit, the semitones added to the lane's `note`. The sum stays within 0 to 127 |
| `velocity` | 0 to 127 | MIDI velocity at the start of the note or hit |
| `length_in_ticks` | 0 to 65,535 ticks | Duration unless `infinite` is enabled. MPE and AFTR require at least 1 tick. Zero plays for a few milliseconds on POLY and DRUM tracks. Lengths above 24,576 produce a warning. Playback limits notes and hits to one loop, or one pattern for MPE and AFTR. |
| `chance` | 0 to 100 | Playback probability in percent |
| `math` | the names in [Math](#math) | MATH, the condition under which the note plays |
| `roll` | `OFF`, `1/8`, `1/12`, `1/16`, `1/24`, `1/32`, `1/48`, `1/64`, `1/96`, `1/128`, `1/256` | Rate at which the note or hit repeats |
| `muted` | boolean | `true` for a muted note or hit |
| `infinite` | boolean | `true` for a note of length INF, which plays until STOP |
| `note_off_velocity` | 0 to 127 | Release velocity for notes. The Hapax sends no Note Off above 127. Notes entered on the panel use 0. |
| `original_velocity` | 0 to 127 | The velocity when the drum hit was entered. Editing `velocity` leaves `original_velocity` unchanged. |

#### Expression Curves

In `mpe.dat`, each note has a `curves` object containing `pitchbend` (0–16,383, centre 8,192), `pressure` and `timbre` (both 0–127). AFTR tracks play only pressure.

Each curve contains `interpolate`, which hapaxOS writes as 0, and a list of `points`. A point has a `value` and a `position_in_ticks` measured **from the start of the note**. A point at tick 12 on a note starting at tick 48 falls at pattern tick 60. Shortening a note preserves the points. Points at or after the note end send no messages.

### Drum Lanes

A track's `drum_lanes.lanes` array contains 16 lanes. `live_first_lane` selects the first visible lane, 0 or 8. In the first bank, lane 0 is the top row and lane 7 is the bottom row.

| Field of a lane | Values | Meaning |
|---|---|---|
| `name` | Latin-1 text | Label for the drum sound |
| `note` | 0 to 127 | OUT NOTE, the note the lane's hits play |
| `output_channel` | `TRACK CH`, `CH01` to `CH16` | Use the track's channel or select a specific MIDI channel |
| `cv_gate_output` | `null`, `GATE 1` to `GATE 4`, `CV 1` to `CV 4`, `CV/G 1` to `CV/G 4` | The CV or GATE output the lane plays, past CH16 in OUTPUT. Use the listed names. The encoder warns about other codes and refuses codes that stop the Hapax. |
| `input` | `LINKED`, or 0 to 127 | MIDI note that triggers the lane. `LINKED` uses the output note. Other codes appear as `{"stored": n}`. |

### Automation

Find the track by `track` in `files["autom.dat"].content.tracks`. The `lanes` array can contain up to 64 entries per track. A lane has one destination and separate settings and points for each pattern.

| Lane field | Contents |
| --- | --- |
| `destination` | [Target](#destinations) such as `{"type": "CC", "number": 74}` |
| `default` | Value to send where the lane has no point, or `null` |
| `patterns` | Exactly 17 entries in the current layout. Indices 0–15 correspond to patterns 1–16. |
| `row_values` | Eight pad values from the bottom row up, or `null` until a row is edited |

**Preserve `patterns[16]` in each automation lane.** The Hapax uses this entry for the SNAPSHOT copy of the current pattern's automation. The lane requires all 17 entries. Upgrading the older per-pattern automation layout clears the extra entry's points.

When `current_pattern` is 16, the Hapax plays the SNAPSHOT copy. Conversion preserves 16 with a warning. The track has settings for only the 16 numbered patterns. Keep note and hit lists on indices 0 to 15 because the Hapax omits lists at index 16 when saving.

For example, the first ACID automation lane controls CC 74. The first element of `patterns` contains the following settings.

```json
{
  "muted": false,
  "interpolate": true,
  "locked": false,
  "max_rate": "48PPQN",
  "points": [
    {"position_in_ticks": 0, "value": 14},
    {"position_in_ticks": 6096, "value": 26}
  ]
}
```

| Field | Values | Meaning |
|---|---|---|
| `muted` | boolean | `true` disables the lane for this pattern |
| `interpolate` | boolean | `true` generates intermediate values between points |
| `locked` | boolean | LOCK, which stops edits and recording |
| `max_rate` | `192PPQN`, `96PPQN`, `64PPQN`, `48PPQN`, `32PPQN`, `24PPQN`, `16PPQN`, `12PPQN`, `8PPQN`, `6PPQN`, `4PPQN`, `3PPQN`, `2PPQN`, `1PPQN` | Maximum update rate in pulses per quarter note |
| `points` | a list | Each point pairs a `position_in_ticks` relative to the pattern start with a `value`. |

| Destination | Point values |
| --- | --- |
| PITCHBEND, CC PAIR, 14-bit NRPN | 0–16,383 |
| CV IN, CV OUT | 0–65,535 |
| FX | [FX automation limits](#effect-automation) |
| VELOCITY | 0–65,535. The Hapax sends 127 for values above 127. |
| Other destinations | 0–127 |

The same ranges apply to lane defaults and pad values. Interpolation does not extend the range.

### Math

Use `math` to control when a note or hit plays or which events bypass the effects. `new_note_math` sets the default for new notes. The [Hapax STEP manual](https://squarp.net/hapax/manual/modestep/) describes these conditions. Use the JSON spellings below, including spaces.

| JSON value | When the event plays |
| --- | --- |
| `OFF` | No MATH condition. The event's `chance` still applies. |
| `FILL` | While you hold the FILL button |
| `FIRST` | On the first pass through the pattern |
| `PRE` | If the previous condition on this track was true |
| `SYNC` | On the first step of a beat |
| `2:4` | On the second pass in each group of four pattern loops |

For a loop condition `X:Y`, X selects the pass and Y sets the number of loops in the group. For groups of 2, 3 or 4 loops, you can select any pass. For 5–16 loops, only the first pass is available (`1:5` through `1:16`).

Prefix `FILL`, `FIRST`, `PRE`, `SYNC` or a loop condition with `! ` to invert the condition. For example, `! 1:4` skips the first pass of every four and plays on the other three.

The following conditions count notes across the entire project. Each accepts `=0`, `<2`, `<3`, `<4` or `<5` after a space.

| Example | When the event plays |
| --- | --- |
| `NT =0` | If no other notes are sounding |
| `PS <2` | If the previous step played zero or one note |
| `PB <3` | If the previous beat played fewer than three notes |

`FX IF FILL` routes the event through the effects only while you hold the FILL button. `NO FX IF FILL` bypasses the effects while you hold the FILL button. `NO FX` always bypasses the effects, including pSCALE and pTRSP.

### Ports, Outputs and Inputs

DIN ports use `"port": "A"` through `"port": "D"`. USB ports use `"USB HOST"` or `"USB DEVICE"` and a `cable` number from 1 to 16.

The ACID track sends MIDI to port B on channel 1. The track's `output` object also records the port's MPE configuration.

```json
{"channel": 1, "type": "MIDI", "port": "B", "zone": "LOWER", "member_channels": 15}
```

- A `LOWER` zone uses master channel 1 and counts member channels up from 2. An `UPPER` zone uses master channel 16 and counts down from 15. `member_channels` ranges from 1 to 15. The project's `outputs` array records the zone settings for each MIDI port used by an MPE track. An MPE track routed to CV, GATE or CV/GATE has no entry in this array and plays without expression.
- A `CV`, `GATE` or `CV/GATE` output uses `number` from 1 to 4 in place of a port. Keep `zone` set to `LOWER` and `member_channels` set to 0.
- The track's `input.channel` accepts 1–16 or `"ALL"`. MPE tracks use `input.mpe`. POLY, AFTR and DRUM tracks use `input.poly`. Each source can be a port object such as `{"port": "USB HOST", "cable": 1}` or a label such as `"NONE"`, `"ALL"` or `"CV/GATE"`.

### Destinations

A destination specifies what an automation lane, ASSIGN slot, MATRIX row, LFO, ENV or track list controls. For example, to address MIDI controller 74, use the following object.

```json
{"type": "CC", "number": 74}
```

A MATRIX row also has a `source`, which supplies the modulation signal. `CV IN` is a valid source. A MATRIX destination cannot be `CV IN`, `VOID` or `POLY AFTERTOUCH`. The table lists the keys to include alongside `type`.

| Type | Used as | Keys |
|---|---|---|
| `CC` | destination, source | `number`, the controller number |
| `NRPN` | destination, source | `msb`, `lsb` and `bits`, 7 or 14, the size of the value |
| `CC PAIR` | destination | `first_number` and `second_number`, the two controller numbers |
| `CV IN` | destination, source | `number`, 1 for CV IN 1 and 2 for CV IN 2 |
| `CV OUT` | destination | `number`, the output, 1 to 4 |
| `FX` | destination | `project` (`A` or `B`), `track` (0–15), `effect_id` and `parameter_index`. Look up `parameter_index` in the [effect table](#effect-parameters). An automation lane can control an effect on another track. Preserve both fields when converting existing files. |
| `LFO` | source | `lfo`, `"A"` or `"B"`, the project's LFO |
| `POLY AFTERTOUCH` | destination, source | `key`, the key's pitch, such as `"C5"` |
| `VOID` | destination | `number`, the one-based number of an [automation lane without a destination](https://squarp.net/hapax/manual/modeautomation/). Assign a destination to use the saved curve. |
| `AFTERTOUCH`, `PITCHBEND`, `PC`, `VELOCITY` | destination, source | none |
| `KEYTRACKING`, `FILL` | source | none |

An FX automation lane addresses the stored track. MATRIX, ENV and LFO use their own track. ASSIGN changes the effect on the owning track but displays the value from the stored track. If those indices differ, both effects must exist and pyhapax reports a warning.

The stored project identifies the slot used when saving. The Hapax updates the slot on load. Selecting B in the file cannot route modulation between projects.

See [preserving unusual values](#preserving-unusual-values) for numeric types and extra bytes.

### Effects

Each track has an `effects` object. Slot indices identify positions in the chain. An `effect_id` identifies a particular effect when another setting targets a parameter.

| Field | Values | Meaning |
|---|---|---|
| `tr16_transpose` | `OFF`, `TRANSPOSE`, `MATCH CHORD` | TR16 TRSP in the project settings. Only track 16 has this field |
| `follow_tr16_transpose` | boolean | pTRSP on the track's secondary page, whether track 16 transposes the track. Tracks 1 to 15 have this field |
| `slots` | positions `"0"` to `"7"` | Effect chain in slot order. MATRIX occupies slot `"0"`. |
| `assign` | positions `"0"` to `"7"` | The eight ASSIGN destinations ([Destinations](#destinations)) |
| `quantize` | the values of the project's `quantize` | QUANTIZE on the track's secondary page |
| `quantize_strength` | 0 to 255 (panel 0–100) | STRENGTH in percent |

Each occupied slot contains an effect object. Moving an effect to another slot preserves the effect ID. Before deleting an effect, remove or reassign every destination that refers to the ID. The encoder checks automation lanes against the effect chain when the project includes both `autom.dat` and `project.dat`.

Keep the parameters in the order shown in the [effect table](#effect-parameters). A parameter's index can differ from the position in the list. Base values and pattern locks share the same limits. [Automation](#effect-automation) has separate limits. The table shows panel choices. For numeric parameters with no known playback restriction, pyhapax can also store unsigned 16-bit integers outside the panel range. Check warnings before using these values. An invalid choice can stop the Hapax when you open the effect page or launch the locked pattern.

| Field | Values | Meaning |
|---|---|---|
| `effect_id` | 0 to 7 | Unique identifier within the track. MATRIX always uses 0. |
| `type` | `MATRIX`, `ARP`, `CHANCE`, `EUCLID`, `FILTER`, `HARMO`, `LFO`, `RANDOM`, `SCALER`, `SWING`, `ENV`, `OUTPUT`, `ECHO`, `REGISTER`, `SHAPER`, `MONO`, `ARPOLY`, `SPRING` | Determines the available [parameters](#effect-parameters) |
| `muted` | boolean | hapaxOS ignores this field on load. Set the ON/OFF parameter to 0 to mute the effect or 1 to enable the effect. |
| `parameters` | a list | The effect's parameters, ON/OFF last |
| `rows` | 4 rows | Modulation routes for MATRIX only |
| `destination` | a destination, or `null` | Target parameter for LFO and ENV only |

Each parameter has an `index` (255 for ON/OFF), a `name`, a base `value`, a `current` value and `pattern_locks`. The current pattern's lock overrides the base value. hapaxOS recalculates `name` and `current` on load. See [effect parameters](#effect-parameters) for valid values.

| Field of a MATRIX row | Values | Meaning |
|---|---|---|
| `source`, `destination` | an object, or `null` | Where the row's value comes from and what the row changes ([Destinations](#destinations)) |
| `depth` | finite number (panel −200 to 200) | DEPTH in percent |
| `polarity` | `+`, `+-` | Unipolar (`+`) or bipolar (`+-`) modulation |
| `consume` | boolean | Set [CONSUME](https://squarp.net/hapax/manual/modefx/) to `true` to use a CC, AFTERTOUCH or PITCHBEND message for modulation and suppress the original message at the output. |
| `offset` | 0 to 6,553.5, in tenths | OFFSET in percent |

### Pattern Locks

A pattern lock overrides one effect parameter in one pattern. In the following ARP example, the base STYLE value is 0. Pattern 1 selects 2. Pattern 4 explicitly selects 0. A later change to the base value affects unlocked patterns while pattern 4 stays at 0.

```json
{
  "index": 0,
  "name": "STYLE",
  "value": 0,
  "current": 2,
  "pattern_locks": {"0": 2, "3": 0}
}
```

| Dictionary | Keys for occupied positions |
| --- | --- |
| `pattern_locks` | `"0"` through `"15"`. Parameter versions `1`–`3` use `"0"` through `"8"`. |
| `slots` | `"0"` through `"7"` for the eight effect positions |
| `assign` | `"0"` through `"7"` for the eight ASSIGN destinations |

Use `{}` when all positions are empty. To clear a lock, remove the key. Setting the value to zero creates a lock.

### Project LFOs

The project contains two low-frequency oscillators, `lfo_a` and `lfo_b`. Each can supply a [MATRIX source](#destinations).

| Field | Values | Meaning |
|---|---|---|
| `waveform` | `SINE`, `TRI`, `RAMP`, `SQUARE`, `RAND`, `FLAT` | Shape of the modulation signal |
| `sync` | boolean | `true` selects `rate` and `false` selects `free_rate` |
| `rate` | `64BAR`, `32BAR`, `16BAR`, `8BAR`, `4BAR`, `3BAR`, `2BAR`, `1BAR`, `1/2`, `1/3`, `1/4`, `1/8`, `1/12`, `1/16`, `1/24`, `1/32`, `1/48`, `1/64`, `1/128` | Cycle duration relative to the project tempo |
| `free_rate` | 0 to 255 (panel 1–100) | RATE with SYNC off, in percent |
| `phase` | −32,768 to 32,767 (panel −180 to 180) | PHASE in degrees |
| `level` | 0 to 255 (panel 0–100) | Constant output level in percent for `FLAT` |

## Validation

`encode` and `upgrade` validate the input before writing. Errors identify the file, the zero-based path within the file and, for events, the track, pattern and tick position.

```text
hapax2json encode: notes.dat tracks.0.patterns.0.notes.1.pitch (track 1, pattern 0, position_in_ticks 48): "c3" is not a pitch; a pitch is written like "C3", "C#3" or "C10", and this one is "C3"
```

Here, the first entry in the tracks array describes track index 1. Correct the second note's pitch to `"C3"`.

- **Errors** stop conversion. Examples include invalid JSON, missing or unknown fields, invalid names, incorrect types, values too large for their storage and settings the device cannot safely load or retain.
- **Warnings** allow conversion. For example, the panel offers eight held notes, and pyhapax accepts up to 16. Settings the device ignores, such as MPE input on a POLY track, produce no warning.

Repeated entries stay in the document. The encoder warns when the Hapax uses only the first instrument default for a destination, the first point at a tick within a curve or automation pattern, or the first section with a given number in a song. Two lanes with the same destination both play, but panel edits by destination affect the first lane.

The encoder rejects text containing a zero byte, non-finite numbers such as NaN or infinity, and unknown pattern modes. In `project.dat`, track and pattern numbers must match their zero-based positions in the corresponding arrays. Use `track_order` to change the order on the panel.

Use MIDI output channels 1 through 16. For a drum lane, choose `TRACK CH` or `CH01` through `CH16`. Use the listed choices for LIVE scale, play and jump, pattern run mode, follow actions, event MATH and ROLL, track quantize, project LFO waveforms and automation rate. An unknown code can cause the device to stop when you open the corresponding page.

The encoder rejects chord modifier codes 511, 767 and 65535, and 255 for automation `interpolate` or `locked`. The encoder refuses more than 16 held notes per track because playing the LIVE pads can overwrite the seventeenth note. New note velocity, live velocity, pressure and timbre must stay within 0–127. The Hapax can drop a note or controller message above that range.

A drum hit must refer to a lane from 0 to 15. When both `drums.dat` and `project.dat` are present, the encoder also checks the resulting pitch. For example, a lane set to note 36 accepts a transposition of −36 through 91.

## Shared Event Memory

The Hapax shares event memory across tracks and patterns. A drum hit and a POLY note each use one slot in the same pool. Adding hits to one track reduces the space available for notes on other tracks.

| Event pool | Slots per project | RAM per slot |
| --- | ---: | ---: |
| POLY notes and drum hits | 187,245 | 28 bytes |
| MPE and AFTR notes | 5,041 | 104 bytes |
| Automation points | 419,430 | 20 bytes |
| Expression curve points | 367,001 | 20 bytes |

The encoder counts events across all supplied files and reserves one free slot in each pool. For example, a project with 100,000 POLY notes has room for 87,244 drum hits. A single edit on the Hapax can use up to 95% of the free slots in a pool.

## Preserving Unusual Values

Some projects contain settings outside the current panel's choices. Leave unfamiliar values unchanged when editing unrelated fields.

- **Unknown codes.** A code without a display name appears as a number. When a number also names another valid setting, `{"stored": n}` specifies the raw code. A port without a name uses numeric `port` and `value` fields.
- **Switches and track types.** Switch bytes outside 0–1 remain numeric. An unusual combination of track type and aftertouch flags may include a numeric `poly_aftertouch` field.
- **Unused bits.** The decoder omits zero padding. Preserve nonzero `unused_byte` on tracks and version 1 lane hits, `leftover_byte` on notes, and `other_bits` on notes or hits. New events can omit these fields.
- **Destinations.** An unknown destination uses a numeric `type`. A nonzero unused byte appears as `byte_4` or `byte_5`. If a pair cannot be decoded, both bytes replace the usual keys. For example, CV OUT 9 has no panel label. `bytes_6_7` preserves four hexadecimal digits when either of the last two bytes is nonzero. hapaxOS ignores those two bytes.
- **Older layouts.** Pattern versions `1`–`4` can store numbers for `run_mode`, `trigger_mode` and `root_note`. Effect slot versions `1`–`3` use `ARPEGGIATOR`, `HARMONIZER` and `RANDOMIZER`. Version `4` uses `RAND` for RANDOM.

## Projects From Older Releases

`decode` preserves the fields and object versions in the original project. `encode` uses those versions to reconstruct the binary files.

Run `hapax2json upgrade IN.json OUT.json` to upgrade a copy. The command updates older objects to the [latest supported versions](#versions) and sets `trigger_mode` to `RESTART` on qualifying empty patterns. The Python method `Project.open()` accepts a different `pattern_trigger` setting.

A qualifying pattern contains no notes, hits, MPE events or automation points, has no program change, bank or follow action, has no active EUCLID effect and has `length_set_by_hand` set to `false`.

## Scales

The panel separates COLOR and SCALE. JSON combines the labels with a space, so MIN and DORIAN become `"MIN DORIAN"`. Two MIN scales share the name GYPSY. The first uses `GYPSY b7` to distinguish the two.

| COLOR | Names |
|---|---|
| none | `CHROMATIC` |
| `MAJ` | `MAJ MAJOR`, `MAJ HARMONIC`, `MAJ AUGMENTED`, `MAJ PENTATONIC`, `MAJ PENTATONIC (V)`, `MAJ PENTATONIC (ION)`, `MAJ ARABIC`, `MAJ LYDIAN`, `MAJ LYDIAN AUGMENTED` |
| `MIN` | `MIN DORIAN`, `MIN AEOLIAN`, `MIN PHRYGIAN`, `MIN JAPANESE`, `MIN SPANISH`, `MIN PENTATONIC`, `MIN PENTA (DORIAN)`, `MIN PENTA (PELOG)`, `MIN BLUES`, `MIN ROMAN`, `MIN GYPSY b7`, `MIN HAWAIIAN`, `MIN MELODIC`, `MIN HARMONIC`, `MIN DIMINISHED`, `MIN GYPSY`, `MIN LYDIAN b6` |
| `DOMI` | `DOMI MIXOLIDIAN`, `DOMI ARABIC (7)`, `DOMI BLUES`, `DOMI PENTATONIC`, `DOMI PENTA (IV)`, `DOMI PENTA (D II)`, `DOMI LYDIAN DOMINANT`, `DOMI MELODIC`, `DOMI PHRYGIAN DOM`, `DOMI DIMINISHED`, `DOMI TRITONE`, `DOMI ALTERED`, `DOMI ROCK N ROLL`, `DOMI WHOLE TONE`, `DOMI INVERTED (AUG)` |
| `SUS` | `SUS MIXOLIDIAN`, `SUS PENTATONIC`, `SUS RITUSEN`, `SUS DORIAN (B2)` |
| `HALF` | `HALF HALF DIMINISHED`, `HALF LOCRIAN`, `HALF PENTA MINOR B5` |
| `DIMI` | `DIMI DIMINISHED`, `DIMI H TONE`, `DIMI ROMANIAN`, `DIMI ULTRALOC`, `DIMI BLUES HEPTATONIC` |
| `MESS` | `MESS 2ND MODE T`, `MESS 3RD MODE`, `MESS 4TH MODE`, `MESS 4TH I MODE`, `MESS 5TH MODE`, `MESS 5TH I MODE`, `MESS 6TH MODE`, `MESS 6TH I MODE` |
| `INT` | `INT MIN THIRD`, `INT MAJ THIRD`, `INT 4TH`, `INT 5TH OCTAVE`, `INT OCTAVE` |

Track versions `8` through `A` and project versions `4` through `:` use the [original 64 scales](definitions/releases/1.0.json). Later releases extended MAJ and MIN and renamed `DOMI LYDIAN` and `DOMI PHRYGIAN` to `DOMI LYDIAN DOMINANT` and `DOMI PHRYGIAN DOM`.

## Versions

Each type of binary object has a separate version. For example, hapaxOS 2.11 added MONO EDIT to tracks, changing the track version from `<` to `=`. The [firmware release data](definitions/releases/) lists the versions each release writes. Use the [API Reference](API-REFERENCE.md#firmware-versions) to find matching releases for a project.

Within one file, all objects of a given type share one version. The `versions` dictionary records these values once per type, in order of first appearance. If you add a new object type without specifying a version, the encoder identifies the missing entry and suggests the version shown in the last column. The decoder rejects a file that mixes versions of the same type.

| Name | Object | Versions `hapax2json` reads and writes | Version after upgrade |
|---|---|---|---|
| `project_file` | the start of `project.dat` | `1` | `1` |
| `project` | the project | `4` to `<` | `<` |
| `setting` | a setting or a value group | `1` | `1` |
| `track` | a track | `8` to `C` | `C` |
| `output` | a track's output | `4` | `4` |
| `input` | a track's input | `3` | `3` |
| `pattern` | a pattern | `1` to `5` | `5` |
| `effect_chain` | a track's effect chain | `2` | `2` |
| `transposer` | track 16's TR16 TRSP | `1`, `2` | `2` |
| `transpose_follow` | the pTRSP of the other tracks | `1` | `1` |
| `effect_slot` | an effect slot | `1` to `5` | `5` |
| `parameter` | an effect parameter | `1` to `4` | `4` |
| `parameter_index` | a parameter's index, in parameter versions `1` and `2` | `1` | none |
| `matrix_row` | a MATRIX row | `1` to `3` | `3` |
| `source` | a MATRIX row's source | `1` | `1` |
| `id` | a destination | `1` | `1` |
| `drum_lanes` | a track's drum lanes; `versions` has no `drum_lanes` for tracks of versions `8` to `?` | `1` to `3` | `3` |
| `held_notes` | the notes LIVE holds | `1` | `1` |
| `held_note` | one held note | `2` | `2` |
| `chord_modifier` | a Livemode Chord modifier | `1` | `1` |
| `sections` | the section list | `1` | `1` |
| `section` | a section | `3` | `3` |
| `song` | the song | `1` | `1` |
| `song_entry` | a song entry | `1` | `1` |
| `lfo` | a project LFO | `1`, `2` | `2` |
| `track_list` | a track's list in `track_lists` | `1` | `1` |
| `notes_file` | the start of `notes.dat` | `1`, `2` | `2` |
| `note_list` | a pattern's notes | `1` | `1` |
| `drums_file` | the start of `drums.dat` | `1`, `2` | `2` |
| `hit_list` | a pattern's hits | `1`, `2` | `2` |
| `lane_hits` | one lane's hits, in hit list version `1` | `1`, `2` | none |
| `mpe_file` | the start of `mpe.dat` | `1`, `2` | `2` |
| `mpe_list` | a pattern's MPE notes | `1` | `1` |
| `mpe_note` | an MPE note | `1` | `1` |
| `curve` | an MPE note's curve | `2` | `2` |
| `automation_file` | the start of `autom.dat` | `1` | `1` |
| `track_automation` | a track's automation | `1` to `3` | `3` |
| `lane` | an automation lane | `1`, `2` | `2` |
| `pattern_automation` | a lane's settings and points in one pattern | `4` | `4` |
| `pattern_lanes` | one pattern's lanes, in track automation versions `1` and `2` | `1` | none |

Version labels follow ASCII order, so punctuation between digits and letters is intentional. The sequence from `8` to `C` is `8`, `9`, `:`, `;`, `<`, `=`, `>`, `?`, `@`, `A`, `B`, `C`.

The `effects` object inside `versions` groups versions by effect name, as in `"effects": {"ARP": "1"}`. After an upgrade, CHANCE, FILTER, SCALER and OUTPUT use version `2` and other effects use version `1`. Earlier releases use version `1` for all versioned effects. Effect slots of versions `1`–`4` have no entry in `effects`.

## Effect Automation

Playback limits FX values to the range in the [effect table](#effect-parameters). Lane defaults and row values can store 0 to 65,535. For example, CHANCE LOT rows 6 and 7 both write a point at 5. For defaults and rows outside the playback range, the encoder keeps the stored value and reports the value the Hapax uses. The same applies to points that the AUTOM page can display.

Pressing a point above the display limit on the AUTOM page can stop the Hapax. The encoder refuses those points and suggests the equivalent playback value. For example, replace ARP RATE 127 with 10. The display limit equals the panel maximum for the parameters below, except where shown.

| Effect | Parameters with a point limit |
| --- | --- |
| ARP | STYLE, RATE, RE-TRIG |
| CHANCE | LOT, SYNC |
| ECHO | RATE, VEL CURV, GATE CURV |
| ENV | SIDECHAIN |
| EUCLID | RATE |
| LFO | WAVEFOR (5), RATE |
| OUTPUT | OUTPUT, CHANNEL (16) |
| REGISTER | RATE |
| SCALER | SCALE, KEY, STICK |
| SHAPER | CURVE |
| SWING | SYNC |

## Effect Parameters

Use **Index** for `parameter_index` in an FX destination. For example, to control ARP RATE, use the ARP slot’s `effect_id` and `"parameter_index": 1`. The arrow maps a JSON value to the corresponding panel label. For ARP RATE, 7 selects `1/16`. **Default** gives the initial stored value. **Active when** gives the conditions for the parameter to affect playback.

Every effect also has an ON/OFF parameter at index 255. Use 0 for OFF and 1 for ON. MATRIX uses each row's `depth` and ignores the four Mod Depth parameters.

| Effect | Parameter | Index | Stored value and panel label | Default | Active when |
|---|---|---|---|---|---|
| ARP | `STYLE` | 0 | 0 → `ORDER`, 1 → `UP`, 2 → `DOWN`, 3 → `UP/DOWN`, 4 → `DOWN/UP`, 5 → `UP+DOWN`, 6 → `DOWN+UP`, 7 → `RANDOM`, 8 → `VELOCITY UP`, 9 → `VELOCITY DOWN`, 10 → `CONVERGE UP`, 11 → `CONVERGE DOWN`, 12 → `DIVERGE UP`, 13 → `DIVERGE DOWN`, 14 → `CONVERGE DIVERGE`, 15 → `DIVERGE CONVERGE`, 16 → `PINKY UP`, 17 → `PINKY DOWN`, 18 → `THUMB UP`, 19 → `THUMB DOWN`, 20 → `REGRESS 2 UP`, 21 → `REGRESS 2 DOWN`, 22 → `REGRESS 3 UP`, 23 → `REGRESS 3 DOWN`, 24 → `REGRESS 4 UP`, 25 → `REGRESS 4 DOWN`, 26 → `DOUBLE 1:2`, 27 → `SILENCE 1:2`, 28 → `DOUBLE 1:3`, 29 → `SILENCE 1:3` | 0 |  |
| ARP | `RATE` | 1 | 0 → `1/1`, 1 → `1/2`, 2 → `1/3`, 3 → `1/4`, 4 → `1/6`, 5 → `1/8`, 6 → `1/12`, 7 → `1/16`, 8 → `1/24`, 9 → `1/32`, 10 → `1/64` | 7 | SYNC above 0 |
| ARP | `OCTAVE` | 2 | 5 → `OFF`, 0–10 → `-5` to `+5` | 5 |  |
| ARP | `CHORD` | 3 | 2 → `OFF`, 0–4 → `-2` to `+2` | 2 |  |
| ARP | `GATE` | 4 | 0–200 → `0%` to `200%` | 50 |  |
| ARP | `HUMAN` | 5 | 0 → `OFF`, 1–100 → `1%` to `100%` | 0 |  |
| ARP | `RE-TRIG` | 6 | 0 → `OFF`, 1 → `NOTE`, 2 → `8BAR`, 3 → `4BAR`, 4 → `3BAR`, 5 → `2BAR`, 6 → `1BAR`, 7 → `1/2`, 8 → `1/3`, 9 → `1/4`, 10 → `1/6`, 11 → `1/8`, 12 → `1/12`, 13 → `1/16` | 0 |  |
| ARP | `REPEAT` | 7 | 0 → `OFF`, 1–16 → `x1` to `x16` | 0 |  |
| ARP | `SYNC` | 8 | 0 to 2, no text label | 1 |  |
| ARP | `RATE %` | 9 | 0–100 → `0%` to `100%` | 50 | SYNC set to 0 |
| ARPOLY | `T1` | 0 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T2` | 1 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T3` | 2 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T4` | 3 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T5` | 4 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T6` | 5 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T7` | 6 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `T8` | 7 | 0–63 → `-64` to `-1`, 64 → `--`, 65 → `OFF`, 66 → `TIE`, 67 → `RAND`, 68 → `JUMP`, 69–132 → `+1` to `+64` | 64 |  |
| ARPOLY | `SPEED  I` | 8 | 12–14 → `1/64`, 15–20 → `1/48`, 21–29 → `1/32`, 30–41 → `1/24`, 42–59 → `1/16`, 60–83 → `1/12`, 84–119 → `1/8`, 120–167 → `1/6`, 168–239 → `1/4`, 240–335 → `1/3`, 336–575 → `1/2`, 576–768 → `1/1` | 48 | LOOP  I above 0 |
| ARPOLY | `SPEED  II` | 9 | 12–14 → `1/64`, 15–20 → `1/48`, 21–29 → `1/32`, 30–41 → `1/24`, 42–59 → `1/16`, 60–83 → `1/12`, 84–119 → `1/8`, 120–167 → `1/6`, 168–239 → `1/4`, 240–335 → `1/3`, 336–575 → `1/2`, 576–768 → `1/1` | 48 | LOOP  II above 0 |
| ARPOLY | `SPEED  III` | 10 | 12–14 → `1/64`, 15–20 → `1/48`, 21–29 → `1/32`, 30–41 → `1/24`, 42–59 → `1/16`, 60–83 → `1/12`, 84–119 → `1/8`, 120–167 → `1/6`, 168–239 → `1/4`, 240–335 → `1/3`, 336–575 → `1/2`, 576–768 → `1/1` | 48 | LOOP  III above 0 |
| ARPOLY | `LOOP  I` | 11 | 0 → `OFF`, 1–8 → `1` to `8` | 8 |  |
| ARPOLY | `LOOP  II` | 12 | 0 → `OFF`, 1–8 → `1` to `8` | 8 |  |
| ARPOLY | `LOOP  III` | 13 | 0 → `OFF`, 1–8 → `1` to `8` | 8 |  |
| ARPOLY | `GATE` | 14 | 0–800 → `0%` to `800%` | 50 |  |
| ARPOLY | `SHIFT` | 15 | 0 → `OFF`, 1–512 → `+1` to `+512` | 0 |  |
| CHANCE | `CHANCE` | 0 | 0–100 → `0%` to `100%` | 100 |  |
| CHANCE | `LOT` | 1 | 0 → `OFF`, 1 → `BAR`, 2 → `1/4`, 3 → `1/8`, 4 → `1/16`, 5 → `1/32` | 0 | USE VELO set to 0 |
| CHANCE | `SYNC` | 2 | 0 → `OFF`, 1 → `BAR`, 2 → `1/4`, 3 → `1/8`, 4 → `1/16`, 5 → `1/32` | 0 |  |
| CHANCE | `SYNC-CH` | 3 | 0–100 → `0%` to `100%` | 100 | SYNC above 0 |
| CHANCE | `USE VELO` | 4 | 0 → `OFF`, 1 → `ON` | 0 |  |
| ECHO | `SYNC` | 0 | 0 → `OFF`, 1 → `ON` | 1 |  |
| ECHO | `RATE` | 1 | 0 → `1/64`, 1 → `1/32`, 2 → `1/24`, 3 → `1/20`, 4 → `1/16`, 5 → `1/15`, 6 → `1/14`, 7 → `1/12`, 8 → `1/10`, 9 → `1/8`, 10 → `1/7`, 11 → `1/6`, 12 → `3/16`, 13 → `1/5`, 14 → `1/4`, 15 → `2/7`, 16 → `3/10`, 17 → `5/16`, 18 → `1/3`, 19 → `3/8`, 20 → `2/5`, 21 → `5/12`, 22 → `3/7`, 23 → `7/16`, 24 → `1/2`, 25 → `9/16`, 26 → `4/7`, 27 → `7/12`, 28 → `3/5`, 29 → `5/8`, 30 → `2/3`, 31 → `11/16`, 32 → `7/10`, 33 → `5/7`, 34 → `3/4`, 35 → `4/5`, 36 → `13/16`, 37 → `5/6`, 38 → `6/7`, 39 → `7/8`, 40 → `9/10`, 41 → `11/12`, 42 → `15/16`, 43 → `1/1` | 14 | SYNC above 0 |
| ECHO | `RATE %` | 2 | 0–100 → `0%` to `100%` | 50 | SYNC set to 0 |
| ECHO | `REPEATS` | 3 | 1–63 → `1` to `63` | 4 |  |
| ECHO | `VEL CURV` | 4 | 0 to 3, no text label | 1 |  |
| ECHO | `GATE CURV` | 5 | 0 to 3, no text label | 1 |  |
| ECHO | `NOTE +` | 6 | 0 → `OFF`, 1–60 → `+1` to `+60` | 0 |  |
| ECHO | `NOTE -` | 7 | 0 → `OFF`, 1–60 → `-1` to `-60` | 0 |  |
| ECHO | `VOICES` | 8 | 0 → `RE-LATCH`, 1–12 → `1` to `12` | 12 |  |
| ECHO | `VEL END` | 9 | 1–127 → `1` to `127` | 1 | VEL CURV above 0 |
| ECHO | `GATE END` | 10 | 1–100 → `1%` to `100%` | 1 | GATE CURV above 0 |
| ENV | `ATTACK` | 0 | 0–3072 → `0` to `3072` | 24 |  |
| ENV | `DECAY` | 1 | 0–3072 → `0` to `3072` | 24 |  |
| ENV | `SUSTAIN` | 2 | 0–100 → `0%` to `100%` | 66 |  |
| ENV | `RELEASE` | 3 | 0–3072 → `0` to `3072` | 24 |  |
| ENV | `DEPTH` | 4 | 0–200 → `-100%` to `100%` | 200 |  |
| ENV | `OFFSET` | 5 | 0–200 → `-100%` to `100%` | 100 |  |
| ENV | `HOLD` | 6 | 0 → `OFF`, 1–3072 → `1` to `3072` | 0 |  |
| ENV | `CURVE A` | 7 | 0–20 → `-100%` to `100%` | 10 |  |
| ENV | `CURVE D` | 8 | 0–20 → `-100%` to `100%` | 10 |  |
| ENV | `CURVE R` | 9 | 0–20 → `-100%` to `100%` | 10 |  |
| ENV | `SIDECHAIN` | 10 | 0 → `ALL`, 1–128 → `C 0` to `G10` (chromatic) | 0 |  |
| ENV | `WAIT AHD` | 11 | 0 → `OFF`, 1 → `ON` | 0 |  |
| EUCLID | `NOTE` | 0 | 0 → `INPUT`, 1–128 → `C0` to `G10` (chromatic) | 0 |  |
| EUCLID | `RATE` | 1 | 0 → `1/1`, 1 → `1/2`, 2 → `1/3`, 3 → `1/4`, 4 → `1/6`, 5 → `1/8`, 6 → `1/12`, 7 → `1/16`, 8 → `1/24`, 9 → `1/32`, 10 → `1/64` | 7 |  |
| EUCLID | `STEPS` | 2 | 1–32 → `1` to `32` | 16 |  |
| EUCLID | `PULSES` | 3 | 1–32 → `1` to `32` | 4 |  |
| EUCLID | `ROTATE` | 4 | 0 → `OFF`, 1–31 → `1` to `31` | 0 |  |
| EUCLID | `GATE` | 5 | 0–200 → `0%` to `200%` | 50 |  |
| FILTER | `NOTE MIN` | 0 | 0–127 → `C0` to `G10` (chromatic) | 0 |  |
| FILTER | `NOTE MAX` | 1 | 0–127 → `C0` to `G10` (chromatic) | 127 |  |
| FILTER | `CC MIN` | 2 | 0–119 → `CC0` to `CC119` | 0 |  |
| FILTER | `CC MAX` | 3 | 0–119 → `CC0` to `CC119` | 119 |  |
| FILTER | `DROP PB` | 4 | 0 → `OFF`, 1 → `ON` | 0 |  |
| FILTER | `DROP AFT` | 5 | 0 → `OFF`, 1 → `ON` | 0 |  |
| FILTER | `VELO MIN` | 6 | 0–127 → `0` to `127` | 0 |  |
| FILTER | `VELO MAX` | 7 | 0–127 → `0` to `127` | 127 |  |
| HARMO | `ORIGIN` | 0 | 0 → `OFF`, 1 → `ON` | 1 |  |
| HARMO | `NOTE 2` | 1 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 3` | 2 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 4` | 3 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 5` | 4 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 6` | 5 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 7` | 6 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| HARMO | `NOTE 8` | 7 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| LFO | `WAVEFOR` | 0 | 0 → `SINE`, 1 → `TRI`, 2 → `RAMP`, 3 → `SQUARE`, 4 → `RAND`, 5 → `FLAT` | 0 |  |
| LFO | `SYNC` | 1 | 0 → `OFF`, 1 → `ON` | 1 |  |
| LFO | `RATE %` | 2 | 1–100 → `1%` to `100%` | 60 | SYNC set to 0 |
| LFO | `RATE` | 3 | 0 → `64BAR`, 1 → `32BAR`, 2 → `16BAR`, 3 → `8BAR`, 4 → `4BAR`, 5 → `3BAR`, 6 → `2BAR`, 7 → `1BAR`, 8 → `1/2`, 9 → `1/3`, 10 → `1/4`, 11 → `1/8`, 12 → `1/12`, 13 → `1/16`, 14 → `1/24`, 15 → `1/32`, 16 → `1/48`, 17 → `1/64`, 18 → `1/128` | 10 | SYNC above 0 |
| LFO | `PHASE` | 4 | 0–360 → `-180°` to `180°` | 180 |  |
| LFO | `DEPTH` | 5 | 0–200 → `-100%` to `100%` | 200 |  |
| LFO | `OFFSET` | 6 | 0–200 → `-100%` to `100%` | 100 |  |
| LFO | `MODE` | 7 | 0 → `LOOP`, 1 → `RLOOP`, 2 → `ONCE`, 3–17 → `2x` to `16x` | 0 |  |
| MONO | `MODE` | 0 | 0 → `FIRST`, 1 → `LAST`, 2 → `RANDOM`, 3 → `LOW`, 4 → `HIGH` | 0 |  |
| MONO | `LEGATO` | 1 | 0 → `OFF`, 1 → `ON` | 0 |  |
| MONO | `RETRIG` | 2 | 0 → `OFF`, 1 → `ON` | 0 |  |
| OUTPUT | `OUTPUT` | 0 | 0 → `OFF`, 1 → `A MIDI`, 2 → `B MIDI`, 3 → `C MIDI`, 4 → `D MIDI TRS`, 5 → `USB DEVICE`, 6 → `USB HOST`, 7–10 → `CV 1/GATE` to `CV 4/GATE` | 0 |  |
| OUTPUT | `CHANNEL` | 1 | 0–15 → `01` to `16` | 0 | MIDI or USB output |
| OUTPUT | `CONSUME` | 2 | 0 → `OFF`, 1 → `ON` | 0 | OUTPUT above 0 |
| OUTPUT | `RETRIG` | 3 | 0 → `OFF`, 1 → `ON` | 0 | OUTPUT above 0 |
| OUTPUT | `CABLE` | 4 | 0–15 → `1` to `16` | 0 | USB output |
| RANDOM | `NOTE-` | 0 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| RANDOM | `NOTE+` | 1 | 36 → `--`, 0–72 → `-36` to `+36` | 36 |  |
| RANDOM | `OCTAVE-` | 2 | 5 → `--`, 0–10 → `-5` to `+5` | 5 |  |
| RANDOM | `OCTAVE+` | 3 | 5 → `--`, 0–10 → `-5` to `+5` | 5 |  |
| RANDOM | `VELO-` | 4 | 100 → `--`, 0–200 → `-100` to `+100` | 100 |  |
| RANDOM | `VELO+` | 5 | 100 → `--`, 0–200 → `-100` to `+100` | 100 |  |
| RANDOM | `LENGTH` | 6 | 0 → `--`, 1–400 → `+1%` to `+400%` | 0 |  |
| RANDOM | `CHANCE` | 7 | 0–100 → `0%` to `100%` | 100 |  |
| RANDOM | `USE VELO` | 8 | 0 → `OFF`, 1 → `ON` | 0 |  |
| REGISTER | `SEED` | 0 | 0–65535 → `0` to `65535` | 0 |  |
| REGISTER | `RATE` | 1 | 0 → `1/1`, 1 → `1/2`, 2 → `1/3`, 3 → `1/4`, 4 → `1/6`, 5 → `1/8`, 6 → `1/12`, 7 → `1/16`, 8 → `1/24`, 9 → `1/32`, 10 → `1/48`, 11 → `1/64` | 7 |  |
| REGISTER | `BITS` | 2 | 2–16 → `2` to `16` | 8 |  |
| REGISTER | `TOGGLE` | 3 | 0–100 → `0%` to `100%` | 50 |  |
| REGISTER | `CENTER` | 4 | 0–127 → `C0` to `G10` (chromatic) | 72 |  |
| REGISTER | `SPAN` | 5 | 0–60 → `0` to `60` | 12 |  |
| REGISTER | `GATE` | 6 | 0–800 → `0%` to `800%` | 50 |  |
| REGISTER | `STEADY` | 7 | 0 → `OFF`, 1 → `ON` | 0 |  |
| SCALER | `SCALE` | 0 | 0 → `FOLLOW pSCALE`, 1–66 → [scales](#scales) starting at `MAJ MAJOR` | 0 | POLY, MPE or AFTR track |
| SCALER | `KEY` | 1 | 0 → `C`, 1 → `C#`, 2 → `D`, 3 → `Eb`, 4 → `E`, 5 → `F`, 6 → `F#`, 7 → `G`, 8 → `Ab`, 9 → `A`, 10 → `Bb`, 11 → `B` | 0 | POLY, MPE or AFTR track and a scale selected in SCALER |
| SCALER | `STICK` | 2 | 0 → `STICK DOWN`, 1 → `STICK UP`, 2 → `FILTER` | 0 | POLY, MPE or AFTR track with a scale enabled in SCALER or the project |
| SCALER | `TRSP` | 3 | 36 → `OFF`, 0–72 → `-36` to `+36` | 36 |  |
| SHAPER | `RESHAPE` | 0 | 0 → `KEYS`, 1 → `VELOCITY`, 2 → `PBEND`, 3 → `AFTR`, 4–123 → `CC0` to `CC119` | 0 |  |
| SHAPER | `CURVE` | 1 | 0 to 1, no text label | 0 |  |
| SHAPER | `BEND` | 2 | 0–200 → `-100%` to `100%` | 150 |  |
| SHAPER | `OFFS IN` | 4 | 0 to 200, no text label | 100 |  |
| SHAPER | `SPAN IN` | 3 | 0 to 400, no text label | 100 |  |
| SHAPER | `OFFS OUT` | 6 | 0 to 200, no text label | 100 |  |
| SHAPER | `SPAN OUT` | 5 | 0 to 400, no text label | 100 |  |
| SPRING | `TARGET` | 0 | 0 → `PBEND`, 1 → `AFTR`, 2–121 → `CC0` to `CC119` | 3 |  |
| SPRING | `FREQ` | 1 | 0–200 → `0.10` to `20` (`0.1 × 200^(value / 200)`) | 87 |  |
| SPRING | `DAMPING` | 2 | 87 → `OFF`, 0–100 → `0.01` to `2` (`0.01 × 200^(value / 100)`) | 87 |  |
| SPRING | `PRESHOT` | 3 | 50 → `OFF`, 0–100 → `-100%` to `100%` | 50 |  |
| SPRING | `SCALE` | 4 | 0 → `AUTO`, 1–101 → `0%` to `100%` | 0 |  |
| SWING | `GROOVE` | 0 | 0–100 → `0%` to `100%` | 50 |  |
| SWING | `SYNC` | 1 | 0 → `1/3`, 1 → `1/4`, 2 → `1/6`, 3 → `1/8`, 4 → `1/12`, 5 → `1/16`, 6 → `1/24`, 7 → `1/32`, 8 → `1/64` | 5 |  |
| SWING | `ACCENT` | 2 | 0–100 → `0%` to `100%` | 50 |  |
| SWING | `HUMAN` | 3 | 0 → `OFF`, 1–100 → `1%` to `100%` | 0 |  |

[Back to the reference index](#hapax-project-json-reference)
