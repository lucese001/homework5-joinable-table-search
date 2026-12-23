"""Keep the mathematical slide, replacing Bonferroni with independent strata."""
import json, re, subprocess
from pathlib import Path
from PIL import Image

here=Path(__file__).resolve().parent
rows=[x['latex'] for x in json.loads((here/'formula-layout.json').read_text())['lines']]
rows=[r.replace(chr(92)+'Pr_d', ' P') for r in rows]
groups=[rows[:2],rows[2:3],rows[3:4],rows[4:6],
 [r'X_3\perp X_4\ \Longrightarrow\ P(A_3\cap A_4)=P(A_3)P(A_4)',
  r'P(A_3\cap A_4)\geq0.975^2=0.950625>0.95'],
 [r'[L_R,U_R]=R_{\mathrm{testa}}+[L_3+L_4,\ U_3+U_4]',rows[8]]]
html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="katex/katex.min.css">
<style>html,body{margin:0;background:transparent;color:#112a41}
#panel{width:1304px;padding:2px 0 2px 2px;box-sizing:border-box}
.group{margin-bottom:20px}.group:nth-child(5){margin-bottom:12px}.group:last-child{margin-bottom:0}
.line{font-size:30px;line-height:1.55}.group:nth-child(n+5) .line{font-size:28px}.katex{font-size:1.15em}
#layout{display:none}</style><div id="panel"></div><pre id="layout"></pre>
<script src="katex/katex.min.js"></script><script>
const groups=GROUPS;
for(const lines of groups){const g=document.createElement('div');g.className='group';
for(const tex of lines){const d=document.createElement('div');d.className='line';katex.render(tex,d,{displayMode:false,throwOnError:true});g.append(d)}panel.append(g)}
document.fonts.ready.then(()=>{for(const span of document.querySelectorAll('.katex')){
 if(span.getBoundingClientRect().width>1096)throw new Error('formula too wide')}
 layout.textContent=JSON.stringify({height:panel.getBoundingClientRect().height,groups:[...document.querySelectorAll('.group')].map(e=>({y:e.offsetTop,height:e.offsetHeight}))});document.title='ready'})
</script>'''.replace('GROUPS',json.dumps(groups))
(here/'formulas-probability-P.html').write_text(html,encoding='utf-8')
(here/'formulas-probability-P.tex').write_text('\n\n'.join('\\['+t+'\\]' for g in groups for t in g),encoding='utf-8')
cmd=[r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless=new','--disable-gpu','--no-first-run',
 '--disable-extensions','--hide-scrollbars','--allow-file-access-from-files','--default-background-color=00000000',
 '--window-size=1304,1000','--virtual-time-budget=3000','--screenshot='+str(here/'probability-P-viewport.png'),
 '--dump-dom',(here/'formulas-probability-P.html').as_uri()]
r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
match=re.search(r'<pre id="layout">(.*?)</pre>',r.stdout,re.S)
if not match or not match.group(1):raise RuntimeError('No valid math layout: '+r.stdout[-700:])
geometry=json.loads(match.group(1));height=int(geometry['height']+1)
Image.open(here/'probability-P-viewport.png').crop((0,0,1100,height)).save(here/'formulas-probability-P.png')
(here/'probability-P-layout.json').write_text(json.dumps({**geometry,'image_width':1100,'image_height':height},indent=2))
print(json.dumps(geometry))
