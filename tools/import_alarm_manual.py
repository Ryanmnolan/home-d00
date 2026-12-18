"""Extract local alarm catalog from the exact CNC-D00 manual revision 69A789001(20).
Requires PyMuPDF; do not commit generated manufacturer content.
Usage: python tools/import_alarm_manual.py INPUT.pdf OUTPUT.json
"""
import fitz,re,json,collections,sys
from pathlib import Path
p=fitz.open(sys.argv[1]); out=[]; issues=[]; cont=0
if len(p)!=1012 or "69A789001(20)" not in p[0].get_text():
 raise SystemExit("Unexpected manual revision or page count; extraction stopped.")
bounds=[(76,116),(116,140),(140,163.5),(163.5,245),(245,374.5),(374.5,530)]
# Geometry specific to revision 69A789001(20); use word origins, not arbitrary whitespace.
def col(w):
 return next((i for i,(a,b) in enumerate(bounds) if a<=w[0]<b),None)
def text(ws):
 lines=[]
 for w in sorted(ws,key=lambda x:(round(x[1],1),x[0])):
  if not lines or abs(w[1]-lines[-1][0])>2:lines.append((w[1],[w]))
  else:lines[-1][1].append(w)
 return '\n'.join(' '.join(w[4] for w in sorted(l,key=lambda x:x[0])) for y,l in lines).strip()
for n in range(310,899):
 ws=p[n-1].get_text('words'); hs=[w for w in ws if w[4]=='No.' and col(w)==0];
 if len(hs)!=1:issues.append((n,'header',len(hs)));continue
 ws=[w for w in ws if hs[0][1]+8<w[1]<799 and col(w)!=None]
 codes=[w for w in ws if col(w)==0 and re.fullmatch(r'(?:EX|EC|SV|NC|IO|SP|SM|SL|CM|PN|FN|OM)?\d{4}',w[4])]
 # A new row must have a stop and reset column on the same baseline; range endpoints do not.
 starts=[w for w in codes if any(col(v)==1 and abs(v[1]-w[1])<3 for v in ws) or any(col(v)==2 and abs(v[1]-w[1])<3 for v in ws)]
 starts.sort(key=lambda w:w[1]);
 def get(a,b):return [text([w for w in ws if a<=w[1]<b and col(w)==i]) for i in range(6)]
 first=starts[0][1]-2 if starts else 800
 before=get(0,first)
 if any(before):
  if out and not before[0]:
   for i,k in enumerate(['message','cause','solution'],3):
    if before[i]:out[-1][k]+=('\n' if out[-1][k] else '')+before[i]
   out[-1]['page_end']=n;cont+=1
  else:issues.append((n,'leading',before))
 for j,w in enumerate(starts):
  cells=get(w[1]-2, starts[j+1][1]-2 if j+1<len(starts) else 800)
  cat=w[4][:2] if w[4][:2].isalpha() else 'OM'
  ids=re.findall(r'(?:[A-Z]{2})?(\d{4})',cells[0]);
  if len(ids) not in (1,2) or (len(ids)==2 and ':' not in cells[0]):issues.append((n,'code',cells[0]));continue
  try: stop=int(cells[1]); reset=int(cells[2])
  except ValueError:issues.append((n,'level',cells[:4]));continue
  if not cells[3]:issues.append((n,'blank message',cells[:4]))
  out.append(dict(category=cat,start=int(ids[0]),end=int(ids[-1]),message=cells[3].replace('\n',' '),cause=cells[4],solution=cells[5],stop_level=stop,reset_level=reset,page=n,page_end=n,source='69A789001(20)'))
 for w in codes:
  if not any(x['page']==n and x['category']==(w[4][:2] if w[4][:2].isalpha() else 'OM') and x['start']<=int(w[4][-4:])<=x['end'] for x in out[-30:]):issues.append((n,'unmatched',w[4]))
print('records',len(out),'codes',sum(x['end']-x['start']+1 for x in out),'continuations',cont,'categories',collections.Counter(x['category'] for x in out),'issues',len(issues)); print(*issues[:80],sep='\n')
if any(i[1]!='blank message' for i in issues) or len(out)!=3224 or sum(x['end']-x['start']+1 for x in out)!=4470:
 raise SystemExit('Unexpected table structure or count; review extraction before use.')
Path(sys.argv[2]).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');Path(sys.argv[2]+'.issues.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2))
