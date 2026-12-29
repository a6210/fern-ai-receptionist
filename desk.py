import os,json,sqlite3,secrets,hmac,hashlib,base64,re,urllib.request
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from html import escape
from pathlib import Path
os.chdir(Path(__file__).parent)
env=os.environ.get
demo=not env('CLINICS')
clinics=json.loads(env('CLINICS','{}')) or {k:dict(name=n,zone='America/New_York',address=a,staff='',urgent='',number='',key='') for k,n,a in [('oak','Oak & Pine Veterinary','18 Oak Lane'),('bay','Bay Animal Care','42 Harbor Road')]}
if not demo:
 assert all(len(c['key'])>=32 and all(re.fullmatch(r'\+[1-9]\d{7,14}',c[f]) for f in ['staff','urgent','number']) for c in clinics.values())
 assert len(set(c['key'] for c in clinics.values()))==len(set(c['number'] for c in clinics.values()))==len(clinics)
 assert env('BASE','').startswith('https://') and env('TWILIO_TOKEN')
dbfile=env('DB','sample.sqlite' if demo else 'clinic.sqlite')
def connect():
 d=sqlite3.connect(dbfile)
 d.row_factory=sqlite3.Row
 return d
def slots(c):
 now=datetime.now(ZoneInfo(c['zone']))
 for i in range(15):
  day=now+timedelta(days=i)
  if day.weekday()<5:
   for h in range(9,17):
    t=day.replace(hour=h,minute=0,second=0,microsecond=0)
    if t>now: yield t.strftime('%Y-%m-%d %H:%M')
def label(t):return datetime.fromisoformat(t).strftime('%A %B %d at %I %p')
def setup():
 with connect() as d:
  d.executescript("""create table if not exists streams(id primary key,k,phone,token,created,route);
  create table if not exists visits(k,slot,pet,owner,phone,reason,primary key(k,slot));
  create table if not exists sessions(k,id,data,primary key(k,id));
  create table if not exists calls(id integer primary key,k,stamp,phone,status,detail);
  create table if not exists replies(k,id,step,xml,primary key(k,id,step));""")
  if demo:
   for k,c in clinics.items():
    if not d.execute('select 1 from calls where k=?',(k,)).fetchone():
     for i,(p,o,r) in enumerate([('Milo','Alex Lee','Vaccination'),('Luna','Sam Patel','Wellness'),('Pepper','Jo Chen','Wellness')]):
      d.execute('insert into visits values(?,?,?,?,?,?)',(k,list(slots(c))[i*2],p,o,'202555010'+str(i),r))
     log(d,k,'2025550100','Booked','Milo · Vaccination')
     log(d,k,'2025550102','Callback','Change appointment for Pepper')
def log(d,k,phone,status,detail):
 d.execute('insert into calls(k,stamp,phone,status,detail) values(?,?,?,?,?)',(k,datetime.now(ZoneInfo(clinics[k]['zone'])).strftime('%b %d · %H:%M'),phone,status,detail))
def free(d,k):
 taken={r[0] for r in d.execute('select slot from visits where k=?',(k,))}
 return [t for t in slots(clinics[k]) if t not in taken]
def classify(x):
 if env('ENABLE_AI')=='1':
  try:
   payload=dict(model='gpt-4o-mini',messages=[dict(role='system',content='Return only one word. For explicit routine vaccination return vaccine, routine wellness check return wellness, business hours return hours, directions return address. For any symptoms, possible danger or medical advice return urgent. Otherwise return staff.'),dict(role='user',content=x)])
   req=urllib.request.Request('https://api.openai.com/v1/chat/completions',json.dumps(payload).encode(),{'Authorization':'Bearer '+env('OPENAI_API_KEY'),'Content-Type':'application/json'})
   return json.load(urllib.request.urlopen(req,timeout=4))['choices'][0]['message']['content'].strip().lower()
  except Exception:return 'staff'
 if re.search('vaccin|shots',x):return 'vaccine'
 if re.search('wellness|check.?up|routine',x):return 'wellness'
 if re.search('hours|open|close',x):return 'hours'
 if re.search('address|located|direction',x):return 'address'
 return 'staff'
