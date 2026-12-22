import sys, math, threading, html, logging
import re, time, json
from datetime import datetime
from PySide6.QtCore import Qt, QRect, QRectF, QPoint, QPointF, QTimer, QObject, Signal, QFileInfo, QSize
from PySide6.QtGui import QPainter, QFont, QColor, QPen, QIcon, QPixmap, QFontMetrics
from PySide6.QtWidgets import (QApplication, QWidget, QFileIconProvider, QSystemTrayIcon,
                              QMenu, QToolTip)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from feeds import Store, Note, NAMES, UUID, Claude, gpt, antigravity
import alerts, system
import agent_icons, struct
from desktop_feeds import (hermes, hermes_agent, hermes_in_use, HERMES_DB,
                           HERMES_ID, zcode, Kimi, sidebar_title)
import grok
from heads import Heads
from preferences import Preferences
from receipts import Receipts
from questions import Questions, PREFIX as QUESTION_PREFIX
from languages import APP_NAMES, language, translate
# Tests reach these three by name in this file.
from system import maintain_topmost, hermes_taskbar_icon, app_files as paths

DIR=system.data_dir()
DATA=DIR/'inbox.sqlite'
PREF=DIR/'settings.json'
COLORS=['#52ddba','#81baff','#ffa784','#baafff','#6eddf1','#f3c66d','#ff9ecb']
FG='#f1f4fb'
SUB='#a6b1c4'
MUTED='#919fb6'
WIDTH=378
TOP=56
RH=54
HEAD=44

