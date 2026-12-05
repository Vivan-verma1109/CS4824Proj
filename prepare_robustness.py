from concurrent.futures import ThreadPoolExecutor
import csv,difflib,io,json,random,re,sys,unicodedata,urllib.parse,urllib.request
from pathlib import Path
KEYS={'eng':'english','amh':'amharic','yor':'yoruba'}
REV='edbca854db6fc5096f83af38858b035d83f32afb'
MAS='1f8be590da6699aee3dc23de6f63e801e2352eff'
def get(url):
 for tries in range(3):
  try:
   with urllib.request.urlopen(url,timeout=20) as f: return f.read()
  except Exception:
   if tries==2: raise
def readlang(l):
 u=f'https://raw.githubusercontent.com/masakhane-io/masakhane-nlu/{MAS}/IrokoBench/afrimgsm/{l}/test.tsv'
 return l,list(csv.DictReader(io.StringIO(get(u).decode('utf-8')),delimiter='\t')),u
def readpage(t):
 l,offset=t
 qs=urllib.parse.urlencode(dict(dataset='McGill-NLP/mgsm-pro',config='symbolic',split=KEYS[l],offset=offset,length=100))
 d=json.loads(get('https://datasets-server.huggingface.co/rows?'+qs))
 assert d['num_rows_total']==2480 and not d['partial'] and all(not x.get('truncated_cells') for x in d['rows'])
 return l,[x['row'] for x in d['rows']]
assert json.loads(get('https://huggingface.co/api/datasets/McGill-NLP/mgsm-pro'))['sha']==REV
with ThreadPoolExecutor(max_workers=12) as p:
 originals={l:(o,u) for l,o,u in p.map(readlang,KEYS)}
 pages=list(p.map(readpage,[(l,o) for l in KEYS for o in range(0,1300,100)]))
assert json.loads(get('https://huggingface.co/api/datasets/McGill-NLP/mgsm-pro'))['sha']==REV
assert all(len(o)==250 for o,u in originals.values())
pro={l:{} for l in KEYS}
for l,rr in pages:
 for r in rr:
  k=r['id'],r['instance']
  assert k not in pro[l]
  pro[l][k]=r
target=set(range(5))
shared=set.intersection(*[{i for i,v in pro[l] if v in target} for l in KEYS])
shared={i for i in shared if 0<=i<250 and all((i,v) in pro[l] for l in KEYS for v in target)}
def tok(s):
 s=unicodedata.normalize('NFKC',s).lower()
 return tuple(re.sub(r'\d+(?:[.,]\d+)*','#',x) for x in re.findall(r'[\w]+(?:[.,]\d+)*',s))
def ratio(q,p): return difflib.SequenceMatcher(None,q,p,autojunk=False).ratio()
def gold(r, key='answer'): return float(str(r[key]).replace(',',''))
engs=[tok(r['question']) for r in originals['eng'][0]]
eligible=[]
margins={}
for i in sorted(shared):
 if any(len({gold(pro[l][i,v]) for l in KEYS})!=1 for v in target): continue
 if len({gold(originals[l][0][i]) for l in KEYS})!=1: continue
 scores=[]
 for v in (0,4):
  s=tok(pro['eng'][i,v]['question'])
  bysrc=[ratio(s,o) for o in engs]
  a=bysrc[i]; sec=max(bysrc[:i]+bysrc[i+1:])
  scores.append((a,sec))
 if min(a for a,b in scores)<.68 or min(a-b for a,b in scores)<.10: continue
 if any(len({pro[l][i,v]['question'] for v in target})!=len(target) for l in KEYS): continue
 eligible.append(i); margins[i]=scores
selected=sorted(random.Random(4824).sample(eligible,25))
print('shared',len(shared),'eligible',len(eligible),'selected',selected)
print('min lexical match and runner-up gap',min(a for i in selected for a,b in margins[i]),min(a-b for i in selected for a,b in margins[i]))
with Path(sys.argv[1]).open('x',encoding='utf-8') as out:
 def emit(value):out.write(json.dumps(value,ensure_ascii=True)+'\n')
 for i in selected:
  for l in KEYS:
   afris,src=originals[l]
   r=afris[i]
   emit(dict(lang=l,family=i,variant='original',question=r['question'],gold=gold(r),source=dict(dataset='masakhane/afrimgsm',revision=MAS,url=src,row=i)))
   for v in sorted(target):
    r=pro[l][i,v]
    emit(dict(lang=l,family=i,variant=v,question=r['question'],gold=gold(r),source=dict(dataset='McGill-NLP/mgsm-pro',revision=REV,split=KEYS[l],id=i,instance=v)))

