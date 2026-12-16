"""Job board parsing, with the HTTP call faked."""

from types import SimpleNamespace

from autoapply.sources import greenhouse


def test_greenhouse_job_without_a_location(monkeypatch):
    data = {"jobs": [{"id": 1, "title": "Data Analyst", "location": {"name": None}},
                     {"id": 2, "title": "Analyst", "location": None},
                     {"id": 3, "title": "Engineer", "location": {"name": "Remote, US"}}]}

    class Client:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, url, params=None): return SimpleNamespace(raise_for_status=lambda: None, json=lambda: data)

    monkeypatch.setattr(greenhouse, "client", Client)
    jobs = greenhouse.fetch("acme")
    assert [j.location for j in jobs] == ["", "", "Remote, US"]
    assert [j.remote for j in jobs] == [None, None, True]
