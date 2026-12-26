#!/usr/bin/env python3
"""KaiaStrudel — Kaia live-coding music in Strudel, without the Discord bot.

STANDALONE-ONLY FILE: the entry point. Everything it drives is Kaiacord's own code
(utils/audio/strudel_*.py, tracks.py, dj.py; shared byte-for-byte, see sync.py).
Each genre is an arranged track she performs in a real Strudel REPL — intro, groove,
build, drop, break, outro — and takes requests while it plays. No model, no GPU.

    python3 kaiastrudel.py play                  she picks a genre for her mood and the hour
    python3 kaiastrudel.py play techno           a genre (see `genres`)
    python3 kaiastrudel.py play --mood heavy --minutes 20
    python3 kaiastrudel.py play trance --out set.wav --minutes 5   record instead of playing
    python3 kaiastrudel.py genres                the genres
    python3 kaiastrudel.py audition [--calibrate] [GENRE]   tools/maintenance/audition_tracks.py

While a set plays, type a request and press Enter: darker, brighter, faster, slower,
drop, more bass, less drums … (what `!music <request>` does in Kaiacord). `stop` ends it.
The Strudel window shows the code as it plays (music.show_window); `--hide-window`
parks it off-screen.
"""
from __future__ import annotations

from standalone.bootstrap import INVOCATION_DIR

import argparse
import asyncio
import math
import os
import signal
import sys
from datetime import datetime


def _say(text: str) -> None:
    print(text, flush=True)


async def _requests(session, stop: asyncio.Event) -> None:
    """Lines typed on stdin become DJ requests."""
    loop = asyncio.get_running_loop()
    ready = asyncio.Event()
    fd = sys.stdin.fileno()
    while not stop.is_set():
        # A blocking readline in the default executor survives cancellation.
        # Wait on the terminal fd so a timer or signal can stop an idle set.
        loop.add_reader(fd, ready.set)
        try:
            await ready.wait()
        finally:
            loop.remove_reader(fd)
        ready.clear()
        line = sys.stdin.readline()
        if not line:
            # Closing the input stream does not end a timed recording.
            await stop.wait()
            return
        text = line.strip()
        if not text:
            continue
        if text.lower() in ("stop", "quit", "exit", "off"):
            stop.set()
            return
        try:
            result = await session.request(text, who="you")
        except Exception as exc:
            _say(f"request failed: {exc}")
            continue
        _say(f"  kaia: {result.reply}" if result.understood else f"  kaia: {result.reply or 'not sure what you want there.'}")


async def cmd_play(a) -> int:
    from utils.audio import dj, strudel_session
    from utils.audio.strudel_patterns import genre_names
    from utils.core.kaia_art_intent import feeling_word, mood
    from utils.infrastructure.system.yaml_config import config
    from standalone.speaker import SpeakerChannel, player_command
    if a.mood:
        os.environ["KAIA_MOOD"] = a.mood
    if a.out:
        config.set("music.monitor_on_speakers", False)
    if a.hide_window:
        config.set("music.show_window", False)
    genres = genre_names()
    if a.genre:
        if a.genre not in genres:
            _say(f"no genre {a.genre!r}; one of: {', '.join(genres)}")
            return 1
        genre, why = a.genre, "you asked for it"
    else:
        genre, why = dj.pick_genre(mood(), datetime.now().hour, genres)
    if not a.out and not player_command():
        raise RuntimeError("install pw-cat, paplay, aplay or ffplay, or record with --out FILE")
    _say(f"starting {genre} — {why} (mood: {feeling_word(mood())}). Chromium and the audio capture take a few seconds…")
    channel = SpeakerChannel(out=INVOCATION_DIR / a.out if a.out else None)
    session = await strudel_session.start_session(channel, genre=genre, requested_by="you")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    signals = (signal.SIGINT, signal.SIGTERM)
    tasks = []
    try:
        for sig in signals:
            loop.add_signal_handler(sig, stop.set)
        if sys.stdin and sys.stdin.isatty():
            tasks.append(asyncio.create_task(_requests(session, stop)))
        tasks.append(asyncio.create_task(session.wait_closed()))
        tasks.append(asyncio.create_task(stop.wait()))
        _say("playing" + (f" → writing {a.out}" if a.out else " on the speakers")
             + ". type a request and Enter. Use stop or Ctrl+C to end.")
        end = loop.time() + a.minutes * 60 if a.minutes else None
        while not stop.is_set() and not session.vc.error:
            timeout = 0.2 if end is None else min(0.2, end - loop.time())
            if timeout <= 0 or await _session_finished(tasks, timeout):
                break
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await session.stop()
        await session.wait_closed()
        for sig in signals:
            loop.remove_signal_handler(sig)
    if session.vc.error or session.failure:
        _say(f"playback failed: {session.vc.error or session.failure}")
        return 1
    seconds = session.vc.frames * 0.02
    _say(f"set over: {genre}, {seconds:.2f} s" + (f", {session.requests} requests" if session.requests else ""))
    return 0


async def _session_finished(tasks, timeout):
    done, _ = await asyncio.wait(tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
    for task in done:
        task.result()
    return bool(done)


def cmd_genres(a) -> int:
    from utils.audio.strudel_patterns import GENRES, genre_names
    for g in genre_names():
        track = GENRES[g]["track"]
        minutes, seconds = divmod(round(track.seconds()), 60)
        _say(f"{g:14} {track.bpm:3g} bpm  {minutes}:{seconds:02d}  {track.blurb}")
    return 0


def _minutes(value):
    minutes = float(value)
    if not math.isfinite(minutes) or minutes <= 0:
        raise argparse.ArgumentTypeError("minutes must be a positive finite number")
    return minutes


def main() -> int:
    from utils.core.kaia_art_intent import WORDS
    ap = argparse.ArgumentParser(prog="kaiastrudel", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("play", help="perform a set")
    p.add_argument("genre", nargs="?", help="a genre; none: she picks for her mood and the hour")
    p.add_argument("--mood", choices=WORDS, type=str.lower, help="wired, restless, tired, hollow, bright, heavy, calm or curious")
    p.add_argument("--minutes", type=_minutes, help="stop after this long")
    p.add_argument("--out", help="write the set to this WAV instead of the speakers")
    p.add_argument("--hide-window", action="store_true", help="park the Strudel window off-screen")
    sub.add_parser("genres", help="list the genres")
    au = sub.add_parser("audition", help="solo and measure every part (tools/maintenance/audition_tracks.py)")
    if sys.argv[1:2] == ["audition"]:
        from tools.maintenance import audition_tracks
        audition_tracks.add_arguments(au)
    a = ap.parse_args()
    try:
        if a.cmd == "audition":
            if a.demo:
                a.demo = INVOCATION_DIR / a.demo
            return audition_tracks.run(a)
        if a.cmd == "genres":
            return cmd_genres(a)
        return asyncio.run(cmd_play(a))
    except (OSError, RuntimeError, ValueError) as exc:
        _say(f"{a.cmd} failed: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
