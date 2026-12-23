"""A compact LaTeX asset retaining the key estimators and coverage argument."""
import json, subprocess
from pathlib import Path
from PIL import Image

here=Path(__file__).resolve().parent
lines=[
 (0,r'Y_i\in\{0,1\},\qquad R=\sum_{i\in C}Y_i'),
 (132,r'\widehat R_{\mathrm{HT}}=\sum_{i\in S}\frac{Y_i}{\pi_i}'),
 (216,r'\widehat R_{\mathrm{PPI}}=\sum_{i\in C}f_i+\sum_{i\in S}\frac{Y_i-f_i}{\pi_i}'),
 (402,r'\Pr(\text{tutti gli IC corretti})\geq1-\sum_h\alpha_h=95\%'),
 (524,r'\mathrm{Recall}@10\in\left[\frac{T}{U},\frac{T}{L}\right],\qquad L>0'),
]
html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="katex/katex.min.css">
<style>html,body{margin:0;background:transparent;color:#112a41;width:1236px;height:620px}
.line{position:absolute;left:2px;font-size:34px;line-height:1.55}.katex{font-size:1.15em}</style>
<body><script src="katex/katex.min.js"></script><script>
const lines=LINES;
for(const [y,tex] of lines){const d=document.createElement('div');d.className='line';d.style.top=y+'px';
document.body.append(d);katex.render(tex,d,{displayMode:false,throwOnError:true})}
document.fonts.ready.then(()=>document.title='ready');
</script>'''.replace('LINES',json.dumps(lines))
(here/'formulas-light.html').write_text(html,encoding='utf-8')
(here/'formulas-light.tex').write_text('\n\n'.join('\\['+t+'\\]' for _,t in lines),encoding='utf-8')
cmd=[r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless=new','--disable-gpu',
 '--no-first-run','--disable-extensions','--hide-scrollbars','--allow-file-access-from-files',
 '--default-background-color=00000000','--window-size=1236,800','--virtual-time-budget=3000',
 '--screenshot='+str(here/'formulas-light-viewport.png'),(here/'formulas-light.html').as_uri()]
r=subprocess.run(cmd,capture_output=True,timeout=40)
if r.returncode: raise RuntimeError(r.stderr.decode(errors='replace'))
Image.open(here/'formulas-light-viewport.png').crop((0,0,1236,620)).save(here/'formulas-light.png')
print(here/'formulas-light.png')
