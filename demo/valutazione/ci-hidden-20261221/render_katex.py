"""Render the saved LaTeX formulas with KaTeX and local headless Chrome."""
import json, re, subprocess, urllib.request
from pathlib import Path
from PIL import Image

here = Path(__file__).resolve().parent
asset = here / 'katex'
asset.mkdir(exist_ok=True)
base = 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/'
for name in ['katex.min.js', 'katex.min.css']:
    dest = asset / name
    if not dest.exists():
        urllib.request.urlretrieve(base + name, dest)
css = (asset/'katex.min.css').read_text(encoding='utf-8')
for name in sorted(set(re.findall(r'url\((fonts/[^)]+\.woff2)\)', css))):
    dest = asset / name
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        urllib.request.urlretrieve(base + name, dest)
layout = json.loads((here/'formula-layout.json').read_text())
rows = [x['latex'] for x in layout['lines']]
groups = [rows[:2], rows[2:3], rows[3:4], rows[4:6], rows[6:8], rows[8:]]
html = '''<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="katex/katex.min.css">
<style>html,body{margin:0;background:transparent;color:#112a41}
#panel{width:1304px;padding:2px 0 2px 2px;box-sizing:border-box}
.group{margin-bottom:20px}.group:last-child{margin-bottom:0}
.line{font-size:30px;line-height:1.55}.katex{font-size:1.15em}
#layout{display:none}</style><div id="panel"></div><pre id="layout"></pre>
<script src="katex/katex.min.js"></script><script>
const groups=GROUPS;
for(const lines of groups){const g=document.createElement('div');g.className='group';
 for(const tex of lines){const d=document.createElement('div');d.className='line';
 katex.render(tex,d,{displayMode:false,throwOnError:true});g.append(d)}panel.append(g)}
document.fonts.ready.then(()=>{layout.textContent=JSON.stringify({height:panel.getBoundingClientRect().height,
 groups:[...document.querySelectorAll('.group')].map(e=>({y:e.offsetTop,height:e.offsetHeight}))});document.title='ready'})
</script>'''.replace('GROUPS', json.dumps(groups))
(here/'formulas.html').write_text(html,encoding='utf-8')
cmd = [r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless=new','--disable-gpu',
       '--no-first-run','--disable-extensions','--hide-scrollbars','--allow-file-access-from-files',
       '--default-background-color=00000000','--window-size=1304,1000','--virtual-time-budget=3000',
       '--screenshot='+str(here/'formulas-viewport.png'),'--dump-dom',(here/'formulas.html').as_uri()]
result = subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
match = re.search(r'<pre id="layout">(.*?)</pre>',result.stdout,re.S)
if not match or not match.group(1):
    raise RuntimeError(result.stdout[-1500:]+result.stderr[-500:])
geometry = json.loads(match.group(1))
im = Image.open(here/'formulas-viewport.png')
im.crop((0,0,1100,int(geometry['height']+1))).save(here/'formulas-katex.png')
(here/'katex-layout.json').write_text(json.dumps(geometry,indent=2),encoding='utf-8')
print(json.dumps(geometry))
