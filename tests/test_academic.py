from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.services.academic import get_grade

API = "/api/v1/academic"


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user()[1]


def add_semester(client: TestClient, headers: dict, number: int, **values) -> int:
    response = client.post(
        f"{API}/semesters", json={"semester_no": number} | values, headers=headers
    )
    return response.json()["id"]


def add_course(client: TestClient, headers: dict, semester_id: int, code: str, **values):
    body = {"course_code": code, "course_name": f"Course {code}", "credit": 3} | values
    return client.post(f"{API}/semesters/{semester_id}/courses", json=body, headers=headers)


def overview(client: TestClient, headers: dict) -> dict:
    response = client.get(f"{API}/overview", headers=headers)
    assert response.status_code == 200
    return response.json()


def activities(client: TestClient, headers: dict, **params) -> list[str]:
    response = client.get(f"{API}/activities", params=params, headers=headers)
    return [activity["title"] for activity in response.json()]


@pytest.mark.parametrize(
    ("marks", "letter", "point"),
    [
        ("100", "A+", "4"),
        ("80", "A+", "4"),
        ("79.99", "A", "3.75"),
        ("75", "A", "3.75"),
        ("70", "A-", "3.5"),
        ("65", "B+", "3.25"),
        ("60", "B", "3"),
        ("55", "B-", "2.75"),
        ("50", "C+", "2.5"),
        ("45", "C", "2.25"),
        ("40", "D", "2"),
        ("39.99", "F", "0"),
        ("0", "F", "0"),
    ],
)
def test_grades(marks: str, letter: str, point: str):
    assert get_grade(Decimal(marks)) == (letter, Decimal(point))


def test_no_courses_is_not_an_error(client: TestClient, student):
    empty = {
        "cgpa": None,
        "attendance": None,
        "total_courses": 0,
        "completed_courses": 0,
        "semesters": [],
        "at_risk": [],
        "best_semester": None,
        "perfect_attendance": [],
    }
    assert overview(client, student) == empty
    add_semester(client, student, 1)
    assert overview(client, student) == empty
    assert activities(client, student) == []


def test_numbers_match_a_calculation_by_hand(client: TestClient, student):
    # Added in the wrong order on purpose
    second = add_semester(client, student, 2)
    first = add_semester(client, student, 1, name="Spring 2026")
    add_course(client, student, first, "A1", credit=3, marks=82, attendance=100)  # 4.00
    add_course(client, student, first, "A2", credit=1.5, marks=61.5, attendance=90)  # 3.00
    add_course(client, student, second, "B1", credit=3, marks=48, attendance=80)  # 2.25
    add_course(client, student, second, "B2", credit=2, marks=39, attendance=71)  # 0.00
    add_course(client, student, second, "B3", credit=3, attendance=69)  # no result yet

    result = overview(client, student)
    # Semester 1: (4*3 + 3*1.5) / 4.5 = 3.67. Semester 2: 2.25*3 / 5 = 1.35
    # Both: (16.5 + 6.75) / 9.5 = 2.447
    assert result["semesters"] == [
        {"semester_no": 1, "name": "Spring 2026", "gpa": 3.67, "cgpa": 3.67},
        {"semester_no": 2, "name": "Semester 2", "gpa": 1.35, "cgpa": 2.45},
    ]
    assert result["cgpa"] == 2.45
    assert result["best_semester"]["semester_no"] == 1
    assert result["attendance"] == 82.0  # (100 + 90 + 80 + 71 + 69) / 5
    assert (result["total_courses"], result["completed_courses"]) == (5, 4)
    assert [(c["course_code"], c["reasons"]) for c in result["at_risk"]] == [
        ("B1", ["Marks are low (48%)"]),
        ("B2", ["Marks are low (39%)"]),
        ("B3", ["Attendance is low (69%)"]),
    ]
    assert [course["course_code"] for course in result["perfect_attendance"]] == ["A1"]


