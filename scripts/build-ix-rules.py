"""Turn the live site's Webflow interactions (client-docs/live/ix2.json, decoded from the
live page chunk by scripts/parse-ix2.py) into src/data/ix2.json, the data the replica's
IX2 runtime (src/scripts/ix2.ts) plays back.

Kept: scroll in/out, click / second click and hover events, with their action lists.
Skipped: events WebflowInteractions.astro implements by hand (header dropdowns, homepage
entrances, sliders, gallery hovers, video arrow, callbar modal, notice pop-up) and
events whose target exists on no ported page.

Usage (repo root): python -I scripts/build-ix-rules.py
"""
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8")

ix = json.load(open("client-docs/live/ix2.json", encoding="utf-8"))
HAND = {
    "e", "e-3", "e-5", "e-7", "e-9", "e-29", "e-391", "e-405", "e-751",  # homepage entrances
    "e-1081", "e-1079", "e-715", "e-716", "e-627", "e-379", "e-1095", "e-1097",  # arrow, gallery, callbar, notice
    "e-641", "e-642", "e-643", "e-644", "e-1021", "e-1022",  # header dropdowns
}
TYPES = {"SCROLL_INTO_VIEW", "SCROLL_OUT_OF_VIEW", "MOUSE_CLICK", "MOUSE_SECOND_CLICK", "MOUSE_OVER", "MOUSE_OUT"}

# which targets exist anywhere on the ported pages (cheap text search over the saved live pages)
pages = "".join(open(os.path.join("client-docs/live/pages", f), encoding="utf-8").read() for f in os.listdir("client-docs/live/pages"))

events, lists = [], {}
for k, e in ix["events"].items():
    if k in HAND or e["eventTypeId"] not in TYPES:
        continue
    t = e.get("target") or {}
    if t.get("appliesTo") == "CLASS":
        sel = t["selector"]
        if f'"{sel[1:].split(".")[0]}' not in pages and f' {sel[1:].split(".")[0]}' not in pages:
            continue
        target = {"selector": sel}
    elif t.get("appliesTo") == "ELEMENT":
        page, _, wid = t["id"].rpartition("|")
        if f'data-w-id="{wid}"' not in pages:
            continue
        target = {"wid": wid, "page": page or None}
    else:
        continue
    cfg = e["config"][0] if isinstance(e["config"], list) else e["config"]
    act = e["action"]
    ev = {
        "id": k,
        "type": e["eventTypeId"],
        "target": target,
        "media": e.get("mediaQueries") or ["main", "medium", "small", "tiny"],
        "delay": cfg.get("delay") or 0,
        "loop": bool(cfg.get("loop")),
        "stop": act["config"].get("autoStopEventId"),
    }
    if act["actionTypeId"] == "GENERAL_START_ACTION":
        al = act["config"]["actionListId"]
        ev["list"] = al
        lists[al] = ix["actionLists"][al]
    else:
        ev["preset"] = act["config"]["actionListId"]
    events.append(ev)

# a scroll-in preset re-runs on every entry only when its out-of-view partner exists
ids = {e["id"] for e in events}
for ev in events:
    ev["repeat"] = ev["type"] == "SCROLL_INTO_VIEW" and bool(ev["stop"]) and ev["stop"] in ids

for al in lists.values():
    for g in al["actionItemGroups"]:
        for it in g["actionItems"]:
            it["config"].get("target", {}).pop("selectorGuids", None)
    al.pop("createdOn", None)

os.makedirs("src/data", exist_ok=True)
json.dump({"events": events, "actionLists": lists, "breakpoints": ix["site"]["mediaQueries"]},
          open("src/data/ix2.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(len(events), "events,", len(lists), "action lists ->", sorted({e.get("preset") or e["list"] for e in events}))
