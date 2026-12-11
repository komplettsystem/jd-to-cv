"""Cover letter rules are split by door: recruiters get the owner's voice, visitors checking their own CV get neutral defaults.
Neither tells the writer to open with a question. Each is editable on its own, and the settings page says where the defaults
came from and what the code checks whatever the rules say."""
import letters
import webfixtures
from service import DEFAULT_LIMITS
from test_caps import setup
from test_upload import upload
from webfixtures import Browser, make_app, public_check, token_of


def test_neither_default_leads_with_a_question_and_they_are_not_the_same_text():
    for rules in (letters.DEFAULT_RULES_RECRUITER, letters.DEFAULT_RULES_SEEKER):
        assert "company's problem" in rules and "Open with the method" not in rules and "questions you would ask" not in rules
        assert "do not open with a question" in rules.lower()
    assert letters.DEFAULT_RULES_RECRUITER != letters.DEFAULT_RULES_SEEKER
    assert "colleague" in letters.DEFAULT_RULES_RECRUITER and "colleague" not in letters.DEFAULT_RULES_SEEKER
    assert "apologise" in letters.DEFAULT_RULES_SEEKER


def test_each_door_uses_its_own_rules_with_the_default_as_the_fallback(tmp_path, monkeypatch):
    _, svc = setup(tmp_path, monkeypatch, {})
    assert svc.letter_rules("recruiter") == letters.DEFAULT_RULES_RECRUITER and svc.letter_rules("seeker") == letters.DEFAULT_RULES_SEEKER
    assert svc.letter_rules() == letters.DEFAULT_RULES_RECRUITER                    # the owner's own letters
    svc.db.set_setting("letter_rules_seeker", "Say it plainly.")
    assert svc.letter_rules("seeker") == "Say it plainly." and svc.letter_rules("recruiter") == letters.DEFAULT_RULES_RECRUITER
    svc.db.set_setting("letter_rules_seeker", "")
    assert svc.letter_rules("seeker") == letters.DEFAULT_RULES_SEEKER


