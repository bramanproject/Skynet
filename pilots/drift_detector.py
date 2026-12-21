from skynet_runtime.bench import drift


def inspect_markers(speech, motion, fps):
    change = drift(speech, motion, fps, "pairs")
    return {"drift_frames": change, "progressive": abs(change) > 0.5}
