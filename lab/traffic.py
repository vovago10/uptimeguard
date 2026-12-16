#!/usr/bin/env python3
import http.client, multiprocessing as mp, os, random, subprocess, threading, time
from urllib.parse import quote

HOST, PORT = "127.0.0.1", 8090
RUN = "/run/uglab"
UA = ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
      "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
      "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
      "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
      "Googlebot/2.1 (+http://www.google.com/bot.html)", "curl/8.5.0"]
OK_PATHS = [("/", 20), ("/index.html", 6), ("/products.html", 14), ("/about.html", 5), ("/contact.html", 4),
            ("/static/style.css", 10), ("/static/app.js", 8), ("/static/logo.svg", 8),
            ("/api/products", 14), ("/api/status", 4), ("/api/search?q=", 7)]
WORDS = ["ноут", "миш", "ssd", "мон", "роут", "камера", "клав"]
MISSING = ["/old-page.html", "/wp-login.php", "/admin", "/images/banner.jpg", "/favicon.ico", "/products/42", "/.env"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def flag(name):
    return os.path.exists(os.path.join(RUN, name))


def one_request():
    r = random.random()
    if r < 0.02:
        method, path = "GET", random.choice(MISSING)
    elif r < 0.025:
        method, path = "GET", "/error"
    elif r < 0.04:
        method, path = "POST", "/api/order"
    else:
        path = random.choices([p for p, _ in OK_PATHS], [w for _, w in OK_PATHS])[0]
        if path.endswith("q="):
            path += quote(random.choice(WORDS))
        method = "GET"
    src = f"127.{random.randint(1, 3)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
    try:
        c = http.client.HTTPConnection(HOST, PORT, timeout=15, source_address=(src, 0))
        c.request(method, path, body="{}" if method == "POST" else None,
                  headers={"User-Agent": random.choice(UA), "Referer": f"http://lab.local{random.choice(['/', '/products.html'])}"})
        c.getresponse().read(); c.close()
    except OSError:
        pass


def background():
    while True:
        if flag("pause"):
            time.sleep(1); continue
        for _ in range(random.randint(1, 5)):
            threading.Thread(target=one_request, daemon=True).start()
        time.sleep(1)


def burn(seconds):
    end = time.time() + seconds
    while time.time() < end:
        pass


def cpu_load(seconds):
    procs = [mp.Process(target=burn, args=(seconds,)) for _ in range(os.cpu_count() or 2)]
    for p in procs: p.start()
    for p in procs: p.join()


def outage(seconds):
    subprocess.run(["systemctl", "stop", "nginx"]); time.sleep(seconds); subprocess.run(["systemctl", "start", "nginx"])


def degrade(seconds):
    open(os.path.join(RUN, "degraded"), "w").close(); time.sleep(seconds)
    try: os.remove(os.path.join(RUN, "degraded"))
    except FileNotFoundError: pass


def events():
    now = time.time()
    due = {"outage": now + random.uniform(25, 35) * 60, "degrade": now + random.uniform(15, 45) * 60,
           "cpu": now + random.uniform(10, 40) * 60}
    every = {"outage": (25, 35), "degrade": (40, 50), "cpu": (50, 70)}
    while True:
        time.sleep(5)
        if flag("pause") or flag("no-events"):
            continue
        name = min(due, key=due.get)
        if time.time() < due[name]:
            continue
        if name == "outage":
            s = random.randint(120, 180); log(f"подія: простій nginx {s} с"); outage(s)
        elif name == "degrade":
            log("подія: деградація /api на 180 с"); degrade(180)
        else:
            log("подія: навантаження CPU 150 с"); cpu_load(150)
        log(f"подія {name} завершена")
        a, b = every[name]
        due[name] = time.time() + random.uniform(a, b) * 60
        for k in due:
            due[k] = max(due[k], time.time() + 5 * 60)


if __name__ == "__main__":
    os.makedirs(RUN, exist_ok=True)
    log("генератор трафіку запущено")
    threading.Thread(target=background, daemon=True).start()
    events()
