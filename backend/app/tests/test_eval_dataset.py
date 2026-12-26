import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import evaluations, knowledge, repos
from app.core.config import settings
from app.db.models import Base, Conversation, Document, EvalRun, Issue, Repository
from app.db.session import get_db
from app.services.evals.ragas_runner import _hard_rules
from app.services.evals.suites import (
    CURRENT_CRLF_DEFAULT_EVAL_SHA256,
    CURRENT_LF_DEFAULT_EVAL_SHA256,
    DEFAULT_EVAL_COMPATIBLE_SHA256S,
    DEFAULT_EVAL_SUITE_ID,
    DEFAULT_SUITE_DIR,
    LEGACY_DEFAULT_EVAL_SHA256,
    _read_suite,
    load_eval_suite,
)


ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("prepare_eval_data", ROOT / "scripts" / "prepare_eval_data.py")
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


@pytest.fixture
def dataset_api(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "milvus_enabled", False)
    monkeypatch.setattr(settings, "embedding_provider", "deterministic")
    monkeypatch.setattr(settings, "embedding_model", "deterministic-demo")
    monkeypatch.setattr(settings, "embedding_dimensions", 128)
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "ragas_judge_api_key", None)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(evaluations, "SessionLocal", factory)
    app = FastAPI()
    app.include_router(repos.router, prefix="/api/repos")
    app.include_router(knowledge.router, prefix="/api/repos")
    app.include_router(evaluations.router, prefix="/api/evals")

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = database
    with TestClient(app) as client:
        yield client, factory
    engine.dispose()


def test_bundled_dataset_and_default_loader_directory_match():
    dataset = prepare.load_dataset()
    assert DEFAULT_SUITE_DIR == ROOT / "docs" / "datas" / "evals"
    assert len(dataset["suite"]["cases"]) == 5
    assert len(dataset["files"]) == 4
    assert dataset["sha256"] == CURRENT_LF_DEFAULT_EVAL_SHA256
    assert prepare.main(["--check"]) == 0


def test_default_suite_hashes_preserve_raw_lf_and_crlf_bytes(tmp_path):
    raw = prepare.SUITE_PATH.read_bytes()
    lf_bytes = raw.replace(b"\r\n", b"\n")
    crlf_bytes = lf_bytes.replace(b"\n", b"\r\n")
    lf_path = tmp_path / "rag_cases_lf.json"
    crlf_path = tmp_path / "rag_cases_crlf.json"
    lf_path.write_bytes(lf_bytes)
    crlf_path.write_bytes(crlf_bytes)

    lf_dataset = prepare.load_dataset(lf_path, prepare.KNOWLEDGE_DIR)
    crlf_dataset = prepare.load_dataset(crlf_path, prepare.KNOWLEDGE_DIR)
    assert lf_dataset["sha256"] == CURRENT_LF_DEFAULT_EVAL_SHA256
    assert crlf_dataset["sha256"] == CURRENT_CRLF_DEFAULT_EVAL_SHA256
    assert _read_suite(lf_path)[1] == CURRENT_LF_DEFAULT_EVAL_SHA256
    assert _read_suite(crlf_path)[1] == CURRENT_CRLF_DEFAULT_EVAL_SHA256
    assert lf_dataset["suite"]["cases"] == crlf_dataset["suite"]["cases"]
    assert len(LEGACY_DEFAULT_EVAL_SHA256) == 64
    assert DEFAULT_EVAL_COMPATIBLE_SHA256S == {
        LEGACY_DEFAULT_EVAL_SHA256,
        CURRENT_CRLF_DEFAULT_EVAL_SHA256,
        CURRENT_LF_DEFAULT_EVAL_SHA256,
    }


@pytest.mark.parametrize("broken", ["missing_source", "duplicate_id", "bad_regex", "bad_reference"])
def test_dataset_check_rejects_broken_distribution(tmp_path, broken):
    suite = json.loads(prepare.SUITE_PATH.read_text(encoding="utf-8"))
    if broken == "missing_source":
        suite["cases"][0]["source_file"] = "missing.md"
    elif broken == "duplicate_id":
        suite["cases"][1]["id"] = suite["cases"][0]["id"]
    elif broken == "bad_regex":
        suite["cases"][0]["answer_regex"] = "["
    else:
        suite["cases"][0]["reference"] = "wrong"
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(suite, ensure_ascii=False), encoding="utf-8")
    with pytest.raises((ValueError, __import__("re").error)):
        prepare.load_dataset(path)


