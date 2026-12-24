"""Argon2id hashing. The work is CPU heavy, so it runs in a worker thread and never blocks
the event loop."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # argon2-cffi defaults follow RFC 9106 (Argon2id)
_dummy_hash: str | None = None
# Each hash uses 64 MiB. A small dedicated pool caps memory and keeps a login burst from
# taking every thread the rest of the app needs.
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="argon2")


async def _in_pool[T](fn: Callable[..., T], *args: str) -> T:
    return await asyncio.get_running_loop().run_in_executor(_pool, partial(fn, *args))


async def hash_password(password: str) -> str:
    return await _in_pool(_hasher.hash, password)


async def verify_password(password_hash: str, password: str) -> bool:
    try:
        return await _in_pool(_hasher.verify, password_hash, password)
    except (VerificationError, InvalidHashError):
        # VerifyMismatchError is a VerificationError.
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


async def warm_up() -> None:
    """Make the dummy hash at startup, so the first unknown-email login is not slower."""
    global _dummy_hash  # noqa: PLW0603
    if _dummy_hash is None:
        _dummy_hash = await hash_password("quorum-dummy-password")


async def verify_against_dummy(password: str) -> None:
    """Take as long as a real check, so an unknown email looks like a wrong password."""
    await warm_up()
    assert _dummy_hash is not None
    await verify_password(_dummy_hash, password)
