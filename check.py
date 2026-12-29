import os,tempfile
for name in ['CLINICS','ENABLE_AI']:os.environ.pop(name,None)
import desk as f
from xml.etree import ElementTree
with tempfile.TemporaryDirectory() as folder:
 f.dbfile=folder+'/test'
 f.setup()
 with f.connect() as d:
  def state(k):return f.api(d,dict(clinic=k))
  before=state('bay')
  for id in ['a','b']:
   for msg in ['vaccination','Bean','Alice','2025550123','one']:
    q=f.turn(d,'oak',id,msg,'Demo')[0]
   assert 'Say yes' in q
  assert 'Booked' in f.turn(d,'oak','a','yes','Demo')[0]
  assert 'Choose' in f.turn(d,'oak','b','yes','Demo')[0]
  a=next(v for v in state('oak')['visits'] if v['pet']=='Bean')
  new=state('oak')['slots'][0]
  f.api(d,dict(clinic='oak',action='move',new=new,**a))
  f.api(d,dict(clinic='oak',action='cancel',slot=new,pet='Bean'))
  assert state('bay')==before
  f.demo=False
  f.clinics['oak'].update(key='secret',number='+12025550100',urgent='+12025550101',staff='+12025550102')
  try:state('oak');raise AssertionError
  except PermissionError:pass
  os.environ.update(BASE='https://example.org',TWILIO_TOKEN='test')
  def call(i,msg,id='call',bad=False):
   path='/voice/'+str(i)
   p=dict(CallSid=id,From='+12025550103',To='+12025550100',SpeechResult=msg)
   sig=f.base64.b64encode(f.hmac.digest(b'test',('https://example.org'+path+''.join(k+p[k] for k in sorted(p))).encode(),'sha1')).decode()
   xml=f.voice(d,path,p,'bad' if bad else sig)
   ElementTree.fromstring(xml)
   return xml
  try:call(0,'',bad=True);raise AssertionError
  except PermissionError:pass
  for i,x in enumerate(['','wellness','Rex','Tom','two','yes']):xml=call(i,x)
  assert 'Booked' in xml and call(5,'yes')==xml
  assert '+12025550101' in call(1,'cannot breathe','danger')
  assert '+12025550102' in call(1,'cancel','change')
print('Passed booking, conflict, move, cancel, isolation, access, signed voice, retry and routing checks')
