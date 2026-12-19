"""The heads of Grok's bots: a saved picture, or a drawn shape with two eyes.

Grok stores a shape and a color by name. The drawings here are our own.
"""
from functools import lru_cache
import math
import re
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap, QPolygonF

import grok

PICTURE = re.compile(r"[0-9a-f]{32}")
RETRY = 30  # Seconds until a picture that couldn't be read is tried again.
EYES = "#111823"  # The panel's own background, so the eyes look cut out.
COLORS = {"brown": "#a5744a", "red": "#f23d4f", "orange": "#ff7420", "yellow": "#ffa21f", "green": "#10b96f",
          "cyan": "#14b3a2", "blue": "#2f8bfa", "violet": "#9466f5", "magenta": "#f2489c", "gray": "#8b919c",
          # Black would vanish on the panel. Grok shows it as white on a dark background too.
          "black": "#eef1f6", "lemon": "#ffd21f"}
# A bot without a chosen look gets one from its id, by the rule Grok uses.
DEFAULT_COLORS = tuple(COLORS)[:10]
DEFAULT_SHAPES = ("blob", "pebble", "squircle", "tablet", "wedge", "hex", "cloud", "teardrop")


def _hash(text):
    value = 2166136261
    for char in text:
        value = (value ^ ord(char)) * 16777619 % 2**32
    return value


def _default_shape(bot_id):
    value = _hash(bot_id)
    for shift, factor in ((16, 73244475), (13, 3266489909)):
        value = (value ^ value >> shift) * factor % 2**32
    return DEFAULT_SHAPES[(value ^ value >> 16) % len(DEFAULT_SHAPES)]


def _default_color(bot_id):
    seed = (_hash(bot_id) + 1831565813) % 2**32
    value = (seed ^ seed >> 15) * (seed | 1) % 2**32
    value ^= (value + (value ^ value >> 7) * (value | 61)) % 2**32
    return DEFAULT_COLORS[(value ^ value >> 14) % 2**32 * len(DEFAULT_COLORS) // 2**32]


def look(bot):
    """The name of a bot's shape and color, as Grok shows them."""
    shape, color = bot.get("avatarShape"), bot.get("avatarColor")
    return (shape if shape in SHAPES else _default_shape(bot["id"]),
            color if color in COLORS else _default_color(bot["id"]))


def picture(bot):
    """Where the bot's picture is saved, or None if it has none. Grok may still be loading it."""
    saved = bot.get("avatarPhoto")
    key = saved.get("key") if isinstance(saved, dict) else None
    if not isinstance(key, str) or not PICTURE.fullmatch(key):
        return None
    return grok.RECORDS.parent / "roster-avatars" / key


# Every outline sits in a square from -1 to 1 with y pointing down.
def _oval(x, y, rx, ry):
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), rx, ry)
    return path


def _join(*paths):
    """Overlapping parts as one outline. Uniting them would flatten curves this small."""
    whole = QPainterPath()
    whole.setFillRule(Qt.WindingFill)
    for path in paths:
        whole.addPath(path)
    return whole


def _soft(points, radius):
    """A polygon with round corners. The points mark the outline before rounding."""
    path = QPainterPath()
    count = len(points)
    for i, (x, y) in enumerate(points):
        ends = []
        for ox, oy in (points[i-1], points[(i+1) % count]):
            length = math.hypot(ox-x, oy-y)
            share = min(radius / length, .5)
            ends.append(QPointF(x + (ox-x)*share, y + (oy-y)*share))
        path.lineTo(ends[0]) if i else path.moveTo(ends[0])
        path.quadTo(QPointF(x, y), ends[1])
    path.closeSubpath()
    return path


def _super(rx, ry, power):
    """Between an ellipse (power 2) and a rectangle."""
    points = []
    for step in range(96):
        a = math.tau*step/96
        c, s = math.cos(a), math.sin(a)
        points.append(QPointF(rx*math.copysign(abs(c)**(2/power), c), ry*math.copysign(abs(s)**(2/power), s)))
    path = QPainterPath()
    path.addPolygon(QPolygonF(points))
    path.closeSubpath()
    return path


