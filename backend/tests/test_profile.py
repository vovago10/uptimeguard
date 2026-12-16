import io

from PIL import Image

from tests.conftest import register


def png(w=600, h=400, fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 136, 229)).save(buf, fmt)
    return buf.getvalue()


def test_change_name(client, admin):
    h, _ = admin
    r = client.patch("/api/auth/me", headers=h, json={"fullName": "  Володимир   Рожко "})
    assert r.status_code == 200 and r.json()["fullName"] == "Володимир Рожко"
    assert client.get("/api/auth/me", headers=h).json()["fullName"] == "Володимир Рожко"
    assert client.patch("/api/auth/me", headers=h, json={"fullName": " "}).status_code == 422
    assert client.patch("/api/auth/me", json={"fullName": "Хтось"}).status_code == 401


def test_change_password_invalidates_old_tokens(client):
    h1, _ = register(client, "p@test.local")
    h2 = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": "p@test.local", "password": "secret123"}).json()["token"]}
    bad = client.post("/api/auth/password", headers=h1, json={"current": "wrong-pass", "new": "newpass123"})
    assert bad.status_code == 400
    assert client.post("/api/auth/password", headers=h1, json={"current": "secret123", "new": "п" * 37}).status_code == 422
    assert client.post("/api/auth/password", headers=h1, json={"current": "secret123", "new": "123"}).status_code == 422
    assert client.post("/api/auth/password", headers=h1, json={"current": "secret123", "new": "secret123"}).status_code == 400
    r = client.post("/api/auth/password", headers=h1, json={"current": "secret123", "new": "newpass123"})
    assert r.status_code == 200
    new = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.get("/api/auth/me", headers=new).status_code == 200
    for old in (h1, h2):
        assert client.get("/api/auth/me", headers=old).status_code == 401
    assert client.post("/api/auth/login", json={"email": "p@test.local", "password": "secret123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "p@test.local", "password": "newpass123"}).status_code == 200


def test_avatar_upload_resize_and_validation(client, admin, devops):
    h, _ = admin
    r = client.put("/api/auth/avatar", headers={**h, "Content-Type": "image/png"}, content=png())
    assert r.status_code == 200, r.text
    url = r.json()["avatar"]
    assert url.startswith("data:image/jpeg;base64,")
    import base64
    img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert img.size == (256, 256)
    assert client.get("/api/auth/me", headers=h).json()["avatar"] == url
    assert client.get("/api/auth/me", headers=devops[0]).json()["avatar"] is None
    assert client.put("/api/auth/avatar", headers={**h, "Content-Type": "image/gif"}, content=png(fmt="GIF")).status_code == 415
    assert client.put("/api/auth/avatar", headers={**h, "Content-Type": "image/png"}, content=b"<?php echo 1; ?>").status_code == 400
    assert client.put("/api/auth/avatar", headers={**h, "Content-Type": "image/jpeg"}, content=png(fmt="GIF")).status_code == 415
    assert client.put("/api/auth/avatar", headers={**h, "Content-Type": "image/png"}, content=b"\0" * (2 * 1024 * 1024 + 1)).status_code == 413
    assert client.put("/api/auth/avatar", headers={"Content-Type": "image/png"}, content=png()).status_code == 401
    assert client.delete("/api/auth/avatar", headers=h).json()["avatar"] is None
