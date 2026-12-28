"""Explicit live submission run. Only fictional inputs leave the test fixture."""
import os
from uuid import uuid4

import pytest
from langsmith import traceable, tracing_context

from app.graph import build
from db.seed import tomorrow


@pytest.mark.skipif(os.getenv("RUN_SUBMISSION_TRACES") != "1", reason="Opt in to remote traces")
def test_submission_traces(session, monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    session.graph = build(session.db)

    @traceable(name="Shramii visit confirmation")
    def confirm(visit):
        def turn(text):
            return session.turn(visit, str(uuid4()), text)

        assert turn("What is the inspection fee?").get("source_id") == "P1"
        assert turn("1")["action"] == "confirm"
        result = turn("फ्रिज ठंडा नहीं करता, मंदिर के पास, सुबह 9 से 11")
        assert result["action"] == "confirmed" and not result["pending"]
        return result

    @traceable(name="Shramii unknown booking")
    def missing(visit):
        return session.turn(visit, str(uuid4()), "1")

    with tracing_context(enabled=True, project_name=os.environ["LANGSMITH_PROJECT"]):
        for fn, visit in [(missing, "missing-demo-visit"), (confirm, f"{tomorrow()}-C1")]:
            run_id = uuid4()
            print(fn.__name__, run_id)
            if fn is missing:
                with pytest.raises(ValueError, match="Unknown visit"):
                    fn(visit, langsmith_extra={"run_id": run_id})
            else:
                fn(visit, langsmith_extra={"run_id": run_id})
