"""Audit 43. Index a local Python source snapshot without loading its modules."""
import ast


def _module(path):
    if type(path) is not str or not path.endswith(".py"):
        raise ValueError("Expected a relative Python source path")
    parts = path[:-3].split("/")
    initializer = parts[-1] == "__init__"
    if initializer:
        parts.pop()
    if not parts or not all(part.isidentifier() for part in parts):
        raise ValueError("Invalid module path")
    return ".".join(parts), parts if initializer else parts[:-1]


def _imports(nodes, package):
    if package:
        yield ".".join(package)
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                if node.level > len(package):
                    raise ValueError("Relative import outside package")
                prefix = package[:len(package) + 1 - node.level]
                base = ".".join(prefix + ([base] if base else []))
            yield base
            for alias in node.names:
                if alias.name != "*":
                    yield base + "." + alias.name


def _hints(nodes, known):
    # File-level aliases may be shadowed. Never add these calls as graph edges.
    libraries = set()
    functions = {"__import__"}
    for node in nodes:
        if isinstance(node, ast.Import):
            libraries.update(a.asname or a.name for a in node.names if a.name == "importlib")
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module == "importlib":
            functions.update(a.asname or a.name for a in node.names if a.name == "import_module")
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        direct = isinstance(func, ast.Name) and func.id in functions
        qualified = (isinstance(func, ast.Attribute) and func.attr == "import_module"
                     and isinstance(func.value, ast.Name) and func.value.id in libraries)
        if direct or qualified:
            arg = node.args[0] if node.args else None
            name = arg.value if isinstance(arg, ast.Constant) else None
            yield node.lineno, name if name in known else None


def index_sources(sources):
    """Map repo-relative paths and source strings to a graph for capability_gap.impact.

    Include known package initializers. A from-import may refer to a submodule
    or a re-export, so the graph describes possible dependencies. Dynamic calls
    are separate (caller, line, known literal target or None) review hints.
    """
    modules = {}
    for path, source in sources.items():
        name, package = _module(path)
        if name in modules or type(source) is not str:
            raise ValueError("Duplicate module or invalid source")
        modules[name] = (package, source)

    graph = {}
    hints = []
    for name in sorted(modules):
        package, source = modules[name]
        try:
            nodes = list(ast.walk(ast.parse(source)))
        except (SyntaxError, ValueError):
            raise ValueError("Invalid Python source") from None
        links = set()
        for target in _imports(nodes, package):
            while target:
                if target in modules and target != name:
                    links.add(target)
                target = target.rpartition(".")[0]
        graph[name] = sorted(links)
        hints.extend((name, line, target) for line, target in _hints(nodes, modules))
    return graph, sorted(hints, key=lambda item: item[:2])