def snapshot_icon(source):
    """Keep real pixels, not a lazy shell icon tied to a versioned EXE path."""
    if source.isNull():return QIcon()
    for size in (48,32,16):
        pix=source.pixmap(QSize(size,size),1.0)
        if pix.isNull():continue
        sample=pix.toImage().scaled(16,16,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        if not any(sample.pixelColor(x,y).alpha()>16 for y in range(16) for x in range(16)):
            continue
        owned=pix.copy()
        owned.setDevicePixelRatio(1.0)
        return QIcon(owned)
    return QIcon()


def saved_icon(path):
    return snapshot_icon(QIcon(str(path))) if path.is_file() else QIcon()

def valid_icon(path):
    return not saved_icon(path).isNull()

def uri_for(n):
    if n.app==5 and re.fullmatch(HERMES_ID,n.target):return 'hermes://open/'+n.target
    if n.app==6 and re.fullmatch(grok.BOT_ID,n.target):return 'grokbot://app/v1/agent?id='+n.target
    if n.app==0 and re.fullmatch(UUID,n.target):return 'codex://threads/'+n.target
    if n.app==2 and re.fullmatch('local_'+UUID,n.target):return 'claude://claude.ai/epitaxy/'+n.target

class Monitor(QObject):
    scanned=Signal(int,bool,str)
    result=Signal(str)
    def run(self):
        start=time.time()
        db=Store(DATA)
        receipts=Receipts()
        questions=Questions()
        sources=[gpt,antigravity,Claude().scan,zcode,Kimi().scan,hermes,grok.Grok().scan]
        previous=[None]*len(NAMES)
        while not self.stop.is_set():
            for a,source in enumerate(sources):
                changed=False
                error=''
                try:
                    changed=db.collect(a,source,start)
                    if self.sync_reads:
                        changed=receipts.sync(db,a) or changed
                except Exception as e:
                    error=type(e).__name__
                    if error!=previous[a]:logging.warning('Source %s: %s',a,error)
                if a==0:
                    try:
                        changed=questions.poll(db,self.sync_reads) or changed
                    except Exception as e:
                        logging.warning('GPT question check: %s',type(e).__name__)
                if changed or error!=previous[a]:self.scanned.emit(a,changed,error)
                previous[a]=error
            self.stop.wait(2.5)
        db.c.close()

    def jump(self,n):
        try:
            uri=uri_for(n)
            if uri:
                try:
                    system.open_uri(uri)
                    return
                except OSError:pass
            system.foreground(n.app)
            if not n.target:return
            # Only ZCode and Kimi have a sidebar title to select.
            title=sidebar_title(n)
            if title and system.select_conversation(NAMES[n.app],title):return
            if n.app==1 and re.fullmatch(UUID,n.target) and system.open_antigravity(n.target):return
            self.result.emit('已尝试打开应用，请按标题查找对话')
        except Exception:
            self.result.emit('未能定位对话，可右键复制标题')

def color(value,alpha=1):
    c=QColor(value)
    c.setAlphaF(max(0,min(1,alpha)))
    return c

def font(size,heavy=False):
    f=QFont(system.ui_font())
    f.setPixelSize(size)
    if heavy:f.setWeight(QFont.Weight.DemiBold)
    return f

def tray_icon(num):
    pix=QPixmap(64,64)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#192333'))
    p.drawRoundedRect(1,1,62,62,16,16)
    for i in range(3):
        p.setBrush(QColor(COLORS[i]))
        p.drawRoundedRect(13,15+i*13,38-i*6,7,3.5,3.5)
    if num:
        p.setBrush(QColor('#ff746f'))
        p.drawEllipse(42,0,22,22)
    p.end()
    return QIcon(pix)

class Panel(QWidget):
    def __init__(self,db,watch):
        # Use a Windows tool window so only the tray icon represents the panel.
        super().__init__(None,Qt.FramelessWindowHint|Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        # macOS hides tool windows while another app is active unless told otherwise.
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.db=db
        self.watch=watch
        self.started=time.time()
        self.player=alerts.Player(watch.result.emit)
        self.prefs={}
        if PREF.exists():
            try:self.prefs=json.loads(PREF.read_text('utf8'))
            except Exception:pass
        self.language=language(self.prefs.get('language'))
        self.sound,self.tones,self.volume=alerts.read_options(self.prefs)
        self.watch.sync_reads=self.prefs.get('sync_reads',True) is not False
        shown=self.prefs.get('visible',NAMES)
        prior=self.prefs.get('tones')
        # Settings saved before an app was supported hold fewer tones. Show that app if it is in use.
        if isinstance(shown,list) and shown and isinstance(prior,list):
            for app,in_use in ((5,lambda:hermes_in_use(HERMES_DB)),(6,grok.in_use)):
                if 5<=len(prior)<=app and NAMES[app] not in shown and in_use():shown=shown+[NAMES[app]]
        self.visible_ids=[a for a,name in enumerate(NAMES) if not isinstance(shown,list) or name in shown]
        self.pinned=self.prefs.get('pinned',True)
        self.compact=self.prefs.get('compact',False)
        self.rows=self.prefs.get('rows',3)
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.pinned)
        self.items=[db.items(a) for a in range(len(NAMES))]
        self.errors=['连接中']*len(NAMES)
        self.offsets=[0]*len(NAMES)
        self.first=0
        self.hits=[]
        self.hover=self.pressed=self.drag=None
        self.status=''
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.update)
        self.pin_check=QTimer(self)
        self.pin_check.timeout.connect(self.check_pin)
        self.fade=QTimer(self)
        self.fade.setSingleShot(True)
        self.fade.timeout.connect(lambda:self.notice(''))
        self.icons=[QIcon() for _ in NAMES]
        self.heads=Heads()
        self.icon_retry=QTimer(self)
        self.icon_retry.timeout.connect(self.load_missing_icons)
        self.load_missing_icons()
        self.tray=QSystemTrayIcon(self)
        self.setWindowIcon(tray_icon(0))
        self.tray.activated.connect(self.tray_clicked)
        self.menu=QMenu()
        self.show_action=self.menu.addAction('',self.restore)
        self.settings_action=self.menu.addAction('',self.preferences)
        self.quit_action=self.menu.addAction('',QApplication.quit)
        self.retranslate()
        self.tray.setContextMenu(self.menu)
        self.refresh()
        self.tray.show()
        self.resize_panel()
        screen=QApplication.primaryScreen().availableGeometry()
        pos=QPoint(*self.prefs.get('pos',[screen.right()-self.width()-20,screen.bottom()-self.height()-20]))
        if not QApplication.screenAt(pos+QPoint(40,20)):pos=screen.topLeft()+QPoint(40,40)
        self.move(pos)
        self.resize_panel()
        bounds=self.screen().availableGeometry()
        self.move(max(bounds.left(), min(pos.x(),bounds.right()-self.width()+1)),
                  max(bounds.top(), min(pos.y(),bounds.bottom()-self.height()+1)))
        watch.scanned.connect(self.scanned)
        watch.result.connect(self.notice)
    def load_missing_icons(self):
        files=None
        for i,icon in enumerate(self.icons):
            if not icon.isNull():continue
            target=DIR/'icons'/agent_icons.FILES[i]
            self.icons[i]=saved_icon(target)
            if not self.icons[i].isNull():continue
            legacy=DIR/'Hermes.ico'
            if i==5 and valid_icon(legacy):
                self.icons[i]=saved_icon(legacy)
                if not target.exists():
                    try:agent_icons.save_missing(target,legacy.read_bytes(),valid_icon)
                    except OSError:pass
                continue
            if files is None:files=paths()
            path=files[i]
            # An app is one file on Windows and a folder on macOS.
            if not path or not path.exists():continue
            if not target.exists():
                try:
                    agent_icons.save_missing(target,system.extract_icon(path),valid_icon,i==5)
                    self.icons[i]=saved_icon(target)
                except (OSError,IndexError,ValueError,struct.error):
                    logging.debug('Icon extraction unavailable for %s',target.name,exc_info=True)
            if self.icons[i].isNull():
                self.icons[i]=snapshot_icon(QFileIconProvider().icon(QFileInfo(str(path))))
        if any(icon.isNull() for icon in self.icons):
            self.icon_retry.start(30000)
        else:
            self.icon_retry.stop()
        self.update()
    def t(self,source,**values):
        return translate(self.language,source,**values)
    def title_for(self,n):
        return n.title or self.t('{app} 对话',app=NAMES[n.app])
    def retranslate(self):
        self.setWindowTitle(APP_NAMES[self.language])
        QApplication.setApplicationName(self.windowTitle())
        self.show_action.setText(self.t('显示Agent通知'))
        self.settings_action.setText(self.t('提醒设置')+'…')
        self.quit_action.setText(self.t('退出'))
        self.hover=None
        self.setToolTip('')
        QToolTip.hideText()
        self.refresh()
    def preferences(self):
        dialog=Preferences(self)
        dialog.exec()
        dialog.deleteLater()
    def save(self):
        tmp=PREF.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(pos=[self.x(),self.y()],compact=self.compact,
              pinned=self.pinned,rows=self.rows,sound=self.sound,tones=self.tones,
              visible=[NAMES[i] for i in self.visible_ids],volume=self.volume,
              sync_reads=self.watch.sync_reads,language=self.language)),encoding='utf8')
        for attempt in range(4):
            try:
                tmp.replace(PREF)
                break
            except PermissionError:
                if attempt == 3: raise
                time.sleep(.025)
    def resize_panel(self):
        count=len(self.visible_ids)
        available=self.screen().availableGeometry().height()-TOP-57
        # A small screen can't hold every group. The wheel then moves through them.
        self.shown=max(1,min(count,available//(HEAD+RH+6)))
        self.first=max(0,min(self.first,count-self.shown))
        capacity=(available//self.shown-HEAD-6)//RH
        self.display_rows=max(1,min(capacity,self.rows))
        self.block=HEAD+self.display_rows*RH+6
        self.setFixedSize(WIDTH,112 if self.compact or not count else TOP+self.shown*self.block+37)
    def layout_change(self,rows,persist=True):
        old=self.height()
        self.compact=not rows
        if rows:self.rows=rows
        self.resize_panel()
        bound=self.screen().availableGeometry()
        self.move(self.x(),max(bound.top(),min(bound.bottom()-self.height(),self.y()+old-self.height())))
        self.offsets=[0]*len(NAMES)
        if persist:self.save()
        self.update()
    def refresh(self):
        self.counts=[sum(int(n.unread) for n in col) for col in self.items]
        num=sum(self.counts[a] for a in self.visible_ids)
        self.tray.setIcon(tray_icon(num))
        self.tray.setToolTip(self.windowTitle()+' · '+(self.t('{n} 条未读',n=num) if num else self.t('没有未读')))
        self.clock.start(55 if num and self.isVisible() else 15000)
        self.update()
    def scanned(self,a,changed,error):
        if a==6 and (changed or error!=self.errors[a]):self.heads.refresh()
        self.errors[a]=error
        if changed:
            after=self.db.items(a)
            if self.sound and a in self.visible_ids and alerts.fresh_reply(self.items[a],after,self.started):
                self.player.play(self.tones[a],self.volume)
            if after and (not self.items[a] or self.items[a][0].key!=after[0].key):
                self.offsets[a]=0
            self.items[a]=after
        self.refresh()
    def notice(self,text):
        self.status=text
        if text:self.fade.start(6500)
        self.update()
    def tray_clicked(self,why):
        if why in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):self.restore()
    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.refresh()
    def closeEvent(self,event):
        event.ignore()
        self.hide()
        self.clock.start(15000)
    def check_pin(self):
        if (self.pinned and self.isVisible() and not self.isMinimized()
                and not QApplication.activePopupWidget() and not QApplication.activeModalWidget()):
            maintain_topmost(int(self.winId()))
    def hideEvent(self,event):
        self.pin_check.stop()
    def showEvent(self,event):
        system.panel_shown(int(self.winId()),self.pinned)
        self.refresh()
        if self.pinned:self.pin_check.start(1000)
    def mark(self,a,key=None):
        self.db.read(a,key)
        self.items[a]=self.db.items(a)
        self.refresh()
    def activate_item(self,a,n,whole=False):
        if n:self.mark(a,None if whole else n.key)
        else:n=Note(a,'','','','',0)
        threading.Thread(target=self.watch.jump,args=(n,),daemon=True).start()


    def paintEvent(self,event):
        p=QPainter(self)
        try:self.paint(p)
        finally:p.end()
    def paint(self,p):
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.hits=[]
        def box(x,y,w,h,c,r=8,alpha=1):
            p.setPen(Qt.NoPen)
            p.setBrush(color(c,alpha))
            p.drawRoundedRect(QRectF(x,y,w,h),r,r)
        def label(x,y,w,h,s,c=FG,size=13,b=False,align=Qt.AlignLeft,alpha=1):
            f=font(size,b)
            p.setFont(f)
            p.setPen(color(c,alpha))
            p.drawText(QRect(x,y,w,h),align|Qt.AlignVCenter,QFontMetrics(f).elidedText(s,Qt.ElideRight,w))
        def hit(x,y,w,h,what,tip=''):
            self.hits.append((QRect(x,y,w,h),what,tip))
            return what==self.hover
        def line(x,y,xx,yy,c=SUB):
            p.setPen(QPen(color(c),1.55,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(x,y),QPointF(xx,yy))
        w,h=self.width(),self.height()
        box(0,0,w,h,'#394557',17)
        box(1,1,w-2,h-2,'#111823',16)
        for i,c in enumerate(COLORS[:3]):box(19,19+7*i,21-i*4,4,c,2)
        t=self.t
        title=t('Agent通知')
        title_size=15 if self.language=='de' else 17
        title_w=QFontMetrics(font(title_size,True)).horizontalAdvance(title)+2
        label(49,8,title_w,38,title,FG,title_size,True)
        total=sum(self.counts[a] for a in self.visible_ids)
        if total:
            left=49+title_w+8
            badge=t('{n} 未读',n=total)
            size=12 if QFontMetrics(font(12,True)).horizontalAdvance(badge)<=235-left else 11
            if QFontMetrics(font(size,True)).horizontalAdvance(badge)>235-left:
                badge=str(total)
            label(left,10,235-left,36,badge,COLORS[0],size,True)
        for i,(key,tip) in enumerate([('pin','取消置顶' if self.pinned else '置顶'),('fold','展开' if self.compact else '折叠'),('more','显示设置与退出'),('hide','隐藏到系统托盘')]):
            x=250+i*31
            tooltip=t(tip)
            if key=='hide':
                tooltip+='\n'+t('从 ∧ 拖出图标即可常显。重新打开程序也能找回面板。')
            if hit(x-13,12,28,31,key,tooltip):box(x-13,12,28,31,'#2c394b')
            if i==0:
                c=COLORS[0] if self.pinned else SUB
                for a,b,d,e in [(-4,-6,4,-6),(-3,-6,-3,0),(3,-6,3,0),(-3,0,-6,3),(3,0,6,3),(-6,3,6,3),(0,3,0,8)]:
                    line(x+a,27+b,x+d,27+e,c)
            elif i==1:
                d=3 if self.compact else -3
                line(x-5,27-d,x,27+d)
                line(x,27+d,x+5,27-d)
            elif i==2:
                for dx in [-5,0,5]:box(x+dx-1,26,3,3,SUB,1.5)
            else:
                line(x-5,22,x+5,32)
                line(x-5,32,x+5,22)
        blink=(math.sin(time.monotonic()*3.7)+1)/2
        count=len(self.visible_ids)
        if not count:
            hot=hit(12,52,w-24,46,'settings',t('选择要显示的应用'))
            box(12,52,w-24,46,'#283749' if hot else '#1b2432')
            label(15,52,w-30,46,t('所有应用已隐藏  ·  点击选择要显示的应用'),COLORS[0],13,True,Qt.AlignCenter)
            return
        # An even total leaves the same margin on both sides for any number of apps.
        pitch=(w-18)//count
        pitch-=pitch*count%2
        left=(w-(pitch*count-6))//2
        groups=self.visible_ids if self.compact else self.visible_ids[self.first:self.first+self.shown]
        for slot,a in enumerate(groups):
            items=self.items[a]
            c=COLORS[a]
            unread=self.counts[a]
            x=left+slot*pitch if self.compact else 10
            y=TOP+slot*self.block if not self.compact else TOP-4
            width=pitch-6 if self.compact else w-20
            height=48 if self.compact else HEAD
            tip=NAMES[a]+' · '+(t('{n} 条未读',n=unread)+' · ' if unread else '')+t('打开最新通知并将本组标为已读')
            hot=hit(x,y,width,height,('agent',a),tip)
            box(x,y,width,height if self.compact else self.block-6,'#1b2432',11)
            if hot:box(x,y,width,height,'#283749',10)
            if unread:box(x,y,width,height,c,10,.045+.095*blink)
            size=34 if self.compact else 26
            # Kimi's artwork occupies about 80% of its transparent icon canvas.
            if a==4 and not self.icons[a].isNull():size=42 if self.compact else 32
            ix=x+(width-size)//2 if self.compact else x+24-size//2
            iy=y+(height-size)//2
            p.setOpacity(.45+.55*blink if unread else 1)
            if not self.icons[a].isNull():
                if a==0:box(ix,iy,size,size,'#f5f8fa',size*.30)
                self.icons[a].paint(p,QRect(ix,iy,size,size))
            else:
                box(ix,iy,size,size,c,9)
                for j in range(3):box(ix+size/2-8+j*6,iy+size/2-2,4,4,'#122031',2)
            p.setOpacity(1)
            if self.compact:
                if unread:
                    box(x+width-13,y+3,11,11,'#111823',5.5)
                    box(x+width-11,y+5,7,7,c,3.5)
                continue
            label(x+47,y,180,HEAD,NAMES[a],FG,15,True)
            if self.errors[a]:
                label(w-155,y,126,HEAD,t('连接中' if self.errors[a]=='连接中' else '读取异常'),'#ffae80',12,False,Qt.AlignRight)
            elif unread:
                badge=t('{n} 未读',n=unread)
                bw=max(69,QFontMetrics(font(12,True)).horizontalAdvance(badge)+20)
                box(w-26-bw,y+11,bw,22,c,11,.12+.12*blink)
                label(w-26-bw,y+11,bw,22,badge,c,12,True,Qt.AlignCenter)
            elif items:
                label(w-152,y,124,HEAD,t('已读   ·   {n} 条',n=len(items)),MUTED,11,False,Qt.AlignRight)
            else:label(w-98,y,68,HEAD,t('监听中'),c,11,False,Qt.AlignRight)
            if not items:
                label(20,y+HEAD,w-40,self.display_rows*RH,t('等待下一条回答' if not self.errors[a] else '等待连接本地记录'),MUTED,13,False,Qt.AlignCenter)
            off=self.offsets[a]
            if len(items)>self.display_rows:
                area=self.display_rows*RH-12
                thumb=max(12,area*self.display_rows/len(items))
                box(w-15,y+HEAD+6+(area-thumb)*off/(len(items)-self.display_rows),2,thumb,'#53617a',1)
            for j,n in enumerate(items[off:off+self.display_rows]):
                yy=y+HEAD+j*RH
                dt=datetime.fromtimestamp(n.at)
                older='%d.%m. %H:%M' if self.language=='de' else '%m/%d %H:%M'
                date=dt.strftime('%H:%M' if dt.date()==datetime.now().date() else older)
                title=self.title_for(n)
                if a==0 and n.key.startswith(QUESTION_PREFIX):
                    title=t('请选择')+' · '+title
                elif a==5 and (agent:=hermes_agent(n.target)):
                    title=agent+' · '+title
                body=n.body or t('已完成回答')
                tip=html.escape(title)+'<br>'+html.escape(body)+'<br>'+dt.strftime('%Y-%m-%d %H:%M')+' · '+t('右键显示操作')
                selected=hit(16,yy,w-32,RH,('row',a,n.key),'<div style="width:300px">'+tip+'</div>')
                if n.unread:box(16,yy,w-32,RH-2,c,7,.045+.13*blink)
                elif j or not selected:box(26,yy,w-53,1,'#2b3545',0)
                if selected:box(16,yy,w-32,RH-2,'#e2edff',7,.075)
                # Every Grok row shows which bot wrote it. The unread dot then sits on its head.
                indent=32 if a==6 else 0
                if indent:self.heads.draw(p,QRect(23,yy+10,32,32),n.target)
                if n.unread and indent:
                    box(47,yy+7,11,11,'#111823',5.5)
                    box(49,yy+9,7,7,c,3.5)
                elif n.unread:box(23,yy+12,6,6,c,3,.45+.55*blink)
                alpha=.68+.32*blink if n.unread else 1
                label(35+indent,yy+3,(260 if len(date)==5 else 225)-indent,23,title,c if n.unread else '#e2e8f2',13,True,alpha=alpha)
                label(w-113,yy+4,83,21,date,MUTED,11,False,Qt.AlignRight)
                label(35+indent,yy+24,w-65-indent,22,body,FG if n.unread else SUB,12,alpha=alpha)
        if not self.compact:
            if count>self.shown:
                # Green while a group out of sight has something unread.
                away=any(self.counts[a] for a in self.visible_ids if a not in groups)
                area=self.shown*self.block-6
                box(w-6,TOP+area*self.first/count,3,area*self.shown/count,COLORS[0] if away else '#53617a',1.5)
            online=sum(not self.errors[i] for i in self.visible_ids)
            box(19,h-22,7,7,'#51d8ad' if online==count else '#ffad7c',3.5)
            label(34,h-32,w-45,27,t(self.status) if self.status else t('本地监听')+'  '+str(online)+'/'+str(count),SUB,11)
            if not self.status:label(123,h-32,w-142,27,t('滚动查看历史   ·   右键操作'),MUTED,11,False,Qt.AlignRight)
    def at(self,pos):
        return next(((key,tip) for rect,key,tip in self.hits if rect.contains(pos)),(None,''))
    def wheelEvent(self,e):
        # A touchpad also reports sideways movement and the start and end of a gesture.
        turn=e.angleDelta().y() or e.pixelDelta().y()
        if self.compact or not turn:return
        slot,inside=divmod(e.position().toPoint().y()-TOP,self.block)
        if slot not in range(min(self.shown,len(self.visible_ids))):return
        a=self.visible_ids[self.first+slot]
        step=-1 if turn>0 else 1
        hidden=len(self.visible_ids)-self.shown
        offset=max(0,min(len(self.items[a])-self.display_rows,self.offsets[a]+step))
        # Over a title, or at the end of a group's replies, the wheel moves through the groups.
        if hidden>0 and (inside<HEAD or offset==self.offsets[a]):
            self.first=max(0,min(hidden,self.first+step))
        else:self.offsets[a]=offset
        QToolTip.hideText()
        self.hover=None
        self.update()
    def leaveEvent(self,e):
        self.hover=None
        self.update()
    def mouseMoveEvent(self,e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint()-self.drag)
            return
        key,tip=self.at(e.position().toPoint())
        if key!=self.hover:
            self.hover=key
            self.setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self.setToolTip(tip)
            self.update()
    def mousePressEvent(self,e):
        key,_=self.at(e.position().toPoint())
        if e.button()==Qt.RightButton:
            self.popup(key,e.globalPosition().toPoint())
        elif e.button()==Qt.LeftButton:
            self.pressed=key
            if not key:self.drag=e.globalPosition().toPoint()-self.pos()
    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        if self.drag is not None:
            self.drag=None
            self.save()
        key,_=self.at(e.position().toPoint())
        pressed=self.pressed
        self.pressed=None
        if not key or key!=pressed:return
        if key=='hide':self.close()
        elif key=='fold':self.layout_change(self.rows if self.compact else 0)
        elif key=='pin':
            self.pinned=not self.pinned
            self.setWindowFlag(Qt.WindowStaysOnTopHint,self.pinned)
            self.show()
            self.save()
        elif key=='settings':self.preferences()
        elif key=='more':self.popup(key,e.globalPosition().toPoint())
        else:
            a=key[1]
            items=self.items[a]
            if key[0]=='row':
                n=next((r for r in items if r.key==key[2]),None)
                if n:self.activate_item(a,n)
            else:self.activate_item(a,next((r for r in items if r.unread),items[0] if items else None),True)
    def popup(self,key,point):
        menu=QMenu(self)
        if isinstance(key,tuple):
            a=key[1]
            if key[0]=='row':
                n=next((r for r in self.items[a] if r.key==key[2]),None)
                if n:
                    menu.addAction(self.t('仅标为已读'),lambda:self.mark(a,n.key))
                    menu.addAction(self.t('复制对话标题'),lambda:QApplication.clipboard().setText(self.title_for(n)))
                    if a==2 and re.fullmatch(UUID,n.target):
                        menu.addAction(self.t('复制终端恢复命令'),lambda:QApplication.clipboard().setText('claude --resume '+n.target))
            menu.addAction(self.t('{app} 全部已读',app=NAMES[a]),lambda:self.mark(a))
            menu.addSeparator()
        menu.addAction(self.t('提醒设置')+'…',self.preferences)
        menu.addSeparator()
        for count in (1,2,3,5):
            act=menu.addAction(self.t('每组显示 1 条' if count==1 else '每组显示 {n} 条',n=count))
            act.setCheckable(True)
            act.setChecked(count==self.rows and not self.compact)
            act.triggered.connect(lambda checked=False,k=count:self.layout_change(k))
        menu.addSeparator()
        menu.addAction(self.t('隐藏到系统托盘'),self.close)
        menu.addAction(self.t('退出Agent通知'),QApplication.quit)
        menu.exec(point)
        menu.deleteLater()


def main():
    DIR.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=DIR/'events.log',level=logging.WARNING,format='%(asctime)s %(message)s')
    def report(t,v,tb):logging.error('UI error',exc_info=(t,v,tb))
    sys.excepthook=report
    app=QApplication(sys.argv)
    app.setApplicationName('Agent Inbox')
    app.setQuitOnLastWindowClosed(False)
    system.app_started()
    app.setStyleSheet("""
    QMenu,QToolTip {background:#1c2737;color:#edf1fb;border:1px solid #38495e;padding:6px;font:13px 'UI_FONT'}
    QMenu::item {padding:7px 22px}
    QMenu::item:selected {background:#354765;border-radius:4px}
    QMenu::separator {height:1px;background:#38495e;margin:4px}
    """.replace('UI_FONT',system.ui_font()))
    name='AgentInbox-v1-'+system.user()
    client=QLocalSocket()
    client.connectToServer(name)
    if client.waitForConnected(400):
        client.disconnectFromServer()
        return
    server=QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(name):return
    db=Store(DATA)
    watcher=Monitor()
    watcher.stop=threading.Event()
    panel=Panel(db,watcher)
    try:icon_path=agent_icons.custom_hermes(DIR,valid_icon)
    except OSError:icon_path=None
    if icon_path:
        try:
            hermes_icon=system.hermes_window_icon(icon_path)
            if hermes_icon:
                icon_timer=QTimer(panel)
                icon_timer.timeout.connect(hermes_icon.sync)
                icon_timer.start(2500)
                app.aboutToQuit.connect(lambda:hermes_icon.sync(restore=True))
        except OSError:
            logging.warning('Cannot load custom Hermes icon')
    def bring_back():
        conn=server.nextPendingConnection()
        if conn:conn.deleteLater()
        panel.restore()
    server.newConnection.connect(bring_back)
    panel.show()
    thread=threading.Thread(target=watcher.run,daemon=True)
    thread.start()
    app.exec()
    watcher.stop.set()
    thread.join(1.5)
    panel.save()
    panel.tray.hide()
    db.c.close()
    server.close()

if __name__=='__main__':main()
