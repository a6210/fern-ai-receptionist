import os,tempfile,xml.etree.ElementTree as ET
os.environ.pop('CLINICS',None)
os.environ.pop('ENABLE_AI',None)
os.environ.update(BASE='https://test.invalid',LIVE_VOICE='1',TWILIO_TOKEN='test')
import bridge as b,desk as f
with tempfile.TemporaryDirectory() as temp:
 f.dbfile=temp+'/sample'
 f.setup();f.demo=False
 f.clinics['oak'].update(number='+12025550100',staff='+12025550101',urgent='+12025550102')
 def post(id,i):
  path='/voice/'+str(i)
  p=dict(From='+12025550103',To='+12025550100',CallSid=id)
  sig=f.base64.b64encode(f.hmac.digest(b'test',('https://test.invalid'+path+''.join(k+p[k] for k in sorted(p))).encode(),'sha1')).decode()
  with f.connect() as d:return ET.fromstring(f.voice(d,path,p,sig))
 for id,action in [('a','urgent'),('b','staff'),('c','reply')]:
  token=post(id,0).find('.//Parameter').get('value')
  start=dict(callSid=id,customParameters=dict(token=token))
  k,phone=b.claim(start)
  assert not b.claim(start)
  assert b.config(k)['audio']['input']['format']['type']=='audio/pcmu'
  if action=='reply':
   for msg in ['wellness','Max','Jo','one','yes']:q,transfer=b.route(k,id,phone,action,msg)
   assert 'Booked' in q and not transfer
  else:assert b.route(k,id,phone,action,'')[1]
  assert post(id,99).find('Dial').text==f.clinics[k]['urgent' if action=='urgent' else 'staff']
 print('Voice checks passed')
