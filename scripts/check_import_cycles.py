#!/usr/bin/env python3
"""Check for import cycles among the shipped Python modules.

    python scripts/check_import_cycles.py [dir ...]     (default: app/helper app/installer)

Parses top-level imports with the stdlib AST walker, builds the module graph
over the given directories (flat modules by stem), and reports any cycle.
Only edges between modules present in the scanned directories count; stdlib and
third-party imports are ignored. Exit 0 = acyclic, 1 = a cycle was found
(each cycle printed as a -> b -> a chain).
"""
import ast
import sys
from pathlib import Path


def module_imports(path):
    """Top-level module names imported by the file at `path` (best effort)."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8', errors='ignore'), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split('.')[0])
    return names


def find_cycles(dirs):
    """Import cycles (each a list of module names ending where it started)."""
    modules = {}
    for directory in dirs:
        for path in sorted(Path(directory).rglob('*.py')):
            if '__pycache__' in path.parts:
                continue
            modules.setdefault(path.stem, path)
    graph = {name: sorted(module_imports(path) & modules.keys()) for name, path in modules.items()}
    cycles = []
    state = {}          # 0=unvisited, 1=on stack, 2=done
    stack = []

    def visit(name):
        state[name] = 1
        stack.append(name)
        for dep in graph.get(name, []):
            if state.get(dep, 0) == 1:
                cycles.append(stack[stack.index(dep):] + [dep])
            elif state.get(dep, 0) == 0:
                visit(dep)
        stack.pop()
        state[name] = 2

    for name in sorted(graph):
        if state.get(name, 0) == 0:
            visit(name)
    return cycles


def main(argv=None):
    args = list(argv[1:]) if argv else []
    root = Path(__file__).resolve().parents[1]
    dirs = [Path(a) for a in args] or [root / 'app' / 'helper', root / 'app' / 'installer']
    cycles = find_cycles(dirs)
    for cycle in cycles:
        print('import cycle: ' + ' -> '.join(cycle))
    if cycles:
        return 1
    print(f'no import cycles under {[str(d) for d in dirs]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
