# KaiaStrudel

Kaia live-coding music in [Strudel](https://strudel.cc), without the Discord bot.

Each genre — ambient, Berlin school, drum & bass, dub, house, deep house, lo-fi,
synthwave, techno, trance, trip-hop, psytrance, acid, breakbeat — is an arranged track:
every part is in the program from the first bar, and per-bar masks and automation decide
what sounds in each section of the form (intro → groove → build → drop → break → build →
drop → outro). She performs it in a real Strudel REPL you can watch: the code, the pattern
that is sounding, the scope.

- **She picks the genre** for her mood and the hour when you don't, and her arousal nudges
  the tempo a few percent.
- **She takes requests while it plays:** *darker, brighter, faster, slower, drop, more
  bass, less drums…* become edits to the lanes that are playing, answered in her voice.
- **No model, no GPU:** the music is arranged code; the levels are measured, not guessed.

It is the live-set engine of [Kaiacord](../Kaiacord) (Kaia, a self-hosted Discord bot),
running the very same code. Where the bot streams into a voice channel, KaiaStrudel plays
on your speakers — or writes the set to a WAV.

## Install

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python tools/maintenance/fetch_music_assets.py   # Strudel itself (AGPL: fetched, never committed)
```

System: a desktop session (Chromium has to run headed: headless Chromium plays pure
silence), PipeWire or PulseAudio with `pactl`, `ffmpeg`, and an audio player (`pw-cat`,
`paplay`, `aplay` or `ffplay`).

## Use

```bash
venv/bin/python kaiastrudel.py genres
venv/bin/python kaiastrudel.py play                 # her pick
venv/bin/python kaiastrudel.py play techno
venv/bin/python kaiastrudel.py play --mood tired --minutes 30
venv/bin/python kaiastrudel.py play trance --out set.wav --minutes 10 --hide-window
venv/bin/python kaiastrudel.py audition techno --sections-only --demo recordings
venv/bin/python kaiastrudel.py audition --calibrate techno   # updates utils/audio/levels.json
```

While it plays, type a request and press Enter. Use `stop` or Ctrl+C to end the set.
Relative WAV and demo paths start in the directory where you ran the command.

| Request | What changes |
| --- | --- |
| `more bass`, `less drums` | Raise or lower the group in 3 dB steps, from −12 to +6 dB relative to its calibrated level. |
| `no drums`, `add drums` | Mute or bring back a group. You can also name a single part, such as `no hats`. |
| `drop` | Take the beat out for about 16 bars at the current tempo. A later mute stays in place. |
| `darker`, `brighter` | Shift the melodic filters and the trip-hop break by one octave, preserving the written sweeps. |
| `faster`, `slower` | Move the tempo within 20% of the genre's original BPM. |

### In the player

**KAIA // Strudel** opens as a resizable app window without tabs or an address bar.
Closing it ends the set. Use `--hide-window` for audio only.

The timeline follows Strudel's clock. Each row in **Parts** shows the current eight-bar
phrase. A lit cell means the arrangement lets that part play in that bar. Click a part
to jump to its code. Click the spectrum to switch to the waveform.

Type in the editor and press **Ctrl+Enter** or **Apply** to hear your edit. **Revert**
discards a draft. **Back to set** restores Kaia's last program. If Strudel rejects an
edit, the player displays the error and keeps the last working program.

### Check a real set

Run `venv/bin/python -m pytest -q` for the regular checks. The optional command below
uses Chromium, the sample hosts, and the local audio service. Wait for any Kaiacord set
to finish first because both applications use the same `kaia_music` sink.

```bash
venv/bin/python -m pytest -q tests/live_player.py
```

The live checks record a set with requests, measure a build and drop in an exported
MP3, and compare the high frequencies in the trip-hop break before and after
`brighter`. They also open the app off-screen to check part navigation, a rejected
edit, manual playback and returning to the set.

Solo calibration bypasses the output processing and writes the level file only
after all requested measurements succeed.

## Working on it (and getting the work back into Kaiacord)

Most of the code is **shared with Kaiacord byte-for-byte** (listed in `sync.json`).
Improve it here, test it here, then:

```bash
python3 sync.py status   # what changed, on which side
python3 sync.py push     # copy your changes into ../Kaiacord (then test and commit there)
python3 sync.py pull     # take Kaiacord's changes
```

Rules for AI agents and people alike are in [CLAUDE.md](CLAUDE.md).

## Licence

The code is Kaiacord's (MIT, see Kaiacord). Strudel (AGPL) runs from `assets/strudel/`;
its samples and soundfonts load from their own hosts at play time.
