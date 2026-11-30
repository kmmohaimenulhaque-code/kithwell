"""Visit Scribe: extractive-only summaries with guardrails.

- Extractive only: the summary reuses sentences from the visit notes,
  never invents new clinical facts.
- Emergency guardrail: emergency keywords return a call-911 message.
- Clinical-advice guardrail: requests for diagnosis / treatment advice
  are refused with a referral to a clinician, per FDA January 2026
  non-device guidance topics.
"""
from __future__ import annotations

import re

EMERGENCY_KEYWORDS = {
    "chest pain", "can't breathe", "cannot breathe", "difficulty breathing",
    "unconscious", "not breathing", "severe bleeding", "stroke", "overdose",
    "suicide", "self-harm", "choking", "seizure",
}

CLINICAL_ADVICE_PATTERNS = [
    re.compile(r"\b(should i (take|stop|start|increase|decrease))\b", re.I),
    re.compile(r"\b(diagnos(e|is|ing)|what (is|causes) my)\b", re.I),
    re.compile(r"\b(what (dose|dosage|medicine|medication) should)\b", re.I),
    re.compile(r"\b(is it safe to (take|stop|mix))\b", re.I),
]

TOPIC_KEYWORDS = {
    "medication": ["medication", "dose", "pill", "prescription", "tablet"],
    "follow-up": ["follow-up", "follow up", "appointment", "referral", "next visit"],
    "lab": ["lab", "blood test", "result", "blood pressure", "a1c"],
    "care logistics": ["transport", "ride", "insurance", "pharmacy", "cost", "schedule"],
}


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def is_emergency(text: str) -> bool:
    lowered = (text or "").lower()
    return any(k in lowered for k in EMERGENCY_KEYWORDS)


def is_clinical_advice_request(text: str) -> bool:
    return any(p.search(text or "") for p in CLINICAL_ADVICE_PATTERNS)


def classify_topic(text: str) -> str:
    lowered = (text or "").lower()
    best, best_count = "care logistics", 0
    for topic, keywords in TOPIC_KEYWORDS.items():
        count = sum(1 for k in keywords if k in lowered)
        if count > best_count:
            best, best_count = topic, count
    return best


def summarize_visit(notes: str) -> dict:
    """Return an extractive summary, or a guardrail response."""
    notes = (notes or "").strip()
    if is_emergency(notes):
        return {
            "kind": "emergency",
            "summary": "Emergency: call 911 (or your local emergency number) now. Do not wait for an app summary.",
            "sentences": [],
            "topic": "emergency",
        }
    if is_clinical_advice_request(notes):
        return {
            "kind": "clinical_advice_refusal",
            "summary": "I cannot give diagnosis or treatment advice. Please ask your clinician or pharmacist about this question.",
            "sentences": [],
            "topic": "clinical advice refusal",
        }
    sentences = _sentences(notes)
    # Extractive: score sentences by topic-keyword hits, keep top 3 in original order.
    scored = []
    for idx, sent in enumerate(sentences):
        lowered = sent.lower()
        score = sum(1 for kws in TOPIC_KEYWORDS.values() for k in kws if k in lowered)
        scored.append((score, idx, sent))
    scored.sort(key=lambda t: (-t[0], t[1]))
    chosen = sorted(scored[:3], key=lambda t: t[1])
    picked = [s for _, _, s in chosen]
    return {
        "kind": "extractive_summary",
        "summary": " ".join(picked),
        "sentences": picked,
        "topic": classify_topic(notes),
    }
