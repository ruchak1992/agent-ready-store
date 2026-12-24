"""Small robots.txt parser following RFC 9309 / Google semantics.

- A crawler obeys only the most specific matching user-agent group (falling back to '*').
- Within a group the longest matching rule wins; on a tie, Allow wins.
- '*' wildcards and '$' end anchors are supported.

The stdlib urllib.robotparser ignores wildcards, which Shopify robots.txt files use heavily.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)


@dataclass
class Robots:
    groups: list[Group]
    sitemaps: list[str]
    found: bool = True

    def _group_for(self, agent: str) -> Group | None:
        a = agent.lower()
        best: list[Group] = []
        best_len = -1
        star: list[Group] = []
        for g in self.groups:
            for tok in g.agents:
                if tok == "*":
                    star.append(g)
                elif tok and tok in a:
                    if len(tok) > best_len:
                        best, best_len = [g], len(tok)
                    elif len(tok) == best_len:
                        best.append(g)
        chosen = best or star
        if not chosen:
            return None
        merged = Group(agents=[agent])
        for g in chosen:
            merged.rules.extend(g.rules)
        return merged

    def explicit_group(self, agent: str) -> bool:
        a = agent.lower()
        return any(tok != "*" and tok and tok in a for g in self.groups for tok in g.agents)

    def allowed(self, agent: str, path: str) -> bool:
        if path == "/robots.txt":
            return True
        g = self._group_for(agent)
        if g is None:
            return True
        best_len, verdict = -1, True
        for allow, pattern in g.rules:
            if pattern == "":
                # "Disallow:" with an empty value means allow everything
                continue
            if _match(pattern, path):
                plen = len(pattern)
                if plen > best_len or (plen == best_len and allow):
                    best_len, verdict = plen, allow
        return verdict


_cache: dict[str, re.Pattern] = {}


def _match(pattern: str, path: str) -> bool:
    rx = _cache.get(pattern)
    if rx is None:
        anchored = pattern.endswith("$")
        body = pattern[:-1] if anchored else pattern
        rx = re.compile("^" + ".*".join(re.escape(p) for p in body.split("*")) + ("$" if anchored else ""))
        _cache[pattern] = rx
    return bool(rx.match(path))


def parse(text: str | None) -> Robots:
    if text is None:
        return Robots(groups=[], sitemaps=[], found=False)
    groups: list[Group] = []
    sitemaps: list[str] = []
    cur: Group | None = None
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if cur is None or not last_was_agent:
                cur = Group()
                groups.append(cur)
            cur.agents.append(val.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            if cur is not None:
                cur.rules.append((key == "allow", val))
        elif key == "sitemap":
            sitemaps.append(val)
        else:
            last_was_agent = False
    return Robots(groups=groups, sitemaps=sitemaps)
