"""Original notification sounds. Playback and sign-in settings come from the system backend."""
from array import array
from functools import lru_cache
from io import BytesIO
from math import exp, sin, tau
from queue import Queue
from threading import Thread
import logging
import wave

# The preferences dialog reaches the three sign-in functions as alerts.<name>.
from system import current_startup, play_wave, set_startup, startup_command

VERSION = "0.7.5"
TONE_NAMES = {
    "wood": "木鱼双击", "water": "水滴上滑", "strings": "三拍拨弦",
    "drum": "低音鼓点", "glass": "玻璃风铃", "flute": "双音短笛",
    "pulse": "电子脉冲", "off": "静音",
}
AVAILABLE_TONES = tuple(key for key in TONE_NAMES if key != "off")
# Match the app order in feeds.NAMES. Saved choices take precedence.
DEFAULT_TONES = ("wood", "water", "strings", "drum", "glass", "flute", "pulse")
TONE_LEVELS = {  # Duration in seconds and peak level at full volume.
    "wood": (.39, .86), "water": (.49, .53), "strings": (.78, .65),
    "drum": (.47, .89), "glass": (.82, .53), "flute": (.52, .48),
    "pulse": (.46, .50),
}
RATE = 32000


def read_options(prefs):
    stored = prefs.get("tones")
    if not isinstance(stored, list):
        stored = []
    stored = stored + list(DEFAULT_TONES[len(stored):])
    tones = [t if isinstance(t, str) and t in TONE_NAMES else d
             for t, d in zip(stored, DEFAULT_TONES)]
    volume = prefs.get("volume", 55)
    if type(volume) is not int:
        volume = 55
    return bool(prefs.get("sound", True)), tones, max(1, min(volume, 100))


def _pulse(t):
    """Three soft electronic blips on one note, each quieter than the last."""
    value = 0
    for start, level in ((0, 1), (.095, .62), (.19, .38)):
        u = t - start
        if u < 0:
            break
        phase = tau*830.61*u
        value += level*(1-exp(-420*u))*exp(-21*u)*sin(phase + 1.7*exp(-34*u)*sin(2*phase))
    return value


def _voice(tone, t):
    if tone == "pulse":
        return _pulse(t)
    if tone == "flute":
        u, hz = (t, 587.33) if t < .19 else (t-.19, 880)
        phase = tau*hz*u
        return (1-exp(-90*u))*exp(-10*u)*(sin(phase)+.16*sin(2*phase))
    if tone == "drum":
        # A single low strike. The higher modes carry on small speakers.
        phase = tau * (176*t + 5.4*(1-exp(-t/.023)))
        return (1-exp(-820*t)) * (
            exp(-10*t)*sin(phase) + .55*exp(-14*t)*sin(1.61*phase)
            + .30*exp(-24*t)*sin(2.15*phase) + .19*exp(-100*t)*sin(5.4*phase))
    if tone == "glass":
        # A light glass chime with a beating fundamental and a bright attack.
        phase = tau*1174.66*t
        return (1-exp(-480*t)) * (
            exp(-5.7*t)*(sin(phase) + .36*sin(phase + tau*3.2*t))
            + .29*exp(-10*t)*sin(2.71*phase) + .09*exp(-26*t)*sin(4.16*phase))
    if tone == "water":
        # A rising bubble with a short, quieter harmonic.
        phase = tau * (520*t + 690*(t - .075*(1-exp(-t/.075))))
        return (1-exp(-t*190))*exp(-10*t)*(sin(phase) + .12*sin(2*phase))
    if tone == "wood":
        strikes = ((0, 710), (.157, 452))
        decay, overtone, gain = 31, 2.68, .40
    else:
        strikes = ((0, 392), (.108, 493.88), (.225, 659.25))
        decay, overtone, gain = 9, 2.005, .32
    value = 0
    for start, hz in strikes:
        u = t - start
        if u < 0:
            break
        phase = tau*hz*u
        value += (1-exp(-u*880))*exp(-decay*u) * (
            sin(phase) + gain*exp(-18*u)*sin(overtone*phase) + .12*sin(3.97*phase))
    return value


@lru_cache(maxsize=len(AVAILABLE_TONES))
def _samples(tone):
    duration, level = TONE_LEVELS[tone]
    count = int(RATE*duration)
    raw = [_voice(tone, i/RATE) * min(1, (count-i-1)/(RATE*.035)) for i in range(count)]
    peak = max(map(abs, raw))
    gain = level * 32767 / peak
    return tuple(v*gain for v in raw)


def wave_bytes(tone, volume):
    if tone not in AVAILABLE_TONES or volume <= 0:
        return b""
    scale = min(volume, 100)/100
    frames = array("h", (round(x*scale) for x in _samples(tone)))
    stream = BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(frames.tobytes())
    return stream.getvalue()


def fresh_reply(before, after, started):
    known = {n.key for n in before}
    return any(n.unread and n.at >= started and n.key not in known for n in after)


class Player:
    def __init__(self, report):
        self.report = report
        self.jobs = Queue()
        self.generation = 0
        Thread(target=self._run, daemon=True).start()

    def play(self, tone, volume, preview=False):
        if tone in AVAILABLE_TONES and (preview or self.jobs.qsize() < len(DEFAULT_TONES)):
            self.jobs.put((self.generation, tone, volume))

    def cancel(self):
        self.generation += 1

    def _run(self):
        while True:
            generation, tone, volume = self.jobs.get()
            if generation != self.generation:
                continue
            try:
                data = wave_bytes(tone, volume)
                if data:
                    play_wave(data)
            except (RuntimeError, OSError):
                logging.warning("No playback device or audio unavailable")
                self.report("无法播放提示音，请检查音频输出设备")
