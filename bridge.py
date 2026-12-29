"""Run alongside desk.py with the same environment and SQLite file."""
import asyncio,json,os
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
import desk
def claim(s):
 with desk.connect() as d:
  return d.execute("update streams set token=null where id=? and token=? and created>=unixepoch()-60 returning k,phone",(s['callSid'],s['customParameters']['token'])).fetchone()
def route(k,sid,phone,action,msg):
 with desk.connect() as d:
  d.execute('begin immediate')
  if action in ('staff','urgent'):
   result=desk.talk(d,k,{},action,phone)
  else:result=desk.turn(d,k,sid,msg[:300],phone)
  reply,num,end=result
  if num:
   dest='urgent' if num==desk.clinics[k]['urgent'] else 'staff'
   d.execute('update streams set route=? where id=? and k=?',(dest,sid,k))
  return reply,bool(num)
def config(k):
 c=desk.clinics[k]
 return dict(type='realtime',audio=dict(input=dict(format=dict(type='audio/pcmu'),turn_detection=dict(type='server_vad',interrupt_response=True)),output=dict(format=dict(type='audio/pcmu'),voice='marin')),
 instructions=f"""You are Fern at {c['name']} in {c['zone']}. Speak brief US English. Start by asking how you can help. Never offer medical advice. For any symptoms or possible emergency call desk action urgent immediately. For staff requests, changes, cancellations, uncertainty or unsupported needs call desk action staff. For every other caller turn call desk action reply exactly once. Supply only the current answer, normalizing routine intent to wellness, vaccination, hours or address, names to plain names, slot selection to one or two, confirmation to yes or no. Never invent consent. Speak the returned prompt accurately, then wait. Do not promise bookings without tool success. After success ask if anything else is needed. If finished say goodbye and invite the caller to hang up.""",
 tools=[dict(type='function',name='desk',description='Use the clinic desk for every answer.',parameters=dict(type='object',properties=dict(action=dict(type='string',enum=['reply','staff','urgent']),answer=dict(type='string')),required=['action','answer']))])
async def bridge(ws):
 if ws.request.path!='/media':return
 async with asyncio.timeout(8):
  while True:
   event=json.loads(await ws.recv())
   if event['event']=='start':break
  s=event['start'];row=await asyncio.to_thread(claim,s)
  if not row:return
  k,phone=row;sid=s['callSid'];stream=s['streamSid']
 model=os.getenv('VOICE_MODEL','gpt-realtime')
 async with connect('wss://api.openai.com/v1/realtime?model='+model,additional_headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']},open_timeout=6) as ai:
  async def send(t,**data):await ai.send(json.dumps(dict(type=t,**data)))
  async def play(t,**data):await ws.send(json.dumps(dict(event=t,streamSid=stream,**data)))
  await send('session.update',session=config(k))
  async def inbound():
   async for raw in ws:
    x=json.loads(raw)
    if x['event']=='stop':return
    if x['event']=='media':await send('input_audio_buffer.append',audio=x['media']['payload'])
  async def outbound():
   seen=set()
   async for raw in ai:
    x=json.loads(raw);t=x['type']
    if t=='session.updated':await send('response.create')
    if t=='error':return
    if t=='response.output_audio.delta':await play('media',media={'payload':x['delta']})
    if t=='input_audio_buffer.speech_started':await play('clear')
    if t=='response.done':
     calls=[a for a in x['response']['output'] if a['type']=='function_call']
     if not calls:continue
     if len(calls)!=1:return
     a=calls[0];cid=a['call_id']
     if cid in seen:continue
     seen.add(cid);p=json.loads(a['arguments'])
     reply,transfer=await asyncio.to_thread(route,k,sid,phone,p['action'],p['answer'])
     if transfer:return
     await send('conversation.item.create',item=dict(type='function_call_output',call_id=cid,output=json.dumps(dict(prompt=reply))))
     await send('response.create')
  tasks=[asyncio.create_task(fn()) for fn in (inbound,outbound)]
  try:await asyncio.wait(tasks,timeout=900,return_when=asyncio.FIRST_COMPLETED)
  finally:
   for task in tasks:task.cancel()
   await asyncio.gather(*tasks,return_exceptions=True)
async def main():
 if desk.demo or os.getenv('LIVE_VOICE')!='1' or not os.getenv('OPENAI_API_KEY'):raise SystemExit('Configure private voice mode first')
 desk.setup()
 async with serve(bridge,'127.0.0.1',8766,max_size=65536) as server:await server.serve_forever()
if __name__=='__main__':asyncio.run(main())