def test_risk_limits(client: TestClient, student):
    semester = add_semester(client, student, 1)
    add_course(client, student, semester, "OK", marks=50, attendance=70)
    add_course(client, student, semester, "MARKS", marks=49.99, attendance=70)
    add_course(client, student, semester, "BOTH", marks=49.5, attendance=69.99)
    add_course(client, student, semester, "EMPTY")
    assert {c["course_code"]: c["reasons"] for c in overview(client, student)["at_risk"]} == {
        "MARKS": ["Marks are low (49.99%)"],
        "BOTH": ["Marks are low (49.5%)", "Attendance is low (69.99%)"],
    }


def test_only_zero_credit_courses(client: TestClient, student):
    semester = add_semester(client, student, 1)
    add_course(client, student, semester, "SEMINAR", credit=0, marks=90)
    result = overview(client, student)
    assert result["cgpa"] is None and result["completed_courses"] == 1


def test_grade_follows_the_marks(client: TestClient, student):
    semester = add_semester(client, student, 1)
    saved = add_course(client, student, semester, " cse 101 ", attendance=88.5).json()
    assert saved["course_code"] == "CSE101"
    assert (saved["marks"], saved["grade"], saved["is_completed"]) == (None, None, False)
    assert activities(client, student) == []

    url = f"{API}/courses/{saved['id']}"
    saved = client.patch(url, json={"marks": 76}, headers=student).json()
    assert (saved["grade"], saved["grade_point"], saved["is_completed"]) == ("A", 3.75, True)
    assert saved["attendance"] == 88.5
    client.patch(url, json={"marks": 81}, headers=student)
    client.patch(url, json={"marks": 81, "attendance": 90}, headers=student)  # same result
    saved = client.patch(url, json={"marks": None}, headers=student).json()
    assert (saved["grade"], saved["grade_point"], saved["is_completed"]) == (None, None, False)

    assert activities(client, student) == [
        "Updated Course cse 101 result",
        "Added Course cse 101 result",
    ]
    assert len(activities(client, student, limit=1)) == 1


def test_same_semester_or_course_twice(client: TestClient, student, make_user):
    first = add_semester(client, student, 1)
    second = add_semester(client, student, 2)
    body = {"semester_no": 1}
    assert client.post(f"{API}/semesters", json=body, headers=student).status_code == 409
    url = f"{API}/semesters/{second}"
    assert client.patch(url, json=body, headers=student).status_code == 409

    assert add_course(client, student, first, "CSE101", marks=80).status_code == 201
    assert add_course(client, student, first, "cse 101", marks=80).status_code == 409
    other = add_course(client, student, second, "CSE101").json()
    move = {"semester_id": first, "marks": 70}
    url = f"{API}/courses/{other['id']}"
    assert client.patch(url, json=move, headers=student).status_code == 409
    assert len(activities(client, student)) == 1  # nothing is left from the failed ones

    _, someone = make_user("other@seu.edu.bd")
    assert client.post(f"{API}/semesters", json=body, headers=someone).status_code == 201


def test_update_a_semester_and_move_a_course(client: TestClient, student):
    first = add_semester(client, student, 1)
    second = add_semester(client, student, 2, name="Fall 2026")
    course = add_course(client, student, first, "CSE101").json()
    client.patch(f"{API}/courses/{course['id']}", json={"semester_id": second}, headers=student)

    # A name the student did not choose follows the number
    client.patch(f"{API}/semesters/{first}", json={"semester_no": 4}, headers=student)
    client.patch(f"{API}/semesters/{second}", json={"semester_no": 3}, headers=student)
    semesters = client.get(f"{API}/semesters", headers=student).json()
    assert [(s["semester_no"], s["name"], len(s["courses"])) for s in semesters] == [
        (3, "Fall 2026", 1),
        (4, "Semester 4", 0),
    ]


