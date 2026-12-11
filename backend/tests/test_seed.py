from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.demo.seed import seed
from app.models import Analysis, Base


def test_demo_seed_produces_the_intended_spread(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        assert seed(session, tmp_path / "shop") is True
        assert seed(session, tmp_path / "again") is False
        analyses = session.scalars(select(Analysis).order_by(Analysis.id)).all()
    assert [a.status for a in analyses] == ["completed"] * 6
    readiness = {a.readiness for a in analyses}
    assert readiness == {"ready", "needs_review", "not_ready", "insufficient_evidence"}
