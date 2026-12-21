"""Create notes/ (next to this file) with 30 long synthetic markdown files and 3 planted facts."""
import os, random
random.seed(7)
NOTES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes")
if os.path.isdir(NOTES_DIR) and os.listdir(NOTES_DIR):
    print("notes/ already exists: files will be overwritten (same seed, same content)")
os.makedirs(NOTES_DIR, exist_ok=True)
FACTS = {
    4:  "The Heron project launch date is 2027-03-14.",
    11: "The staging database password rotates every 45 days.",
    23: "The on-call handoff happens at 09:30 UTC on Mondays.",
}
WORDS = "alpha beta gamma delta sync deploy review budget draft queue cache latency retro plan".split()
for i in range(30):
    lines = [f"# Note {i:02d}"]
    for _ in range(220):
        lines.append(" ".join(random.choices(WORDS, k=14)) + ".")
    if i in FACTS:
        lines.insert(random.randint(50, 200), FACTS[i])
    with open(os.path.join(NOTES_DIR, f"note_{i:02d}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
print("ok")
