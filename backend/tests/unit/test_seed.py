import shutil
from collections import Counter
from pathlib import Path

import pytest
import yaml

from app.agent.openapi_index import OpenApiOperation
from app.agent.schemas.domain import ReportFacts
from app.agent.schemas.llm import EndpointClaimOut
from app.rag.runtime import SPEC_YAML_KEY
from app.seed import SeedError, load_index, read_seeds, seed_records

SEED_DIR = Path(__file__).parents[3] / "knowledge" / "seed"
OPERATION = OpenApiOperation(
    "api_views.users.get_by_username", "GET", "/users/v1/{username}"
)
SEED_FACTS = ReportFacts(
    model="hand-written",
    title="SQL injection in the user lookup endpoint",
    vuln_class="sqli",
    endpoints=[EndpointClaimOut(method="GET", path="/users/v1/{username}")],
    required_role="anonymous",
    preconditions=[],
    steps=["Request a username with an injected OR condition"],
    claimed_impact="Read other users' data",
    expected_secure_behavior="Return 404 for the injected username",
    claimed_severity=None,
    claimed_cvss_vector=None,
    version_referenced=None,
    distinct_vulnerabilities=1,
)


def make_seed_dir(target: Path, ids: list[str]) -> Path:
    """A seed folder with the real index entries, reports and specs for `ids`, plus hand-written facts."""
    entries = [
        e
        for e in yaml.safe_load((SEED_DIR / "index.yaml").read_text())
        if e["id"] in ids
    ]
    (target / "facts").mkdir(parents=True)
    for entry in entries:
        for key in ("file", "spec"):
            if entry[key]:
                (target / entry[key]).parent.mkdir(exist_ok=True)
                shutil.copy(SEED_DIR / entry[key], target / entry[key])
        (target / entry["facts"]).write_text(SEED_FACTS.model_dump_json())
    (target / "index.yaml").write_text(yaml.safe_dump(entries))
    return target


def test_load_index_reads_real_seed_index() -> None:
    entries = load_index(SEED_DIR)
    assert [e.id for e in entries] == [f"SEED-{n:03d}" for n in range(1, 11)]
    assert Counter(e.group for e in entries) == {"A": 2, "B": 2, "C": 4, "oos": 2}
    assert [e.id for e in entries if e.spec is not None] == ["SEED-001", "SEED-003"]


@pytest.mark.parametrize(
    ("field", "value"),
    [("verdict", "maybe"), ("group", "D"), ("decided_at", None)],
)
def test_load_index_rejects_invalid_entries(
    tmp_path: Path, field: str, value: object
) -> None:
    [entry, *_] = yaml.safe_load((SEED_DIR / "index.yaml").read_text())
    entry[field] = value
    (tmp_path / "index.yaml").write_text(yaml.safe_dump([entry]))
    with pytest.raises(SeedError):
        load_index(tmp_path)


def test_load_index_rejects_missing_field(tmp_path: Path) -> None:
    [entry, *_] = yaml.safe_load((SEED_DIR / "index.yaml").read_text())
    del entry["facts"]
    (tmp_path / "index.yaml").write_text(yaml.safe_dump([entry]))
    with pytest.raises(SeedError, match="facts"):
        load_index(tmp_path)


def test_read_seeds_with_hand_written_facts(tmp_path: Path) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001", "SEED-002"])
    seeds = read_seeds(seed_dir, load_index(seed_dir))
    assert [s.entry.id for s in seeds] == ["SEED-001", "SEED-002"]
    assert seeds[0].spec is not None
    assert seeds[0].spec.id == "SEED-001"
    assert seeds[1].spec is None


def test_read_seeds_lists_every_missing_file(tmp_path: Path) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001", "SEED-002"])
    (seed_dir / "facts" / "SEED-001.json").unlink()
    (seed_dir / "reports" / "SEED-002.md").unlink()
    with pytest.raises(SeedError) as raised:
        read_seeds(seed_dir, load_index(seed_dir))
    assert "SEED-001.json: missing" in str(raised.value)
    assert "SEED-002.md: missing" in str(raised.value)


def test_read_seeds_rejects_spec_without_id(tmp_path: Path) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001"])
    (seed_dir / "specs" / "SEED-001.exploit.yaml").write_text("name: no id\n")
    with pytest.raises(SeedError, match="string id and name"):
        read_seeds(seed_dir, load_index(seed_dir))


def test_seed_records_use_index_metadata_and_spec_line(tmp_path: Path) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001"])
    [seed] = read_seeds(seed_dir, load_index(seed_dir))
    records = seed_records(seed, [OPERATION])

    assert records.report.source == "seed"
    assert records.report.filename == "SEED-001.md"
    assert records.report.facts is not None
    facts_text = records.report.facts["facts_text"]
    assert "operations: GET api_views.users.get_by_username" in facts_text
    assert records.history.metadata["operation_ids"] == [
        "api_views.users.get_by_username"
    ]
    assert records.history.metadata["verdict"] == "confirmed_fix_verified"
    assert records.history.metadata["status"] == "approved_pr_opened"
    assert records.saved_spec is not None
    assert records.saved_spec.id == "SEED-001"
    assert records.saved_spec_doc is not None
    assert records.saved_spec_doc.text == (
        f"{facts_text}\nspec: sqli: username lookup does not run injected SQL"
    )
    assert seed.spec is not None
    assert records.saved_spec_doc.metadata[SPEC_YAML_KEY] == seed.spec.yaml


def test_vector_metadata_comes_from_index_even_when_unmapped(tmp_path: Path) -> None:
    seed_dir = make_seed_dir(tmp_path, ["SEED-001"])
    [seed] = read_seeds(seed_dir, load_index(seed_dir))
    records = seed_records(seed, [])

    assert "operations: GET /users/v1/{username}" in records.history.text
    assert records.history.metadata["operation_ids"] == [
        "api_views.users.get_by_username"
    ]
    assert records.saved_spec_doc is not None
    assert records.saved_spec_doc.metadata["methods"] == ["GET"]
