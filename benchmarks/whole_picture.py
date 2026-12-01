"""Does the transformed text give the whole picture? python benchmarks/whole_picture.py

Asks a reader model the same questions about each fixture screenshot three
ways: with the image itself, with the Seivings Claude transform, and with
local OCR text only. Several questions can only be answered from visuals
(which toggles are on, how many bars, bar or line chart), so OCR text alone
should fail them and a good transform should not.

Reports accuracy and the reader's exact input tokens (from the API's usage
field) for each way. Spends real money: about $0.15 with the defaults. It
only calls the API with --run.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from seivings import convert, transform  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"

# expect: every group must match (any alternative in a group, case insensitive).
# reject: none of these may appear.
QUESTIONS = {
    "chat": [
        ("Which conversation in the sidebar is about a database index? Give its exact title.",
         [["sql index question"]], []),
        ("Which file path could not be found? Give the path only.",
         [["/app/config/prod.json"]], []),
        ("Who suggested checking the Dockerfile, the user or the assistant? One word.",
         [["assistant"]], []),
    ],
    "dashboard": [
        ("What is the churn rate, and did it go up or down?",
         [["2.3%"], ["down", "decreas", "-0.4"]], []),
        ("How many bars are in the Daily revenue chart? Answer with a number.",
         [["30"]], []),
        ("Is the Daily revenue chart a bar chart or a line chart? One word.",
         [["bar"]], ["line"]),
    ],
    "form": [
        ("Which field in the form has not been filled in yet? Give its label.",
         [["workflow name"]], ["owner", "repository name", "project name"]),
        ("What repository name has been entered?",
         [["seivings"]], []),
    ],
    "settings": [
        ("Which notification settings are switched on? List their names.",
         [["email alerts"], ["mentions"]], ["weekly digest", "marketing"]),
        ("What does the button at the bottom say?",
         [["save changes"]], []),
    ],
}

READER_SYSTEM = ("Answer each question using only the material provided. If the material "
                 "does not contain the answer, say \"unknown\". Keep each answer short.")

ANSWERS_SCHEMA = {
    "type": "object",
    "properties": {"answers": {"type": "array", "items": {"type": "string"}}},
    "required": ["answers"],
    "additionalProperties": False,
}


def grade(answer: str, expect: list[list[str]], reject: list[str]) -> bool:
    a = answer.lower()
    return all(any(alt in a for alt in group) for group in expect) and not any(r in a for r in reject)


def ask(client, reader: str, material: list[dict], questions: list[str]) -> tuple[list[str], int]:
    numbered = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
    resp = client.beta.messages.create(
        model=reader,
        max_tokens=4000,
        betas=[transform.FALLBACK_BETA],
        fallbacks="default",
        system=READER_SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ANSWERS_SCHEMA}},
        messages=[{"role": "user", "content": material + [
            {"type": "text", "text": f"Questions:\n{numbered}\n\nReturn one answer per question, in order."}]}],
    )
    if resp.stop_reason == "refusal":
        return ["refused"] * len(questions), resp.usage.input_tokens
    text = next(b.text for b in resp.content if getattr(b, "type", None) == "text")
    answers = json.loads(text)["answers"]
    return (answers + ["unknown"] * len(questions))[: len(questions)], resp.usage.input_tokens


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true", help="actually call the API (costs money)")
    ap.add_argument("--reader", default="claude-opus-5-5", help="model that answers the questions")
    ap.add_argument("--model", default=transform.DEFAULT_MODEL, help="model that transforms the images")
    args = ap.parse_args()

    total_q = sum(len(q) for q in QUESTIONS.values())
    if not args.run:
        print(f"{len(QUESTIONS)} screenshots, {total_q} questions, 3 ways each.")
        print(f"Transform model: {args.model}. Reader: {args.reader}. Estimated cost: about $0.15.")
        print("Add --run to call the API (needs ANTHROPIC_API_KEY).")
        return
    if not transform.has_credentials():
        sys.exit("Set ANTHROPIC_API_KEY first.")

    import anthropic

    client = anthropic.Anthropic()
    totals = {k: {"right": 0, "tokens": 0} for k in ("image", "seivings", "local")}
    transform_cost = 0.0
    rows = []
    for name, qa in QUESTIONS.items():
        png = FIXTURES / f"{name}.png"
        questions = [q for q, _, _ in qa]
        seiv = convert(png, engine="claude", model=args.model, client=client)
        local = convert(png, engine="local")
        transform_cost += seiv.transform_cost_usd or 0.0
        image_block = {"type": "image", "source": {
            "type": "base64", "media_type": "image/png",
            "data": base64.standard_b64encode(png.read_bytes()).decode("ascii")}}
        materials = {
            "image": [image_block],
            "seivings": [{"type": "text", "text": f"Screenshot as {seiv.content_kind}:\n{seiv.text}"}],
            "local": [{"type": "text", "text": f"Text found in the screenshot:\n{local.text}"}],
        }
        for way, material in materials.items():
            answers, in_tok = ask(client, args.reader, material, questions)
            totals[way]["tokens"] += in_tok
            for (q, expect, reject), a in zip(qa, answers):
                ok = grade(a, expect, reject)
                totals[way]["right"] += ok
                rows.append((name, way, q, a, ok))

    print("| Way | Correct | Reader input tokens |")
    print("|---|---:|---:|")
    for way, t in totals.items():
        print(f"| {way} | {t['right']} of {total_q} | {t['tokens']:,} |")
    print(f"\nTransform cost ({args.model}): ${transform_cost:.4f}")
    print("\nAnswers:")
    for name, way, q, a, ok in rows:
        print(f"  [{'ok' if ok else 'XX'}] {name} / {way}: {q} -> {a}")


if __name__ == "__main__":
    main()
