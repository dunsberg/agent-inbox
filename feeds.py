"""Local, read-only sources for the three inboxes."""
from pathlib import Path
from datetime import datetime
from contextlib import closing
from dataclasses import dataclass
import json, sqlite3, re, time
import system

HOME = Path.home()
CODEX = HOME / '.codex'
AG = HOME / '.gemini/antigravity/conversation_summaries.db'
CLAUDE = HOME / '.claude/projects'
DESKTOP = system.client_data() / 'Claude/claude-code-sessions'
NAMES = ['GPT','Antigravity','Claude Code','ZCode','Kimi','Hermes','Grok']
UUID = r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}'

def clean(s, n=220):
    s = ' '.join((s or '').split())
    s = re.sub(r'!?\[([^\]]{1,120})\]\([^)]+\)',r'\1',s)
    return s.replace('**','').replace(chr(96),'').lstrip('# >-')[:n]

def stamp(s):
    return datetime.fromisoformat(s).timestamp()

def db(path):
    return closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.5))

@dataclass(frozen=True)
class Note:
    app:int
    key:str
    target:str
    title:str
    body:str
    at:float
    unread:bool=False

@dataclass(frozen=True)
class ShardState:
    shard:str
    retry_since:float|None=None
    remove:bool=False

def gpt(since):
    with db(CODEX/'thread_history_1.sqlite') as h, db(CODEX/'state_5.sqlite') as s:
        recent = h.execute("""select thread_id,turn_id,final_agent_item_id,completed_at
             from thread_turns where status='completed' and final_agent_item_id is not null
             and completed_at>=? order by completed_at desc""",(int(since),))
        for tid,turn,item,ts in recent:
            row=s.execute("""select coalesce(nullif(name,''),substr(title,1,96))
                 from threads where id=? and archived=0 and source not like '{%'""",(tid,)).fetchone()
            if not row: continue
            answer=h.execute("""select item_json from thread_items
                  where thread_id=? and turn_id=? and item_id=?""",(tid,turn,item)).fetchone()
            if not answer: continue
            data=json.loads(answer[0])
            if data.get('phase')=='commentary': continue
            yield Note(0,'g:'+turn,tid,clean(row[0],96),clean(data.get('text')),ts)

def antigravity(since):
    with db(AG) as c:
        rows=c.execute("""select conversation_id,title,last_modified_time,last_user_input_step_index,
               step_count,last_user_input_time from conversation_summaries
               where status='CASCADE_RUN_STATUS_IDLE' and not_fully_idle=0 and killed=0
               and nesting_depth=0 order by last_modified_time desc""")
        for tid,title,modified,user,count,user_time in rows:
            ts=stamp(modified)
            if ts<since: continue
            last=c.execute("""select agent_step_byte_offsets,agent_body from conversations_fts
                  where conversation_id=? order by chunk_index desc limit 1""",(tid,)).fetchone()
            if not last or not last[0] or not last[1]: continue
            offsets=json.loads(last[0])
            if not offsets: continue
            step,start=offsets[-1]
            if step<=user or step<count-1: continue
            body=clean(last[1].encode('utf8')[start:].decode('utf8','ignore'))
            if body:
                turn=user_time if user>=0 else str(step)
                yield Note(1,'a:'+tid+':'+turn,tid,clean(title,96),body,ts)

def _inherited_claude_session(sid):
    for path in CLAUDE.glob('*/'+sid+'.jsonl'):
        with path.open('rb') as f:
            for line in f:
                if b'"entrypoint"' not in line and b'entrypointInherited' not in line: continue
                try: return json.loads(line).get('entrypointInherited') is True
                except (ValueError,AttributeError): continue
    return False

def _desktop_claude_sessions():
    listed=set()
    for path in DESKTOP.glob('*/*/local_*.json'):
        try: listed.add(json.loads(path.read_bytes())['cliSessionId'])
        except (ValueError,KeyError,TypeError,OSError): continue
    return listed

def _stale_claude_targets(targets):
    stale=set()
    for sid in targets:
        if not re.fullmatch(UUID,sid): continue
        try:
            if _inherited_claude_session(sid): stale.add(sid)
        except OSError: continue
    return stale-_desktop_claude_sessions() if stale else stale

