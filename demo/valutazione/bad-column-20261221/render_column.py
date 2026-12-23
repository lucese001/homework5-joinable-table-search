"""Show every original row of the malformed column, with two context columns."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

here = Path(__file__).resolve().parent
data = json.loads((here/'original-cells.json').read_text(encoding='utf-8'))
grid = {(r['row_index'],r['column_index']):r['text'] for r in data['rows']}
assert max(r['row_index'] for r in data['rows']) == 11
width,height=620,310
fig=plt.figure(figsize=(width/72,height/72),dpi=240,facecolor='white')
ax=fig.add_axes([0,0,1,1]);ax.set_xlim(0,width);ax.set_ylim(height,0);ax.axis('off')
navy,teal,gray='#112A41','#096E80','#4C6270'
ax.text(2,5,'Lanthanide · colonna completa',fontsize=18,fontweight='bold',color=navy,va='top')
xs=[0,430,525,620]
top=36
for r in range(12):
    rowh=22 if r==0 else 20
    y=top if r==0 else top+22+(r-1)*20
    for c in range(3):
        bg=teal if r==0 else '#FFF3E8' if c==0 else '#F0F6F8' if r%2 else '#FAFCFD'
        ax.add_patch(Rectangle((xs[c],y),xs[c+1]-xs[c],rowh,facecolor=bg,edgecolor='#CBDDE4',linewidth=.6))
        text=grid[r,c]
        ax.text(xs[c]+7,y+rowh/2,text,fontsize=14,color='white' if r==0 else navy,
                fontweight='bold' if r==0 else 'normal',va='center',ha='left')
ax.add_patch(Rectangle((0,top),430,242,fill=False,edgecolor='#EA7936',linewidth=1.5))
ax.text(2,286,'Tutte le 11 righe originali; La e Ce mostrano il contesto della tabella.',
        fontsize=11.5,color=gray,va='top')
fig.savefig(here/'column-full.png',dpi=240,facecolor='white')
plt.close(fig)
