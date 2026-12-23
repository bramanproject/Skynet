from skynet_runtime.bench import drift


def inspect_markers(speech, motion, fps, *, allow_bad_marker=False, rounded_speech=None):
    detail = {}
    change = drift(speech, motion, fps, "pairs", observation=detail,
                   allow_bad_marker=allow_bad_marker, rounded_speech=rounded_speech)
    if detail.get("ambiguous"):
        return {"drift_frames": None, "progressive": None, "needs_precision": True}
    result = {"drift_frames": change, "progressive": abs(change) > 0.5}
    if "drift_range" in detail:
        result["drift_range"] = detail["drift_range"]
    return result
