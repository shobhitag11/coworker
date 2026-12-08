"""Mermaid normalisation of model-written diagrams."""

from coworker_orchestrator.diagrams import normalise_mermaid


def test_adds_header_and_strips_fences():
    out = normalise_mermaid("```mermaid\nA --> B\n```")
    assert out.startswith("flowchart LR") and "```" not in out


def test_quotes_labels_with_special_characters():
    out = normalise_mermaid("flowchart TB\n  API[FastAPI (JSON /api)] --> DB[(SQLite: dev)]\n  U[Users]")
    assert 'API["FastAPI (JSON /api)"]' in out
    assert 'DB[("SQLite: dev")]' in out
    assert "U[Users]" in out  # simple labels untouched


def test_handles_literal_newlines_and_semicolons():
    out = normalise_mermaid("flowchart LR\\n A[Web UI]-->B[API];")
    assert out.count("\n") >= 1 and not out.rstrip().endswith(";")


def test_empty_source_gets_placeholder():
    assert "flowchart" in normalise_mermaid("   ")


def test_nested_brackets_in_labels_are_quoted():
    out = normalise_mermaid("flowchart TD\n  AP[FastAPI API ['/api']] --> OR[(\"SQLAlchemy ORM\")]\n  FE[Web (React)]")
    assert "AP[\"FastAPI API ['/api']\"]" in out
    assert 'OR[("SQLAlchemy ORM")]' in out  # already quoted: untouched
    assert 'FE["Web (React)"]' in out


def test_edge_text_subgraphs_and_stadium_shapes_survive():
    source = "flowchart LR\n  subgraph Backend\n    A([Start here]) -- HTTP/HTTPS --> B{Is valid?}\n  end\n  B -->|yes| C[Done]"
    out = normalise_mermaid(source)
    assert "subgraph Backend" in out and out.splitlines()[-1].startswith("  B -->|yes|")
    assert 'A(["Start here"])' in out and 'B{"Is valid?"}' in out and "C[Done]" in out


LIVE_MODEL_DIAGRAM = """flowchart TD
    FE["Frontend: React+Vite SPA"]
    subgraph Backend
        AP[FastAPI API ['/api']]
        OR[("SQLAlchemy ORM")]
        DB["SQLite (dev) / PostgreSQL (prod)"]
    end
    ID["header-demo-identity middleware"]
    FE-- HTTP/HTTPS -->AP
    AP--REST/JSON-->OR
    OR--SQL-->DB
    ID-- Inject user/role headers -->AP"""


def test_real_model_diagram_that_mermaid_rejected_is_repaired():
    """This exact diagram (written by the live model) failed Mermaid's parser with 'Parse error on line 4'."""
    out = normalise_mermaid(LIVE_MODEL_DIAGRAM)
    assert "AP[\"FastAPI API ['/api']\"]" in out
    assert out.count('"') % 2 == 0 and "subgraph Backend" in out and "FE-- HTTP/HTTPS -->AP" in out
    assert normalise_mermaid(out) == out  # idempotent
