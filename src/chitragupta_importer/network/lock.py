"""The `openalex.lock` file: the OpenAlex work ID each citekey was matched to."""

import re
from collections.abc import Mapping

_WORK_ID = re.compile(r"W[0-9]+")


def _chain(renames: Mapping[str, str], start: str) -> list[str]:
    """The citekeys `start` was renamed to in turn, stopping before a repeat."""
    seen = [start]
    while seen[-1] in renames and renames[seen[-1]] not in seen:
        seen.append(renames[seen[-1]])
    return seen[1:]


def _linked(renames: Mapping[str, str], first: str, second: str) -> bool:
    return second in _chain(renames, first) or first in _chain(renames, second)


def parse_openalex_lock(text: str, renames: Mapping[str, str] | None = None) -> dict[str, str]:
    """Read lock text (`<citekey>\t<ID>` lines) into citekey -> OpenAlex work ID.

    Raises ValueError for a line without a tab, an ID that is not `W<digits>`,
    a citekey listed twice, or an ID held by two citekeys that no chain in
    `renames` links: a carried line repeats the ID of its old citekey.
    """
    renames = renames or {}
    lock: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            citekey, tab, work_id = line.partition("\t")
            if not tab:
                raise ValueError(f"line {number}: expected <citekey><tab><OpenAlex ID>")
            if not _WORK_ID.fullmatch(work_id):
                raise ValueError(f"line {number}: {work_id!r} is not an OpenAlex work ID")
            if citekey in lock:
                raise ValueError(f"line {number}: citekey {citekey!r} is listed twice")
            for holder, held in lock.items():
                if held == work_id and not _linked(renames, holder, citekey):
                    raise ValueError(
                        f"line {number}: OpenAlex ID {work_id!r} is held by "
                        f"both {holder!r} and {citekey!r}"
                    )
            lock[citekey] = work_id
    return lock


def format_openalex_lock(lock: Mapping[str, str]) -> str:
    """Write the lock as `<citekey>\t<ID>` lines sorted by citekey."""
    return "".join(f"{citekey}\t{lock[citekey]}\n" for citekey in sorted(lock))


def carry_renames(lock: Mapping[str, str], renames: Mapping[str, str]) -> dict[str, str]:
    """Give each renamed citekey's last successor the old citekey's ID.

    The old line stays. A successor that already has a line keeps it. The
    nearest predecessor with a line supplies the ID. A chain that loops
    carries nothing.
    """
    chains = {old: _chain(renames, old) for old in sorted(lock)}
    carried = dict(lock)
    for old in sorted(chains, key=lambda key: len(chains[key]), reverse=True):
        last = chains[old][-1:]
        if last and last[0] not in renames and last[0] not in lock:
            carried[last[0]] = lock[old]
    return carried
