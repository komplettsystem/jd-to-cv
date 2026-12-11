"""Cover letter drafts: the rules, and the checks that run on every draft in code.

The model writes paragraphs and cites the CV lines each one rests on. These checks then decide whether the
draft may be shown as clean. Nothing here sends anything."""
import re

import match

MAX_WORDS = 320
BANNED = ("leverage", "seamless", "seamlessly", "robust", "delve", "unlock", "paradigm", "tapestry",
          "game-changing", "synergy", "cutting-edge", "state-of-the-art", "holistic", "load-bearing")
CLAIM_IN_QUESTION = re.compile(
    r"\bI (led|built|own|owned|ran|run|shipped|designed|wrote|launched|managed|drove|created)\b|\bmy (team|work|experience)\b", re.I)
GAP_PATTERNS = (r"\bnew to me\b", r"\bi am new to\b", r"\bi'm new to\b", r"\bi have not (yet )?worked\b",
                r"\bsteep learning curve\b", r"\bdespite (my )?lack of\b")

# Default rules for the letters. Both open on the company's problem, not on the writer (the owner's decision, 2026-12-11; before that they
# opened with a proof, which read as a list of CV lines). The owner can replace either in the admin settings.
OPENING = """- Open with the company's problem, not with the writer: name the company and say in one or two plain sentences what this team needs solved and what makes it hard, taken from what the posting says. Nothing the posting does not support. Do not open with a question, with flattery, or with "I am excited".
- Follow it in the same paragraph with the cited CV line that speaks to that problem most directly, at the scope the line states."""
THREAD = """- Keep one line of thought: each paragraph picks up something the one before it ended on. Do not walk down the posting's requirements one paragraph at a time, and leave out proof that does not fit the thread.
- At most one paragraph starts with "I"."""

DEFAULT_RULES_RECRUITER = f"""Voice and structure:
{OPENING}
- Then one or two more pieces of proof, each from a cited CV line. Do not turn a team's work into personal work unless the line says it was the person's own.
{THREAD}
- Never mention what is new to the writer or what they lack. Do not address a requirement that is marked not_on_record.
- One question about the role is welcome after the proof, where it helps; never as the opening.
- End with a plain offer to talk. No sign-off flourish.
- Plain and direct, the way a person would say it to a colleague. Under 300 words, no buzzwords, at most one dash in the whole letter."""

DEFAULT_RULES_SEEKER = f"""Voice and structure:
{OPENING}
- Then one or two more pieces of proof, each from a cited CV line. Say only what the cited lines say: do not turn a team's work into personal work unless the line says it was the person's own.
{THREAD}
- Leave out requirements marked not_on_record rather than apologise for them, and do not write about what the writer lacks.
- Where a question about the role helps, ask it after the proof, never as the opening.
- End with a plain offer to talk.
- Plain and professional. Under 300 words, no buzzwords, at most one dash in the whole letter."""

DEFAULT_RULES = DEFAULT_RULES_RECRUITER


# Three ways to open, to be compared blind by the owner (see the letter arena in the admin). "problem" is the default.
VARIANTS = {
    "proof": """Voice and structure:
- Open with the single most relevant proof for this role: one cited CV line, stated at the scope the line states, in the posting's own terms. Do not open with a question, with flattery, or with "I am excited".
- Then one or two more pieces of proof, each from a cited CV line. Do not turn a team's work into personal work unless the line says it was the person's own.
- Never mention what is new to the writer or what they lack. Do not address a requirement that is marked not_on_record.
- One question about the role is welcome after the proof, where it helps; never as the opening.
- End with a plain offer to talk. No sign-off flourish.
- Plain and direct, the way a person would say it to a colleague. Under 300 words, no buzzwords, at most one dash in the whole letter.""",
    "question": """Voice and structure:
- Open with the method: how you would look at this role's problem, as one or two concrete questions you would ask (a question paragraph). Do not open with a claim about yourself, with flattery, or with "I am excited".
- Then one or two pieces of proof, each taken from a cited CV line, stated at the scope the line states. Do not turn a team's work into personal work unless the line says it was the person's own.
- Never mention what is new to the writer or what they lack. Do not address a requirement that is marked not_on_record, except as one of the questions you would ask.
- End with a plain offer to talk. No sign-off flourish.
- Under 300 words, plain sentences, no buzzwords, at most one dash in the whole letter.""",
    "problem": DEFAULT_RULES_RECRUITER,
}
VARIANT_LABELS = {"proof": "Proof first", "question": "Question first", "problem": "Problem first"}

# The letter may say what the person did, not what it taught them, unless the CV says so: a model once wrote "that work is where I learned to
# treat provenance and access as product requirements", which no line said.
LESSON = re.compile(
    r"\b(?:I(?:'ve| have)?(?: also| since)? (?:learned|learnt|realised|realized|discovered|c[ao]me to (?:see|believe|understand|realise|realize|appreciate))"
    r"|(?:taught|showed) me|made me (?:realise|realize|see|understand)|habe ich (?:\w+ ){0,4}gelernt|ich habe (?:\w+ ){0,4}gelernt|hat mi(?:r|ch) (?:\w+ ){0,3}(?:gezeigt|gelehrt))\b", re.I)