def _ring(count, inner, outer, start=-90):
    """Points that alternate between two radii, for stars. Equal radii give a polygon."""
    angles = (math.radians(start + 180*i/count) for i in range(2*count))
    return [((inner if i % 2 else outer)*math.cos(a), (inner if i % 2 else outer)*math.sin(a))
            for i, a in enumerate(angles)]


def _petals(count, distance, size, start=-90):
    angles = [math.radians(start + 360*i/count) for i in range(count)]
    return _join(_oval(0, 0, distance, distance),
                 *(_oval(distance*math.cos(a), distance*math.sin(a), size, size) for a in angles))


def _wavy(amount):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF((.88 + amount*math.sin(3*a + .6))*math.cos(a),
                                       (.88 + amount*math.sin(2*a + 1.1))*math.sin(a))
                               for a in (math.tau*i/96 for i in range(96))]))
    path.closeSubpath()
    return path


def _heart():
    path = QPainterPath(QPointF(0, .92))
    path.cubicTo(-.35, .68, -1, .28, -1, -.28)
    path.cubicTo(-1, -.94, -.26, -1.06, 0, -.52)
    path.cubicTo(.26, -1.06, 1, -.94, 1, -.28)
    path.cubicTo(1, .28, .35, .68, 0, .92)
    return path


def _drop(tip, rx, middle, ry):
    """A round body that narrows to a soft point at the top."""
    path = QPainterPath(QPointF(-.1, tip + .06))
    path.quadTo(0, tip - .04, .1, tip + .06)
    path.cubicTo(.34, tip + .5, rx, middle - .5, rx, middle)
    path.cubicTo(rx, middle + ry*.62, rx*.56, middle + ry, 0, middle + ry)
    path.cubicTo(-rx*.56, middle + ry, -rx, middle + ry*.62, -rx, middle)
    path.cubicTo(-rx, middle - .5, -.34, tip + .5, -.1, tip + .06)
    return path


def _arched(shoulder, bottom, corner):
    path = QPainterPath(QPointF(-.88, shoulder))
    path.cubicTo(-.88, shoulder - 1.12, .88, shoulder - 1.12, .88, shoulder)
    path.lineTo(.88, bottom - corner)
    path.quadTo(.88, bottom, .88 - corner, bottom)
    path.lineTo(-.88 + corner, bottom)
    path.quadTo(-.88, bottom, -.88, bottom - corner)
    path.closeSubpath()
    return path


def _leaf():
    path = QPainterPath(QPointF(.9, -.9))
    path.cubicTo(-.5, -.98, -.98, -.2, -.86, .62)
    path.quadTo(-.84, .86, -.6, .88)
    path.cubicTo(.3, .98, .98, .4, .9, -.9)
    return path


