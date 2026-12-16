import json, os, re, urllib.request

API = os.environ.get("UG_API", "http://localhost:8088/api")
CRED = os.path.join(os.path.dirname(__file__), "..", ".demo-credentials.txt")


def devops_password():
    for line in open(CRED, encoding="utf-8"):
        m = re.match(r"devops@uptimeguard\.local\s+\S+\s+(\S+)", line.strip())
        if m:
            return m.group(1)
    raise SystemExit("пароль devops не знайдено в .demo-credentials.txt")


def req(path, body=None, token=None, method=None):
    r = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(), method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(r, timeout=30) as resp:
        data = resp.read()
        return json.loads(data) if data else None


def login():
    return req("/auth/login", {"email": "devops@uptimeguard.local", "password": devops_password()})["token"]
