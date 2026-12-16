import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

MAX_K = 8
_ID = re.compile(r"(?<=/)(?:\d+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}|[0-9a-fA-F]{16,}|[A-Za-z0-9_-]{24,})(?=/|$|\?)")
_QS = re.compile(r"=([^&]*)")
_BOT = re.compile(r"bot|crawl|spider|slurp|scan|nikto|sqlmap|zgrab|masscan|nmap", re.I)
_SCRIPT = re.compile(r"curl|wget|python|go-http|java|okhttp|httpclient|powershell|axios|node", re.I)
_BROWSER = re.compile(r"mozilla|chrome|safari|firefox|edge|opera", re.I)


def ua_class(ua: str | None) -> str:
    ua = ua or ""
    if not ua or ua == "-":
        return "empty"
    if _BOT.search(ua):
        return "bot"
    if _SCRIPT.search(ua):
        return "script"
    if _BROWSER.search(ua):
        return "browser"
    return "other"


def template(path: str | None) -> str:
    path = (path or "/")[:300]
    base, _, qs = path.partition("?")
    base = _ID.sub("{id}", base)
    return base + ("?" + _QS.sub("=*", qs) if qs else "")


def tokens(method: str | None, tpl: str, status: int, ua: str) -> str:
    parts = [p for p in re.split(r"[/?&=.]+", tpl) if p]
    return " ".join([f"m_{(method or '-').upper()}", f"s_{status}", f"c_{status // 100}xx", f"ua_{ua}"]
                    + [f"p_{p.lower()}" for p in parts[:6]])


@dataclass
class Cluster:
    signature: str
    label: str
    count: int
    share: float
    statuses: dict[int, int]
    methods: dict[str, int]
    ua: dict[str, int]
    examples: list[str] = field(default_factory=list)
    is_new: bool = False


def cluster(rows: list, max_k: int = MAX_K, seed: int = 0) -> list[Cluster]:
    if not rows:
        return []
    items = []
    for r in rows:
        ua = ua_class(r.user_agent)
        tpl = template(r.path)
        items.append(((r.method or "-").upper(), tpl, int(r.status), ua, r.raw))
    docs = Counter(tokens(m, t, s, u) for m, t, s, u, _ in items)
    uniq = list(docs)
    weights = np.array([docs[d] for d in uniq], dtype=float)
    if len(uniq) == 1:
        labels_u = np.zeros(1, int)
    else:
        X = TfidfVectorizer(token_pattern=r"[^ ]+", sublinear_tf=True).fit_transform(uniq)
        best = None
        for k in range(2, min(max_k, len(uniq) - 1) + 1):
            km = KMeans(n_clusters=k, n_init=5, random_state=seed).fit(X, sample_weight=weights)
            if len(set(km.labels_)) < 2:
                continue
            sil = silhouette_score(X, km.labels_)
            if best is None or sil > best[0] + 1e-6:
                best = (sil, km.labels_)
        labels_u = best[1] if best else np.arange(len(uniq)) if len(uniq) <= 2 else np.zeros(len(uniq), int)
    lab = dict(zip(uniq, labels_u))
    groups: dict[int, list] = {}
    for it in items:
        groups.setdefault(int(lab[tokens(*it[:4])]), []).append(it)
    total = len(items)
    out = []
    for members in groups.values():
        tpl_status = Counter((m, t, s) for m, t, s, _, _ in members)
        (m0, t0, s0), _ = tpl_status.most_common(1)[0]
        statuses = Counter(s for _, _, s, _, _ in members)
        classes = sorted({s // 100 for s in statuses})
        sig = f"{'/'.join(f'{c}xx' for c in classes)} {m0} {t0}"[:255]
        other = len(tpl_status) - 1
        label = f"{m0} {t0} → {s0}" + (f" (+{other} схож.)" if other else "")
        examples = []
        for *_, raw in members:
            if raw not in examples:
                examples.append(raw[:300])
            if len(examples) == 3:
                break
        out.append(Cluster(sig, label, len(members), round(len(members) / total * 100, 1), dict(statuses.most_common()),
                           dict(Counter(m for m, *_ in members).most_common()),
                           dict(Counter(u for _, _, _, u, _ in members).most_common()), examples))
    out.sort(key=lambda c: -c.count)
    return out
