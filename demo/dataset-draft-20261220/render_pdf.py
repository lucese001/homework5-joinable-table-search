import sys
from pathlib import Path
import pymupdf

args = sys.argv[1:]
dpi = int(args[args.index('-r') + 1]) if '-r' in args else 120
source, prefix = args[-2:]
with pymupdf.open(source) as document:
    for index, page in enumerate(document, 1):
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
        pixmap.save(f'{prefix}-{index:02}.png')
print('Rendered PDF', flush=True)