WRITER_FIRST = re.compile(r"(?:I|I'm|I've|My|Ich|Mein|Meine)\b|(?:As an?|At [^,.]{2,40},|With (?:over|more than|my)) (?:I\b)?")
COMPANY_FILLER = {"the", "gmbh", "inc", "ltd", "llc", "spa", "srl", "group", "company", "and", "corp", "corporation", "limited"}


# A place in a CV section title is where a job was located, not where the person lives; a model once wrote "I am based in Paris / Milan" from one.
LIVES_IN = re.compile(r"\b(?:I(?:'m| am)(?: currently)? (?:based|located|living)|I live|I(?:'m| am) from|based in|living in)\b[^.!?\n]{0,40}", re.I)


def default_rules(door):
    return DEFAULT_RULES_SEEKER if door == "seeker" else DEFAULT_RULES_RECRUITER


def words(text):
    return len(re.findall(r"\b[\w'-]+\b", text))


def render(paragraphs):
    return "\n\n".join(p["text"].strip() for p in paragraphs)


def _style(paragraphs, chunks_by_id, text, company, opening):
    """What is worth one more draft but never a reason to withhold a letter: the source of each example, and how the letter opens."""
    redo = []
    for i, p in enumerate(paragraphs):
        cited = [chunks_by_id[e] for e in p.get("evidence_ids") or [] if e in chunks_by_id]
        if p.get("kind") != "body" or not cited:
            continue
        source = " ".join((p.get("source") or "").split())
        if not source or not any(source.lower() in f"{c['section']} {c['text']}".lower() for c in cited):
            redo.append(f"paragraph {i + 1} does not name the employer or project its example comes from (give it in source, copied from a cited line or its section, and say it in the letter)")
        elif source.lower() not in text.lower():
            redo.append(f"paragraph {i + 1} uses an example from {source} and the letter never says so")
    first = next((p["text"].strip() for p in paragraphs if p.get("kind") != "greeting"), "")
    if opening and WRITER_FIRST.match(first):
        redo.append("the letter opens with the writer; open with the company's problem")
    name = [w for w in re.findall(r"[\w&]+", company.lower()) if len(w) > 2 and w not in COMPANY_FILLER]
    if opening and name and not any(re.search(rf"\b{re.escape(w)}", text, re.I) for w in name):
        redo.append(f"the letter never names {company}")
    if sum(bool(re.match(r"(?:I|I'm|I've|Ich)\b", p["text"].strip())) for p in paragraphs if p.get("kind") == "body") > 1:
        redo.append("more than one paragraph starts with \"I\"")
    return redo


def check_letter(paragraphs, chunks_by_id, items, max_words=MAX_WORDS, company="", opening=False):
    """errors make the draft unusable until fixed; redo is worth one more draft; warnings are for the reader to judge.
    `opening` says whether the letter was asked to open on the company's problem."""
    text = render(paragraphs)
    n = words(text)
    errors, warnings = [], []
    if n > max_words:
        errors.append(f"{n} words, over the limit of {max_words}")
    hits = sorted({b for b in BANNED if re.search(rf"\b{re.escape(b)}\b", text, re.I)})
    if hits:
        errors.append("banned words: " + ", ".join(hits))
    for pat in GAP_PATTERNS:
        m = re.search(pat, text, re.I)
        if m:
            errors.append(f"gap line: \"{m.group(0)}\"")
    for i, p in enumerate(paragraphs):
        ids = p.get("evidence_ids") or []
        bad = [e for e in ids if e not in chunks_by_id]
        if bad:
            errors.append(f"paragraph {i + 1} cites lines that do not exist: {', '.join(bad)}")
        if p.get("kind") == "body" and not ids:
            errors.append(f"paragraph {i + 1} states things with no CV line behind it")
        if p.get("kind") == "question" and CLAIM_IN_QUESTION.search(p["text"]):
            errors.append(f"paragraph {i + 1} is a question paragraph but makes a claim about the writer")
        lesson = LESSON.search(p["text"])
        if lesson and lesson.group(0).lower() not in " ".join(chunks_by_id[e]["text"] for e in ids if e in chunks_by_id).lower():
            errors.append(f"paragraph {i + 1} says what the writer learned or realised (\"{lesson.group(0)}\"), which no cited line states")
    where = LIVES_IN.search(text)
    if where:
        errors.append(f"says where the writer lives or is based (\"{where.group(0)}\"), which no CV line states")
    dashes = len(re.findall(r"[—–]| - ", text))
    if n and dashes / n * 100 > 1.0:
        warnings.append(f"{dashes} dashes in {n} words")
    lowered = set(match.tokens(text))
    for it in items:
        if match.effective_verdict(it) != "not_on_record":
            continue
        want = set(match.tokens(it["text"]))
        if len(want) >= 3 and len(want & lowered) / len(want) >= 0.6:
            warnings.append(f"touches a requirement that is not shown: {it['text'][:90]}")
    redo = _style(paragraphs, chunks_by_id, text, company, opening)
    return {"words": n, "errors": errors, "redo": redo, "warnings": warnings + redo, "ok": not errors}
