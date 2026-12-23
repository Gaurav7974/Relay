import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "investigations" / "RCA-001.md"
OUTPUT = ROOT / "investigations" / "evidence" / "worksheet-rca-001.json"

FIELDS = [
    "Reported complaint",
    "Business impact",
    "Environment",
    "Request identifiers",
    "Timeline",
    "Observed evidence",
    "Relevant log references",
    "Relevant database evidence",
    "Confirmed facts",
    "Hypotheses",
    "Alternative explanations",
    "Reproduction steps",
    "Root cause",
    "Workaround",
    "Permanent fix",
    "Escalation notes",
    "Customer communication",
    "Validation",
]

text = SOURCE.read_text(encoding="utf8")
sections = {}
current = None
for line in text.splitlines():
    if line.startswith("## "):
        current = line[3:].strip()
        sections[current] = []
    elif current:
        sections[current].append(line)

notes = {}
for field in FIELDS:
    body = "\n".join(sections.get(field, [])).strip()
    if not body:
        raise SystemExit("Missing section in the worksheet: " + field)
    notes[field] = body

OUTPUT.write_text(
    json.dumps({"notes": notes, "evidence": []}, ensure_ascii=False, indent=1),
    encoding="utf8",
)
print("Wrote", OUTPUT)
print("Fields:", len(notes))
