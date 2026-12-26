"""Opt-in end-to-end recording. Run only when the kaia_music sink is idle.

    venv/bin/python -m pytest -q tests/live_player.py

Uses a real terminal, Chromium, the sample hosts and PulseAudio. This file is
outside automatic discovery so normal tests never start a set.
"""
import os
import pty
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.network
@pytest.mark.integration
def test_live_requests_and_timed_stop_on_an_idle_terminal(tmp_path):
    master, slave = pty.openpty()
    path = tmp_path / "live.wav"
    log = tmp_path / "player.log"
    try:
        with log.open("w") as output:
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "kaiastrudel.py"), "play", "techno",
                 "--minutes", "0.4", "--hide-window", "--out", path.name],
                stdin=slave, stdout=output, stderr=subprocess.STDOUT, cwd=tmp_path,
                env={**os.environ, "KAIACORD_LOG_FILE": str(tmp_path / "kaia.log")},
            )
            try:
                deadline = time.monotonic() + 150
                while proc.poll() is None and not path.exists() and time.monotonic() < deadline:
                    time.sleep(0.1)
                assert path.exists(), log.read_text()
                for request in ("more bass", "less drums", "brighter", "faster"):
                    time.sleep(4)
                    os.write(master, (request + "\n").encode())
                # An idle terminal must not keep asyncio.run() alive.
                assert proc.wait(timeout=22) == 0, log.read_text()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    finally:
        os.close(master)
        os.close(slave)
    assert "4 requests" in log.read_text(), log.read_text()
    with wave.open(str(path)) as stream:
        assert stream.getnchannels() == 2 and stream.getframerate() == 48000
        assert 23.8 <= stream.getnframes() / 48000 <= 24.8
        audio = np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2") / 32768
    assert 0.02 < np.abs(audio).max() < 0.98
    for segment in np.array_split(audio, 12):
        assert np.sqrt(np.mean(segment ** 2)) > 0.005


@pytest.mark.network
@pytest.mark.integration
def test_build_to_drop_demo_keeps_the_original_wav(tmp_path):
    """Listen through the whole transition, including the pre-drop kick cut."""
    (tmp_path / "techno.wav").write_bytes(b"existing recording")
    result = subprocess.run(
        [sys.executable, str(ROOT / "kaiastrudel.py"), "audition", "techno",
         "--sections-only", "--demo", "."],
        cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        env={**os.environ, "KAIACORD_LOG_FILE": str(tmp_path / "audition.log")}, timeout=300)
    assert result.returncode == 0, result.stdout
    assert (tmp_path / "techno.wav").read_bytes() == b"existing recording"
    pcm = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(tmp_path / "techno.mp3"),
                                   "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], timeout=20)
    audio = np.frombuffer(pcm, dtype="<f4")
    bar = 48000 * 240 / 132
    assert len(audio) == pytest.approx(28 * bar, abs=4800)

    def low(start, end):
        section = audio[round(start * bar):round(end * bar)]
        # Compare mean square energy under 150 Hz in equal-length passages.
        spec = np.fft.rfft(section * np.hanning(len(section)))
        return np.sum(abs(spec[:int(len(section) * 150 / 48000)]) ** 2)

    assert low(12.25, 13.75) > low(10.25, 11.75)


@pytest.mark.network
@pytest.mark.integration
def test_app_window_keeps_the_set_during_edits_and_closes():
    """Exercise the live editor in the actual app window, parked off-screen."""
    from utils.audio.strudel_engine import StrudelEngine
    from utils.audio.strudel_patterns import GENRES
    from utils.audio.tracks import TrackPerformance

    engine = StrudelEngine(show_window=False)

    def interact():
        page = engine._page
        assert engine._context.pages == [page]
        assert page.title() == "KAIA // Strudel"
        page.set_default_timeout(5000)
        original = page.evaluate("window.__kaia.current")
        page.locator(".part:enabled").last.click()
        selection = page.evaluate("""() => {
            const state = document.getElementById('ed').editor.editor.state;
            return state.doc.lineAt(state.selection.main.head).text;
        }""")
        assert selection == [s for s in original.splitlines() if s.startswith("$: ")][-1]
        assert not page.evaluate("window.__kaia.dirty")

        def submit(code):
            page.keyboard.press("Control+a")
            page.keyboard.insert_text(code)
            page.wait_for_function("() => window.__kaia.dirty")
            page.keyboard.press("Control+Enter")

        submit('$: s("bd").noSuchEffect(2)')
        page.wait_for_function("() => window.__kaia.error && !window.__kaia.applying")
        assert page.evaluate("window.__kaia.current") == original
        assert page.locator("#notice").is_visible()
        assert page.locator("#genre").inner_text() == "Techno"
        page.locator("#revert").click()
        assert page.evaluate("window.__kaiaGetCode()") == original

        page.locator(".part:enabled").first.click()
        manual = 'setcpm(25)\n$: s("bd*4").gain(.55)'
        submit(manual)
        page.wait_for_function("() => window.__kaia.manual && !window.__kaia.applying")
        assert page.evaluate("window.__kaia.current") == manual
        page.locator("#revert").click()
        page.wait_for_function("() => !window.__kaia.manual && !window.__kaia.applying")
        assert page.evaluate("window.__kaia.current") == original
        assert page.locator("#genre").inner_text() == "Techno"
        page.close()

    try:
        engine.start()
        assert engine.play(TrackPerformance(GENRES["techno"]["track"]))
        engine._call(interact)
        assert not engine.alive()
    finally:
        engine.close()


@pytest.mark.network
@pytest.mark.integration
def test_brighter_opens_the_trip_hop_break():
    """Compare two bars of the same sampled break before and after a request."""
    from tools.maintenance.audition_tracks import bands, record, render_at
    from utils.audio import dj
    from utils.audio.strudel_engine import StrudelEngine
    from utils.audio.strudel_patterns import GENRES, warmup_program
    from utils.audio.tracks import TrackPerformance

    perf = TrackPerformance(GENRES["triphop"]["track"])
    perf.soloed = "break"
    engine = StrudelEngine()
    try:
        engine.start()
        engine.warm_up(warmup_program())
        assert engine.play(perf)

        def high_band():
            seconds = render_at(perf, 6, engine)
            measure = bands(record(2 * seconds))
            assert measure["rms"] > .01
            return measure["high"]

        before = high_band()
        assert dj.apply_request("brighter", perf, perf.cpm).changed
        after = high_band()
        print(f"Trip-hop break above 5 kHz {before:.3%} → {after:.3%}")
        assert after > before * 1.5
    finally:
        engine.close()
