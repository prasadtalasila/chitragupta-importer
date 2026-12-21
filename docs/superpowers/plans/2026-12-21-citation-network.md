# Citation Network Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `chitragupta-importer network --out papers` command that reads
`papers/bibliography.bib`, asks OpenAlex for citations, and writes
`papers/citation-network.gexf` plus the private `papers/openalex.lock`.

**Architecture:** A new subpackage `chitragupta_importer.network`, one
module per responsibility: read the corpus from the bibliography, the
`openalex.lock`, a response cache, a paced and retrying OpenAlex client over
an injectable transport, matching rules, matching, collecting candidates,
selecting within bounds (pure), writing GEXF, and the run that ties them
together. Everything that refuses happens before the first write; only the
cache is written during a run.

**Tech Stack:** Python 3.12, uv, click/rich-click, rich, bibtexparser 1.x,
networkx (new), `urllib.request` (no HTTP library), pytest, ruff, pylint.

**Spec:** `docs/superpowers/specs/2026-12-21-citation-network-design.md`,
with `docs/adr/0010-citation-network-file.md`,
`docs/adr/0011-openalex-for-citations.md` and
`docs/adr/0012-openalex-matching-and-lock.md`. Read all four before Task 1.

## Global Constraints

- Functions at most 25 statements, modules at most 250 lines (pylint enforces).
- Line and branch coverage stays at 100%: `uv run pytest --cov --cov-report=term-missing`.
- Lint: `uv run ruff check . && uv run ruff format --check . && uv run pylint src tests`.
- Tests never touch the network: every OpenAlex response comes from a fake transport.
- New runtime dependency: `networkx>=3.6,<4` only. No HTTP library.
- Writes only inside `--out`; `zotero.sqlite` is never opened by this command.
- The API key comes from `OPENALEX_API_KEY` and appears in no file, cache
  entry, cache file name, summary or error message.
- At most one network request per `--request-interval` seconds (default and
  minimum 1.0). Cache hits are not paced.
- Retried: HTTP 429, any 5xx, timeouts and connection errors; `Retry-After`
  if given, else back off 2, 4, 8, 16, 32 seconds; give up after 5 retries.
  404 means "not found". Any other 4xx fails at once.
- Cache in `<out>/.openalex-cache/`: single-work fetches and ID batches fresh
  for 180 days; citing lists and searches for 30 days; `--refresh` ignores it.
- A failed run writes neither `citation-network.gexf` nor `openalex.lock`;
  cache entries survive.
- Bounds defaults: `--max-cited 50`, `--max-citing 50`,
  `--max-citing-per-paper 50`, `--min-links 3`.
- Commit messages follow `PROJECT.md` (imperative title; body bullets that
  start with a present-tense verb; 72-column lines) and end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never stage `.gitignore` or `.env`.

## Review Focus

1. **A bibliography title with BibTeX escapes** (`{GPU}s \& the {CPU}`) must
   equal OpenAlex's plain title (`GPUs & the CPU`), or every DOI match is
   rejected by the title check. Test in Task 6.
2. **OpenAlex records with nulls** (`title`, `primary_location`,
   `primary_topic`, `fwci`, `open_access.oa_url` null; `authorships` empty)
   must parse, and the matching node attribute must be left off. Tests in
   Tasks 1 and 10.
3. **The API key leaking** into a cache file's name or content, or an error
   message after a failed request. Test in Task 5.
4. **A run that dies partway** (budget exhausted, 5 retries spent) must leave
   the old network and lock untouched, keep the cache, and a rerun must reuse
   it. Test in Task 11.
5. **A corpus entry with no year or a non-numeric year** (`in press`) must
   not crash: no `year` attribute, and the search year rule fails cleanly.
   Tests in Tasks 2 and 6.

---

## File Structure