# The outline, how far down the eyes sit, and their size.
SHAPES = {
    "blob": (lambda: _wavy(.1), 0, 1),
    "pebble": (lambda: _super(.98, .8, 2.3), 0, 1),
    "bean": (lambda: _join(_oval(-.12, -.46, .54, .5), _oval(.1, 0, .6, .64), _oval(-.12, .46, .54, .5)), -.1, .85),
    "egg": (lambda: _drop(-.98, .82, .18, .78), .12, .95),
    "squircle": (lambda: _super(.92, .92, 4.2), 0, 1),
    "tablet": (lambda: _super(.99, .66, 3.6), 0, .9),
    "capsule": (lambda: _super(.64, .98, 3.2), -.16, .8),
    "cylinder": (lambda: _super(.78, .94, 5.5), -.06, .9),
    "hex": (lambda: _soft(_ring(3, 1.02, 1.02), .34), 0, 1),
    "gem": (lambda: _soft([(-.56, -.82), (.56, -.82), (1, -.2), (0, .98), (-1, -.2)], .3), -.22, .9),
    "crystal": (lambda: _soft([(0, -1), (.68, -.42), (.68, .42), (0, 1), (-.68, .42), (-.68, -.42)], .24), 0, .8),
    "wedge": (lambda: _soft([(0, -1.16), (1.08, .88), (-1.08, .88)], .62), .28, .85),
    "shield": (lambda: _soft([(-.88, -.84), (.88, -.84), (.86, .2), (0, 1.04), (-.86, .2)], .4), -.16, .95),
    "dome": (lambda: _arched(.2, .72, .3), .08, .95),
    "arch": (lambda: _arched(-.06, .94, .24), .02, .95),
    "cloud": (lambda: _join(_oval(-.56, .24, .42, .42), _oval(.56, .24, .42, .42), _oval(-.2, -.2, .5, .5),
                            _oval(.34, -.06, .42, .42), _oval(0, .3, .6, .36)), .1, .85),
    "teardrop": (lambda: _drop(-1.02, .8, .26, .72), .3, .9),
    "leaf": (_leaf, .02, .85),
    "square": (lambda: _soft([(-.88, -.88), (.88, -.88), (.88, .88), (-.88, .88)], .3), 0, 1),
    "sparkle": (lambda: _soft(_ring(4, .6, 1.16), .34), 0, .75),
    "clover": (lambda: _petals(4, .46, .5, -45), 0, .95),
    "flower": (lambda: _petals(6, .56, .4), 0, .9),
    "heart": (_heart, -.16, .9),
    "house": (lambda: _soft([(0, -1.02), (.94, -.18), (.78, .9), (-.78, .9), (-.94, -.18)], .24), .18, .9),
    "star": (lambda: _soft(_ring(5, .64, 1.12), .34), .04, .8),
    "pumpkin": (lambda: _join(_oval(-.5, .12, .46, .68), _oval(.5, .12, .46, .68), _oval(0, .12, .52, .76),
                              _soft([(-.12, -.96), (.18, -.96), (.14, -.4), (-.14, -.4)], .1)), .08, .9),
    "turkey": (lambda: _join(_petals(7, .58, .34), _oval(0, .3, .62, .62)), .16, .85),
}


@lru_cache(maxsize=256)
def _drawn(shape, color, side):
    outline, drop, scale = SHAPES[shape]
    head = QPixmap(side, side)
    head.fill(Qt.transparent)
    p = QPainter(head)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(side/2, side/2)
    p.scale(side/2, side/2)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(COLORS[color]))
    p.drawPath(outline())
    p.setBrush(QColor(EYES))
    for x in (-.27, .27):
        p.drawEllipse(QPointF(x*scale, drop), .125*scale, .245*scale)
    p.end()
    return head


@lru_cache(maxsize=256)
def _round(path, side):
    """A picture cropped to a circle. Failures raise, so they are not remembered."""
    image = QImage(str(path))
    if image.isNull():
        raise ValueError("Unreadable picture")
    head = QPixmap(side, side)
    head.fill(Qt.transparent)
    p = QPainter(head)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.setClipPath(_circle(side))
    scaled = image.scaled(side, side, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    p.drawImage((side-scaled.width())//2, (side-scaled.height())//2, scaled)
    p.end()
    return head


def _circle(side):
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, side, side))
    return path


class Heads:
    """Looks up and draws heads by bot id, from the list as of the last refresh."""
    def __init__(self):
        self.bots = {}
        self.ready = {}  # Finished heads and when to look again, so that repainting reads no files.
        self.refresh()

    def refresh(self):
        try:
            # Earlier messages can come from another account, so keep its bots too.
            self.bots = {**self.bots, **{bot["id"]: bot for bot in grok.bots()}}
            self.ready = {}
        except (OSError, ValueError, KeyError, TypeError):
            pass  # The group already reports a read error. Keep the heads we have.

    def draw(self, painter, rect, bot_id):
        side = round(rect.width() * painter.device().devicePixelRatioF())
        head, until = self.ready.get((bot_id, side), (None, 0))
        if head is None or time.monotonic() >= until:
            head, until = self.ready[bot_id, side] = self._make(bot_id, side)
        painter.drawPixmap(QRectF(rect), head, QRectF(head.rect()))

    def _make(self, bot_id, side):
        bot = self.bots.get(bot_id, {"id": bot_id})
        path = picture(bot)
        if path:
            try:
                return _round(path, side), math.inf
            except ValueError:
                pass
        return _drawn(*look(bot), side), time.monotonic() + RETRY if path else math.inf