class Claude:
    def __init__(self):
        self.meta={}
        self.cached={}
        self.offset={}
        self.pending={}
    def scan(self,since):
        if not CLAUDE.is_dir(): raise FileNotFoundError()
        for path in DESKTOP.glob('*/*/local_*.json'):
            try:
                m=path.stat().st_mtime_ns
                if self.cached.get(path)==m: continue
                d=json.loads(path.read_bytes())
                self.meta[d['cliSessionId']]=(d['sessionId'],clean(d.get('title'),96))
                self.cached[path]=m
            except (ValueError,KeyError,OSError): continue
        paths=[]
        for path in CLAUDE.glob('*/*.jsonl'):
            if not re.fullmatch(UUID,path.stem): continue
            try: st=path.stat()
            except OSError: continue
            if st.st_mtime>=since: paths.append((st.st_mtime,st.st_size,path))
        for _,size,path in sorted(paths,reverse=True):
            offset=self.offset.get(path)
            if offset==size: continue
            if offset is None or offset>size: offset=max(0,size-524288)
            with path.open('rb') as f:
                f.seek(offset)
                while line:=f.readline():
                    if not line.endswith(b'\n'): break
                    offset=f.tell()
                    if b'"assistant"' not in line or b'end_turn' not in line: continue
                    try: d=json.loads(line)
                    except ValueError: continue
                    msg=d.get('message') or {}
                    if d.get('type')!='assistant' or d.get('isSidechain') or msg.get('stop_reason')!='end_turn': continue
                    body=clean(' '.join(a['text'] for a in msg.get('content',[]) if a.get('type')=='text'))
                    if not body or not d.get('timestamp'): continue
                    at=stamp(d['timestamp'])
                    if at<since:continue
                    sid=path.stem
                    key='c:'+sid+':'+(msg.get('id') or d['uuid'])
                    self.pending[key]=(sid,body,at,d.get('entrypoint')=='claude-desktop',
                                       Path(d.get('cwd') or '').name,d.get('entrypointInherited') is True)
                self.offset[path]=offset
        for key,(sid,body,at,desktop,folder,inherited) in list(self.pending.items()):
            if desktop and sid not in self.meta and time.time()-at<8: continue
            if inherited and sid not in self.meta:
                del self.pending[key]
                continue
            link,title=self.meta.get(sid,(sid,''))
            yield Note(2,key,link,title or folder,body,at)
            del self.pending[key]
    scan.prune=_stale_claude_targets

class Store:
    def __init__(self,path):
        self.pruned=set()
        self.c=sqlite3.connect(path,timeout=4)
        self.c.execute("""create table if not exists notes
            (app integer,k text primary key,target text,title text,body text,at real,unread integer)""")
        self.c.execute("create table if not exists sync(app integer primary key, last real, born real)")
        self.c.execute("""create table if not exists shards
            (app integer,shard text,retry_since real,primary key(app,shard))""")
    def items(self,app):
        return [Note(*r) for r in self.c.execute("select * from notes where app=? order by at desc,rowid desc",(app,))]
    def read(self,app,key=None):
        with self.c:
            self.c.execute("update notes set unread=0 where app=? and (? is null or k=?)",(app,key,key))
    def _prune(self,app,prune):
        if prune is None or app in self.pruned: return ()
        targets=[t for t, in self.c.execute("select distinct target from notes where app=?",(app,))]
        self.pruned.add(app)
        return prune(targets) if targets else ()
    def collect(self,app,reader,start):
        now=time.time()
        row=self.c.execute("select last,born from sync where app=?",(app,)).fetchone()
        born=row[1] if row else start
        since=row[0]-120 if row else start-86400*7
        shards=(dict(self.c.execute("select shard,retry_since from shards where app=?",(app,)))
                if getattr(reader,'sharded',False) else None)
        raw=list(reader(since) if shards is None else reader(since,shards))
        updates=[item for item in raw if isinstance(item,ShardState)]
        entries=sorted((item for item in raw if not isinstance(item,ShardState)),key=lambda n:n.at,reverse=True)
        if not row:
            entries=[n for n in entries if n.at>=born]+[n for n in entries if n.at<born][:3]
        changed=False
        stale=self._prune(app,getattr(reader,'prune',None))
        with self.c:
            for target in stale:
                changed|=self.c.execute("delete from notes where app=? and target=?",(app,target)).rowcount>0
            for n in entries:
                cur=self.c.execute("insert or ignore into notes values(?,?,?,?,?,?,?)",
                  (app,n.key,n.target,n.title,n.body,n.at,int(n.at>=born)))
                changed|=cur.rowcount>0
            if changed:
                self.c.execute("""delete from notes where app=? and unread=0 and k not in
                    (select k from notes where app=? order by at desc limit 100) and at<?""",(app,app,now-120))
            if not row or now-row[0]>45 or changed:
                self.c.execute("insert or replace into sync values(?,?,?)",(app,now,born))
            if shards is not None:
                for u in updates:
                    if u.remove:
                        self.c.execute("delete from shards where app=? and shard=?",(app,u.shard))
                    else:
                        self.c.execute("insert or replace into shards values(?,?,?)",(app,u.shard,u.retry_since))
        return changed