| File | Responsibility |
| :--- | :--- |
| `src/chitragupta_importer/network/__init__.py` | Package docstring only |
| `network/works.py` | `Work` record parsed from OpenAlex JSON; `SELECT` field list; `short_id` |
| `network/corpus.py` | `CorpusPaper`, `Corpus`, `read_corpus(text)`: entries, renames, SHA-256 |
| `network/lock.py` | Parse, check and format `openalex.lock`; carry renames |
| `network/cache.py` | `ResponseCache`: one JSON file per request, freshness by age |
| `network/transport.py` | `Response`, `urllib_transport`: one GET, no retries |
| `network/client.py` | `OpenAlexClient`: key, pacing, retries, cache, request counts |
| `network/rules.py` | Pure matching predicates: title, surname, year, venue |
| `network/matching.py` | `match_corpus`: lock, DOI, arXiv, search; `same-work`; rewrites |
| `network/collect.py` | Fetch citing lists and candidate records through the client |
| `network/select.py` | Pure: corpus edges, alias fold, link counts, bounds, `maybe_corpus` |
| `network/gexf.py` | Build the `DiGraph` with attributes; write GEXF with `<meta><description>` |
| `network/run.py` | `Bounds`, `NetworkSummary`, `NetworkRefused`, `plan_network`, `write_network` |
| `network/console.py` | Print the network summary with rich |
| `__main__.py` | The `network` command |
| `scripts/benchmark_network.py` | Cold builds at 50, 100, 200 from a Zotero directory |
| `tests/network_fixture.py` | Fake transport, fake clock, work-JSON builder |

---

### Task 1: Work records and the networkx dependency

**Files:**
- Modify: `pyproject.toml` (add `"networkx>=3.6,<4"` to `dependencies`)
- Create: `src/chitragupta_importer/network/__init__.py`, `src/chitragupta_importer/network/works.py`
- Create: `tests/network_fixture.py`
- Test: `tests/test_network_works.py`

**Interfaces:**
- Produces:
  - `short_id(url_or_id: str) -> str`: `"https://openalex.org/W12"` gives `"W12"`; `"W12"` stays.
  - `@dataclass(frozen=True) Work`: `id: str`, `doi: str` (normalised with `normalise.normal_doi`, `""` if none), `title: str`, `year: int | None`, `venue: str`, `authors: tuple[str, ...]` (display names, in order), `cited_by_count: int | None`, `fwci: float | None`, `counts_by_year: tuple[tuple[int, int], ...]`, `retracted: bool | None`, `work_type: str`, `subfield: str`, `oa_url: str`, `referenced_works: tuple[str, ...]` (short IDs).
  - `work_from_json(data: Mapping) -> Work`
  - `SELECT: str`: comma-joined fields `id,doi,title,publication_year,primary_location,authorships,cited_by_count,fwci,counts_by_year,is_retracted,type,primary_topic,open_access,referenced_works`.
  - `tests/network_fixture.py`: `work_json(id: str, **overrides) -> dict` (a full OpenAlex work with sensible defaults). Task 5 adds the fake transport and clock.

- [ ] **Step 1: Write the failing tests**

```python
def test_work_from_json_reads_every_field():
    work = work_from_json(work_json("W1", doi="https://doi.org/10.1/ABC",
                                    referenced_works=["https://openalex.org/W2"]))
    assert work.id == "W1" and work.doi == "10.1/abc"
    assert work.referenced_works == ("W2",)

def test_work_from_json_tolerates_nulls():
    work = work_from_json(work_json("W1", title=None, primary_location=None,
        primary_topic=None, fwci=None, open_access={"oa_url": None}, authorships=[]))
    assert (work.title, work.venue, work.subfield, work.oa_url) == ("", "", "", "")
    assert work.fwci is None and work.authors == ()

def test_short_id():
    assert short_id("https://openalex.org/W12") == "W12" and short_id("W12") == "W12"
```

- [ ] **Step 2: Run** `uv run pytest tests/test_network_works.py -v`. Expected: FAIL, module not found.
- [ ] **Step 3: Implement `works.py`** as specified. Venue is `primary_location.source.display_name`; subfield is `primary_topic.subfield.display_name`. Add networkx to `pyproject.toml` and run `uv sync`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `Add OpenAlex work records and the networkx dependency`.

---

### Task 2: Read the corpus from the bibliography

