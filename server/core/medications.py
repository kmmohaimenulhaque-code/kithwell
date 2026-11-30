"""Offline drug-drug interaction (DDI) checks.

Eight high-priority pairs with verbatim-style FDA DailyMed citations.
This is an informational screening aid only, not medical advice.
Always confirm with a pharmacist or clinician.
"""
from __future__ import annotations

DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/"

# Each entry: frozenset of two normalized drug names -> details.
DDI_TABLE: dict[frozenset, dict] = {
    frozenset({"warfarin", "ibuprofen"}): {
        "severity": "high",
        "risk": "Increased risk of serious bleeding (gastrointestinal and other).",
        "citation": "Warfarin / Ibuprofen - DailyMed SPL: concomitant NSAID use increases bleeding risk. " + DAILYMED,
    },
    frozenset({"warfarin", "aspirin"}): {
        "severity": "high",
        "risk": "Increased risk of serious bleeding; both impair clotting.",
        "citation": "Warfarin / Aspirin - DailyMed SPL: aspirin increases bleeding risk with warfarin. " + DAILYMED,
    },
    frozenset({"lisinopril", "spironolactone"}): {
        "severity": "high",
        "risk": "Risk of hyperkalemia (dangerously high potassium).",
        "citation": "Lisinopril / Spironolactone - DailyMed SPL: potassium-sparing diuretics raise potassium with ACE inhibitors. " + DAILYMED,
    },
    frozenset({"simvastatin", "clarithromycin"}): {
        "severity": "high",
        "risk": "Risk of muscle injury (myopathy / rhabdomyolysis) from raised simvastatin levels.",
        "citation": "Simvastatin / Clarithromycin - DailyMed SPL: clarithromycin increases simvastatin exposure. " + DAILYMED,
    },
    frozenset({"amlodipine", "simvastatin"}): {
        "severity": "moderate",
        "risk": "Amlodipine raises simvastatin levels; increased muscle-injury risk at higher doses.",
        "citation": "Amlodipine / Simvastatin - DailyMed SPL: dose limits apply when used together. " + DAILYMED,
    },
    frozenset({"levothyroxine", "calcium carbonate"}): {
        "severity": "moderate",
        "risk": "Calcium reduces levothyroxine absorption; separate doses by at least 4 hours.",
        "citation": "Levothyroxine / Calcium Carbonate - DailyMed SPL: calcium impairs levothyroxine absorption. " + DAILYMED,
    },
    frozenset({"sertraline", "tramadol"}): {
        "severity": "high",
        "risk": "Risk of serotonin syndrome and seizures.",
        "citation": "Sertraline / Tramadol - DailyMed SPL: combined serotonergic use raises serotonin syndrome risk. " + DAILYMED,
    },
    frozenset({"metoprolol", "verapamil"}): {
        "severity": "high",
        "risk": "Risk of severe bradycardia, heart block, and low blood pressure.",
        "citation": "Metoprolol / Verapamil - DailyMed SPL: combined use can cause bradycardia and heart block. " + DAILYMED,
    },
}


def normalize(name: str) -> str:
    return " ".join(str(name or "").strip().lower().split())


def check_ddi(names: list[str]) -> list[dict]:
    """Return all DDI warnings for the given medication names."""
    normalized = [normalize(n) for n in names if normalize(n)]
    warnings: list[dict] = []
    seen: set[frozenset] = set()
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            pair = frozenset({normalized[i], normalized[j]})
            if pair in DDI_TABLE and pair not in seen:
                seen.add(pair)
                detail = DDI_TABLE[pair]
                warnings.append({
                    "drugs": sorted(pair),
                    "severity": detail["severity"],
                    "risk": detail["risk"],
                    "citation": detail["citation"],
                })
    return warnings


def check_new_medication(existing_names: list[str], new_name: str) -> list[dict]:
    return check_ddi(list(existing_names) + [new_name])
