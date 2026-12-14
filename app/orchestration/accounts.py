"""Staff accounts: authentication, demo seeding, and managing a real clinic's team."""
from __future__ import annotations

import logging
import re
from typing import List, Optional, Sequence, Tuple

from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.domain.ports import AuditLog, StaffRepository, UserRepository
from app.domain.staff import AuditEvent, StaffMember, User, UserRole
from app.orchestration.staff import DEFAULT_ROSTER

log = logging.getLogger("accounts")

# roster id → (username, role)
_DEMO_ACCOUNTS = {
    "N-01": ("nurse.hakobyan", UserRole.NURSE),
    "N-02": ("nurse.ivanova", UserRole.NURSE),
    "D-01": ("dr.grigoryan", UserRole.PHYSICIAN),
    "D-02": ("dr.petrosyan", UserRole.PHYSICIAN),
    "D-99": ("dr.sargsyan", UserRole.PHYSICIAN),
}

# Clinical role → (account role, default place in the on-call chain).
CLINICAL_ROLES = {
    "triage_nurse": (UserRole.NURSE, 1),
    "physician": (UserRole.PHYSICIAN, 2),
    "senior_physician": (UserRole.PHYSICIAN, 3),
}
LANGUAGES = ("hy", "ru", "en")
MIN_PASSWORD_LENGTH = 10
_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
_STAFF_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")


class AccountError(ValueError):
    """A team change that would leave the roster or an account invalid."""


class AccountService:
    def __init__(self, users: UserRepository, staff: StaffRepository, audit: AuditLog):
        self.users = users
        self.staff = staff
        self.audit = audit

    async def authenticate(self, username: str, password: str) -> Optional[User]:
        user = await self.users.get(username)
        ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
        if user is None or not ok or not user.active:
            await self.audit.record(AuditEvent(username[:64], "auth.login_failed", "user", username[:64]))
            return None
        await self.audit.record(AuditEvent(user.username, "auth.login", "user", user.username))
        return user

    async def seed_demo(self, password: str) -> None:
        """Create the demo roster and accounts on an empty database (dev only)."""
        if await self.users.count() > 0:
            return
        for member in DEFAULT_ROSTER:
            await self.staff.upsert(member)
        hashed = hash_password(password)
        for member in DEFAULT_ROSTER:
            username, role = _DEMO_ACCOUNTS[member.staff_id]
            await self.users.add(User(username, member.name, role, hashed, member.staff_id))
        await self.users.add(User("admin", "System administrator", UserRole.ADMIN, hashed))
        log.warning("Seeded demo roster and %d accounts (password from TRIAGE_DEMO_PASSWORD)",
                    len(_DEMO_ACCOUNTS) + 1)

    # --- Managing a real team (scripts/manage_staff.py) -------------------------------------------

    async def accounts(self) -> List[Tuple[User, Optional[StaffMember]]]:
        """Every account with its roster entry (administrators have none)."""
        roster = {m.staff_id: m for m in await self.staff.all()}
        return [(u, roster.get(u.staff_id) if u.staff_id else None) for u in await self.users.all()]

    async def create_clinician(self, username: str, display_name: str, role: str, staff_id: str,
                               password: str, languages: Sequence[str] = LANGUAGES,
                               rank: Optional[int] = None, on_duty: bool = False,
                               actor: str = "cli") -> User:
        """Add a clinician to the roster with a sign-in account. Starts off shift unless told otherwise."""
        if role not in CLINICAL_ROLES:
            raise AccountError(f"role must be one of {', '.join(CLINICAL_ROLES)}")
        account_role, default_rank = CLINICAL_ROLES[role]
        rank = default_rank if rank is None else rank
        if rank not in (1, 2, 3):
            raise AccountError("rank must be 1 (first responder), 2 or 3 (top of the on-call chain)")
        langs = [lang.strip().lower() for lang in languages if lang.strip()]
        if not langs or any(lang not in LANGUAGES for lang in langs):
            raise AccountError(f"languages must be chosen from {', '.join(LANGUAGES)}")
        if not _STAFF_ID.match(staff_id):
            raise AccountError("staff ID: letters, digits, '.', '_' or '-', at most 32 characters")
        if await self.staff.get(staff_id) is not None:
            raise AccountError(f"staff ID {staff_id} is already on the roster")
        await self._check_new_account(username, display_name, password)
        await self.staff.upsert(StaffMember(staff_id, display_name.strip(), role, langs, on_duty, rank))
        user = User(username, display_name.strip(), account_role, hash_password(password), staff_id)
        await self.users.add(user)
        await self.audit.record(AuditEvent(actor, "staff.created", "staff", staff_id,
                                           f"{role}, rank {rank}, speaks {'/'.join(langs)}, account {username}"))
        return user

    async def create_admin(self, username: str, display_name: str, password: str, actor: str = "cli") -> User:
        """An administrator: audit log and everyone's shifts, but cannot acknowledge alerts (not rostered)."""
        await self._check_new_account(username, display_name, password)
        user = User(username, display_name.strip(), UserRole.ADMIN, hash_password(password))
        await self.users.add(user)
        await self.audit.record(AuditEvent(actor, "user.created", "user", username, "administrator"))
        return user

    async def set_password(self, username: str, password: str, actor: str = "cli") -> None:
        check_password(password, username)
        if not await self.users.set_password(username, hash_password(password)):
            raise AccountError(f"no account named {username}")
        await self.audit.record(AuditEvent(actor, "user.password_changed", "user", username))

    async def set_active(self, username: str, active: bool, actor: str = "cli") -> None:
        """Deactivate (someone left) or reactivate an account. Deactivating also ends their shift,
        so no alert is routed to them; the roster entry and history stay for the audit trail."""
        user = await self.users.get(username)
        if user is None:
            raise AccountError(f"no account named {username}")
        await self.users.set_active(username, active)
        if not active and user.staff_id:
            await self.staff.set_on_duty(user.staff_id, False)
        await self.audit.record(AuditEvent(actor, "user.activated" if active else "user.deactivated",
                                           "user", username))

    async def _check_new_account(self, username: str, display_name: str, password: str) -> None:
        if not _USERNAME.match(username):
            raise AccountError("username: 3-32 lowercase letters, digits, '.', '_' or '-'")
        if not display_name.strip():
            raise AccountError("a display name is required")
        if await self.users.get(username) is not None:
            raise AccountError(f"an account named {username} already exists")
        check_password(password, username)


def check_password(password: str, username: str) -> None:
    """Length over complexity rules (NIST SP 800-63B); never the username."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AccountError(f"the password needs at least {MIN_PASSWORD_LENGTH} characters")
    if username.lower() in password.lower():
        raise AccountError("the password must not contain the username")
