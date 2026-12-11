"""The voice check, using a fake Claude client (no API calls)."""

from autoapply import llm, voice
from autoapply.profile import Profile

from test_tailoring_guardrails import PROFILE, B, FakeClient

VOICED = Profile.model_validate({**PROFILE.model_dump(), "writing_style": "Plain.", "never_say": ["just"]})


def test_stock_phrases_and_exact_counts_are_caught():
    assert voice.tells("Getting a score is the easy part. Trusting it is the messier problem.")
    assert voice.tells("The posting talks about owning data quality. That's how I work.")
    assert voice.tells("A matching layer of 12,345 rows.")
    assert voice.tells("Mined 811 calls.")


def test_plain_writing_is_left_alone():
    for text in ("It ran in production, about 80 records a day.", "Helped move more than 400 members in 2025.",
                 "I use the product every day, so I already know it as a user.", "Saved $75,000, up 100%."):
        assert voice.tells(text, ["just"]) == []


def test_tidy_drops_just_and_em_dashes():
    assert voice.tidy("Just applied — I just like data.") == "Applied, I like data."
    assert voice.tidy("It's not just data.") == "It's not just data."   # the rewrite handles this one


def test_surviving_stock_sentences_are_dropped_unless_that_guts_the_text():
    assert voice.drop_tells("I build tools. That's how I work. I like it.", min_words=3) == "I build tools. I like it."
    assert voice.drop_tells("That's how I work.", min_words=3) == "That's how I work."


def test_repeated_phrases_across_letters():
    others = ["I think data is only as good as its source, always.", "Well, data is only as good as its source to me.", "No."]
    assert voice.repeated("Here data is only as good as its source again.", others) == ["data is only as good as its source"]
    assert voice.repeated("Something new and different every single time here.", others) == []


def test_voice_fixes_can_only_cut_or_simplify():
    def run(text):
        check = llm.VoiceCheck(fixes=[llm.VoiceFix(item_id="a", problem="x", text=text)])
        return llm.LLM(VOICED, client=FakeClient([check])).plain_voice({"a": "I own the data model for the sales team."})
    assert run("I own the data model.") == {"a": "I own the data model."}
    assert run("I own the data model for 12 teams.") == {}          # brings in a number
    assert run("I own the data model for the sales team, which is the best part of a job I really love.") == {}   # longer


def test_voice_fixes_never_turn_built_into_helped_build():
    check = llm.VoiceCheck(fixes=[llm.VoiceFix(item_id="a", problem="x", text="I helped build a webhook.")])
    model = llm.LLM(VOICED, client=FakeClient([check]))
    assert model.plain_voice({"a": "I built a webhook in Workato and Apex."}) == {}


def test_written_answers_are_checked_for_voice_then_facts():
    answer = llm.FieldAnswer(key="q", source="written", values=["I built pipelines — and everyone uses them daily at the company."])
    model = llm.LLM(VOICED, client=FakeClient([
        llm.FieldAnswers(answers=[answer]), llm.VoiceCheck(fixes=[]),
        llm.FactCheck(issues=[llm.FactIssue(item_id="q", problem="daily use", fix="I built pipelines.")])]))
    out = model.answer_fields({"company": "X", "title": "Y"}, [{"key": "q", "label": "What have you built?", "type": "textarea"}])
    assert out[0].values == ["I built pipelines."]


def test_project_leads_with_what_it_is():
    data = VOICED.model_dump()
    data["projects"] = [{"id": "app", "name": "App", "bullets": ["Built an app.", "Scores jobs.", "Sends email."]}]
    draft = llm.TailoredResumeOut(summary=PROFILE.summary, experience=[], skills=[], projects=[
        llm.TailoredProject(id="app", include=True, bullets=[B(["app.1"], "Scores jobs."), B(["app.2"], "Sends email.")])])
    resume = llm.LLM(Profile.model_validate(data), client=FakeClient([draft, llm.FactCheck(issues=[])])).tailor_resume(
        {"company": "X", "title": "Y"})
    assert [b.text for b in resume.projects[0].bullets] == ["Built an app.", "Scores jobs."]


def test_stock_sounding_bullet_goes_back_to_the_candidates_wording():
    draft = llm.TailoredResumeOut(
        summary=PROFILE.summary, projects=[], skills=[],
        experience=[llm.TailoredRole(id="acme", bullets=[B(["acme.1"], "Spearheaded seamless Tableau dashboards.")])])
    check = llm.VoiceCheck(fixes=[llm.VoiceFix(item_id="acme#0", problem="buzzwords", text="Ran Tableau dashboards.")])
    resume = llm.LLM(VOICED, client=FakeClient([draft, check, llm.FactCheck(issues=[])])).tailor_resume({"company": "X", "title": "Y"})
    bullet = resume.experience[0].bullets[0]
    assert bullet.text == "Maintained Tableau dashboards." and bullet.reverted


def test_voice_settings_stay_out_of_the_facts():
    p = Profile.model_validate({**VOICED.model_dump(), "voice_good": ["I like FOOBAR."], "voice_bad": ["I hate BAZQUX."]})
    assert "FOOBAR" not in p.to_prompt_yaml() and "BAZQUX" not in p.to_prompt_yaml()