def talk(d,k,s,msg,phone):
 c=clinics[k]; x=msg.lower().strip(' .!?'); stage=s.get('stage','start')
 def finish(status,reply,target=''):
  log(d,k,s.get('phone',phone),status,msg if status!='Booked' else s['pet']+' · '+s['reason'])
  s.clear()
  return reply,target,True
 def urgent():return finish('Urgent','Please contact an emergency veterinary hospital immediately. Do not wait for a callback.',c['urgent'])
 def staff():return finish('Callback','Please speak with the clinic team. For emergencies contact an emergency veterinary hospital immediately.',c['staff'])
 def ask(stage,q):
  s['stage']=stage
  return q,'',False
 def offer():
  a=free(d,k)[:2]
  if not a:return staff()
  s['options']=a
  return ask('time','Choose '+', or '.join(str(i+1)+' for '+label(t) for i,t in enumerate(a))+'. Or say staff.')
 if re.search('emergen|urgent|breath|bleed|poison|seiz|collaps|chok|hit by|vomit|sick|pain|swallow|dying|unconscious|cannot pee|ate |injur',x):return urgent()
 if re.search(r'\b(staff|human|agent|receptionist|cancel|reschedule|change|help|person)\b',x) or not x:return staff()
 if stage=='start':
  intent=classify(x)
  if intent=='urgent':return urgent()
  if intent=='hours':return finish('Answered','We are open Monday through Friday, 9 AM to 5 PM local time.')
  if intent=='address':return finish('Answered','We are at '+c['address'])
  if intent not in ['wellness','vaccine']:return staff()
  s['reason']='Wellness' if intent=='wellness' else 'Vaccination'
  return ask('pet','What is your pet’s name?')
 if stage in ['pet','owner']:
  if len(x)>45 or len(x.split())>4:return staff()
  s[stage]=msg.strip(' .')
  if stage=='pet':return ask('owner','What is your name?')
  if not re.fullmatch(r'\+\d{8,15}',phone):return ask('phone','What is your callback number? Enter digits.')
  s['phone']=phone
  return offer()
 if stage=='phone':
  n=re.sub(r'\D','',x)
  if not 8<=len(n)<=15:return staff()
  s['phone']=n
  return offer()
 if stage=='time':
  i={'one':0,'1':0,'first':0,'two':1,'2':1,'second':1}.get(x,9)
  if i>=len(s['options']):return staff()
  s['slot']=s['options'][i]
  return ask('confirm',f"{s['reason']} for {s['pet']} on {label(s['slot'])}, clinic time. Say yes to book or no to stop.")
 if x not in ('yes','confirm','yes please'):return finish('Declined','No appointment was made.')
 if s['slot'] not in free(d,k):return offer()
 d.execute('insert into visits values(?,?,?,?,?,?)',(k,*(s[f] for f in ['slot','pet','owner','phone','reason'])))
 return finish('Booked','Booked for '+label(s['slot'])+'. Thank you!')
def turn(d,k,id,msg,phone):
 row=d.execute('select data from sessions where k=? and id=?',(k,id)).fetchone()
 s=json.loads(row[0]) if row else {}
 result=talk(d,k,s,msg,phone)
 d.execute('insert or replace into sessions values(?,?,?)',(k,id,json.dumps(s)))
 return result
