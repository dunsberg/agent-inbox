"""Interface strings only. Never translate a user's titles or replies."""
LANGUAGES = {"en": "English", "zh-CN": "简体中文", "de": "Deutsch"}
APP_NAMES = {"en": "Agent Inbox", "zh-CN": "Agent通知", "de": "Agent Inbox"}
DEFAULT = "en"

# Simplified Chinese source -> English, German
TEXT = {
    "Agent通知": ("Agent Inbox", "Posteingang"),
    "语言": ("Language", "Sprache"),
    "提醒设置": ("Notification settings", "Benachrichtigungen"),
    "显示Agent通知": ("Show Agent Inbox", "Agent Inbox anzeigen"),
    "退出": ("Quit", "Beenden"),
    "退出Agent通知": ("Quit Agent Inbox", "Agent Inbox beenden"),
    "取消置顶": ("Stop keeping on top", "Nicht mehr im Vordergrund halten"),
    "置顶": ("Keep on top", "Im Vordergrund halten"),
    "展开": ("Expand", "Ausklappen"),
    "折叠": ("Collapse", "Einklappen"),
    "显示设置与退出": ("Settings and more", "Einstellungen und mehr"),
    "隐藏到系统托盘": ("Hide in system tray", "In den Infobereich minimieren"),
    "从 ∧ 拖出图标即可常显。重新打开程序也能找回面板。": (
        "Drag the icon out of ∧ to keep it visible. Reopen the app to restore the panel.",
        "Ziehe das Symbol aus ∧ auf die Taskleiste. Öffne die App erneut, um das Fenster anzuzeigen."),
    "选择要显示的应用": ("Choose visible apps", "Sichtbare Apps auswählen"),
    "所有应用已隐藏  ·  点击选择要显示的应用": (
        "All apps hidden  ·  Choose apps", "Alle Apps ausgeblendet  ·  Apps auswählen"),
    "打开最新通知并将本组标为已读": (
        "Open the latest notification and mark this group as read",
        "Neueste Nachricht öffnen und alle in dieser Gruppe als gelesen markieren"),
    "{n} 条未读": ("{n} unread", "{n} ungelesen"),
    "{n} 未读": ("{n} unread", "{n} ungelesen"),
    "没有未读": ("All caught up", "Alles gelesen"),
    "已读   ·   {n} 条": ("{n} read", "{n} gelesen"),
    "连接中": ("Connecting…", "Verbinde…"),
    "读取异常": ("Read error", "Lesefehler"),
    "监听中": ("Listening", "Aktiv"),
    "等待下一条回答": ("Waiting for a reply", "Warte auf Antwort"),
    "等待连接本地记录": ("Waiting for local data", "Warte auf lokale Daten"),
    "右键显示操作": ("Right-click for options", "Rechtsklick für Optionen"),
    "本地监听": ("Local", "Lokal"),
    "滚动查看历史   ·   右键操作": (
        "Scroll for history  ·  Right-click for options",
        "Verlauf per Mausrad  ·  Menü per Rechtsklick"),
    "仅标为已读": ("Mark as read", "Als gelesen markieren"),
    "复制对话标题": ("Copy conversation title", "Gesprächstitel kopieren"),
    "复制终端恢复命令": ("Copy terminal resume command", "Terminalbefehl zum Fortsetzen kopieren"),
    "{app} 全部已读": ("Mark all in {app} as read", "Alle in {app} als gelesen markieren"),
    "每组显示 1 条": ("1 reply per group", "1 Antwort pro Gruppe"),
    "每组显示 {n} 条": ("{n} replies per group", "{n} Antworten pro Gruppe"),
    "已尝试打开应用，请按标题查找对话": (
        "Find the conversation by title in the app.", "Bitte in der App nach dem Gesprächstitel suchen."),
    "未能定位对话，可右键复制标题": (
        "Chat not found. Right-click to copy the title.", "Chat fehlt. Titel per Rechtsklick kopieren."),
    "登录 Windows 后自动启动": ("Start when I sign in to Windows", "Bei der Windows-Anmeldung starten"),
    "仅对当前账户生效。移动程序后请重新设置。": (
        "This account only. Save again if you move the app.",
        "Nur für dieses Konto. Nach dem Verschieben erneut speichern."),
    "已设为从其他位置启动，保存后将改用此版本。": (
        "Saving will replace the previous startup path.",
        "Beim Speichern wird der bisherige Startpfad ersetzt."),
    "无法读取当前账户的启动项。": (
        "Could not read startup settings.", "Autostart-Einstellungen sind nicht lesbar."),
    "在原应用查看对话后，自动标为已读": (
        "Mark as read when viewed in the original app",
        "Beim Öffnen in der jeweiligen App als gelesen markieren"),
    "新回复提示音": ("Play a sound for new replies", "Ton bei neuen Antworten"),
    "勾选要显示的应用。隐藏后保留历史，不响铃也不计入未读。": (
        "Choose which apps to show. Hidden apps keep their history without sounds or unread counts.",
        "Sichtbare Apps auswählen. Ausgeblendete Apps behalten ihren Verlauf, ohne Ton und ohne Zähler."),
    "试听": ("Preview", "Anhören"),
    "提示音量": ("Volume", "Lautstärke"),
    "木鱼双击": ("Wooden taps", "Holzklopfen"),
    "水滴上滑": ("Rising drop", "Wassertropfen"),
    "三拍拨弦": ("Plucked strings", "Gezupfte Saiten"),
    "低音鼓点": ("Low drum", "Tiefe Trommel"),
    "玻璃风铃": ("Glass chime", "Glaswindspiel"),
    "恢复默认音效": ("Reset sounds", "Standardtöne"),
    "双音短笛": ("Flute duo", "Zwei Flötentöne"),
    "电子脉冲": ("Electronic pulse", "Elektronischer Impuls"),
    "静音": ("Mute", "Stumm"),
    "取消": ("Cancel", "Abbrechen"),
    "保存": ("Save", "Speichern"),
    "无法保存设置，请检查目录和登录启动项权限。": (
        "Check folder and startup permissions, then save again.",
        "Bitte Ordner- und Autostartberechtigungen prüfen und erneut speichern."),
    "请将程序放到较短的路径后重试。": (
        "Move the app to a shorter path and try again.",
        "Bitte einen kürzeren Pfad für die App wählen und erneut versuchen."),
    "无法播放提示音，请检查音频输出设备": (
        "Sound unavailable. Check your audio device.", "Kein Ton. Bitte das Audiogerät prüfen."),
    "{app} 对话": ("{app} chat", "{app}-Chat"),
    "已完成回答": ("Reply complete", "Antwort fertig"),
    "请选择": ("Choose an option", "Bitte auswählen"),
}


def language(value):
    return value if isinstance(value, str) and value in LANGUAGES else DEFAULT


def translate(lang, source, **values):
    if source in TEXT and lang in ("en", "de"):
        source = TEXT[source][0 if lang == "en" else 1]
    return source.format(**values) if values else source
