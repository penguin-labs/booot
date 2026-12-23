"""A small, explainable, interest-based recommender, not a black-box engagement trap."""
import hashlib
import math
import time
from collections import Counter

def _jitter(viewer, post_id, day):
    payload = f"{viewer}:{post_id}:{day}".encode()
    return int.from_bytes(hashlib.blake2s(payload,digest_size=4).digest(),"big") / (2**32)

def rank(candidates, viewer, liked_tags=(), saved_tags=(), follows=(), skips=(), muted=(), now=None, mode="for_you", limit=100):
    """Score only posts the database has already confirmed visible.

    A person's explicit likes/saves/follows are the only interest signals.
    Novelty and author diversity are built in; no inferred demographics.
    """
    now = int(time.time()) if now is None else now
    if mode == "trending":
        candidates = [p for p in candidates if now-int(p["created"]) <= 7*86400]
    likes = Counter(liked_tags)
    saves = Counter(saved_tags)
    followed=set(follows)
    muted=set(muted)
    skipped=set(skips)
    results=[]
    for p in candidates:
        if p["id"] in skipped or p["author"] in muted:
            continue
        age=max(0,now-int(p["created"]))
        fresh=math.exp(-age/(5*86400)) * 8
        interactions=math.log1p(max(0,p.get("likes",0)))*1.8 + math.log1p(max(0,p.get("comments",0)))*1.2
        interest=0 if not p["tag"] else min(7,3*likes[p["tag"]]+4*saves[p["tag"]])
        following=5 if p["author"] in followed else 0
        explore_bonus=1.2 if p["author"]!=viewer else -0.8
        wobble=_jitter(viewer,p["id"],now//86400)*1.5
        score=fresh + interactions + interest + following + explore_bonus + wobble
        if mode=="trending":
            score=(interactions*3.2)+(fresh*1.5)+wobble
        results.append((score,p))
    results.sort(key=lambda t:(-t[0],-t[1]["id"]))
    selected=[]
    author_count=Counter()
    # Avoid the feed becoming dominated by one prolific creator.
    for _,p in results:
        if author_count[p["author"]] >= 2:
            continue
        selected.append(p["id"])
        author_count[p["author"]]+=1
        if len(selected)>=min(20,limit):
            return selected
    for _,p in results:
        if p["id"] not in selected:
            selected.append(p["id"])
            if len(selected)>=limit:
                break
    return selected
