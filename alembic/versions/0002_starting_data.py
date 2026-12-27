"""starting data"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# slug, name, path, icon, whether students get it by default. Admins get every menu.
MENUS = [
    ("dashboard", "Dashboard", "/app/dashboard", "LayoutDashboard", True),
    ("career", "Career Confusion", "/app/career", "Compass", True),
    ("academic", "Academic", "/app/academic", "ChartColumn", True),
    ("mentor", "AI Mentor", "/app/mentor", "Bot", True),
    ("jobs", "Internship & Jobs", "/app/jobs", "BriefcaseBusiness", True),
    ("resources", "Resources", "/app/resources", "BookOpen", True),
    ("users", "Users", "/app/users", "Users", False),
    ("menus", "Menu permission", "/app/menus", "ListChecks", False),
    ("manage-jobs", "Manage jobs", "/app/manage-jobs", "SquarePen", False),
    ("manage-resources", "Manage resources", "/app/manage-resources", "Library", False),
    ("settings", "Settings", "/app/settings", "Settings", True),
]

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("EEE", "Electrical and Electronic Engineering"),
    ("BBA", "Business Administration"),
    ("English", "English"),
    ("Pharmacy", "Pharmacy"),
    ("Textile", "Textile Engineering"),
]

SKILLS = [
    "Python",
    "JavaScript",
    "SQL",
    "Data structures",
    "Communication",
    "Figma",
    "Linux",
    "Excel",
]

CATEGORIES = [
    "Programming & Development",
    "AI & Machine Learning",
    "Data Science & Analysis",
    "Web Development",
    "Career Growth",
]

QUESTIONS = [
    "Which career is best for me?",
    "How can I improve my CGPA?",
    "How to learn Python?",
    "How to learn AI?",
    "Suggest me a project",
    "How to prepare for an interview?",
    "Create my study plan",
]

# YouTube stays hidden until there is a real channel address.
SOCIAL_LINKS = [
    ("Facebook", "https://www.facebook.com/ahrifat2003", True),
    ("YouTube", "https://www.youtube.com", False),
]


def table(name: str, *columns: str) -> sa.TableClause:
    return sa.table(name, *(sa.column(column) for column in columns))


menus = table("menus", "id", "slug", "name", "path", "icon", "sort_order")
role_menus = table("role_menus", "role", "menu_id")
departments = table("departments", "short_name", "name")
skills = table("skills", "name")
categories = table("resource_categories", "name", "sort_order")
questions = table("popular_questions", "question", "sort_order")
social_links = table("social_links", "platform", "url", "sort_order", "is_active")


def upgrade() -> None:
    op.bulk_insert(
        menus,
        [
            {"slug": slug, "name": name, "path": path, "icon": icon, "sort_order": order}
            for order, (slug, name, path, icon, _) in enumerate(MENUS, start=1)
        ],
    )
    defaults = {
        "admin": [menu[0] for menu in MENUS],
        "student": [menu[0] for menu in MENUS if menu[4]],
    }
    for role, slugs in defaults.items():
        op.execute(
            role_menus.insert().from_select(
                ["role", "menu_id"],
                sa.select(sa.literal(role), menus.c.id).where(menus.c.slug.in_(slugs)),
            )
        )

    op.bulk_insert(departments, [{"short_name": short, "name": name} for short, name in DEPARTMENTS])
    op.bulk_insert(skills, [{"name": name} for name in SKILLS])
    op.bulk_insert(
        categories,
        [{"name": name, "sort_order": order} for order, name in enumerate(CATEGORIES, start=1)],
    )
    op.bulk_insert(
        questions,
        [{"question": text, "sort_order": order} for order, text in enumerate(QUESTIONS, start=1)],
    )
    op.bulk_insert(
        social_links,
        [
            {"platform": platform, "url": url, "sort_order": order, "is_active": active}
            for order, (platform, url, active) in enumerate(SOCIAL_LINKS, start=1)
        ],
    )


def downgrade() -> None:
    # Deleting a menu also deletes its rows in role_menus.
    op.execute(menus.delete().where(menus.c.slug.in_([menu[0] for menu in MENUS])))
    op.execute(
        departments.delete().where(departments.c.short_name.in_([row[0] for row in DEPARTMENTS]))
    )
    op.execute(skills.delete().where(skills.c.name.in_(SKILLS)))
    op.execute(categories.delete().where(categories.c.name.in_(CATEGORIES)))
    op.execute(questions.delete().where(questions.c.question.in_(QUESTIONS)))
    op.execute(
        social_links.delete().where(social_links.c.platform.in_([row[0] for row in SOCIAL_LINKS]))
    )
