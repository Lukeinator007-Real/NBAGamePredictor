"""Tests for scripts/data_manifest.py.

The load bearing one is the last group: the manifest script must be incapable of
writing anything inside data/raw or data/processed. Everything else in this file
checks that the numbers it reports are the right numbers.

All fixtures are built in pytest's temp directory, which lives in the system
temp area. Nothing here reads or writes the real data tree, so the whole module
runs on a checkout that has no CSVs at all.
"""
from __future__ import annotations

import builtins
import hashlib
import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

import data_manifest as dm          # noqa: E402
from nba import paths               # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------

GAMES_CSV = (
    "gameId,gameDateTimeEst,hometeamName,awayteamName,homeScore,awayScore,winner\n"
    "22300001,2023-10-24 19:30:00,Celtics,Knicks,108,104,1610612738\n"
    "22300002,2023-10-25 22:00:00,Lakers,Suns,95,100,1610612756\n"
    "42300003,2024-04-20 15:30:00,Celtics,Heat,114,94,1610612738\n"
    "12300004,2023-10-07 19:00:00,Bulls,Pistons,99,98,1610612741\n"
)


@pytest.fixture
def fake_roots(tmp_path, monkeypatch):
    """A stand in for data/raw and data/processed, with dm pointed at them."""
    raw = tmp_path / "raw"
    processed = tmp_path / "processed"
    raw.mkdir()
    processed.mkdir()
    (raw / "Games.csv").write_text(GAMES_CSV, encoding="utf-8", newline="")
    (processed / "team_level_features.csv").write_text(
        "teamId,season,win_pct\n1,2023,0.5\n2,2023,0.6\n",
        encoding="utf-8", newline="")
    monkeypatch.setattr(dm, "ROOTS", {"raw": raw, "processed": processed})
    return {"raw": raw, "processed": processed}


def snapshot(root: Path):
    """Name, size, mtime_ns and content hash for every file under root."""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = (
                st.st_size, st.st_mtime_ns,
                hashlib.sha256(p.read_bytes()).hexdigest())
    return out


# ---------------------------------------------------------------------------
# Hashing.
# ---------------------------------------------------------------------------

def test_sha256_matches_hashlib_over_the_whole_file(tmp_path):
    payload = b"a,b\n" + b"".join(f"{i},{i * 2}\n".encode() for i in range(5000))
    f = tmp_path / "big.csv"
    f.write_bytes(payload)
    scan = dm.hash_and_scan(f)
    assert scan["sha256"] == hashlib.sha256(payload).hexdigest()
    assert scan["bytes"] == len(payload)


def test_hash_is_independent_of_chunk_size(tmp_path):
    """The chunked read must not be able to change the answer.

    A 650 MB tree is only hashable in blocks, so the block size must be a
    performance knob and nothing else.
    """
    payload = bytes(range(256)) * 400
    f = tmp_path / "blob.bin"
    f.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()
    for chunk in (1, 7, 64, 4096, 1 << 20):
        assert dm.hash_and_scan(f, chunk_bytes=chunk)["sha256"] == expected


def test_hash_changes_on_a_one_byte_edit(tmp_path):
    a = tmp_path / "a.csv"
    a.write_bytes(b"x,y\n1,2\n")
    before = dm.hash_and_scan(a)["sha256"]
    a.write_bytes(b"x,y\n1,3\n")
    assert dm.hash_and_scan(a)["sha256"] != before


def test_hashing_never_loads_the_file_whole(tmp_path, monkeypatch):
    """Every read is bounded by the chunk size, whatever the file size."""
    f = tmp_path / "big.csv"
    f.write_bytes(b"c\n" + b"0\n" * 100_000)
    sizes = []

    class Watched:
        def __init__(self, fh):
            self._fh = fh

        def read(self, n=-1):
            sizes.append(n)
            return self._fh.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._fh.close()
            return False

    real_open = builtins.open

    def fake_open(path, mode="r", *a, **kw):
        fh = real_open(path, mode, *a, **kw)
        if "b" in mode and Path(path) == f:
            return Watched(fh)
        return fh

    monkeypatch.setattr(builtins, "open", fake_open)
    dm.hash_and_scan(f, chunk_bytes=4096)
    assert sizes, "no read happened"
    assert all(n == 4096 for n in sizes), sizes


