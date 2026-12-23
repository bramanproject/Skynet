"""Run from the repository root. Read only source, without importing the modules."""
import ast
from collections import defaultdict
from pathlib import Path


def scan(root):
    modules = {}
    groups = defaultdict(list)
    for path in sorted(root.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level and not node.module or node.module == "skynet_runtime":
                    imports.update(a.name for a in node.names)
                elif node.level:
                    imports.add(node.module.split(".")[0])
                elif (node.module or "").startswith("skynet_runtime."):
                    imports.add(node.module.split(".")[1])
            elif isinstance(node, ast.Import):
                imports.update(a.name.split(".")[1] for a in node.names if a.name.startswith("skynet_runtime."))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if len(list(ast.walk(node))) < 20:
                    continue
                label = f"{path.stem}.{node.name}@{node.lineno}"
                node.name = "_"
                groups[ast.dump(node)].append(label)
        modules[path.stem] = imports
    return {k: sorted(v & modules.keys()) for k,v in modules.items()}, [v for v in groups.values() if len(v)>1]


if __name__ == "__main__":
    links, repeats = scan(Path("skynet_runtime"))
    print("# Инвентаризация модулей Skynet\n")
    print(f"Модулей {len(links)}, направленных зависимостей {sum(map(len,links.values()))}, групп совпадений {len(repeats)}.")
    print("\nСтатические импорты внутри skynet_runtime. Динамические связи и совпадения поведения требуют отдельной проверки. Сравнение синтаксических деревьев функций от 20 узлов без имени и координат. Совпадение требует проверки назначения.\n")
    for group in repeats:
        print("- " + ", ".join(group))
    print("\n| Модуль | Зависит от |\n|---|---|")
    for name,deps in links.items():
        print(f"| [{name}](skynet_runtime/{name}.py) | {', '.join(deps) or '—'} |")