def test_a_letter_is_written_with_the_rules_of_the_door_its_report_came_through(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    svc = app.extensions["svc"]
    svc.db.set_setting("letter_rules", "RECRUITER-RULES-MARKER")
    svc.db.set_setting("letter_rules_seeker", "SEEKER-RULES-MARKER")
    public_check(Browser(app, addr="203.0.113.181"))                                # the automatic letter
    assert "RECRUITER-RULES-MARKER" in webfixtures.SEEN["letter"] and "SEEKER-RULES-MARKER" not in webfixtures.SEEN["letter"]
    b = Browser(app, addr="203.0.113.182")
    token = token_of(upload(b))
    b.post(f"/r/{token}/letter", {"language": "English", "length": "short"})
    assert "SEEKER-RULES-MARKER" in webfixtures.SEEN["letter"] and "RECRUITER-RULES-MARKER" not in webfixtures.SEEN["letter"]


def test_the_writer_is_told_a_question_paragraph_is_optional():
    from llm import agents
    assert "optional" in agents.LETTER_RULES_HEAD.lower() and "greeting, body and closing" in agents.LETTER_RULES_HEAD


def test_the_settings_page_has_two_rule_boxes_with_notes_and_saves_them_separately(tmp_path, monkeypatch):
    app, svc = setup(tmp_path, monkeypatch, {})
    admin = Browser(app, addr="127.0.0.1")
    html = admin.get("/admin/settings").data.decode()
    assert 'id="letter_rules"' in html and 'id="letter_rules_seeker"' in html
    assert "replaces the default" in html and "checked in code" in html and "do not open with a question" in html.lower()
    token = admin.token("/admin/settings")
    r = admin.c.post("/admin/settings", data={"_csrf": token, "section": "letter_rules_seeker", "letter_rules_seeker": "Neutral."},
                     environ_base={"REMOTE_ADDR": "127.0.0.1"}, follow_redirects=True)
    assert b"visitors&#39; own CVs saved" in r.data or b"visitors' own CVs saved" in r.data
    assert svc.db.get_setting("letter_rules_seeker") == "Neutral." and svc.db.get_setting("letter_rules", "") == ""


# --- the three faults found when a generated letter was scored against a hand-written one (2026-12-11) ---

CHUNKS = {"c1": {"id": "c1", "section": "Senior Director, Initech | Paris", "text": "Led the team that cut onboarding from days to minutes."},
          "c2": {"id": "c2", "section": "Senior Director, Initech | Paris", "text": "Adopted C2PA, where I learned to read standards."}}


def letter(*bodies, source="Initech", ids=("c1",)):
    paras = [{"kind": "greeting", "text": "Dear team,"}]
    paras += [{"kind": "body", "text": t, "evidence_ids": list(ids), "source": source} for t in bodies]
    return paras + [{"kind": "closing", "text": "I would be glad to talk."}]


GOOD = "Globex needs its teams to adopt one standard, which is hard while each has its own work. At Initech, the team I led cut onboarding to minutes."


def test_a_lesson_the_cv_does_not_state_is_an_error_and_one_it_states_is_not():
    for lesson in ("That work is where I learned to treat provenance as a requirement.", "It taught me patience.", "I've come to see reuse matters.",
                   "Dabei habe ich viel gelernt."):
        assert "learned or realised" in " ".join(letters.check_letter(letter(GOOD + " " + lesson), CHUNKS, [])["errors"]), lesson
    stated = letters.check_letter(letter(GOOD + " There I learned to read standards.", ids=("c2",)), CHUNKS, [])
    assert stated["ok"]


def test_each_example_names_its_employer_but_a_missing_one_never_withholds_the_letter():
    assert letters.check_letter(letter(GOOD), CHUNKS, [], company="Globex Ltd", opening=True)["redo"] == []
    silent = letters.check_letter(letter("Globex needs a standard. The team I led cut onboarding to minutes."), CHUNKS, [])
    assert silent["ok"] and "from Initech and the letter never says so" in silent["redo"][0] and silent["redo"][0] in silent["warnings"]
    assert "does not name the employer" in letters.check_letter(letter(GOOD, source=""), CHUNKS, [])["redo"][0]
    assert "does not name the employer" in letters.check_letter(letter(GOOD, source="Hooli"), CHUNKS, [])["redo"][0]   # not in the cited line


def test_the_opening_is_about_the_company():
    def redo(text, **kw):
        return " | ".join(letters.check_letter(letter(text), CHUNKS, [], company="Globex Ltd", **{"opening": True, **kw})["redo"])
    for text in ("I led the team at Initech.", "My team at Initech did it.", "At Initech, I led the team.", "Ich habe bei Initech geführt."):
        assert "opens with the writer" in redo(text) and "never names Globex" in redo(text)
        assert redo(text, opening=False) == ""
    assert redo(GOOD) == ""
    assert redo("Innovation at Globex stalls on data. At Initech my team fixed that.") == ""
    two = letters.check_letter(letter(GOOD, "I built one thing.", "I built another."), CHUNKS, [])
    assert any("more than one paragraph" in r for r in two["redo"])


def test_a_usable_first_draft_is_not_traded_for_a_worse_second_one(tmp_path, monkeypatch):
    from llm.agents import Agents
    drafts = [letter("I led it at Initech.", ids=()), letter("I led it at Initech.", ids=("c404",))]
    for d in drafts:
        d[1]["kind"] = "question" if not d[1]["evidence_ids"] else "body"
    drafts[0][1]["text"] = "My question: who decides?"          # usable, opens on the writer
    calls = []
    monkeypatch.setattr(Agents, "letter", lambda self, *a, **k: calls.append(a) or drafts[min(len(calls), 2) - 1])
    app = make_app(tmp_path, monkeypatch)
    svc = app.extensions["svc"]
    token = token_of(public_check(Browser(app, addr="203.0.113.183")))
    run = svc.db.one("SELECT id FROM runs WHERE share_token=?", (token,))["id"]
    (l,) = svc.db.letters_for(run, "shared")
    assert len(calls) == 2 and "open with the company's problem" in calls[1][-1]
    assert l["status"] == "done" and "who decides" in l["content"]


def test_the_owners_own_rules_are_not_held_to_the_built_in_opening(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    svc = app.extensions["svc"]
    svc.db.set_setting("letter_rules", "Open any way you like.")
    seen = []
    real = letters.check_letter
    monkeypatch.setattr(letters, "check_letter", lambda *a, **k: seen.append(k["opening"]) or real(*a, **k))
    public_check(Browser(app, addr="203.0.113.184"))
    svc.db.set_setting("letter_rules", "")
    public_check(Browser(app, addr="203.0.113.185"))
    assert seen[0] is False and seen[-1] is True
