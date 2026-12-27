from pathlib import Path
from urllib.parse import quote

import pypdfium2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Resume, ResumeScore
from app.services import resumes as resumes_service
from app.utils.pdf import read_pdf

API = "/api/v1/resumes"
# A PDF saved from a browser, with Bangla and English text
BANGLA_PDF = Path("tests/files/resume_bangla.pdf").read_bytes()
FULL = {
    "name": "আবু রায়হান",
    "email": "abu@example.com",
    "phone": "01700-000000",
    "summary": "Student who builds web apps",
    "education": "BSc in CSE\nSoutheast University",
    "skills": "Python, SQL",
    "projects": "Library system — ১২০ জন ব্যবহারকারী 🚀",
    "experience": "Club member",
}


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user(full_name="Nusrat Jahan", phone="01700")[1]


def create(client: TestClient, headers: dict, **body):
    return client.post(API, json=body, headers=headers)


def upload(client: TestClient, headers: dict, data: bytes, name: str = "My CV.pdf"):
    return client.post(f"{API}/upload", files={"resume": (name, data)}, headers=headers)


def points(client: TestClient, headers: dict) -> int:
    return client.get("/api/v1/me", headers=headers).json()["rating_points"]


def empty_pdf(pages: int = 1) -> bytes:
    document = pypdfium2.PdfDocument.new()
    for _ in range(pages):
        document.new_page(200, 200)
    path = Path("/tmp/empty.pdf")
    document.save(path)
    return path.read_bytes()


def test_new_resume_starts_with_what_we_know(client: TestClient, student):
    saved = create(client, student).json()
    assert saved["title"] == "My resume"
    assert saved["content"]["name"] == "Nusrat Jahan"
    assert saved["content"]["phone"] == "01700"
    assert (saved["percent"], saved["is_completed"]) == (38, False)  # 3 of 8 sections


def test_fill_in_step_by_step_and_get_points_once(client: TestClient, student):
    resume = create(client, student, title="First", content={}).json()
    assert resume["percent"] == 0
    url = f"{API}/{resume['id']}"
    for section, text in FULL.items():
        assert points(client, student) == 0
        saved = client.patch(url, json={"content": {section: text}}, headers=student).json()
    assert saved["content"] == FULL
    assert (saved["percent"], saved["is_completed"]) == (100, True)
    assert points(client, student) == 50

    client.patch(url, json={"content": {"summary": " "}}, headers=student)
    assert client.get(url, headers=student).json()["is_completed"] is False
    client.patch(url, json={"title": "New name", "content": FULL}, headers=student)
    create(client, student, content=FULL)
    assert upload(client, student, BANGLA_PDF).status_code == 201
    assert points(client, student) == 50
    titles = [resume["title"] for resume in client.get(API, headers=student).json()]
    assert sorted(titles) == ["My CV", "My resume", "New name"]


@pytest.mark.parametrize(
    "body",
    [
        {"title": " "},
        {"content": {"hobby": "x"}},
        {"content": {"summary": "x" * 3001}},
        {"content": None},
        {"source": "uploaded"},
    ],
)
def test_wrong_changes_are_rejected(client: TestClient, student, body: dict):
    url = f"{API}/{create(client, student).json()['id']}"
    assert client.patch(url, json=body, headers=student).status_code == 422


def test_download_a_resume_with_bangla_text(client: TestClient, student, tmp_path: Path):
    resume = create(client, student, title="আমার CV/1", content=FULL).json()
    response = client.get(f"{API}/{resume['id']}/download", headers=student)
    assert response.headers["content-type"] == "application/pdf"
    assert quote("আমার CV/1.pdf", safe="") in response.headers["content-disposition"]
    (tmp_path / "out.pdf").write_bytes(response.content)
    text = read_pdf(tmp_path / "out.pdf")
    for part in ("abu@example.com", "Education", "Southeast University", "ব্যবহারকারী", "Club"):
        assert part in text

    # Works with nothing in it, and with more text than one page
    for content in ({}, {"summary": "word " * 599, "projects": "x" * 3000}):
        resume = create(client, student, content=content).json()
        response = client.get(f"{API}/{resume['id']}/download", headers=student)
        assert response.content.startswith(b"%PDF-")


