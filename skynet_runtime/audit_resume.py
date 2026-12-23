"""Private development evidence. No action dispatcher and no permission grants."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LABEL={"bench":"На стенде","partial":"Частично","open":"Нет отметки","stale":"Перепроверить"}


def read(plan, root=ROOT):
    data=json.loads((root/"skynet_runtime/audit_checkpoint.json").read_text(encoding="utf-8"))
    if (data["version"]!=plan["version"] or data["source"]!=plan["source"]["sha256"]
            or not plan["source"]["approved"]):
        raise ValueError("Audit revision mismatch")
    tracks=data["tracks"]
    if (len(tracks)!=5 or any(not isinstance(label,str) or type(step) is not int or
                              not 1<=step<=100 or not isinstance(action,str) or not action
                              for label,step,action in tracks)):
        raise ValueError("Invalid next actions")
    state={n:{"state":"open"} for n in range(1,101)}
    changed=set()
    for name,digest in data["proofs"].items():
        path=root/name
        if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ValueError("Missing evidence")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            changed.add(name)
    for record in data["records"]:
        if (record["state"] not in ("bench","partial") or not record["files"] or
                not set(record["files"])<=data["proofs"].keys() or not record["next"]):
            raise ValueError("Invalid receipt")
        for n in record["steps"]:
            if type(n) is not int or n not in state or state[n]["state"]!="open":
                raise ValueError("Invalid audit step")
            state[n]=dict(record)
            if changed.intersection(record["files"]):
                state[n]["state"]="stale"
    return state,data["tracks"],sorted(changed)


def load(plan):
    try:
        return read(plan)
    except (OSError,ValueError,TypeError,KeyError):
        return {},[],["checkpoint"]


def summary(plan,state,tracks,changed):
    if changed:
        return "Изменились материалы аудита. Нужна повторная сверка."
    lines=["Аудит · "+plan["version"]+" · этапы разработки, без подтверждения выпуска"]
    for title,n,action in tracks:
        lines.append(f"{title} · №{n} · {action}")
    return "\n".join(lines)
