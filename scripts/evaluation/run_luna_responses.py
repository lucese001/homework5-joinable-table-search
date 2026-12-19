import argparse,json,hashlib,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import httpx
from src.semantic.openai_embeddings import api_key
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--workers',type=int,default=8);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True); key=api_key()
 files=sorted(a.run.glob('requests-*.jsonl')); state=a.out/'responses-state.json'; done=json.loads(state.read_text()) if state.exists() else {}
 def one(item):
  name,line=item; custom=json.loads(line)['custom_id']
  if custom in done:return name,None
  body=json.loads(line)['body']
  for attempt in range(4):
   try:
    with httpx.Client(base_url='https://api.openai.com',timeout=180,headers={'Authorization':f'Bearer {key}'}) as c:
     r=c.post('/v1/responses',json=body)
    if r.status_code==200:return name,(custom,r.json())
    if r.status_code not in {408,429,500,502,503,504}:return name,(custom,{'error':{'status':r.status_code,'code':r.json().get('error',{}).get('code','')}})
   except httpx.HTTPError:pass
   time.sleep(2**attempt)
  return name,(custom,{'error':{'code':'transport_exhausted'}})
 items=[(f.name,l) for f in files for l in f.read_text(encoding='utf-8').splitlines() if l]
 with ThreadPoolExecutor(max_workers=a.workers) as ex:
  futs=[ex.submit(one,x) for x in items]
  handles={}
  for i,f in enumerate(files): handles[f.name]=(a.out/(f.stem+'.responses.jsonl')).open('a',encoding='utf-8')
  for n,f in enumerate(as_completed(futs),1):
   name,res=f.result()
   if res:
    custom,payload=res; handles[name].write(json.dumps({'custom_id':custom,'response':payload},ensure_ascii=False,separators=(',',':'))+'\n');handles[name].flush();done[custom]=name;state.write_text(json.dumps(done),encoding='utf-8')
   if n%25==0:print(f'{n}/{len(items)}',flush=True)
  for h in handles.values():h.close()
 print(json.dumps({'submitted':len(done),'total':len(items)}))
if __name__=='__main__':main()