def test_upload_and_download_the_same_file(client: TestClient, student, uploads: Path):
    saved = upload(client, student, BANGLA_PDF, name="../আমার  র‍্যাম.exe").json()
    assert (saved["title"], saved["source"]) == ("আমার র‍্যাম", "uploaded")
    assert (saved["percent"], saved["content"]) == (100, None)
    assert points(client, student) == 50
    response = client.get(f"{API}/{saved['id']}/download", headers=student)
    assert response.content == BANGLA_PDF

    url = f"{API}/{saved['id']}"
    assert client.patch(url, json={"content": FULL}, headers=student).status_code == 409
    assert client.patch(url, json={"title": "Better"}, headers=student).json()["title"] == "Better"
    # Never public, unlike the photos
    file = next((uploads / "resumes").iterdir())
    assert client.get(f"/uploads/resumes/{file.name}").status_code == 404
    file.unlink()
    assert client.get(f"{API}/{saved['id']}/download", headers=student).status_code == 404


def test_bangla_text_is_read_correctly(tmp_path: Path):
    (tmp_path / "a.pdf").write_bytes(BANGLA_PDF)
    text = read_pdf(tmp_path / "a.pdf")
    assert "আমি কম্পিউটার বিজ্ঞানের শিক্ষার্থী। ক্ষুদ্র প্রকল্প, স্ক্রিপ্ট" in text


def test_bad_files_are_rejected_and_not_kept(client: TestClient, student, uploads: Path):
    scan = upload(client, student, empty_pdf())
    assert scan.status_code == 422
    assert "can't find text" in scan.json()["message"]
    assert upload(client, student, empty_pdf(pages=11)).status_code == 422
    assert upload(client, student, b"%PDF-1.7 broken").status_code == 422
    assert upload(client, student, b"\x89PNG\r\n\x1a\n").status_code == 415
    too_big = BANGLA_PDF.ljust(5 * 1024 * 1024 + 1, b"0")
    assert upload(client, student, too_big).status_code == 413
    assert list((uploads / "resumes").iterdir()) == []
    assert client.get(API, headers=student).json() == []
    assert points(client, student) == 0


def test_newest_job_score_is_shown(client: TestClient, db: Session, student):
    resume = create(client, student).json()
    assert resume["job_score"] is None
    for score, feedback in ((40, "Old"), (72.5, "New")):
        db.add(ResumeScore(resume_id=resume["id"], score=score, feedback=feedback))
        db.commit()
    # In one test the database clock stands still, so the order is set by hand
    old = db.query(ResumeScore).filter_by(feedback="Old").one()
    old.created_at = old.created_at.replace(year=2020)
    db.commit()
    db.expire_all()
    saved = client.get(f"{API}/{resume['id']}", headers=student).json()
    assert (saved["job_score"], saved["score_feedback"]) == (72.5, "New")
    assert client.get(API, headers=student).json()[0]["job_score"] == 72.5


def test_nobody_can_reach_the_resume_of_someone_else(client: TestClient, student, make_user):
    mine = create(client, student).json()["id"]
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    for method, path in (("GET", ""), ("PATCH", ""), ("GET", "/download")):
        url = f"{API}/{mine}{path}"
        assert client.request(method, url, json={"title": "x"}).status_code == 401
        assert client.request(method, url, json={"title": "x"}, headers=other).status_code == 404
        assert client.request(method, url, json={"title": "x"}, headers=admin).status_code == 404
    assert client.get(API, headers=other).json() == []


def test_number_of_resumes_has_a_limit(client: TestClient, db: Session, make_user, monkeypatch):
    monkeypatch.setattr(resumes_service, "MAX_RESUMES", 2)
    _, headers = make_user()
    assert create(client, headers).status_code == 201
    assert create(client, headers).status_code == 201
    assert create(client, headers).status_code == 409
    assert upload(client, headers, BANGLA_PDF).status_code == 409
    assert db.query(Resume).count() == 2
