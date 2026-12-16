import re

from tests.test_notifications import make_server


def test_install_scripts_are_public(client):
    sh = client.get("/api/agent/install.sh")
    assert sh.status_code == 200 and sh.text.startswith("#!/usr/bin/env bash") and "\r\n" not in sh.text
    for flag in ("--server", "--key", "--url", "--uninstall", "systemctl", "uptimeguard-agent", "nginx -t"):
        assert flag in sh.text
    ps = client.get("/api/agent/install.ps1")
    assert ps.status_code == 200 and not ps.text.startswith("﻿") and "-Uninstall" in ps.text
    py = client.get("/api/agent/uptimeguard_agent.py")
    assert py.status_code == 200 and "def main()" in py.text


def test_no_secrets_and_whitelist(client, db, devops):
    sid, key = make_server(client, devops[0])
    for name in ("install.sh", "install.ps1", "uptimeguard_agent.py", "uptimeguard_agent.ps1"):
        body = client.get(f"/api/agent/{name}").text
        assert key not in body and sid not in body
        assert not re.search(r"\d{8,10}:[A-Za-z0-9_-]{30,}", body)
    for bad in ("../app/config.py", "..%2F..%2F.env", "README.md", ".env"):
        assert client.get(f"/api/agent/{bad}").status_code == 404