def test_delete_a_course_and_a_semester(client: TestClient, student):
    first = add_semester(client, student, 1)
    second = add_semester(client, student, 2)
    add_course(client, student, first, "CSE101", marks=80)
    wrong = add_course(client, student, first, "CSE102", marks=40).json()
    add_course(client, student, second, "CSE201", marks=60)
    add_course(client, student, second, "CSE202")

    url = f"{API}/courses/{wrong['id']}"
    assert client.delete(url, headers=student).json() == {"message": "Course deleted."}
    assert client.delete(url, headers=student).status_code == 404
    assert overview(client, student)["cgpa"] == 3.5
    # The line about the wrong course is gone too
    assert activities(client, student) == [
        "Added Course CSE201 result",
        "Added Course CSE101 result",
    ]

    url = f"{API}/semesters/{second}"
    assert client.delete(url, headers=student).json() == {"message": "Semester deleted."}
    assert client.delete(url, headers=student).status_code == 404
    numbers = overview(client, student)
    assert (numbers["cgpa"], numbers["total_courses"]) == (4, 1)
    assert activities(client, student) == ["Added Course CSE101 result"]
    # Both can be added again
    add_course(client, student, add_semester(client, student, 2), "CSE201")
    assert overview(client, student)["total_courses"] == 2


def test_students_can_not_reach_each_others_results(client: TestClient, student, make_user):
    _, other = make_user("other@seu.edu.bd")
    mine = add_semester(client, student, 1)
    course = add_course(client, student, mine, "CSE101", marks=80).json()
    theirs = add_semester(client, other, 1)
    their_course = add_course(client, other, theirs, "CSE102").json()

    for method, path, body in [
        ("PATCH", f"/semesters/{mine}", {"name": "x"}),
        ("PATCH", f"/courses/{course['id']}", {"marks": 1}),
        ("PATCH", f"/courses/{their_course['id']}", {"semester_id": mine}),
        ("PATCH", "/courses/999999", {}),
        ("DELETE", f"/semesters/{mine}", None),
        ("DELETE", f"/courses/{course['id']}", None),
    ]:
        assert client.request(method, API + path, json=body, headers=other).status_code == 404
    assert add_course(client, other, mine, "X1").status_code == 404
    assert overview(client, student)["cgpa"] == 4
    assert overview(client, other)["cgpa"] is None
    assert activities(client, other) == []
    semesters = client.get(f"{API}/semesters", headers=other).json()
    assert [semester["id"] for semester in semesters] == [theirs]


@pytest.mark.parametrize(
    "values",
    [
        {"marks": 101},
        {"marks": -1},
        {"attendance": 100.5},
        {"marks": 70.123},
        {"credit": 21},
        {"credit": None},
        {"course_name": " "},
        {"grade_point": "x", "credit": "three"},
    ],
)
def test_wrong_courses_are_rejected(client: TestClient, student, values: dict):
    semester = add_semester(client, student, 1)
    assert add_course(client, student, semester, "CSE101", **values).status_code == 422
    for number in (0, 13):
        body = {"semester_no": number}
        assert client.post(f"{API}/semesters", json=body, headers=student).status_code == 422


def test_profile_shows_the_courses(client: TestClient, student, make_user):
    add_course(client, student, add_semester(client, student, 1), "CSE101", marks=80)
    add_course(client, student, add_semester(client, student, 2), "CSE201")
    courses = client.get("/api/v1/me", headers=student).json()["courses"]
    assert [(c["course_code"], c["semester_no"], c["is_completed"]) for c in courses] == [
        ("CSE201", 2, False),
        ("CSE101", 1, True),
    ]
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get("/api/v1/me", headers=admin).json()["courses"] == []


def test_visitors_have_no_results_and_admins_only_their_own(client: TestClient, make_user):
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    for path in ("overview", "semesters", "activities"):
        assert client.get(f"{API}/{path}").status_code == 401
        assert client.get(f"{API}/{path}", headers=admin).status_code == 200
