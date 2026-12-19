"""Submit and collect the verified Luna semantic batch bundle."""
import argparse, hashlib, json, time
from pathlib import Path
from src.semantic.openai_embeddings import OpenAI, api_key

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--run',type=Path,required=True); ap.add_argument('--out',type=Path,required=True); ap.add_argument('--poll',type=int,default=30); args=ap.parse_args()
    key=api_key()
    if not key: raise SystemExit('OPENAI_API_KEY non disponibile')
    args.out.mkdir(parents=True,exist_ok=True)
    state_path=args.out/'state.json'
    state=json.loads(state_path.read_text()) if state_path.exists() else {'files':{},'started_at':time.time()}
    files=sorted(args.run.glob('requests-*.jsonl'))
    with OpenAI(key,timeout=120) as client:
      for path in files:
        name=path.name; item=state['files'].setdefault(name,{'sha256':digest(path)})
        if item['sha256']!=digest(path): raise SystemExit(f'Hash cambiato: {name}')
        if item.get('status') in {'failed','expired','cancelled'}:
          item['attempt']=item.get('attempt',1)+1; item.pop('batch_id',None); item.pop('file_id',None); item.pop('status',None)
        if item.get('batch_id') is None:
          item['file_id']=client.upload(path)
          response = client.client.post('/v1/batches', json={
              'input_file_id': item['file_id'], 'endpoint': '/v1/responses',
              'completion_window': '24h',
              'metadata': {'mentor_run': 'luna-semantic-twenty-20261219',
                           'mentor_attempt': f'{name}-attempt-{item.get("attempt",1)}'}})
          client.check(response)
          item['batch_id']=response.json()['id']
          item['submitted_at']=time.time(); state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
          print(f'submitted {name} {item["batch_id"]}',flush=True)
        while True:
          remote=client.batch(item['batch_id']); item['status']=remote.get('status'); state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
          if remote.get('status') in {'completed','failed','expired','cancelled'}: break
          time.sleep(args.poll)
        if remote.get('status')!='completed': raise SystemExit(f'{name}: {remote.get("status")}')
        if not item.get('output_file_id'): item['output_file_id']=remote['output_file_id']; state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
        out=args.out/f'{path.stem}.output.jsonl'
        if not out.exists(): out.write_text('\n'.join(client.output(item['output_file_id']))+'\n',encoding='utf-8')
        item['output_sha256']=digest(out); item['collected']=True; state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
        print(f'collected {name}',flush=True)
    print(json.dumps({'files':len(files),'collected':sum(x.get('collected',False) for x in state['files'].values())}))
if __name__=='__main__': main()
