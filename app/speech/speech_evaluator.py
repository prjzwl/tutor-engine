"""Provider-agnostic transcript comparison for Listen-and-Repeat lessons.

Note: This module evaluates STT word matching only. It does not score pronunciation
or accent quality.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

DISCLAIMER = (
    "Feedback is based on speech-to-text word matching, not pronunciation or accent scoring. "
    "You can retry if a word was misheard."
)

CONTRACTIONS: dict[str, str] = {
    "i'm": "i am",
    "you're": "you are",
    "he's": "he is",
    "she's": "she is",
    "it's": "it is",
    "we're": "we are",
    "they're": "they are",
    "i've": "i have",
    "you've": "you have",
    "we've": "we have",
    "they've": "they have",
    "i'll": "i will",
    "you'll": "you will",
    "he'll": "he will",
    "she'll": "she will",
    "it'll": "it will",
    "we'll": "we will",
    "they'll": "they will",
    "i'd": "i would",
    "you'd": "you would",
    "he'd": "he would",
    "she'd": "she would",
    "we'd": "we would",
    "they'd": "they would",
    "can't": "cannot",
    "won't": "will not",
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
    "couldn't": "could not",
    "wouldn't": "would not",
    "shouldn't": "should not",
    "what's": "what is",
    "where's": "where is",
    "who's": "who is",
    "how's": "how is",
    "that's": "that is",
    "there's": "there is",
    "let's": "let us",
}

_PUNCT_KEEP_APOSTROPHE_RE = re.compile(r"[^\w\s']+")
_APOSTROPHE_ONLY_RE = re.compile(r"(?<!\w)'|'(?!\w)")


@dataclass(frozen=True)
class RepeatEvaluation:
    status: str  # "correct" | "almost_correct" | "try_again"
    status_label: str
    similarity_percent: int
    expected_sentence: str
    recognized_transcript: str
    normalized_expected: str
    normalized_actual: str
    missing_words: list[str]
    extra_words: list[str]
    substituted_words: list[dict[str, str]]
    word_diff: list[dict[str, str]]
    feedback: str
    disclaimer: str = DISCLAIMER


def normalize_text(text: str, allow_contractions: bool = True) -> list[str]:
    """Normalize punctuation, capitalization, whitespace, and optional contractions into words."""
    s = unicodedata.normalize("NFKC", text or "")
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = s.lower()
    s = _PUNCT_KEEP_APOSTROPHE_RE.sub(" ", s)
    s = _APOSTROPHE_ONLY_RE.sub(" ", s)

    tokens: list[str] = []
    for raw in s.split():
        if allow_contractions and raw in CONTRACTIONS:
            tokens.extend(CONTRACTIONS[raw].split())
        else:
            cleaned = raw.replace("'", "").strip()
            if cleaned:
                tokens.append(cleaned)
    return tokens


def evaluate_repeat(
    expected_sentence: str,
    transcript: str,
    *,
    allow_contractions: bool = True,
    correct_threshold: float = 0.90,
    almost_threshold: float = 0.70,
) -> RepeatEvaluation:
    """Compare recognized STT transcript against expected sentence using word-level diff."""
    expected_words = normalize_text(expected_sentence, allow_contractions=allow_contractions)
    actual_words = normalize_text(transcript, allow_contractions=allow_contractions)

    matcher = SequenceMatcher(None, expected_words, actual_words, autojunk=False)
    ratio = matcher.ratio() if expected_words else (1.0 if not actual_words else 0.0)
    similarity_percent = int(round(ratio * 100))

    missing_words: list[str] = []
    extra_words: list[str] = []
    substituted_words: list[dict[str, str]] = []
    word_diff: list[dict[str, str]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for w in expected_words[i1:i2]:
                word_diff.append({"op": "equal", "word": w})
        elif tag == "delete":
            for w in expected_words[i1:i2]:
                missing_words.append(w)
                word_diff.append({"op": "missing", "word": w})
        elif tag == "insert":
            for w in actual_words[j1:j2]:
                extra_words.append(w)
                word_diff.append({"op": "extra", "word": w})
        elif tag == "replace":
            exp_slice = expected_words[i1:i2]
            act_slice = actual_words[j1:j2]
            paired = min(len(exp_slice), len(act_slice))
            for k in range(paired):
                substituted_words.append({"expected": exp_slice[k], "actual": act_slice[k]})
                word_diff.append({"op": "substituted", "expected": exp_slice[k], "actual": act_slice[k]})
            for w in exp_slice[paired:]:
                missing_words.append(w)
                word_diff.append({"op": "missing", "word": w})
            for w in act_slice[paired:]:
                extra_words.append(w)
                word_diff.append({"op": "extra", "word": w})

    if not actual_words:
        status = "try_again"
        status_label = "Try again"
        feedback = "No speech was recognized. Please speak clearly into the microphone and try again."
    elif ratio >= correct_threshold:
        status = "correct"
        status_label = "Correct"
        if not missing_words and not extra_words and not substituted_words:
            feedback = "Correct! Every expected word matched."
        else:
            feedback = "Correct! Your spoken words closely matched the expected sentence."
    elif ratio >= almost_threshold:
        status = "almost_correct"
        status_label = "Almost correct"
        feedback = "Almost correct! Review the highlighted differences and try speaking the sentence again."
    else:
        status = "try_again"
        status_label = "Try again"
        feedback = "Try again. Listen to the sentence once more, then record clearly."

    return RepeatEvaluation(
        status=status,
        status_label=status_label,
        similarity_percent=similarity_percent,
        expected_sentence=expected_sentence,
        recognized_transcript=(transcript or "").strip(),
        normalized_expected=" ".join(expected_words),
        normalized_actual=" ".join(actual_words),
        missing_words=missing_words,
        extra_words=extra_words,
        substituted_words=substituted_words,
        word_diff=word_diff,
        feedback=feedback,
    )
