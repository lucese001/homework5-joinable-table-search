"""Render LaTeX math expressions as a transparent, high-resolution slide asset."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
width, height = 652, 310
lines = [
    (0, r'Y_i\sim\mathrm{Bernoulli}(p_i),\quad R=\sum_{i\in C}Y_i', 19),
    (23, r'I_i=\mathbf{1}\{i\in S\},\quad \pi_i=\Pr_d(I_i=1\mid\mathbf{Y})>0', 18),
    (60, r'\widehat R_{\mathrm{HT}}=\sum_{i\in S}\frac{Y_i}{\pi_i},\qquad \mathbb{E}_d[\widehat R_{\mathrm{HT}}\mid\mathbf{Y}]=R', 20),
    (108, r'\widehat R_{\mathrm{PPI}}=\sum_{i\in C}f_i+\sum_{i\in S}\frac{Y_i-f_i}{\pi_i}', 21),
    (158, r'X_h\sim_d\mathrm{Hypergeom}(M_h,K_h,m_h)', 19),
    (181, r'A_h=\{K_h\in[L_h,U_h]\},\quad\Pr_d(A_h^c)\leq\alpha_h', 18),
    (215, r'\Pr_d\!\left(\bigcap_h A_h\right)\geq 1-\sum_h\Pr_d(A_h^c)\geq 1-\sum_h\alpha_h', 19),
    (239, r'H=2,\quad\alpha_h=0.05/2=0.025\quad\Longrightarrow\quad\Pr_d\!\left(\bigcap_h A_h\right)\geq0.95', 17),
    (275, r'\mathrm{Recall}@k\in\left[\frac{T_k}{U_R},\frac{T_k}{L_R}\right],\quad T_k\ \mathrm{censito},\ L_R>0', 21),
]
fig = plt.figure(figsize=(width/72, height/72), dpi=260)
fig.patch.set_alpha(0)
texts = [fig.text(0, 1-y/height, '$'+latex+'$', va='top', ha='left', fontsize=size,
                  color='#112A41', math_fontfamily='dejavusans') for y, latex, size in lines]
fig.canvas.draw()
renderer = fig.canvas.get_renderer()
for text in texts:
    while text.get_window_extent(renderer).width > fig.bbox.width - 4:
        text.set_fontsize(text.get_fontsize() - .25)
        if text.get_fontsize() < 16:
            raise RuntimeError('Formula would be too small')
        fig.canvas.draw()
    box = text.get_window_extent(renderer)
    if box.y0 < 0:
        raise RuntimeError('Formula exceeds image height')
fig.savefig(here/'formulas.png', dpi=260, transparent=True)
plt.close(fig)
(here/'formulas.tex').write_text('\n\n'.join('\\['+latex+'\\]' for _,latex,_ in lines),encoding='utf-8')
(here/'formula-layout.json').write_text(json.dumps(dict(width_pt=width,height_pt=height,
    lines=[dict(y_pt=y,latex=latex,font_pt=size) for y,latex,size in lines]),indent=2),encoding='utf-8')
print(here/'formulas.png')
