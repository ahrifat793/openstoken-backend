"""Create the first admin: python -m app.create_admin"""

from getpass import getpass

from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User
from app.schemas.common import FullName, NewPassword, UniversityEmail


class NewAdmin(BaseModel):
    full_name: FullName
    email: UniversityEmail
    password: NewPassword


def create_admin(db: Session, admin: NewAdmin) -> None:
    db.add(
        User(
            full_name=admin.full_name,
            email=admin.email,
            password_hash=hash_password(admin.password),
            role="admin",
            is_email_verified=True,
        )
    )
    db.commit()


def main() -> None:
    full_name = input("Full name: ")
    email = input("Email (@seu.edu.bd): ")
    password = getpass("Password (hidden while you type): ")
    if password != getpass("Password again: "):
        raise SystemExit("The passwords do not match.")
    try:
        admin = NewAdmin(full_name=full_name, email=email, password=password)
    except ValidationError as error:
        raise SystemExit("\n".join(f"{e['loc'][0]}: {e['msg']}" for e in error.errors())) from None
    with SessionLocal() as db:
        try:
            create_admin(db, admin)
        except IntegrityError:
            raise SystemExit("An account with this email already exists.") from None
    print("Admin created.")


if __name__ == "__main__":
    main()
