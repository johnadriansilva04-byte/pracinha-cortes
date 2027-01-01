import ast
from pathlib import Path

all_mods = {}
for f in Path(".").glob("*.py"): all_mods[f.stem] = str(f)
for f in Path("novo").glob("*.py"): all_mods["novo."+f.stem] = str(f)

def deps(path, pkg):
    try: tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except Exception: return set()
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names: out.add(a.name)
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                base = pkg
                for _ in range(n.level-1):
                    base = base.rsplit(".",1)[0] if "." in base else ""
                mod = (base+"."+n.module) if n.module else base
                if mod: out.add(mod)
                for a in n.names:
                    out.add(((mod+"."+a.name) if mod else a.name))
            elif n.module:
                out.add(n.module)
                for a in n.names:
                    out.add(n.module+"."+a.name)
    return out

def resolve(name):
    if name in all_mods: return name
    top = name.split(".")[0]
    if top in all_mods: return top
    if not name.startswith("novo") and "novo."+top in all_mods:
        return "novo."+top
    return None

seen=set(); stack=["novo.servidor-motor","novo.__main__","novo.servidor"]
while stack:
    m=stack.pop()
    if m in seen or m not in all_mods: continue
    seen.add(m)
    pkg = "novo" if m.startswith("novo.") else ""
    for d in deps(all_mods[m], pkg):
        for cand in (d, d.split(".")[0]):
            r = resolve(cand)
            if r and r not in seen:
                stack.append(r); break

Path(".faxina/vivos.txt").write_text("\n".join(sorted(seen)))
Path(".faxina/mortos.txt").write_text("\n".join(sorted(set(all_mods)-seen)))
print("VIVOS",len(seen),"MORTOS",len(set(all_mods)-seen))
print("\n".join(sorted(set(all_mods)-seen)))
