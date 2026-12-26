"""Canonical names and safe reuse for the bundled demo repositories."""

from sqlalchemy.orm import Session

from app.db.models import Repository


LEGACY_DEMO_REPOSITORY_NAMES = {
    "course-demo/repoloom-eval-course": "repoloom-demo/repoloom-eval",
    "course-demo/repoloom-sample-api": "repoloom-demo/repoloom-sample-api",
}


def find_demo_repository(db: Session, full_name: str) -> Repository | None:
    """Return the canonical demo row, renaming a legacy row in place when safe."""
    canonical_name = LEGACY_DEMO_REPOSITORY_NAMES.get(full_name, full_name)
    repo = db.query(Repository).filter(Repository.full_name == canonical_name).one_or_none()
    if repo is not None:
        return repo

    legacy_name = next(
        (legacy for legacy, canonical in LEGACY_DEMO_REPOSITORY_NAMES.items() if canonical == canonical_name),
        None,
    )
    if legacy_name is None:
        return None

    repo = db.query(Repository).filter(Repository.full_name == legacy_name).one_or_none()
    if repo is None:
        return None

    owner, name = canonical_name.split("/", 1)
    repo.owner = owner
    repo.name = name
    repo.full_name = canonical_name
    return repo
