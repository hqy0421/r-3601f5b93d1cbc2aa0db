"""The local suggestion adapter uses measured resemblance as ranking evidence."""

from stagevocab.motion import METRICS, phases

WEIGHTS = {"right_height": 1.5, "left_height": 1.5, "spread": .8,
           "right_travel": 1.0, "left_travel": 1.0,
           "right_path": .6, "left_path": .6}
ADAPTER = "joint-distance-v2"


def orientation_note(angle):
    """Explain how image axes map onto body axes for this take."""
    tilt = round(angle, 2)
    if abs(tilt) < .5:
        direction = "画面与身体朝向一致，两肩在画面中水平"
    elif tilt > 0:
        direction = f"相机整体逆时针旋转 {tilt}°（右肩在画面中更高），已按肩线转回身体朝向"
    else:
        direction = f"相机整体顺时针旋转 {abs(tilt)}°（左肩在画面中更高），已按肩线转回身体朝向"
    return {
        "image_tilt_deg": round(angle, 4),
        "summary": direction,
        "image_axes": "画面右方为 +x、下方为 +y",
        "body_axes": "身体右方为 +x、上方为 +y，按肩宽归一",
    }


def compare(subject, exemplar):
    details = []
    distance = 0
    for weight, a, b in zip((1, 3, 2), subject, exemplar):
        for name in METRICS:
            actual, reference = a.values[name], b.values[name]
            contribution = abs(actual - reference) * weight * WEIGHTS[name]
            distance += contribution
            details.append({
                "metric": name, "label": METRICS[name], "phase": a.name,
                "source": [a.start, a.stop], "reference": [b.start, b.stop],
                "actual": round(actual, 4), "expected": round(reference, 4),
                "impact": round(contribution, 5),
                "source_orientation": orientation_note(a.orientation),
                "reference_orientation": orientation_note(b.orientation),
            })
    details.sort(key=lambda row: -row["impact"])
    return round(distance, 5), details[:3]


class OfflineAdapter:
    name = ADAPTER

    def rank(self, clip, references):
        observed = phases(clip)
        ranked = []
        for word, model in references:
            distance, details = compare(observed, phases(model))
            ranked.append({"word": word.record(), "distance": distance,
                           "orientation": orientation_note(observed[0].orientation),
                           "evidence": details})
        return sorted(ranked, key=lambda row: (row["distance"], row["word"]["id"]))


class Suggestions:
    def __init__(self, library, adapter=None):
        self.library = library
        self.adapter = OfflineAdapter() if adapter is None else adapter

    @property
    def adapter_name(self):
        return getattr(self.adapter, "name", type(self.adapter).__name__)

    def for_clip(self, clip):
        references = [(word, self.library.exemplar(word.id))
                      for word in self.library.vocabulary().values()]
        return self.adapter.rank(clip, references)

    def contrast(self, word_id, rival_id):
        vocab = self.library.vocabulary()
        if word_id == rival_id:
            raise ValueError("请选择两个不同词义")
        _, evidence = compare(phases(self.library.exemplar(word_id)),
                              phases(self.library.exemplar(rival_id)))
        return {"word": vocab[word_id].record(), "rival": vocab[rival_id].record(),
                "evidence": evidence}
