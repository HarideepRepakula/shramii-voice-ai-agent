"""Offline contract example for Exotel Voice v1. No network client or credentials."""
from urllib.parse import parse_qs

import httpx


def test_standard_call_to_flow_dry_run():
    # Request construction only. Reserved domain and synthetic fixtures even in CI.
    request = httpx.Request(
        "POST", "https://api.example.invalid/v1/Accounts/example/Calls/connect",
        data={
            "From": "+12025550101",
            "CallerId": "+12025550102",
            "Url": "http://my.exotel.com/example/exoml/start_voice/12345",
            "CallType": "trans",
            "TimeLimit": "30",
            "TimeOut": "20",
        },
    )
    assert request.url.host == "api.example.invalid"
    assert request.headers["content-type"] == "application/x-www-form-urlencoded"
    form = parse_qs(request.content.decode(), strict_parsing=True)
    assert set(form) == {"From", "CallerId", "Url", "CallType", "TimeLimit", "TimeOut"}
    assert form["From"] == ["+12025550101"]  # Preserve + through form encoding.
    assert form["CallerId"] != form["From"]
    assert form["Url"][0].endswith("/exoml/start_voice/12345")
    assert "authorization" not in request.headers
