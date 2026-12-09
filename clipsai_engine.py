"""Transcript segmentation and candidate discovery for the local ClipsAI-compatible mode."""

import hashlib
import re

from psychology_engine import deduplicate_candidates


def discover(words, settings):
    minimum, maximum = settings["min_duration"], settings["max_duration"]
    target = settings["clip_count"]
    boundaries = [0]
    for index, word in enumerate(words[:-1]):
        gap = words[index + 1]["start"] - word["end"]
        if gap >= .45 or re.search(r'[.!?]["\u2019\u201d)]*$', word["text"]) or (
            words[index + 1]["start"] - words[boundaries[-1]]["start"] >= max(2, minimum * .65)
        ):
            boundaries.append(index + 1)
    boundaries.append(len(words))
    proposals = []
    ideal = (minimum + maximum) / 2
    for position, first in enumerate(boundaries[:-1]):
        alternatives = []
        for next_position in range(position + 1, len(boundaries)):
            stop = boundaries[next_position]
            first_word, last_word = words[first], words[stop - 1]
            duration = last_word["end"] - first_word["start"]
            if duration > maximum:
                break
            if duration < minimum:
                continue
            density = (stop - first) / duration
            sentence_end = bool(re.search(r'[.!?]["\u2019\u201d)]*$', last_word["text"]))
            # Prefer complete thoughts around the middle of the duration range.
            score = 40 + int(20 * (1 - min(1, abs(ideal - duration) / max(1, ideal))))
            score += min(15, int(density * 4)) + 10 * sentence_end
            alternatives.append((score, stop, sentence_end))
        if not alternatives:
            continue
        score, stop, sentence_end = max(alternatives)
        left, right = words[first], words[stop - 1]
        excerpt = " ".join(word["text"] for word in words[first:stop])
        evidence = " ".join(word["text"] for word in words[first:min(stop, first + 12)])[:300].rsplit(" ", 1)[0]
        if not evidence:
            evidence = words[first]["text"]
        token = hashlib.sha256(f"{left['id']}\x00{right['id']}".encode()).hexdigest()[:14]
        proposals.append({
            "id": f"c_{token}", "start_word_id": left["id"], "end_word_id": right["id"],
            "source_start": left["start"], "source_end": right["end"],
            "title": " ".join(excerpt.split()[:8])[:100], "theme": "Transcript segment",
            "evidence": evidence, "confidence": "low", "score": score,
            "scores": {"hook": 0, "curiosity": 0, "emotion": 0, "clarity": 15 if sentence_end else 8, "payoff": 0},
            "reasons": {"clarity": "Transcript punctuation, pauses and timing.",
                        "hook": "Requires editorial review.", "curiosity": "Requires editorial review.",
                        "emotion": "Requires editorial review.", "payoff": "Requires editorial review."},
            "context_note": "Selected from the local transcript; check context during review.",
            "_local_selection": True,
        })
    # Cap comparisons on long sources while permitting alternatives for the critic.
    proposals.sort(key=lambda row: (-row["score"], row["source_start"]))
    distinct, duplicates = deduplicate_candidates(proposals[:max(120, target * 24)])
    return {"candidates": distinct[:max(18, target * 6)], "rejected": duplicates, "warnings": []}