def test_api_import_is_idempotent_and_source_mapping_is_repo_scoped(dataset_api):
    client, factory = dataset_api
    dataset = prepare.load_dataset()
    created = client.post("/api/repos/connect", json={"owner": "repoloom-test", "repo": "empty", "demo_mode": True}).json()
    empty_repo_id = created["repo_id"]
    before = client.get("/api/evals/suites", params={"repo_id": empty_repo_id}).json()[0]
    assert before["ready"] is False
    assert len(before["missing_sources"]) == 4
    rejected = client.post("/api/evals/rag/run", json={"repo_id": empty_repo_id, "suite_id": dataset["suite"]["name"]})
    assert rejected.status_code == 400
    prepared = prepare.prepare_dataset(client, dataset, repo_id=None, demo_repo=True)
    assert prepared["evaluation_set"]["ready"] is True
    assert prepared["evaluation_set"]["sha256"] == dataset["sha256"]
    again = prepare.prepare_dataset(client, dataset, repo_id=None, demo_repo=True)
    assert again["repo_id"] == prepared["repo_id"]
    assert all(row["duplicate"] for row in again["uploads"])
    with factory() as db:
        assert db.query(Repository).filter(Repository.full_name == prepare.DEMO_FULL_NAME).count() == 1
    assert client.get("/api/evals/suites", params={"repo_id": empty_repo_id}).json()[0]["ready"] is False
    with factory() as db:
        from uuid import UUID

        loaded = load_eval_suite(db, UUID(prepared["repo_id"]), dataset["suite"]["name"])
        count = db.query(Document).count()
        assert count >= 4
        for case in loaded.cases:
            assert case.expected_source_ids
            hard = _hard_rules(case, {"answer": case.reference}, [{"id": case.expected_source_ids[0]}], ["evidence"])
            assert hard["passed"] is True


def test_demo_repository_legacy_name_is_migrated_and_reused(dataset_api):
    client, factory = dataset_api
    with factory() as db:
        legacy = Repository(
            owner="course-demo",
            name="repoloom-eval-course",
            full_name="course-demo/repoloom-eval-course",
            description="Existing demo data",
        )
        db.add(legacy)
        db.flush()
        legacy_id = legacy.id
        db.add(Issue(repo_id=legacy.id, number=7, title="Preserved issue", state="open"))
        db.commit()

    prepared = prepare.prepare_dataset(client, prepare.load_dataset(), repo_id=None, demo_repo=True)
    assert prepared["repo_id"] == str(legacy_id)
    assert prepared["evaluation_set"]["ready"] is True

    with factory() as db:
        repositories = db.query(Repository).all()
        repo = db.get(Repository, legacy_id)
        assert len(repositories) == 1
        assert repo is not None
        assert repo.full_name == "repoloom-demo/repoloom-eval"
        assert db.query(Issue).filter(Issue.repo_id == legacy_id, Issue.title == "Preserved issue").count() == 1