def greeting(c):return 'Welcome to '+c['name']+'. I’m Fern, the automated receptionist. For emergencies contact an emergency vet immediately. Say wellness, vaccination, hours, address or staff.'
def voice(d,path,p,sig):
 if demo:raise PermissionError
 raw=env('BASE').rstrip('/')+path+''.join(a+p[a] for a in sorted(p))
 if not hmac.compare_digest(sig,base64.b64encode(hmac.digest(env('TWILIO_TOKEN').encode(),raw.encode(),'sha1')).decode()):raise PermissionError
 k=next(k for k,c in clinics.items() if c['number']==p['To'])
 c=clinics[k]; id=p['CallSid']; step=int(path.split('/')[-1])
 row=d.execute('select xml from replies where k=? and id=? and step=?',(k,id,step)).fetchone()
 if row:return row[0]
 if env('LIVE_VOICE')=='1' and step in (0,99):
  if step==0:
   token=secrets.token_urlsafe(32)
   d.execute("insert into streams values(?,?,?,?,unixepoch(),'staff')",(id,k,p['From'],token))
   url=escape(env('BASE').rstrip('/').replace('https://','wss://')+'/media')
   xml=f'<Response><Say>Welcome to {escape(c["name"])}. I am Fern, an AI receptionist. For emergencies contact an emergency vet immediately. Say staff for a person. This call uses cloud speech processing.</Say><Connect><Stream url="{url}"><Parameter name="token" value="{token}"/></Stream></Connect><Redirect method="POST">/voice/99</Redirect></Response>'
  else:
   row=d.execute('select route from streams where id=? and k=?',(id,k)).fetchone()
   dest=c['urgent' if row and row[0]=='urgent' else 'staff']
   xml=f'<Response><Say>Connecting you now.</Say><Dial timeout="20">{dest}</Dial><Say>If you could not reach the team, call {" ".join(dest)} directly. For emergencies contact an emergency vet immediately.</Say></Response>'
  d.execute('insert into replies values(?,?,?,?)',(k,id,step,xml))
  return xml
 q,num,end=turn(d,k,id,p.get('SpeechResult',''),p['From']) if step else (greeting(c),'',False)
 say='<Say>'+escape(q)+'</Say>'
 if num:say+=f'<Dial timeout="18">{num}</Dial><Say>If disconnected, call {escape(" ".join(num))} directly.</Say>'
 if not end:say=f'<Gather input="speech" action="/voice/{step+1}" actionOnEmptyResult="true" speechTimeout="auto">'+say+'</Gather>'
 xml='<Response>'+say+'</Response>'
 d.execute('insert into replies values(?,?,?,?)',(k,id,step,xml))
 return xml
def api(d,p):
 k=p['clinic'];c=clinics[k]
 if not hmac.compare_digest(c['key'],p.get('key','')):raise PermissionError
 a=p.get('action')
 if a=='talk':
  if not demo:raise PermissionError
  return turn(d,k,'web'+p['id'],p['msg'][:300],'Demo')
 if a=='resolve':d.execute("update calls set status='Reviewed' where k=? and id=?",(k,p['id']))
 if a in ('move','cancel'):
  if a=='move':
   if p['new'] not in free(d,k):raise ValueError
   r=d.execute('update visits set slot=? where k=? and slot=? and pet=?',(p['new'],k,p['slot'],p['pet']))
  else:r=d.execute('delete from visits where k=? and slot=? and pet=?',(k,p['slot'],p['pet']))
  if not r.rowcount:raise ValueError
  log(d,k,'Desk',a,p['pet']+' · '+p['slot']+' '+p.get('new',''))
 def rows(sql):return [dict(r) for r in d.execute(sql,(k,))]
 return dict(name=c['name'],zone=c['zone'],intro=greeting(c),slots=free(d,k),visits=rows('select * from visits where k=? order by slot'),calls=rows('select * from calls where k=? order by id desc'))
class Handler(BaseHTTPRequestHandler):
 def send(self,data,mime='application/json',code=200):
  self.send_response(code);self.send_header('Content-Type',mime+'; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data.encode())
 def do_GET(self):
  if self.path=='/':return self.send(Path('index.html').read_text(),'text/html')
  self.send(json.dumps({k:v['name'] for k,v in clinics.items()} if demo else {}))
 def do_POST(self):
  try:
   n=int(self.headers['Content-Length'])
   if not 0<n<65536:raise ValueError
   body=self.rfile.read(n).decode()
   with connect() as d:
    d.execute('begin immediate')
    if self.path.startswith('/voice/'):
     data=voice(d,self.path,dict(parse_qsl(body,keep_blank_values=True)),self.headers.get('X-Twilio-Signature',''));mime='text/xml'
    elif self.path=='/api' and self.headers.get_content_type()=='application/json':
     data=json.dumps(api(d,json.loads(body)));mime='application/json'
    else:raise PermissionError
   self.send(data,mime)
  except PermissionError:self.send('{}',code=403)
  except Exception:self.send('{}',code=400)
if __name__=='__main__':
 setup()
 ThreadingHTTPServer(('127.0.0.1',int(env('PORT','8765'))),Handler).serve_forever()
