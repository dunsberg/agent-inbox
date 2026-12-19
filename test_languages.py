"""Exercise language changes with a synthetic inbox and no Windows settings writes."""
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

from languages import LANGUAGES, TEXT, language, translate


class Translations(unittest.TestCase):
    def test_defaults_and_formatting(self):
        for invalid in (None, {}, [], "fr", "zh-TW", ""):
            self.assertEqual(language(invalid), "en")
        for lang in LANGUAGES:
            self.assertEqual(language(lang), lang)
            for source in TEXT:
                value = translate(lang, source, app="GPT", n=7)
                self.assertTrue(value)
                if lang != "zh-CN":
                    self.assertNotRegex(value, r"[\u4e00-\u9fff]")
                if "{app}" in source:
                    self.assertIn("GPT", value)
                if "{n}" in source:
                    self.assertIn("7", value)


@unittest.skipUnless(os.name == "nt", "Windows panel")
class PanelLanguages(unittest.TestCase):
    def test_icons_survive_cache_eviction_and_missing_source(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt, QRect
        from PySide6.QtGui import QIcon, QPixmap, QPixmapCache, QPainter
        app = QApplication.instance() or QApplication(["Icons", "-platform", "offscreen"])
        ns = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))
        pixels = QPixmap(48,48)
        pixels.fill(Qt.transparent)
        self.assertTrue(ns["snapshot_icon"](QIcon(pixels)).isNull())
        pixels.fill(Qt.red)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"agent.png"
            self.assertTrue(pixels.save(str(path)))
            icon = ns["snapshot_icon"](QIcon(str(path)))
            path.rename(path.with_suffix(".old"))
            for size in (26,34,42):
                QPixmapCache.clear()
                target = QPixmap(size,size)
                target.fill(Qt.transparent)
                with QPainter(target) as painter:
                    icon.paint(painter,QRect(0,0,size,size))
                self.assertEqual(target.toImage().pixelColor(size//2,size//2).alpha(),255)

    def test_persistent_icons_without_installed_apps(self):
        import agent_icons
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QIcon, QPixmap
        from PySide6.QtCore import Qt
        app = QApplication.instance() or QApplication(["Icons", "-platform", "offscreen"])
        ns = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))
        load = ns["Panel"].load_missing_icons
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pixels = QPixmap(48,48)
            pixels.fill(Qt.red)
            legacy = folder/"Hermes.ico"
            self.assertTrue(pixels.save(str(legacy), "ICO"))
            panel = Mock(icons=[QIcon() for _ in agent_icons.FILES])
            with patch.dict(load.__globals__, DIR=folder, paths=lambda:[legacy]*len(agent_icons.FILES)), patch.object(
                    agent_icons, "extract", return_value=legacy.read_bytes()) as extract:
                load(panel)
                self.assertEqual(extract.call_count, len(agent_icons.FILES)-1)
            self.assertEqual(agent_icons.custom_hermes(folder, ns["valid_icon"]), folder/"icons"/"Hermes.ico")
            legacy.unlink()
            panel.icons = [QIcon() for _ in agent_icons.FILES]
            with patch.dict(load.__globals__, DIR=folder, paths=Mock(side_effect=AssertionError)):
                load(panel)
            self.assertTrue(all(not icon.isNull() for icon in panel.icons))
            panel.icon_retry.start.assert_not_called()

    def test_hermes_taskbar_icon_can_be_reapplied_and_restored(self):
        from win32com.propsys import propsys, pscon
        import pythoncom
        apply_icon = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))["hermes_taskbar_icon"]
        store = propsys.PSCreateMemoryPropertyStore(propsys.IID_IPropertyStore)
        key = pscon.PKEY_AppUserModel_ID
        icon = Path(r"C:\local icons\Hermes.ico")
        with patch.object(propsys, "SHGetPropertyStoreForWindow", return_value=store):
            for _ in range(2):
                apply_icon(1, icon)
                apply_icon(1, icon)
                self.assertEqual(store.GetValue(key).GetValue(), "AgentInbox.Hermes.CustomIcon")
                self.assertEqual(store.GetValue(pscon.PKEY_AppUserModel_RelaunchIconResource).GetValue(),
                                 str(icon)+",0")
                self.assertIn("HermesBundled", store.GetValue(pscon.PKEY_AppUserModel_RelaunchCommand).GetValue())
                apply_icon(1, icon, restore=True)
                self.assertIsNone(store.GetValue(key).GetValue())
            store.SetValue(key, propsys.PROPVARIANTType("Other.App"))
            apply_icon(1, icon)
            apply_icon(1, icon, restore=True)
            self.assertEqual(store.GetValue(key).GetValue(), "Other.App")
            self.assertIsNone(store.GetValue(pscon.PKEY_AppUserModel_RelaunchIconResource).GetValue())

    def test_switch_cancel_and_restart(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QSystemTrayIcon
        from feeds import Store
        import alerts
        from preferences import Preferences

        app = QApplication.instance() or QApplication(["AgentInboxTest", "-platform", "offscreen"])
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, LOCALAPPDATA=home), \
                patch.object(alerts, "current_startup", return_value=""), \
                patch.object(alerts, "set_startup") as startup:
            ns = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))
            ns["DIR"].mkdir()
            pref = ns["PREF"]
            pref.write_text(json.dumps(dict(volume=23, visible=["GPT"], compact=True)))
            db = Store(":memory:")
            self.addCleanup(db.c.close)
            with db.c:
                db.c.execute("INSERT INTO notes VALUES (0,'k','t','通知中心','Sample',1,1)")
            with patch.dict(ns["Panel"].__init__.__globals__, paths=lambda: [None]*7), \
                    patch.object(alerts, "Player"), patch.object(ns["QSystemTrayIcon"], "show"):
                panel = ns["Panel"](db, ns["Monitor"]())
                self.assertEqual(panel.language, "en")
                self.assertEqual(panel.windowType(), Qt.Tool)
                self.assertIs(panel.tray.contextMenu(), panel.menu)
                panel.show()
                self.assertTrue(panel.pin_check.isActive())
                panel.close()
                self.assertFalse(panel.isVisible())
                self.assertFalse(panel.pin_check.isActive())
                panel.tray.activated.emit(QSystemTrayIcon.Trigger)
                self.assertTrue(panel.isVisible())
                self.assertTrue(panel.pin_check.isActive())
                self.assertEqual(panel.windowType(), Qt.Tool)
                panel.hide()
                self.assertEqual(panel.tones, list(alerts.DEFAULT_TONES))
                for lang, save, tray in [("en", "Save", "1 unread"), ("zh-CN", "保存", "1 条未读"),
                                         ("de", "Speichern", "1 ungelesen")]:
                    dialog = Preferences(panel)
                    dialog.language.setCurrentIndex(dialog.language.findData(lang))
                    self.assertIn(save, [w.text() for w in dialog.labels])
                    self.assertEqual(dialog.tones[0].currentData(), "wood")
                    dialog.commit()
                    self.assertEqual(panel.language, lang)
                    self.assertEqual(json.loads(pref.read_text())["language"], lang)
                    self.assertIn(tray, panel.tray.toolTip())
                    name = "Agent通知" if lang == "zh-CN" else "Agent Inbox"
                    self.assertEqual(panel.windowTitle(), name)
                    self.assertTrue(panel.tray.toolTip().startswith(name + " · "))
                    self.assertIn(name, panel.show_action.text())
                    self.assertEqual(panel.t("Agent通知"), "Posteingang" if lang == "de" else name)
                    self.assertEqual(panel.title_for(panel.items[0][0]), "通知中心")
                    self.assertEqual(panel.visible_ids, [0])
                    self.assertEqual(panel.volume, 23)
                    reopened = ns["Panel"](db, ns["Monitor"]())
                    self.assertEqual(reopened.language, lang)
                    reopened.deleteLater()
                    for rows in (1, 0):
                        panel.layout_change(rows)
                        self.assertFalse(panel.grab().isNull())
                        self.assertTrue(panel.hits)
                        self.assertIn("∧", next(tip for _, key, tip in panel.hits if key == "hide"))
                dialog = Preferences(panel)
                dialog.language.setCurrentIndex(0)
                dialog.reject()
                self.assertEqual(panel.language, "de")
                restored = ns["Panel"](db, ns["Monitor"]())
                self.assertEqual(restored.settings_action.text(), "Benachrichtigungen…")
                self.assertTrue(restored.compact)
                self.assertTrue(restored.items[0][0].unread)
                for count in range(1, len(restored.icons)+1):
                    restored.visible_ids = list(range(count))
                    restored.layout_change(0, persist=False)
                    restored.grab()
                    tiles = [rect for rect, key, _ in restored.hits
                             if isinstance(key, tuple) and key[0] == 'agent']
                    self.assertEqual(len(tiles), count)
                    self.assertEqual(len({r.width() for r in tiles}), 1)
                    self.assertEqual(tiles[0].left(), restored.width()-1-tiles[-1].right())
                    for a, b in zip(tiles, tiles[1:]):
                        self.assertEqual(b.left()-a.right()-1, 6)
                startup.assert_not_called()
                app.processEvents()

    def test_topmost_repair_preserves_focus_and_geometry(self):
        import win32con as c
        import win32gui
        import win32process
        repair = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))["maintain_topmost"]
        with patch.multiple(win32gui, IsWindowVisible=lambda h: True, IsIconic=lambda h: False,
                GetWindowLong=lambda *args: c.WS_EX_TOPMOST, GetWindowRect=lambda h: (0,0,380,112),
                GetAncestor=lambda h, flag: h, GetClassName=lambda h: "Player",
                GetForegroundWindow=lambda: 2), patch.object(win32process, "GetWindowThreadProcessId",
                return_value=(0, os.getpid()+1)), patch.object(win32gui,"WindowFromPoint") as hit, \
                patch.object(win32gui, "SetWindowPos") as move:
            hit.return_value = 1
            repair(1)
            move.assert_not_called()
            hit.return_value = 2
            repair(1)
            move.assert_called_once_with(1, c.HWND_TOPMOST, 0, 0, 0, 0,
                c.SWP_NOACTIVATE | c.SWP_NOMOVE | c.SWP_NOSIZE | c.SWP_NOOWNERZORDER)

    def test_sound_defaults_are_opt_in_for_saved_profiles(self):
        from PySide6.QtWidgets import QApplication
        from feeds import Store, NAMES
        import alerts
        from preferences import Preferences

        app = QApplication.instance() or QApplication(["AgentInboxTest", "-platform", "offscreen"])
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, LOCALAPPDATA=home), \
                patch.object(alerts, "current_startup", return_value=""):
            ns = runpy.run_path(str(Path(__file__).with_name("inbox.pyw")))
            ns["DIR"].mkdir()
            db = Store(":memory:")
            self.addCleanup(db.c.close)
            saved = dict(language="zh-CN", tones=["wood"]*5, volume=74, sync_reads=False)
            ns["PREF"].write_text(json.dumps(saved))
            with patch.dict(ns["Panel"].__init__.__globals__, paths=lambda: [None]*7), \
                    patch.object(alerts, "Player"), patch.object(ns["QSystemTrayIcon"], "show"):
                panel = ns["Panel"](db, ns["Monitor"]())
                self.assertEqual(panel.language, "zh-CN")
                self.assertEqual(panel.tones, saved["tones"]+["flute", "pulse"])
                dialog = Preferences(panel)
                dialog.reset_sounds.click()
                self.assertEqual([c.currentData() for c in dialog.tones], list(alerts.DEFAULT_TONES))
                dialog.reject()
                self.assertEqual(panel.tones, saved["tones"]+["flute", "pulse"])
                self.assertEqual(json.loads(ns["PREF"].read_text()), saved)
                dialog = Preferences(panel)
                dialog.reset_sounds.click()
                for lang in LANGUAGES:
                    dialog.language.setCurrentIndex(dialog.language.findData(lang))
                    for i, combo in enumerate(dialog.tones):
                        self.assertEqual(combo.count(), len(alerts.TONE_NAMES))
                        expected = alerts.DEFAULT_TONES[i]
                        self.assertEqual(combo.currentText(), translate(lang, alerts.TONE_NAMES[expected]))
                        dialog.previews[i].click()
                        panel.player.play.assert_called_with(expected, 74, preview=True)
                dialog.language.setCurrentIndex(dialog.language.findData("zh-CN"))
                dialog.commit()
                data = json.loads(ns["PREF"].read_text())
                self.assertEqual(data["tones"], list(alerts.DEFAULT_TONES))
                self.assertEqual(data["language"], "zh-CN")
                self.assertEqual(data["volume"], 74)
                self.assertEqual(data["visible"], NAMES)
                self.assertFalse(data["sync_reads"])
                app.processEvents()
