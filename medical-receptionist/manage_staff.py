"""Create an individually named clinic account. Password is read without echo."""

import argparse
from getpass import getpass
import bcrypt
from database import SessionLocal
from models import User

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("role", choices=["admin", "staff", "doctor"])
    args = parser.parse_args()
    password = getpass("Password (12 to 72 bytes): ").encode()
    if not 12 <= len(password) <= 72:
        parser.error("Invalid password length")
    with SessionLocal.begin() as db:
        if db.query(User).filter_by(username=args.username).first():
            parser.error("Username already exists")
        db.add(
            User(
                username=args.username,
                role=args.role,
                hashed_password=bcrypt.hashpw(password, bcrypt.gensalt()).decode(),
            )
        )
