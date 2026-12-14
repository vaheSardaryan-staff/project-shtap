"""Manage a clinic's team: clinicians on the on-call roster and their sign-in accounts.

    python -m scripts.manage_staff list
    python -m scripts.manage_staff add --username dr.avagyan --name "Dr. A. Avagyan" \\
        --role physician --staff-id D-03 --languages hy,ru
    python -m scripts.manage_staff add-admin --username clinic.admin --name "Clinic administrator"
    python -m scripts.manage_staff passwd --username dr.avagyan
    python -m scripts.manage_staff deactivate --username dr.avagyan     # someone left (reversible)
    python -m scripts.manage_staff activate --username dr.avagyan

On the server, the database is in the container's volume, so run it inside the container:

    ssh ovh 'sudo docker exec -it shtap python -m scripts.manage_staff list'

It uses the same TRIAGE_DATABASE_URL as the app. Passwords are typed twice at a hidden prompt, read
from standard input with --password-stdin (for scripts), or generated with --generate-password and
shown once; they are stored as scrypt hashes. New clinicians start off shift: each one starts their
own shift on the dashboard. Every change is written to the audit log with the actor "cli".
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import secrets
import sys
from typing import Callable, List, Optional, TextIO

from app.core.config import Settings
from app.orchestration.accounts import CLINICAL_ROLES, LANGUAGES, AccountError, AccountService
from app.persistence.db import Database
from app.persistence.repositories import SqlAuditLog, SqlStaffRepository, SqlUserRepository


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m scripts.manage_staff", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="the roster and every account")

    def with_password(p: argparse.ArgumentParser) -> None:
        g = p.add_mutually_exclusive_group()
        g.add_argument("--password-stdin", action="store_true", help="read the password from standard input")
        g.add_argument("--generate-password", action="store_true", help="generate one and print it once")

    add = sub.add_parser("add", help="add a clinician to the roster, with a sign-in account")
    add.add_argument("--username", required=True)
    add.add_argument("--name", required=True, help='as shown to staff, e.g. "Dr. A. Avagyan"')
    add.add_argument("--role", required=True, choices=sorted(CLINICAL_ROLES))
    add.add_argument("--staff-id", required=True, help="roster ID, e.g. D-03")
    add.add_argument("--languages", default=",".join(LANGUAGES), help="comma-separated: hy,ru,en (default all)")
    add.add_argument("--rank", type=int, choices=(1, 2, 3),
                     help="place in the on-call chain (default: nurse 1, physician 2, senior physician 3)")
    add.add_argument("--on-duty", action="store_true", help="start on shift (default: off shift)")
    with_password(add)

    admin = sub.add_parser("add-admin", help="add an administrator (audit log, shifts; cannot acknowledge alerts)")
    admin.add_argument("--username", required=True)
    admin.add_argument("--name", required=True)
    with_password(admin)

    pw = sub.add_parser("passwd", help="set a new password")
    pw.add_argument("--username", required=True)
    with_password(pw)

    for name, text in (("deactivate", "block sign-in and end the shift (someone left)"),
                       ("activate", "allow sign-in again")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--username", required=True)
    return ap


def _password(args: argparse.Namespace, stdin: TextIO, out: Callable[[str], None],
              prompt: Callable[[str], str]) -> str:
    if getattr(args, "generate_password", False):
        password = secrets.token_urlsafe(12)
        out(f"Generated password (shown once, give it to {args.username} in person): {password}")
        return password
    if getattr(args, "password_stdin", False):
        return stdin.readline().rstrip("\n")
    first = prompt(f"New password for {args.username}: ")
    if prompt("Repeat it: ") != first:
        raise AccountError("the two passwords differ")
    return first


async def run(argv: List[str], settings: Optional[Settings] = None, stdin: TextIO = sys.stdin,
              out: Callable[[str], None] = print, prompt: Callable[[str], str] = getpass.getpass) -> int:
    args = _parser().parse_args(argv)
    settings = settings or Settings()
    db = Database(settings.database_url)
    try:
        await db.create_schema()
        staff = SqlStaffRepository(db)
        accounts = AccountService(SqlUserRepository(db), staff, SqlAuditLog(db))
        if args.command == "list":
            rows = await accounts.accounts()
            if not rows:
                out("No accounts yet. Add one with: add --username … --name … --role … --staff-id …")
            for user, member in rows:
                state = "active" if user.active else "DEACTIVATED"
                if member is None:
                    out(f"{user.username:<18} {user.role.value:<9} {state:<11} (no roster entry)")
                else:
                    shift = "on shift" if member.on_duty else "off shift"
                    out(f"{user.username:<18} {user.role.value:<9} {state:<11} {member.staff_id:<6} "
                        f"rank {member.escalation_rank}  {'/'.join(member.languages):<8} {shift:<9}  {member.name}")
        elif args.command == "add":
            password = _password(args, stdin, out, prompt)
            await accounts.create_clinician(args.username, args.name, args.role, args.staff_id, password,
                                            args.languages.split(","), args.rank, args.on_duty)
            out(f"Added {args.name} ({args.role}, {args.staff_id}) with the account {args.username}."
                + ("" if args.on_duty else " Off shift until they start a shift on the dashboard."))
        elif args.command == "add-admin":
            password = _password(args, stdin, out, prompt)
            await accounts.create_admin(args.username, args.name, password)
            out(f"Added the administrator {args.username}.")
        elif args.command == "passwd":
            await accounts.set_password(args.username, _password(args, stdin, out, prompt))
            out(f"Password changed for {args.username}.")
        else:
            active = args.command == "activate"
            await accounts.set_active(args.username, active)
            out(f"{args.username} {'can sign in again' if active else 'is deactivated and off shift'}.")
        return 0
    except AccountError as exc:
        out(f"Error: {exc}")
        return 2
    finally:
        await db.dispose()


def main() -> None:
    sys.exit(asyncio.run(run(sys.argv[1:])))


if __name__ == "__main__":
    main()
