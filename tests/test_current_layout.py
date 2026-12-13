"""Current entry points must not depend on modules retired by cleanup."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_current_source_imports_resolve_inside_checkout():
    unresolved = []
    for folder in ('src', 'experiments', 'analysis', 'demo'):
        for path in (ROOT/folder).rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
                names = ([node.module] if isinstance(node, ast.ImportFrom) and not node.level else
                         [a.name for a in node.names] if isinstance(node, ast.Import) else [])
                for name in names:
                    if name and name.split('.')[0] in ('src', 'experiments', 'analysis', 'demo'):
                        target = ROOT.joinpath(*name.split('.'))
                        if not target.is_dir() and not target.with_suffix('.py').is_file():
                            unresolved.append((str(path.relative_to(ROOT)), name))
    assert not unresolved


def test_launcher_uses_the_retained_http_explorer():
    launcher = (ROOT/'scripts/data/Start-LexicalExplorer.ps1').read_text(encoding='utf-8')
    assert 'demo/lexical_explorer.py' in launcher
    assert (ROOT/'demo/lexical_explorer.py').is_file()
    assert not (ROOT/'demo/explorer.py').exists()
