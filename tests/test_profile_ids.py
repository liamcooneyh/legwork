"""Bullet ids stay with their bullet when others are added, edited, or removed."""

from autoapply.profile import Profile

BASE = {"personal": {"first_name": "Jane", "last_name": "Doe", "email": "jane@example.com"},
        "experience": [{"id": "acme", "company": "Acme", "title": "Analyst", "start": "2022",
                        "bullets": ["Built reports.", "Ran the survey.", "Cleaned data."]}]}


def ids(p: Profile) -> list[str]:
    return [i for i, _ in p.experience[0].bullet_ids()]


def test_existing_profiles_keep_their_old_ids():
    assert ids(Profile.model_validate(BASE)) == ["acme.0", "acme.1", "acme.2"]


def test_removing_a_bullet_doesnt_renumber_the_rest():
    data = Profile.model_validate(BASE).model_dump()
    role = data["experience"][0]
    del role["bullets"][1], role["bullet_keys"][1]
    p = Profile.model_validate(data)
    assert ids(p) == ["acme.0", "acme.2"]
    data = p.model_dump()
    data["experience"][0]["bullets"].append("Shipped the dashboard.")     # added with no id
    assert ids(Profile.model_validate(data)) == ["acme.0", "acme.2", "acme.3"]   # 1 is never reused


def test_ids_survive_a_save_and_reload():
    p = Profile.model_validate(BASE)
    data = p.model_dump()
    data["experience"][0]["bullets"][0] = "Built weekly reports."        # edited text keeps its id
    again = Profile.model_validate(Profile.model_validate(data).model_dump())
    assert dict(again.experience[0].bullet_ids())["acme.0"] == "Built weekly reports."
