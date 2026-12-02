"""Staff accounts: authentication and demo seeding."""
from __future__ import annotations

import logging
from typing import Optional

from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.domain.ports import AuditLog, StaffRepository, UserRepository
from app.domain.staff import AuditEvent, User, UserRole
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
