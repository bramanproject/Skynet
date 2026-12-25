"""Stage 2 #50: synthesize a tiny string program, never execute model output."""
from itertools import permutations

from .claude_review import MODEL
from .review_dispatch import dispatch
from .review_pair import ReviewPlan

OPS = {
    "lower": str.lower, "upper": str.upper, "trim": str.strip,
    "before_first_colon": lambda s:s.partition(":")[0],
    "after_first_colon": lambda s:s.partition(":")[2],
    "after_last_colon": lambda s:s.rpartition(":")[2],
    "before_last_dot": lambda s:s.rpartition(".")[0] if "." in s else s,
    "before_first_dot": lambda s:s.partition(".")[0],
    "spaces_to_dash": lambda s:s.replace(" ","-"),
    "underscores_to_dash": lambda s:s.replace("_","-"),
    "collapse_whitespace": lambda s:" ".join(s.split()),
}


def execute(program, text):
    if (type(text) is not str or len(text)>200 or type(program) is not tuple
            or not 1 <= len(program) <= 4 or len(set(program)) != len(program)):
        raise ValueError("Invalid text task")
    for op in program:
        if op not in OPS:
            raise ValueError("Unknown operation")
        text = OPS[op](text)
    return text


def learn(examples):
    if (type(examples) is not tuple or not 3 <= len(examples) <= 16
            or any(type(x) is not str or type(y) is not str for x,y in examples)
            or len({x for x,y in examples}) != len(examples)):
        raise ValueError("Expected distinct examples")
    for size in range(1,5):
        matches = [ops for ops in permutations(OPS,size)
                   if all(execute(ops,x)==y for x,y in examples)]
        if matches:
            # Resolve commuting operations only when probe behavior agrees.
            probes = ("A : b : C_d.e.f ", "  Ab C.d : .TXT", "A.:B: C  D", "NoSuffix")
            if len({tuple(execute(m,x) for x in probes) for m in matches}) != 1:
                raise ValueError("Ambiguous training data")
            return matches[0]
    raise ValueError("Outside grammar")


TRAIN = (("Art:  MIX.V2.wav","mix.v2"), ("A:DEMO_9.AIF","demo_9"),
         ("Draft: Set: ONE.mp3","set: one"), ("B :  TXT   .log","txt"),
         ("P.2: DEMO","demo"), ("X:  Space  Name   ","space  name"))
HOLD = (("XX:  TAKE.02.Final.FLAC","take.02.final"), ("K:  Track _ A   .MOV","track _ a"),
        ("A:B:C","b:c"), ("Q: x.y .png","x.y"), ("Z:  ZERO","zero"))
PRIOR = ("after_last_colon","before_first_dot","trim","lower")
RULE = ("For ASCII strings containing a colon, take everything after the FIRST colon. "
        "Remove the final extension starting at the last dot in that part, if present. "
        "Trim the two ends and lowercase. Preserve inner spaces, earlier dots and colons. "
        "Each artifact is a left-to-right list of named string operations. Check all requirements.")


def candidate():
    if all(execute(PRIOR,x)==y for x,y in TRAIN):
        raise ValueError("No missing skill")
    program = learn(TRAIN)
    if not all(execute(program,x)==y for x,y in HOLD):
        raise ValueError("Holdout failed")
    return program


def exam(db, sha, current, reviewer):
    program = candidate()
    items = {"old": " | ".join(PRIOR), "new": " | ".join(program)}
    result = dispatch(db,sha,RULE,items,ReviewPlan(1,2,0,0),{1:"skynet",2:MODEL},
                      send=reviewer.send,lookup=reviewer.lookup,current_sha=current)
    if current() != sha:
        raise ValueError("Stale review")
    ok = result["status"]=="reviewed" and result["decisions"]=={"old":False,"new":True}
    return result, program if ok else None
