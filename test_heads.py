"""Bot heads: the same look as in Grok, drawn from its saved list."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

import grok
import heads
from test_grok import BOT, OTHER, GrokPanel, bot

SIDE = 64


class HeadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["AgentInboxTest", "-platform", "offscreen"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        records = patch.object(grok, "RECORDS", self.root / "records")
        records.start()
        self.addCleanup(records.stop)
        (self.root / "roster-avatars").mkdir()

    def save_picture(self, key, color="#336699"):
        image = QImage(32, 32, QImage.Format_ARGB32)
        image.fill(QColor(color))
        self.assertTrue(image.save(str(self.root / "roster-avatars" / key), "PNG"))

    def book(self, *rows):
        with patch.object(grok, "bots", return_value=iter(rows)):
            return heads.Heads()

    def draw(self, book, bot_id=BOT):
        canvas = QImage(SIDE, SIDE, QImage.Format_ARGB32_Premultiplied)
        canvas.fill(0)
        painter = QPainter(canvas)
        book.draw(painter, QRect(0, 0, SIDE, SIDE), bot_id)
        painter.end()
        return canvas

    def middle(self, book):
        return self.draw(book).pixelColor(SIDE//2, SIDE//2).name()

    def paint(self, bot_id, *rows):
        return self.draw(self.book(*rows), bot_id)

    def test_a_bot_without_a_chosen_look_gets_the_one_grok_gives_it(self):
        # Computed with the rule inside Grok Bot 1.10.2.
        for bot_id, expected in ((BOT, ("tablet", "red")), (OTHER, ("pebble", "orange")),
                                 ("helper", ("wedge", "red")), ("a", ("wedge", "blue")), ("bot5", ("wedge", "red"))):
            self.assertEqual(heads.look(dict(id=bot_id, avatarShape="", avatarColor="")), expected)

    def test_a_chosen_look_wins_and_an_unknown_one_falls_back(self):
        self.assertEqual(heads.look(dict(id=BOT, avatarShape="heart", avatarColor="red")), ("heart", "red"))
        self.assertEqual(heads.look(dict(id=BOT, avatarShape="dragon", avatarColor=None)), ("tablet", "red"))

    def test_every_shape_is_different_fits_and_has_two_eyes(self):
        drawings = set()
        for shape in heads.SHAPES:
            image = self.paint(BOT, dict(id=BOT, avatarShape=shape, avatarColor="green"))
            edge = [image.pixelColor(*point).alpha() for i in range(SIDE)
                    for point in ((i, 0), (i, SIDE-1), (0, i), (SIDE-1, i))]
            solid = sum(a > 200 for a in edge)
            self.assertLess(solid, 70, shape)
            row = round(SIDE/2 * (1 + heads.SHAPES[shape][1]))
            dark = [image.pixelColor(x, row).name() == heads.EYES for x in range(SIDE)]
            self.assertEqual(sum(a and not b for a, b in zip(dark, dark[1:])), 2, shape)
            self.assertEqual(image.pixelColor(SIDE//2, row).name(), QColor(heads.COLORS["green"]).name(), shape)
            drawings.add(bytes(image.constBits()))
        self.assertEqual(len(drawings), len(heads.SHAPES))

    def test_a_saved_picture_replaces_the_drawing_and_is_round(self):
        self.save_picture("a"*32)
        row = dict(id=BOT, avatarShape="heart", avatarColor="red", avatarPhoto=dict(kind="file", key="a"*32))
        image = self.paint(BOT, row)
        self.assertEqual(image.pixelColor(SIDE//2, SIDE//2).name(), "#336699")
        self.assertEqual(image.pixelColor(1, 1).alpha(), 0)

    def test_a_missing_damaged_or_foreign_picture_shows_the_drawing(self):
        plain = self.paint(BOT, dict(id=BOT, avatarShape="heart", avatarColor="red"))
        (self.root / "roster-avatars" / ("b"*32)).write_bytes(b"not a picture")
        self.save_picture("../outside.png")
        for saved in (dict(key="c"*32), dict(key="b"*32), dict(key="../outside.png"), dict(key=5), "text", None):
            row = dict(id=BOT, avatarShape="heart", avatarColor="red", avatarPhoto=saved)
            self.assertEqual(self.paint(BOT, row), plain, saved)

    def test_a_picture_that_was_still_downloading_appears_later(self):
        row = dict(id=BOT, avatarShape="heart", avatarColor="red", avatarPhoto=dict(key="d"*32))
        (self.root / "roster-avatars" / ("d"*32)).write_bytes(b"half a pict")
        self.assertEqual(self.paint(BOT, row), self.paint(BOT, {**row, "avatarPhoto": None}))
        self.save_picture("d"*32)
        self.assertEqual(self.paint(BOT, row).pixelColor(SIDE//2, SIDE//2).name(), "#336699")

    def test_a_head_is_made_once_and_not_on_every_repaint(self):
        self.save_picture("a"*32)
        book = self.book(bot(avatarPhoto=dict(key="a"*32)), bot(OTHER, avatarShape="heart", avatarColor="red"))
        first = [self.draw(book, target) for target in (BOT, OTHER, "unknown")]
        with patch.object(heads, "picture", side_effect=AssertionError("looked up again")), \
                patch.object(heads, "look", side_effect=AssertionError("looked up again")):
            self.assertEqual([self.draw(book, target) for target in (BOT, OTHER, "unknown")], first)

    def test_a_missing_picture_is_tried_again_after_a_while(self):
        book = self.book(bot(avatarShape="square", avatarColor="red", avatarPhoto=dict(key="e"*32)))
        with patch("heads.time.monotonic", return_value=1000):
            self.assertEqual(self.middle(book), QColor(heads.COLORS["red"]).name())
        self.save_picture("e"*32)
        with patch("heads.time.monotonic", return_value=1000 + heads.RETRY - 1), \
                patch.object(heads, "_round", side_effect=AssertionError("read too early")):
            self.assertEqual(self.middle(book), QColor(heads.COLORS["red"]).name())
        with patch("heads.time.monotonic", return_value=1000 + heads.RETRY):
            self.assertEqual(self.middle(book), "#336699")

    def test_bots_of_a_previous_account_keep_their_heads(self):
        book = self.book(bot(avatarShape="square", avatarColor="green"))
        with patch.object(grok, "bots", return_value=iter([bot(OTHER)])):
            book.refresh()
        self.assertEqual(self.middle(book), QColor(heads.COLORS["green"]).name())

    def test_an_unreadable_list_keeps_the_heads_already_known(self):
        with patch.object(grok, "bots", return_value=iter([bot(avatarShape="star")])):
            book = heads.Heads()
        for error in (FileNotFoundError(), json.JSONDecodeError("", "", 0)):
            with patch.object(grok, "bots", side_effect=error):
                book.refresh()
            self.assertEqual(book.bots[BOT]["avatarShape"], "star")


class PanelHeads(GrokPanel):
    def test_only_grok_rows_show_heads_and_a_new_message_updates_them(self):
        self.write(bot(avatarShape="square", avatarColor="green"))
        panel = self.panel(rows=1, visible=["Claude Code", "Grok"], tones=["off"]*7)
        now = time.time()
        for app, target in ((2, "t"), (6, BOT)):
            with panel.db.c:
                panel.db.c.execute("INSERT INTO notes VALUES (?,?,?,'Name','Text',?,0)", (app, f"k{app}", target, now))
            panel.scanned(app, True, "")

        def head(app):
            image = panel.grab().toImage()
            row = next(rect for rect, key, _ in panel.hits if key[:2] == ("row", app))
            scale = image.devicePixelRatio()
            return image.pixelColor(round(39*scale), round((row.top()+38)*scale)).name()
        self.assertEqual(head(6), QColor(heads.COLORS["green"]).name())
        self.assertNotEqual(head(2), QColor(heads.COLORS["green"]).name())
        self.write(bot(avatarShape="square", avatarColor="red"))
        panel.scanned(6, True, "")
        self.assertEqual(head(6), QColor(heads.COLORS["red"]).name())

    def test_heads_return_once_the_list_can_be_read_again(self):
        panel = self.panel()
        self.assertEqual(panel.heads.bots, {})
        self.write(bot(avatarShape="square"))
        panel.scanned(6, False, "")
        self.assertEqual(list(panel.heads.bots), [BOT])


if __name__ == "__main__":
    unittest.main()