# ---------------------------------------------------------------------------
# Row counting.
# ---------------------------------------------------------------------------

def test_row_count_excludes_the_header(tmp_path):
    f = tmp_path / "plain.csv"
    f.write_text("a,b\n1,2\n3,4\n5,6\n", encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/plain.csv")
    assert rec["rows"] == 3
    assert rec["rows_newline_count"] == 3
    assert rec["rows_exact"] is True
    assert rec["rows_method"] == "csv_parser"
    assert rec["n_columns"] == 2
    assert rec["columns"] == ["a", "b"]


def test_row_count_handles_a_missing_final_newline(tmp_path):
    f = tmp_path / "noeol.csv"
    f.write_text("a,b\n1,2\n3,4", encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/noeol.csv")
    assert rec["rows"] == 2
    assert rec["rows_newline_count"] == 2


def test_quoted_embedded_newline_does_not_inflate_the_row_count(tmp_path):
    """The reason the parser count is the one reported.

    This file has two data rows, one of which contains a newline inside a quoted
    field. The newline tally says three. The parser says two.
    """
    f = tmp_path / "quoted.csv"
    f.write_text('a,b\n1,"line one\nline two"\n2,plain\n',
                 encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/quoted.csv")
    assert rec["rows"] == 2
    assert rec["rows_newline_count"] == 3
    assert rec["has_quote_chars"] is True
    assert rec["rows_exact"] is True


def test_no_stats_falls_back_to_the_newline_tally_and_says_so(tmp_path):
    f = tmp_path / "quoted.csv"
    f.write_text('a,b\n1,"line one\nline two"\n2,plain\n',
                 encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/quoted.csv", with_stats=False)
    assert rec["rows"] == 3                      # the honest wrong number
    assert rec["rows_exact"] is False            # and it is labelled as such
    assert rec["rows_method"] == "newline_count"


def test_no_stats_on_a_quote_free_file_is_still_exact(tmp_path):
    f = tmp_path / "plain.csv"
    f.write_text("a,b\n1,2\n3,4\n", encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/plain.csv", with_stats=False)
    assert rec["rows"] == 2
    assert rec["rows_exact"] is True
    assert rec["rows_method"] == "newline_count_quote_free"


def test_empty_file_is_recorded_without_inventing_rows(tmp_path):
    f = tmp_path / "empty.csv"
    f.write_bytes(b"")
    rec = dm.file_record(f, "raw/empty.csv")
    assert rec["bytes"] == 0
    assert rec["rows"] is None
    assert rec["rows_method"] == "empty_file"
    assert rec["sha256"] == hashlib.sha256(b"").hexdigest()


def test_non_csv_file_is_hashed_but_not_counted(tmp_path):
    f = tmp_path / "state.pkl"
    f.write_bytes(b"\x80\x04\x95not really a pickle")
    rec = dm.file_record(f, "raw/state.pkl")
    assert rec["rows"] is None
    assert rec["rows_method"] == "not_tabular"
    assert rec["sha256"] == hashlib.sha256(f.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Dates and per class counts.
# ---------------------------------------------------------------------------

def test_date_range_and_game_classes(tmp_path):
    f = tmp_path / "Games.csv"
    f.write_text(GAMES_CSV, encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/Games.csv")
    assert rec["rows"] == 4
    assert rec["date_column"] == "gameDateTimeEst"
    assert rec["date_min"].startswith("2023-10-07")
    assert rec["date_max"].startswith("2024-04-20")
    assert rec["game_class_counts"] == {
        "playoff": 1, "preseason": 1, "regular": 2}
    assert rec["dates_unparseable"] == 0


def test_season_range_on_a_season_table(tmp_path):
    f = tmp_path / "Team Totals.csv"
    f.write_text("season,lg,team,pts\n1980,NBA,BOS,100\n2024,NBA,DEN,120\n",
                 encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/Team Totals.csv")
    assert rec["season_column"] == "season"
    assert (rec["season_min"], rec["season_max"]) == (1980, 2024)
    assert rec["date_column"] is None
    assert rec["date_min"] is None
    assert rec["value_counts"]["lg"] == {"NBA": 2}


def test_a_file_with_no_date_column_reports_null_rather_than_guessing(tmp_path):
    f = tmp_path / "team_level_features.csv"
    f.write_text("teamId,win_pct\n1,0.5\n2,0.6\n", encoding="utf-8", newline="")
    rec = dm.file_record(f, "processed/team_level_features.csv")
    assert rec["rows"] == 2
    assert rec["date_column"] is None
    assert rec["game_class_counts"] is None


def test_unknown_game_class_digit_stays_visible(tmp_path):
    f = tmp_path / "odd.csv"
    f.write_text("gameId,x\n92300001,1\n", encoding="utf-8", newline="")
    rec = dm.file_record(f, "raw/odd.csv")
    assert rec["game_class_counts"] == {"unknown_class_9": 1}


# ---------------------------------------------------------------------------
# The whole tree.
# ---------------------------------------------------------------------------

def test_build_manifest_covers_both_roots_with_posix_keys(fake_roots):
    man = dm.build_manifest(roots=fake_roots)
    assert set(man["files"]) == {"raw/Games.csv",
                                 "processed/team_level_features.csv"}
    assert man["totals"]["n_files"] == 2
    assert man["totals"]["rows"] == 6
    assert man["schema"] == dm.SCHEMA
    assert man["errors"] == {}


def test_manifest_is_json_serialisable(fake_roots):
    man = dm.build_manifest(roots=fake_roots)
    round_tripped = json.loads(json.dumps(man))
    assert round_tripped["files"]["raw/Games.csv"]["sha256"] == \
        man["files"]["raw/Games.csv"]["sha256"]


def test_building_a_manifest_does_not_touch_the_scanned_files(fake_roots):
    before = {name: snapshot(root) for name, root in fake_roots.items()}
    dm.build_manifest(roots=fake_roots)
    after = {name: snapshot(root) for name, root in fake_roots.items()}
    assert before == after


def test_scanning_opens_the_data_read_only(fake_roots, monkeypatch):
    """A structural check: no write mode open happens under a scanned root.

    Stronger than comparing before and after, because it also catches a write
    that happens to restore the same bytes.
    """
    real_open = builtins.open
    modes = []
    roots = [Path(r).resolve() for r in fake_roots.values()]

    def watching_open(path, mode="r", *a, **kw):
        try:
            resolved = Path(path).resolve()
            inside = any(root == resolved or root in resolved.parents
                         for root in roots)
        except (OSError, ValueError):       # pragma: no cover
            inside = False
        if inside:
            modes.append((str(path), mode))
        return real_open(path, mode, *a, **kw)

    monkeypatch.setattr(builtins, "open", watching_open)
    dm.build_manifest(roots=fake_roots)
    assert modes, "the scan did not open anything, so it proved nothing"
    for path, mode in modes:
        assert not set(mode) & set("wax+"), f"{path} opened with mode {mode!r}"


# ---------------------------------------------------------------------------
# Compare mode.
# ---------------------------------------------------------------------------

def test_compare_detects_nothing_when_nothing_changed(fake_roots):
    a = dm.build_manifest(roots=fake_roots)
    b = dm.build_manifest(roots=fake_roots)
    diff = dm.compare_manifests(a, b)
    assert diff["verdict"] == "IDENTICAL"
    assert diff["added"] == diff["removed"] == diff["changed"] == []
    assert sorted(diff["unchanged"]) == ["processed/team_level_features.csv",
                                         "raw/Games.csv"]


def test_compare_detects_an_added_file(fake_roots):
    baseline = dm.build_manifest(roots=fake_roots)
    (fake_roots["raw"] / "Extra.csv").write_text(
        "a\n1\n", encoding="utf-8", newline="")
    current = dm.build_manifest(roots=fake_roots)
    diff = dm.compare_manifests(baseline, current)
    assert [item["path"] for item in diff["added"]] == ["raw/Extra.csv"]
    assert diff["removed"] == []
    assert diff["changed"] == []
    assert diff["verdict"] == "DRIFTED"


def test_compare_detects_a_removed_file(fake_roots):
    baseline = dm.build_manifest(roots=fake_roots)
    (fake_roots["processed"] / "team_level_features.csv").unlink()
    current = dm.build_manifest(roots=fake_roots)
    diff = dm.compare_manifests(baseline, current)
    assert [item["path"] for item in diff["removed"]] == [
        "processed/team_level_features.csv"]
    assert diff["added"] == []
    assert diff["verdict"] == "DRIFTED"


def test_compare_detects_a_changed_file_and_names_the_fields(fake_roots):
    baseline = dm.build_manifest(roots=fake_roots)
    # One extra regular season game, which moves the hash, the size, the row
    # count, the class counts and the end of the date range.
    with open(fake_roots["raw"] / "Games.csv", "a", encoding="utf-8",
              newline="") as fh:
        fh.write("22300005,2024-05-01 19:00:00,Nets,Heat,101,99,1610612751\n")
    current = dm.build_manifest(roots=fake_roots)
    diff = dm.compare_manifests(baseline, current)
    assert diff["verdict"] == "DRIFTED"
    assert len(diff["changed"]) == 1
    entry = diff["changed"][0]
    assert entry["path"] == "raw/Games.csv"
    assert entry["severity"] == "content"
    fields = entry["fields"]
    assert set(fields) >= {"sha256", "bytes", "rows", "date_max",
                           "game_class_counts"}
    assert fields["rows"] == {"before": 4, "after": 5}
    assert fields["game_class_counts"]["after"]["regular"] == 3
    assert diff["unchanged"] == ["processed/team_level_features.csv"]


def test_compare_separates_a_touch_from_a_content_change(fake_roots):
    """A re-copy or a OneDrive sync moves mtime without changing a byte.

    Reporting that as drift would train the owner to ignore the report, so it
    gets its own verdict.
    """
    baseline = dm.build_manifest(roots=fake_roots)
    current = dm.build_manifest(roots=fake_roots)
    current["files"]["raw/Games.csv"]["mtime_utc"] = "2030-01-01T00:00:00Z"
    diff = dm.compare_manifests(baseline, current)
    assert diff["verdict"] == "METADATA_ONLY"
    assert diff["changed"] == []
    assert [item["path"] for item in diff["metadata_only"]] == ["raw/Games.csv"]


def test_compare_detects_a_column_set_change(fake_roots):
    baseline = dm.build_manifest(roots=fake_roots)
    (fake_roots["processed"] / "team_level_features.csv").write_text(
        "teamId,season,win_pct,new_col\n1,2023,0.5,9\n2,2023,0.6,9\n",
        encoding="utf-8", newline="")
    current = dm.build_manifest(roots=fake_roots)
    diff = dm.compare_manifests(baseline, current)
    changed = {item["path"]: item for item in diff["changed"]}
    assert "processed/team_level_features.csv" in changed
    assert "columns" in changed["processed/team_level_features.csv"]["fields"]
    assert "n_columns" in changed["processed/team_level_features.csv"]["fields"]


def test_compare_mode_exits_3_on_drift_and_0_when_clean(fake_roots, tmp_path,
                                                        capsys):
    baseline_path = tmp_path / "out" / "baseline.json"
    assert dm.main(["--out", str(baseline_path), "--quiet"]) == 0
    assert baseline_path.exists()

    code = dm.main(["--compare", str(baseline_path), "--quiet",
                    "--diff-out", str(tmp_path / "out" / "clean.json")])
    assert code == 0
    assert "IDENTICAL" in capsys.readouterr().out

    (fake_roots["raw"] / "Extra.csv").write_text("a\n1\n", encoding="utf-8",
                                                 newline="")
    code = dm.main(["--compare", str(baseline_path), "--quiet",
                    "--diff-out", str(tmp_path / "out" / "drift.json")])
    out = capsys.readouterr().out
    assert code == 3
    assert "DRIFTED" in out and "raw/Extra.csv" in out
    written = json.loads((tmp_path / "out" / "drift.json").read_text("utf-8"))
    assert written["verdict"] == "DRIFTED"
    assert (tmp_path / "out" / "drift.txt").exists()


def test_two_stored_manifests_can_be_diffed_without_a_scan(fake_roots, tmp_path):
    a_path = tmp_path / "a.json"
    b_path = tmp_path / "b.json"
    dm.write_json(dm.build_manifest(roots=fake_roots), a_path)
    (fake_roots["raw"] / "Extra.csv").write_text("a\n1\n", encoding="utf-8",
                                                 newline="")
    dm.write_json(dm.build_manifest(roots=fake_roots), b_path)

    def explode(*a, **kw):                   # pragma: no cover - must not run
        raise AssertionError("compare of two stored manifests must not scan")

    original = dm.build_manifest
    dm.build_manifest = explode
    try:
        code = dm.main(["--manifest", str(b_path), "--compare", str(a_path),
                        "--quiet", "--print-only"])
    finally:
        dm.build_manifest = original
    assert code == 3


def test_the_drift_report_shows_which_dict_entry_moved(fake_roots):
    """A truncated dump of two count dicts shows two identical prefixes.

    The report has to name the entry that changed, or it is unreadable exactly
    when it matters.
    """
    baseline = dm.build_manifest(roots=fake_roots)
    with open(fake_roots["raw"] / "Games.csv", "a", encoding="utf-8",
              newline="") as fh:
        fh.write("22300005,2024-05-01 19:00:00,Nets,Heat,101,99,1610612751\n")
    current = dm.build_manifest(roots=fake_roots)
    text = dm.render_diff(dm.compare_manifests(baseline, current))
    assert "game_class_counts: 1 of 3 entries differ" in text
    assert "regular: 2 becomes 3" in text


def test_the_drift_report_names_added_and_removed_columns(fake_roots):
    baseline = dm.build_manifest(roots=fake_roots)
    (fake_roots["processed"] / "team_level_features.csv").write_text(
        "teamId,win_pct,new_col\n1,0.5,9\n2,0.6,9\n",
        encoding="utf-8", newline="")
    current = dm.build_manifest(roots=fake_roots)
    text = dm.render_diff(dm.compare_manifests(baseline, current))
    assert "columns: 1 removed, 1 added" in text
    assert 'removed: ["season"]' in text
    assert 'added: ["new_col"]' in text


def test_a_stale_schema_is_refused_rather_than_mis_compared(tmp_path):
    bad = tmp_path / "old.json"
    bad.write_text(json.dumps({"schema": "nba-data-manifest/0", "files": {}}),
                   encoding="utf-8")
    with pytest.raises(ValueError, match="schema"):
        dm.load_manifest(bad)


def test_missing_data_roots_exit_1_rather_than_reporting_an_empty_tree(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dm, "ROOTS", {"raw": tmp_path / "nope",
                                      "processed": tmp_path / "also-nope"})
    assert dm.main(["--quiet"]) == 1
    assert "not in git" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# The one that matters: this script cannot write into the preserved tree.
# ---------------------------------------------------------------------------

def test_the_real_protected_paths_are_recognised():
    """Guards against a future rename of the data directories.

    These resolve without existing, so this runs on a checkout with no data.
    """
    assert paths.is_protected(paths.RAW / "data_manifest.json")
    assert paths.is_protected(paths.PROCESSED / "sub" / "data_manifest.json")
    assert paths.is_protected(paths.RAW)
    assert not paths.is_protected(paths.REPORTS / "data_manifest.json")


def test_default_destinations_are_outside_the_preserved_tree():
    for dest in (dm.DEFAULT_OUT, dm.BASELINE_OUT):
        assert not paths.is_protected(dest)
        assert paths.REPORTS in Path(dest).parents


@pytest.mark.parametrize("dest", [
    "RAW/data_manifest.json",
    "RAW/sub/data_manifest.json",
    "PROCESSED/data_manifest.json",
    "PROCESSED/sub/data_manifest.json",
])
def test_write_json_refuses_the_preserved_tree(dest):
    root = paths.RAW if dest.startswith("RAW") else paths.PROCESSED
    target = root.joinpath(*dest.split("/")[1:])
    with pytest.raises(PermissionError, match="protected"):
        dm.write_json({"schema": dm.SCHEMA}, target)
    assert not target.exists()


def test_write_text_refuses_the_preserved_tree():
    target = paths.PROCESSED / "data_manifest.txt"
    with pytest.raises(PermissionError, match="protected"):
        dm.write_text("anything at all", target)
    assert not target.exists()


def test_the_legacy_engineered_csv_is_refused_too():
    with pytest.raises(PermissionError):
        dm.write_json({"schema": dm.SCHEMA}, paths.LEGACY_ENGINEERED)


def test_a_refused_write_creates_no_directory(tmp_path, monkeypatch):
    """assert_writable runs before ensure_dir, so a refusal leaves no trace."""
    protected = tmp_path / "pretend_raw"
    protected.mkdir()
    monkeypatch.setattr(paths, "_PROTECTED_DIRS", (protected,))
    target = protected / "new_dir" / "manifest.json"
    with pytest.raises(PermissionError):
        dm.write_json({"schema": dm.SCHEMA}, target)
    assert not (protected / "new_dir").exists()
    assert list(protected.iterdir()) == []


def test_cli_out_inside_the_preserved_tree_is_refused(fake_roots):
    target = paths.RAW / "manifest_from_cli.json"
    with pytest.raises(PermissionError, match="protected"):
        dm.main(["--out", str(target), "--quiet"])
    assert not target.exists()


def test_cli_diff_out_inside_the_preserved_tree_is_refused(fake_roots, tmp_path):
    baseline = tmp_path / "baseline.json"
    dm.write_json(dm.build_manifest(roots=fake_roots), baseline)
    target = paths.PROCESSED / "drift_from_cli.json"
    with pytest.raises(PermissionError, match="protected"):
        dm.main(["--compare", str(baseline), "--diff-out", str(target),
                 "--quiet"])
    assert not target.exists()


def test_every_write_in_the_module_goes_through_the_guard():
    """A source level check, so a new output file cannot skip the guard.

    Both writers call assert_writable. If a third one is added without it, this
    fails and names the problem.
    """
    source = (BACKEND / "scripts" / "data_manifest.py").read_text("utf-8")
    body = source.split("# CLI.")[0]
    writers = [line for line in body.splitlines()
               if "open(" in line and '"w"' in line]
    assert len(writers) == 2, writers
    for func in ("def write_json", "def write_text"):
        block = body.split(func, 1)[1].split("\ndef ", 1)[0]
        assert "paths.assert_writable(dest)" in block
        assert block.index("assert_writable") < block.index("ensure_dir")
