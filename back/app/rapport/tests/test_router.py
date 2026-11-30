from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.rapport import make_router


def client(chronology) -> TestClient:
    app = FastAPI()
    app.include_router(make_router(lambda incident_id: chronology if incident_id == "inc_1022" else None))
    return TestClient(app)


def test_markdown_route(chronology):
    r = client(chronology).get("/api/report/inc_1022")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/markdown; charset=utf-8"
    assert "Incident report — INC_1022" in r.text


def test_pdf_route(chronology):
    r = client(chronology).get("/api/report/inc_1022.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == 'inline; filename="incident_report_INC_1022.pdf"'


def test_unknown_incident(chronology):
    c = client(chronology)
    assert c.get("/api/report/inc_9999").status_code == 404
    assert c.get("/api/report/inc_9999.pdf").status_code == 404


def test_empty_chronology():
    app = FastAPI()
    app.include_router(make_router(lambda incident_id: []))
    assert TestClient(app).get("/api/report/inc_1022").status_code == 404
