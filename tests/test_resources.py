import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Menu, ResourceCategory, UserMenu

API = "/api/v1"


@pytest.fixture
def admin(make_user) -> dict[str, str]:
    return make_user("admin@seu.edu.bd", role="admin")[1]


@pytest.fixture
def categories(db: Session) -> dict[str, int]:
    return {category.name: category.id for category in db.scalars(select(ResourceCategory))}


@pytest.fixture
def body(categories) -> dict:
    return {
        "title": "CS50 Python",
        "url": "https://pll.harvard.edu/course/cs50",
        "source_name": "Harvard University",
        "category_id": categories["Programming & Development"],
    }


def add(client: TestClient, admin: dict, body: dict, **changes):
    return client.post(f"{API}/resources", json=body | changes, headers=admin)


def test_who_can_read_and_manage(client: TestClient, make_user, admin, body):
    _, student = make_user()
    saved = add(client, admin, body).json()
    for path in ("/resource-categories", "/social-links", "/resources"):
        assert client.get(f"{API}{path}").status_code == 401
        assert client.get(f"{API}{path}", headers=student).status_code == 200
    one = f"{API}/resources/{saved['id']}"
    assert add(client, student, body).status_code == 403
    assert client.patch(one, json={"title": "x"}, headers=student).status_code == 403
    assert client.delete(one, headers=student).status_code == 403
    assert client.get(f"{API}/resources", headers=student).json() == [saved]


def test_removed_menu_closes_the_apis(client: TestClient, db: Session, make_user):
    user, headers = make_user()
    for slug in ("resources", "jobs"):
        menu_id = db.scalar(select(Menu.id).where(Menu.slug == slug))
        db.add(UserMenu(user_id=user.id, menu_id=menu_id, is_allowed=False))
    db.commit()
    assert client.get(f"{API}/resources", headers=headers).status_code == 403
    assert client.get(f"{API}/jobs", headers=headers).status_code == 403


def test_categories_and_social_links(client: TestClient, admin):
    names = [c["name"] for c in client.get(f"{API}/resource-categories", headers=admin).json()]
    assert names[0] == "Programming & Development" and names[-1] == "Career Growth"
    assert len(names) == 5
    # YouTube is hidden until it has a real address
    links = client.get(f"{API}/social-links", headers=admin).json()
    assert [link["platform"] for link in links] == ["Facebook"]


def test_filters_and_search(client: TestClient, admin, body, categories):
    add(client, admin, body, is_free=True, is_featured=True)
    web = categories["Web Development"]
    add(client, admin, body, title="Django", source_name="Rabbil", category_id=web)
    add(client, admin, body, title="100% CSS", source_name="MDN", category_id=web, is_free=True)

    def find(**params) -> list[str]:
        response = client.get(f"{API}/resources", params=params, headers=admin)
        return [item["title"] for item in response.json()]

    assert find() == ["CS50 Python", "100% CSS", "Django"]  # featured first, then newest
    assert find(category_id=web) == ["100% CSS", "Django"]
    assert find(is_featured=True) == ["CS50 Python"]
    assert find(is_free=False) == ["Django"]
    assert find(is_free=True, category_id=web) == ["100% CSS"]
    assert find(search="dJANGO") == ["Django"]
    assert find(search="harvard") == ["CS50 Python"]
    assert find(search="%") == ["100% CSS"]
    assert find(search="nothing") == []


def test_update_and_delete(client: TestClient, admin, body, categories):
    saved = add(client, admin, body, description="Good").json()
    url = f"{API}/resources/{saved['id']}"
    changes = {"is_featured": True, "category_id": categories["Career Growth"], "description": ""}
    changed = client.patch(url, json=changes, headers=admin).json()
    assert changed["is_featured"] is True
    assert changed["category"]["name"] == "Career Growth"
    assert changed["description"] is None
    assert changed["title"] == saved["title"]

    assert client.patch(url, json={"title": None}, headers=admin).status_code == 422
    assert client.patch(url, json={"category_id": 999999}, headers=admin).status_code == 422
    assert client.delete(url, headers=admin).status_code == 200
    assert client.delete(url, headers=admin).status_code == 404
    assert client.patch(url, json={}, headers=admin).status_code == 404


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "ftp://example.com/file",
        "www.example.com",
        "https://localhost",
        "https://exam ple.com",
        "https://example.com/" + "x" * 1000,
        "",
    ],
)
def test_wrong_links_are_rejected(client: TestClient, admin, body, link: str):
    response = add(client, admin, body, url=link)
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "url"


def test_good_links_are_kept_as_they_are(client: TestClient, admin, body):
    for link in ("http://example.com", "https://www.example.com/a?b=c%20d&e=১#top"):
        assert add(client, admin, body, url=f" {link} ").json()["url"] == link
