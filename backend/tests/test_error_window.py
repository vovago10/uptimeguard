from tests.test_notifications import alerts, make_server

OK = {"responseTimeMs": 40, "available": True}


def push(client, sid, key, total, errors):
    r = client.post(f"/api/servers/{sid}/metrics", headers={"X-API-Key": key},
                    json=OK | {"requestsTotal": total, "error4xx": errors, "error5xx": 0})
    assert r.status_code in (200, 201), r.text


def test_small_noisy_batches_do_not_alert(client, db, devops):
    sid, key = make_server(client, devops[0], maxErrorRate=5)
    for _ in range(6):
        push(client, sid, key, 28, 2 if _ % 3 == 0 else 0)
    assert [a.message for a in alerts(db, sid) if "error rate" in a.message] == []


def test_real_spike_alerts_once_and_healthcheck_does_not_flap(client, db, devops):
    sid, key = make_server(client, devops[0], maxErrorRate=5)
    push(client, sid, key, 40, 1)
    push(client, sid, key, 60, 30)
    push(client, sid, key, 0, 0)
    push(client, sid, key, 50, 20)
    msgs = [a.message for a in alerts(db, sid) if "error rate" in a.message and a.channel == "Telegram"]
    assert len(msgs) == 1, msgs