**Files:**
- Create: `src/chitragupta_importer/network/corpus.py`
- Test: `tests/test_network_corpus.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) CorpusPaper`: `citekey`, `doi` (normalised; from `doi`, else a `doi.org/10.…` link in `url`), `arxiv` (from `url`, `eprint`, `journal`, `note`: `arxiv.org/abs/<id>`, `arxiv.org/pdf/<id>`, `arXiv:<id>`; version suffix `v2` dropped), `title`, `first_surname` (see below), `year: int | None` (only when the field is four digits), `venue` (`journal`, else `booktitle`), `missing: tuple[str, ...]` (names among `doi`, `title`, `author`, `year`, `venue` that are empty, in that order).
  - `@dataclass(frozen=True) Corpus`: `papers: tuple[CorpusPaper, ...]` (citekey order), `renames: dict[str, str]` (old to new, from the `cg-renames v1` block), `sha256: str` (hex digest of the text's UTF-8 bytes).
  - `read_corpus(text: str) -> Corpus`
  - `first_surname`: the first `author` name's family part, lower-cased, its last word. `"van der Berg, Jan and Lee, A"` gives `"berg"`; `"Jan van der Berg"` gives `"berg"`; braces dropped.

- [ ] **Step 1: Write the failing tests**: `test_reads_fields_and_hash`, `test_doi_from_url_when_field_empty`, `test_arxiv_id_from_url_and_note` (`arxiv.org/pdf/2305.18290v2` gives `2305.18290`), `test_year_in_press_is_none_and_missing` (`year = {in press}` gives `year is None` and `"year" in missing`), `test_reads_renames_block`, `test_surname_forms` (both forms above). Parse with `BibTexParser(common_strings=True, ignore_nonstandard_types=False)`, as `scripts/check_zotero_data.py` does; read the `cg-renames v1` block from the parsed `comments`.
- [ ] **Step 2: Run** `uv run pytest tests/test_network_corpus.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `read_corpus`**.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Read the citation corpus from the bibliography`.

---

### Task 3: `openalex.lock`

**Files:**
- Create: `src/chitragupta_importer/network/lock.py`
- Test: `tests/test_network_lock.py`

**Interfaces:**
- Produces:
  - `parse_openalex_lock(text: str, renames: Mapping[str, str] = {}) -> dict[str, str]`: citekey to OpenAlex ID. Raises `ValueError("line N: …")` for no tab, an ID not matching `^W[0-9]+$`, a citekey listed twice, or an ID held by two citekeys. The exception is two citekeys linked by a rename chain in `renames`: a carried line legitimately repeats its old citekey's ID. Blank lines are skipped, as in `citekeys.parse_citekey_lock`.
  - `format_openalex_lock(lock: Mapping[str, str]) -> str`: `<citekey>\t<ID>\n` lines sorted by citekey.
  - `carry_renames(lock: Mapping[str, str], renames: Mapping[str, str]) -> dict[str, str]`: for each `old -> new` with a lock line for `old` and none for `new`, add `new` with `old`'s ID. The `old` line stays. If `new` already has a line, it wins.

- [ ] **Step 1: Write the failing tests**:
  - one per refusal, each asserting the line number in the message
  - `test_round_trip_sorted`
  - `test_carry_rename`
  - `test_carry_rename_keeps_existing_line`
  - `test_duplicate_id_allowed_across_rename` (`a -> b` in `renames`; lines `a W1` and `b W1` parse)
  - `test_duplicate_id_refused_without_rename`
- [ ] **Step 2: Run** `uv run pytest tests/test_network_lock.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Add the openalex.lock format`.

---

### Task 4: Response cache

**Files:**
- Create: `src/chitragupta_importer/network/cache.py`
- Test: `tests/test_network_cache.py`

**Interfaces:**
- Produces:
  - `class ResponseCache(directory: Path, now: Callable[[], datetime])`
  - `get(key: str, max_age: timedelta) -> tuple[int, bytes] | None`: the stored `(status, body)` if fetched within `max_age`, else `None`.
  - `put(key: str, status: int, body: bytes) -> None`: writes `<directory>/<sha256(key)>.json` holding `{"fetched": ISO-8601 UTC, "status": int, "body": str}` via `write.atomic_write`. Creates the directory.
  - `WORK_AGE = timedelta(days=180)`, `LIST_AGE = timedelta(days=30)`.

- [ ] **Step 1: Write the failing tests**: `test_round_trip`, `test_stale_entry_is_none` (FakeClock moved past `max_age`), `test_file_named_by_hash_of_key`, `test_corrupt_entry_is_none` (a non-JSON file is treated as a miss, never a crash).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Add a response cache for OpenAlex`.

---

### Task 5: Transport and the OpenAlex client

**Files:**
- Create: `src/chitragupta_importer/network/transport.py`, `src/chitragupta_importer/network/client.py`
- Modify: `tests/network_fixture.py` (add `FakeTransport`, `FakeClock`)
- Test: `tests/test_network_client.py`

**Interfaces:**
- Consumes: `ResponseCache`, `WORK_AGE`, `LIST_AGE` (Task 4); `Work`, `work_from_json`, `SELECT`, `short_id` (Task 1).
- Produces:
  - `transport.py`: `@dataclass(frozen=True) Response(status: int, headers: Mapping[str, str], body: bytes)`; `Transport = Callable[[str], Response]`; `urllib_transport(url: str) -> Response` (timeout 30 s; an `HTTPError` becomes a `Response`; `URLError` and `TimeoutError` propagate). Marked `# pragma: no cover` only on the one line that opens the URL.
  - `client.py`:
    - `class OpenAlexFailed(Exception)`: its message names the request without the key.
    - `@dataclass Counts`: `single: int`, `list: int`, `search: int` (network requests by kind), `cache_hits: int`, `remaining: str | None` (the remaining daily budget from the last response's rate-limit header; find the header's name in the OpenAlex docs; `None` when absent).
    - `class OpenAlexClient(api_key: str, cache: ResponseCache, transport: Transport, clock, *, interval: float = 1.0, refresh: bool = False, mailto: str | None = None, base: str = "https://api.openalex.org")`
    - `work(ref: str) -> Work | None`: `ref` is `W…`, `doi:…` or `arxiv:…`. GET `/works/<ref>?select=SELECT`. 404 gives `None`. Single, `WORK_AGE`.
    - `works_by_ids(ids: Sequence[str]) -> list[Work]`: batches of 100, `filter=ids.openalex:W1|W2…&per_page=100&select=SELECT`. List, `WORK_AGE`.
    - `citing(work_id: str, limit: int) -> list[str]`: `filter=cites:<id>&sort=cited_by_count:desc&per_page=min(limit,100)&select=id`, pages until `limit` or no more results. List, `LIST_AGE`.
    - `search_title(title: str) -> list[Work]`: `filter=title.search:<quoted, URL-encoded title>&per_page=10&select=SELECT`. Search, `LIST_AGE`.
    - `counts: Counts`
  - The cache key is the full URL **without** `api_key`; `api_key` (and `mailto` when set) are appended only when sending.
- Note: check every query parameter against the current OpenAlex documentation before coding (the spec leaves this to the builder). If a form differs, keep these method signatures.

- [ ] **Step 1: Write the failing tests**:
  - `test_work_404_is_none`
  - `test_paces_network_requests` (two misses lead to a recorded `sleep` of 1.0; a cache hit leads to no sleep)
  - `test_retries_429_with_retry_after` (sleeps `[7]`, then succeeds)
  - `test_backoff_on_503_then_gives_up` (sleeps `[2, 4, 8, 16, 32]`, then `OpenAlexFailed`)
  - `test_connection_error_is_retried`
  - `test_400_fails_at_once`
  - `test_refresh_ignores_cache`
  - `test_citing_pages_until_limit`
  - `test_works_by_ids_batches_by_100`
  - **Review Focus 3:** `test_key_never_stored_or_reported`:

```python
def test_key_never_stored_or_reported(tmp_path):
    client = make_client(tmp_path, key="SECRET", responses={"W1": Response(503, {}, b"")})
    with pytest.raises(OpenAlexFailed) as failure:
        client.work("W1")
    assert "SECRET" not in str(failure.value)
    ok = make_client(tmp_path, key="SECRET", responses={"W2": json_response(work_json("W2"))})
    ok.work("W2")
    for path in (tmp_path / "cache").iterdir():
        assert "SECRET" not in path.name and "SECRET" not in path.read_text()
    assert all("api_key=SECRET" in url for url in ok.transport.calls)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_network_client.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the transport and the client. Pacing: before each network request, sleep `interval - (monotonic() - last_request)` when positive. Retry loop in a helper under 25 statements.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Add a paced, retrying OpenAlex client`.

---

### Task 6: Matching rules

**Files:**
- Create: `src/chitragupta_importer/network/rules.py`
- Test: `tests/test_network_rules.py`

**Interfaces:**
- Consumes: `CorpusPaper` (Task 2), `Work` (Task 1), `normalise.normal_title`.
- Produces:
  - `same_title(bib_title: str, work_title: str) -> bool`: drops BibTeX escapes (`\&`, `\%`, `\_`, `\#`, `\$`, braces) before `normal_title`.
  - `surname(display_name: str) -> str`: last word, case-folded, diacritics removed (NFKD, combining marks dropped). Used on both sides.
  - `venue_agrees(a: str, b: str) -> bool`: true if either is empty. Otherwise lower-case, drop punctuation, digits and the filler words `proceedings international conference symposium workshop journal transactions ieee acm of the on in and for`. Then at least half of the shorter name's remaining words must appear in the longer name's. If either has no words left, true.
  - `candidate_agrees(paper: CorpusPaper, work: Work) -> bool`: `same_title`; the surnames of `paper.first_surname` and the work's first author are equal; both years present and at most 1 apart; `venue_agrees`.

- [ ] **Step 1: Write the failing tests**:
  - **Review Focus 1:** `assert same_title(r"{GPU}s \& the {CPU}", "GPUs & the CPU")`.
  - `assert surname("Jan van der Berg") == surname("Berg") == "berg"`; `surname("José Müller") == "muller"`.
  - `assert venue_agrees("Proceedings of the 2019 IEEE International Conference on Robotics and Automation", "Robotics and Automation")`.
  - `assert not venue_agrees("Journal of Hydrology", "Robotics and Automation")`.
  - **Review Focus 5:** `candidate_agrees` is false when `paper.year is None`, and false when the years are 2 apart.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Add the OpenAlex matching rules`.

---

### Task 7: Match the corpus

**Files:**
- Create: `src/chitragupta_importer/network/matching.py`
- Test: `tests/test_network_matching.py`

**Interfaces:**
- Consumes: `Corpus`, `CorpusPaper` (Task 2); `OpenAlexClient.work`, `.search_title` (Task 5); `candidate_agrees`, `same_title` (Task 6).
- Produces:
  - `@dataclass(frozen=True) Unmatched`: `reason: str` (one of `id-not-found`, `no-match`, `ambiguous`, `missing-fields`, `same-work`, `lock-id-gone`), `missing: tuple[str, ...]`, `candidates: tuple[str, ...]` (up to three IDs, for `ambiguous`), `holder: str` (for `same-work`, else `""`).
  - `@dataclass MatchResult`: `works: dict[str, Work]` (citekey to the corpus work), `how: dict[str, str]` (citekey to `pinned`, `doi`, `arxiv` or `search`), `unmatched: dict[str, Unmatched]`, `lock: dict[str, str]` (updated), `rewrites: int`.
  - `match_corpus(corpus: Corpus, lock: Mapping[str, str], client: OpenAlexClient) -> MatchResult`
- Order:
  1. Resolve every locked citekey present in the corpus. A 404 gives `lock-id-gone`, and the line is kept. A returned ID different from the locked one rewrites the line and counts a rewrite.
  2. In citekey order, for each unlocked paper: try DOI, then arXiv, each accepted only if `same_title` holds. Then search, if `title` and `first_surname` are present. Otherwise the reason is `missing-fields`.
  3. A search with no agreeing candidate gives `id-not-found` if the paper had a DOI or arXiv ID, else `no-match`. More than one gives `ambiguous`.
  4. A new match whose work ID is already held (locked first, then earlier citekeys) gives `same-work` with `holder`.
  5. New matches go into `lock`.

- [ ] **Step 1: Write the failing tests** (fake client, an in-memory stub with the two methods):
  - `test_lock_wins_over_new_match`
  - `test_merged_lock_id_is_rewritten` (`work("W1")` returns a `Work` with id `W9`; then `lock["a"] == "W9"` and `rewrites == 1`)
  - `test_lock_id_gone`
  - `test_doi_title_mismatch_falls_through_to_search`
  - `test_arxiv_used_without_doi`
  - `test_search_only_without_ids` (`how == "search"`)
  - `test_ambiguous_lists_three_candidates`
  - `test_missing_fields_without_title`
  - `test_id_not_found_vs_no_match`
  - `test_same_work_between_new_matches_first_citekey_wins`
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** with one helper per step, each under 25 statements.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Match corpus papers to OpenAlex works`.

---

### Task 8: Select the network within bounds (pure)

**Files:**
- Create: `src/chitragupta_importer/network/select.py`
- Test: `tests/test_network_select.py`

**Interfaces:**
- Consumes: `Work` (Task 1), `MatchResult` (Task 7), `Bounds` (defined here; `run.py` re-exports it).
- Produces:
  - `@dataclass(frozen=True) Bounds(max_cited: int = 50, max_citing: int = 50, max_citing_per_paper: int = 50, min_links: int = 3)`
  - `@dataclass(frozen=True) Selection`: `external: dict[str, Work]` (kept outside papers by ID), `edges: list[tuple[str, str]]` (citing to cited, node IDs; sorted, no duplicates, no self-loops), `maybe_corpus: dict[str, str]` (external ID to citekey), `seen: tuple[int, int]` (cited and citing candidates before bounds).
  - `select(matches: MatchResult, unmatched_titles: Mapping[str, str], cited: Mapping[str, Work], citing: Mapping[str, Work], bounds: Bounds) -> Selection`. `cited` holds the fetched outside works that corpus papers cite. `citing` holds the fetched works that cite corpus papers, each with its `referenced_works`. `unmatched_titles` maps citekey to title.
- Algorithm:
  1. Map corpus work ID to citekey.
  2. Alias: a fetched outside work whose `doi` equals a matched corpus paper's DOI maps to that citekey.
  3. Corpus edges: from each corpus paper's `referenced_works`, through the alias map.
  4. Cited links: the corpus papers citing each outside ID.
  5. Citing links: each citing work's `referenced_works` that land on the corpus.
  6. Keep a cited or citing candidate with at least `min_links` on that side. Rank by (−links, −cited_by_count, ID) and take `max_cited` and `max_citing`; a paper on both lists is one node.
  7. `maybe_corpus`: a kept outside work whose `same_title` matches an unmatched title.

- [ ] **Step 1: Write the failing tests**:
  - `test_corpus_edges_direction` (`("a", "b")` when `a` cites `b`)
  - `test_min_links_per_side` (2 + 2 does not pass 3)
  - `test_rank_ties_by_global_count_then_id`
  - `test_alias_by_doi_moves_edges_to_corpus`
  - `test_paper_on_both_sides_is_one_node`
  - `test_maybe_corpus_flag`
  - `test_bounds_cut`
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Select the citation network within bounds`.

---

### Task 9: Collect candidates from OpenAlex

**Files:**
- Create: `src/chitragupta_importer/network/collect.py`
- Test: `tests/test_network_collect.py`

**Interfaces:**
- Consumes: `OpenAlexClient.citing`, `.works_by_ids` (Task 5); `MatchResult` (Task 7); `Bounds` (Task 8).
- Produces: `collect(matches: MatchResult, client: OpenAlexClient, bounds: Bounds) -> tuple[dict[str, Work], dict[str, Work]]`, giving `(cited, citing)` as `select` takes them. Cited candidates are the outside IDs in corpus `referenced_works` that at least `min_links` corpus papers cite; they are fetched with `works_by_ids`. Citing candidates are the union of `client.citing(id, bounds.max_citing_per_paper)` over matched works, minus corpus IDs, all fetched with `works_by_ids`. Both lists are fetched in sorted ID order, so cache keys are stable.

- [ ] **Step 1: Write the failing tests**:
  - `test_cited_below_min_links_not_fetched`
  - `test_citing_union_excludes_corpus`
  - `test_requests_in_sorted_order` (assert the transport's call order)
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Collect citation candidates from OpenAlex`.

---

### Task 10: Write the GEXF

**Files:**
- Create: `src/chitragupta_importer/network/gexf.py`
- Test: `tests/test_network_gexf.py`

**Interfaces:**
- Consumes: `Corpus` (Task 2), `MatchResult` (Task 7), `Selection`, `Bounds` (Task 8).
- Produces:
  - `build_graph(corpus: Corpus, matches: MatchResult, selection: Selection, today: date) -> networkx.DiGraph`. Nodes are added in sorted ID order and edges in `selection.edges` order. Attributes follow ADR-0010's table exactly:
    - corpus nodes: `kind`, `year` (from the corpus), `matched`, plus the OpenAlex attributes when matched, or `unmatched_reason`, `missing_fields`, `candidates` when not
    - external nodes: `kind`, `label` (`"<surname of first author> <year>"`, or the ID when either is unknown), `year`, the OpenAlex attributes, `title`, `authors` (first three, joined with `"; "`), `venue`, `doi`, `oa_url`, `maybe_corpus`
    - `citations_recent`: the sum of `counts_by_year` for `today.year` and the two years before it
    - a value that is `None` or `""` is left off
  - `gexf_text(graph: DiGraph, description: Mapping[str, str]) -> str`: uses `networkx.readwrite.gexf.GEXFWriter(encoding="utf-8", prettyprint=True, version="1.2draft")`, calls `add_graph`, appends `<description>` holding `key=value` lines in the given order to the `meta` element of `writer.xml`, and writes to a `BytesIO`.
  - `description_for(corpus: Corpus, bounds: Bounds) -> dict[str, str]`: in this order, `format=cg-citation-network`, `version=1`, `bibliography_sha256`, then `max_cited`, `max_citing`, `max_citing_per_paper`, `min_links`.

- [ ] **Step 1: Write the failing tests**:
  - `test_round_trip_with_networkx` (`networkx.read_gexf` gives the same nodes, edges and attribute values)
  - `test_meta_description_lines` (parse with `xml.etree.ElementTree` and assert the exact lines)
  - **Review Focus 2:** `test_null_attributes_left_off` (a work with `fwci=None` and `venue=""` gives a node without those keys)
  - `test_unmatched_corpus_node_attributes`
  - `test_citations_recent_uses_three_years`
  - `test_same_input_same_bytes_except_date`
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Write the citation network as GEXF`.

---

### Task 11: The network run

**Files:**
- Create: `src/chitragupta_importer/network/run.py`
- Test: `tests/test_network_run.py`

**Interfaces:**
- Consumes: everything above; `write.atomic_write`; `run.BIBLIOGRAPHY`.
- Produces:
  - `NETWORK = "citation-network.gexf"`, `OPENALEX_LOCK = "openalex.lock"`, `CACHE = ".openalex-cache"`.
  - `class NetworkRefused(Exception)`: no bibliography; an unreadable or malformed `openalex.lock` (its message names the file and line); `OpenAlexFailed` wrapped as "OpenAlex request failed: … (cached responses kept; rerun to resume)".
  - `@dataclass(frozen=True) NetworkSummary`: `matched: dict[str, int]` (by `how`), `unmatched: dict[str, list[str]]` (reason to citekeys), `rewrites: int`, `seen: tuple[int, int]`, `kept: tuple[int, int]` (cited and citing), `nodes: int`, `edges: int`, `counts: Counts`.
  - `@dataclass(frozen=True) NetworkPlan`: `gexf: str`, `lock: str`.
  - `plan_network(bibliography: str, lock_text: str, client: OpenAlexClient, bounds: Bounds, today: date) -> tuple[NetworkPlan, NetworkSummary]` (writes nothing except the cache, through the client).
  - `write_network(out_dir: Path, client: OpenAlexClient, bounds: Bounds, today: date) -> NetworkSummary`: reads the inputs, refuses before any write, plans, then `atomic_write`s the GEXF and then the lock.

- [ ] **Step 1: Write the failing tests**:
  - `test_missing_bibliography_refused`
  - `test_malformed_lock_refused_names_line`
  - `test_writes_gexf_and_lock`
  - `test_summary_counts`
  - **Review Focus 4:** `test_failure_keeps_old_files_and_cache_then_resumes`:

```python
def test_failure_keeps_old_files_and_cache_then_resumes(tmp_path):
    papers = papers_dir(tmp_path, entries=[A, B])          # writes bibliography.bib
    (papers / NETWORK).write_text("old"); (papers / OPENALEX_LOCK).write_text("")
    failing = make_client(papers, responses=RESPONSES | {"cites:W2": Response(429, {}, b"")})
    with pytest.raises(NetworkRefused):
        write_network(papers, failing, Bounds(), date(2026, 12, 21))
    assert (papers / NETWORK).read_text() == "old"
    assert any((papers / CACHE).iterdir())
    resumed = make_client(papers, responses=RESPONSES)
    write_network(papers, resumed, Bounds(), date(2026, 12, 21))
    assert resumed.counts.cache_hits > 0
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Build and write the citation network`.

---

### Task 12: The `network` command

**Files:**
- Modify: `src/chitragupta_importer/__main__.py` (new command, `EXAMPLES` gains a network example)
- Create: `src/chitragupta_importer/network/console.py`
- Test: `tests/test_network_cli.py`

**Interfaces:**
- Consumes: `write_network`, `NetworkRefused`, `NetworkSummary`, `Bounds` (Task 11); `OpenAlexClient`, `urllib_transport` (Task 5); `ResponseCache` (Task 4); `console.print_error`.
- Produces:
  - `chitragupta-importer network --out DIR [--max-cited N] [--max-citing N] [--max-citing-per-paper N] [--min-links N] [--request-interval S] [--refresh] [--mailto EMAIL]`
  - `--out`: an existing directory.
  - The `--max-*` options and `--min-links`: `click.IntRange(min=1)`. `--request-interval`: `click.FloatRange(min=1.0)`, default `1.0`.
  - Option panels "Locations" (`--out`), "Bounds" (the four bounds) and "OpenAlex" (`--request-interval`, `--refresh`, `--mailto`), matching the `zotero` command's style.
  - A missing `OPENALEX_API_KEY` exits 1 with `Error: OPENALEX_API_KEY is not set; get a free key at https://openalex.org/settings/api`.
  - `NetworkRefused` exits 1 through `print_error`.
  - `print_network_summary(summary: NetworkSummary, console: Console) -> None`. A counts table titled "Citation network" with rows:
    - matched (pinned, doi, arxiv, search)
    - unmatched per reason
    - lock rewrites
    - cited seen and kept, citing seen and kept
    - nodes, edges
    - requests (single, list, search), cache hits
    - estimated cost `$<list*0.0001 + search*0.001>`, to 4 places
    - remaining budget, when `counts.remaining` is set

    Then the first 5 citekeys per unmatched reason, one per line.

- [ ] **Step 1: Write the failing tests** (CliRunner; monkeypatch the transport factory so no network is used):
  - `test_help_lists_options`
  - `test_missing_key_refused`
  - `test_runs_and_prints_summary`
  - `test_request_interval_below_one_rejected`
  - `test_refusal_exits_1`
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Build the client in a small factory function in `__main__.py` (or `network/console.py`), so tests can patch it.
- [ ] **Step 4: Run** the full suite and lint (Global Constraints commands). Expected: all PASS, 100% coverage.
- [ ] **Step 5: Commit** `Add the network command`.

---

### Task 13: Benchmark, documents and version

**Files:**
- Create: `scripts/benchmark_network.py`
- Modify:
  - `README.md` (a "Citation network" section: what it writes, the API key, an example, the bounds, how to fix unmatched papers)
  - `PROJECT.md` (output contract names `citation-network.gexf`, `openalex.lock` and `.openalex-cache/`; the verify section names the benchmark)
  - `pyproject.toml` (`version = "0.4.0"`)
  - the README's `--help` block for `zotero`, if the group epilog changed

**Interfaces:**
- Consumes: `run.plan_import` (existing), `plan_network`, `Bounds`, `OpenAlexClient`, `ResponseCache`, `urllib_transport`.
- Produces: `scripts/benchmark_network.py [--merge-duplicates] ZOTERO_DATA_DIR`. It reads the key from the environment and plans an import with no bootstrap in a temporary directory. Then for each of 50, 100 and 200 it sets all three `--max-*` bounds and runs `plan_network` with a fresh temporary cache. For each, it prints one line: `max=<N> requests single/list/search=<a>/<b>/<c> cost=$<x> time=<s>s cited kept=<k> citing kept=<k> nodes=<n> edges=<e> size=<bytes>`. Aggregates only, and the docstring says so, as in `check_zotero_data.py`.

- [ ] **Step 1:** Write the script. It is not covered by tests: `scripts/` is outside `source`, like `check_zotero_data.py`.
- [ ] **Step 2:** Update the documents. Search the repository for `citation-network.json`, `0.3.0` and the output contract wording, and fix what is stale.
- [ ] **Step 3: Run** the test and lint commands. Expected: all PASS.
- [ ] **Step 4: Live check** (owner's library; uses OpenAlex budget; about 25 minutes cold):
  - load the key into the shell from `.env`
  - run `uv run chitragupta-importer zotero --data-dir C:/Users/au598657/Zotero --out <scratchpad>/papers --merge-duplicates`
  - then run `uv run chitragupta-importer network --out <scratchpad>/papers`

  Expected: exit 0, a GEXF that `networkx.read_gexf` loads, and an estimated cost under $1. Report only the aggregate summary.
- [ ] **Step 5: Benchmark:** `uv run python scripts/benchmark_network.py --merge-duplicates C:/Users/au598657/Zotero`. It makes three cold builds, roughly 75 minutes at one request per second. Run it in the background and report its three lines to the owner.
- [ ] **Step 6: Commit** `Document the network command and add its benchmark`.
