"""Everything the candidate sends uses the plain hyphen he types: never an en dash or an em dash."""

from markupsafe import Markup

from autoapply import voice
from autoapply.apply import mapping
from autoapply.llm import ResumeBullet, ResumeProject, ResumeRole, TailoredResume
from autoapply.profile import Profile
from autoapply.resume_render import LAYOUT, LAYOUT_OPTIONS, _env

PROFILE = Profile.model_validate({
    "personal": {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com",
                 "location": {"city": "New York", "state": "NY"}},
    "summary": "Builds pipelines.",
    "education": [{"school": "State U — School of Management", "degree": "B.S.", "start": "2018", "end": "2022"}],
})
RESUME = TailoredResume(
    summary="I build pipelines — and the reports on top.",
    experience=[ResumeRole(id="a", company="Acme", title="Data Engineer", location="Remote", start="2024",
                           end="Present", bullets=[ResumeBullet(text="Cut a 3–5 day wait to hours.", source_ids=["a.0"])])],
    projects=[ResumeProject(id="p", name="App", url="", dates="2024 – 2026",
                            bullets=[ResumeBullet(text="Shipped an app.", source_ids=["p.0"])])],
    skills=[])


def test_tidy_turns_en_dashes_into_hyphens():
    assert voice.tidy("Ran 3–5 tests a day – mostly SQL — and Python.") == "Ran 3-5 tests a day - mostly SQL, and Python."


def test_plain_dashes_keeps_names_readable():
    assert voice.plain_dashes("State U — School of Management, 2024 – 2026") == "State U - School of Management, 2024 - 2026"


def test_rendered_resume_has_no_en_or_em_dashes():
    for layout in ("resume", "resume_classic", "resume_modern", "resume_refined"):
        html = _env.get_template(f"{layout}.html.j2").render(
            p=PROFILE, r=RESUME, paper="Letter", contact=[Markup("New York, NY")], Markup=Markup, font_pt=10,
            line_height=1.3, opt=LAYOUT_OPTIONS if layout == LAYOUT else {})
        assert "–" not in html and "—" not in html, layout
        assert "2024 - Present" in html and "3-5 day" in html


def test_school_answer_stops_at_the_dash():
    field = {"label": "School", "type": "text"}
    assert mapping.deterministic(field, PROFILE) == "State U"
    plain = PROFILE.model_copy(update={"education": [PROFILE.education[0].model_copy(
        update={"school": "State U - School of Management"})]})
    assert mapping.deterministic(field, plain) == "State U"
