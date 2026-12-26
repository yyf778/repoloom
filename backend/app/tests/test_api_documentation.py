import re
from pathlib import Path

from app.main import app


ROOT = Path(__file__).resolve().parents[3]
API_REFERENCE = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+(/api/[A-Za-z0-9_{}./-]+)", re.IGNORECASE)


def test_markdown_api_references_exist_in_generated_openapi():
    operations = {
        (method.upper(), path)
        for path, path_item in app.openapi()["paths"].items()
        for method in path_item
        if method.lower() in {"get", "post", "put", "patch", "delete"}
    }
    missing = []
    markdown_files = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
    for markdown_path in markdown_files:
        text = markdown_path.read_text(encoding="utf-8")
        for line_number, line in enumerate(text.splitlines(), start=1):
            for match in API_REFERENCE.finditer(line):
                operation = (match.group(1).upper(), match.group(2))
                if operation not in operations:
                    missing.append(f"{markdown_path.relative_to(ROOT)}:{line_number}: {operation[0]} {operation[1]}")

    assert not missing, "Documented API operations are absent from OpenAPI:\n" + "\n".join(missing)