@pytest.mark.parametrize(
    ("left_hash", "right_hash"),
    [
        (LEGACY_DEFAULT_EVAL_SHA256, CURRENT_CRLF_DEFAULT_EVAL_SHA256),
        (LEGACY_DEFAULT_EVAL_SHA256, CURRENT_LF_DEFAULT_EVAL_SHA256),
        (CURRENT_CRLF_DEFAULT_EVAL_SHA256, CURRENT_LF_DEFAULT_EVAL_SHA256),
    ],
)
def test_default_suite_comparison_accepts_only_reviewed_hash_pairs(left_hash, right_hash):
    left = {"id": DEFAULT_EVAL_SUITE_ID, "sha256": left_hash}
    right = {"id": DEFAULT_EVAL_SUITE_ID, "sha256": right_hash}
    assert evaluations._evaluation_sets_compatible(left, right) is True
    assert evaluations._evaluation_sets_compatible(right, left) is True


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ({"id": DEFAULT_EVAL_SUITE_ID, "sha256": None}, {"id": DEFAULT_EVAL_SUITE_ID, "sha256": None}),
        ({"id": DEFAULT_EVAL_SUITE_ID, "sha256": "0" * 64}, {"id": DEFAULT_EVAL_SUITE_ID, "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}),
        ({"id": DEFAULT_EVAL_SUITE_ID, "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}, {"id": "other-suite", "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}),
        ({"id": "other-suite", "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}, {"id": "other-suite-v2", "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}),
        ({"id": "other-suite", "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256}, {"id": "other-suite", "sha256": CURRENT_CRLF_DEFAULT_EVAL_SHA256}),
    ],
)
def test_eval_comparison_rejects_missing_unknown_or_different_suite_identity(left, right):
    assert evaluations._evaluation_sets_compatible(left, right) is False


def test_eval_comparison_accepts_exact_same_hash_only_for_same_suite_id():
    digest = "f" * 64
    assert evaluations._evaluation_sets_compatible({"id": "custom", "sha256": digest}, {"id": "custom", "sha256": digest}) is True
    assert evaluations._evaluation_sets_compatible({"id": "custom", "sha256": digest}, {"id": "different", "sha256": digest}) is False


def test_changed_suite_content_is_not_compatible_with_a_reviewed_version(tmp_path):
    changed_path = tmp_path / "changed.json"
    changed_path.write_bytes(prepare.SUITE_PATH.read_bytes() + b" ")
    changed_hash = _read_suite(changed_path)[1]
    assert changed_hash != CURRENT_LF_DEFAULT_EVAL_SHA256
    assert evaluations._evaluation_sets_compatible(
        {"id": DEFAULT_EVAL_SUITE_ID, "sha256": CURRENT_LF_DEFAULT_EVAL_SHA256},
        {"id": DEFAULT_EVAL_SUITE_ID, "sha256": changed_hash},
    ) is False


def test_frontend_uses_the_same_reviewed_hash_allowlist_and_identity_guards():
    source = (ROOT / "frontend" / "app" / "evals" / "page.tsx").read_text(encoding="utf-8")
    hashes = set(__import__("re").findall(r'"([0-9a-f]{64})"', source))
    assert hashes == set(DEFAULT_EVAL_COMPATIBLE_SHA256S)
    assert "if (!left?.id || left.id !== right?.id) return false;" in source
    assert "hashes.some((hash) => !hash || !/^[0-9a-f]{64}$/.test(hash))" in source
    assert "setBaselineId(compatible?.eval_id || \"\")" in source


def test_api_runs_all_bundled_cases_without_claiming_unscored_quality(dataset_api):
    client, factory = dataset_api
    prepared = prepare.prepare_dataset(client, prepare.load_dataset(), repo_id=None, demo_repo=True)
    result = prepare.run_evaluation(client, prepared, run_judge=False, wait_seconds=60)
    detail = result["result"]
    assert result["status"] not in {"queued", "running", "error", "no_cases"}
    assert len(detail["cases"]) == 5
    assert all(row["retrieved_contexts"] for row in detail["cases"])
    assert all(row["expected_source_ids"] for row in detail["cases"])
    assert detail["evaluation_set"]["sha256"] == prepared["evaluation_set"]["sha256"]
    assert detail["evaluation_complete"] is False
    assert detail["passed"] is False
    with factory() as db:
        assert db.query(Conversation).filter(Conversation.status == "evaluation").count() == 0


def test_import_rejects_same_filename_with_different_content(dataset_api):
    client, _ = dataset_api
    dataset = prepare.load_dataset()
    prepared = prepare.prepare_dataset(client, dataset, repo_id=None, demo_repo=True)
    response = client.post(f"/api/repos/{prepared['repo_id']}/knowledge/upload", files={
        "file": ("04_data_flow_and_sources.md", b"Outdated source content", "text/markdown"),
    })
    assert response.status_code == 200
    with pytest.raises(RuntimeError, match="different version"):
        prepare.prepare_dataset(client, dataset, repo_id=prepared["repo_id"], demo_repo=False)


def test_import_rejects_backend_with_a_different_suite_version(dataset_api):
    client, _ = dataset_api
    dataset = prepare.load_dataset()
    dataset["sha256"] = "not-the-backend-version"
    with pytest.raises(RuntimeError, match="SHA-256 differs"):
        prepare.prepare_dataset(client, dataset, repo_id=None, demo_repo=True)
