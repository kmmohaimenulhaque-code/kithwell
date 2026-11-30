"""Git-style hospital discharge diff engine.

Compares a home medication list with a discharge list and classifies
every medication as Added, Modified, Stopped/Held, Unchanged, or a
Silent Omission (present at home, absent at discharge, with no note).
"""
from __future__ import annotations


def _norm(name: str) -> str:
    return " ".join(str(name or "").strip().lower().split())


def _by_name(meds: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for med in meds or []:
        name = med.get("name", "") if isinstance(med, dict) else str(med)
        key = _norm(name)
        if key:
            out[key] = med if isinstance(med, dict) else {"name": str(med)}
    return out


def diff_discharge(home_meds: list[dict], discharge_meds: list[dict]) -> dict:
    home = _by_name(home_meds)
    discharge = _by_name(discharge_meds)
    added, modified, stopped, unchanged, silent = [], [], [], [], []
    for key, med in discharge.items():
        if key not in home:
            added.append(med)
        else:
            home_med = home[key]
            home_dose = str(home_med.get("dose", "")).strip().lower()
            disc_dose = str(med.get("dose", "")).strip().lower()
            home_sched = str(home_med.get("schedule", "")).strip().lower()
            disc_sched = str(med.get("schedule", "")).strip().lower()
            if home_dose != disc_dose or home_sched != disc_sched:
                modified.append({"home": home_med, "discharge": med})
            else:
                unchanged.append(med)
    for key, med in home.items():
        if key not in discharge:
            note = str(med.get("note", "") or med.get("notes", "")).strip()
            status = str(med.get("status", "")).strip().lower()
            if status in {"stopped", "held"} or "stop" in note.lower() or "hold" in note.lower():
                stopped.append(med)
            else:
                silent.append(med)
    return {
        "added": added,
        "modified": modified,
        "stopped_held": stopped,
        "silent_omissions": silent,
        "unchanged": unchanged,
        "counts": {
            "added": len(added),
            "modified": len(modified),
            "stopped_held": len(stopped),
            "silent_omissions": len(silent),
            "unchanged": len(unchanged),
        },
    }


def checklist_72h(diff: dict) -> list[dict]:
    items = [
        {"hour": "0-24", "task": "Confirm every Silent Omission with the discharging clinician or pharmacist before restarting or stopping anything.", "done": False},
        {"hour": "0-24", "task": "Fill new (Added) prescriptions and check supply for the next 7 days.", "done": False},
        {"hour": "24-48", "task": "Reconcile Modified doses: update the pill organiser and the medication schedule.", "done": False},
        {"hour": "24-48", "task": "Book the follow-up appointment and confirm who to call after hours.", "done": False},
        {"hour": "48-72", "task": "Review Stopped/Held medicines: confirm why each was stopped and whether it resumes.", "done": False},
        {"hour": "48-72", "task": "Complete the first 72-hour dose log and share the I-PASS handoff with the care circle.", "done": False},
    ]
    if diff.get("counts", {}).get("silent_omissions"):
        items.insert(0, {"hour": "0-4", "task": "URGENT: resolve silent omissions first - do not guess. Call the pharmacy or discharge team.", "done": False})
    return items
