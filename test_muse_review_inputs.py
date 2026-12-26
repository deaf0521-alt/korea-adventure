"""Disposable DB only. Muse 23:01 review follow-ups: tileId type/range for airport & festival, accept bool type on all paths, and upgrade/takeover/islandBail/festival coverage."""
import json, os, tempfile
from unittest.mock import patch

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ka-muse-")
os.environ.pop("ALLOW_X_USER", None)
import app as m

m.app.config["TESTING"] = True
checks = []


def check(name, cond):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def state(a, c):
    return a.get("/api/room/state?code=" + c).get_json()


def post(a, path, **kw):
    return a.post("/api/room/" + path, json=kw)


def make_room(c):
    a, b = m.app.test_client(), m.app.test_client()
    assert post(a, "create", code=c, name="A").status_code == 200
    assert post(b, "join", code=c, name="B").status_code == 200
    assert post(a, "start", code=c).status_code == 200
    return a


def patch_state(c, fn):
    db = m.get_db()
    row = db.execute("SELECT state_json FROM rooms WHERE code=?", (c,)).fetchone()
    s = json.loads(row[0])
    fn(s)
    db.execute("UPDATE rooms SET state_json=? WHERE code=?", (json.dumps(s), c))
    db.commit()
    db.close()


def reject(a, c, fields, what, error):
    s = state(a, c)
    r = post(a, "action", code=c, ver=s["ver"], **fields)
    after = state(a, c)
    ok = (r.status_code == 400 and r.get_json(silent=True) == {"ok": False, "error": error}
          and after["ver"] == s["ver"] and after["state"] == s["state"])
    check(what, ok)


def fx_airport(c):
    a = make_room(c)

    def f(s):
        s["players"][0]["pos"] = 24
        s["pending"] = {"type": "airport", "isDouble": False}

    patch_state(c, f)
    return a


def fx_festival(c):
    a = make_room(c)

    def f(s):
        s["players"][0]["pos"] = 16
        s["tiles"][7]["owner"] = 0
        s["tiles"][7]["level"] = 1
        s["tiles"][6]["owner"] = 1
        s["tiles"][6]["level"] = 1
        s["pending"] = {"type": "festival", "isDouble": False}

    patch_state(c, f)
    return a


def fx_buy(c):
    a = make_room(c)
    s = state(a, c)
    with patch.object(m.random, "randint", side_effect=[1, 6]):
        r = post(a, "action", code=c, ver=s["ver"], action="roll")
    assert r.status_code == 200 and state(a, c)["state"]["pending"]["type"] == "buy"
    return a


def fx_upgrade(c):
    a = make_room(c)

    def f(s):
        s["players"][0]["pos"] = 7
        s["tiles"][7]["owner"] = 0
        s["tiles"][7]["level"] = 1
        s["pending"] = {"type": "upgrade", "tileId": 7, "cost": 10, "nextLv": 2, "isDouble": False}

    patch_state(c, f)
    return a


def fx_takeover(c):
    a = make_room(c)

    def f(s):
        s["players"][0]["pos"] = 7
        s["tiles"][7]["owner"] = 1
        s["tiles"][7]["level"] = 1
        s["pending"] = {"type": "takeover", "tileId": 7, "cost": 50, "isDouble": False}

    patch_state(c, f)
    return a


def fx_island(c):
    a = make_room(c)

    def f(s):
        s["players"][0]["pos"] = 30
        s["players"][0]["islandTurns"] = 2
        s["pending"] = {"type": "islandBail", "bail": 20, "dice": [1, 1], "isDouble": False}

    patch_state(c, f)
    return a


# ---------- Muse 필수 1: airport/festival tileId type & range ----------
for i, bad in enumerate(["7", [7], None, True, 7.0, -1, 32]):
    c = "MAIR" + str(i)
    a = fx_airport(c)
    reject(a, c, dict(action="decide", tileId=bad),
           "airport tileId " + repr(bad) + " -> 400 invalid_tile", "invalid_tile")

a = fx_airport("MAIRNONE")
reject(a, "MAIRNONE", dict(action="decide"), "airport missing tileId -> 400 invalid_tile", "invalid_tile")

a = fx_airport("MAIROK")
s = state(a, "MAIROK")
r = post(a, "action", code="MAIROK", ver=s["ver"], action="decide", tileId=7)
check("airport valid tileId=7 -> 200 & pos 7",
      r.status_code == 200 and state(a, "MAIROK")["state"]["players"][0]["pos"] == 7)

for i, bad in enumerate(["7", [7], None, True, 7.0, -1, 32]):
    c = "MFES" + str(i)
    a = fx_festival(c)
    reject(a, c, dict(action="decide", tileId=bad),
           "festival tileId " + repr(bad) + " -> 400 invalid_tile", "invalid_tile")

a = fx_festival("MFESNONE")
reject(a, "MFESNONE", dict(action="decide"), "festival missing tileId -> 400 invalid_tile", "invalid_tile")
a = fx_festival("MFESOPP")
reject(a, "MFESOPP", dict(action="decide", tileId=6), "festival tile owned by opponent -> 400 invalid_tile", "invalid_tile")
a = fx_festival("MFESUN")
reject(a, "MFESUN", dict(action="decide", tileId=0), "festival tile not a city -> 400 invalid_tile", "invalid_tile")

a = fx_festival("MFESOK")
s = state(a, "MFESOK")
r = post(a, "action", code="MFESOK", ver=s["ver"], action="decide", tileId=7)
q = state(a, "MFESOK")
check("festival valid owned city tileId=7 -> 200 & mult 2 & turn passed",
      r.status_code == 200 and q["state"]["tiles"][7].get("mult") == 2
      and q["state"]["pending"] is None and q["state"]["turnIdx"] == 1)

# ---------- Muse 중요 2: accept must be a real bool on every decide path ----------
for i, bad in enumerate(["false", 1, 0, None, []]):
    c = "MBUY" + str(i)
    a = fx_buy(c)
    reject(a, c, dict(action="decide", accept=bad),
           "buy accept " + repr(bad) + " -> 400 invalid_request", "invalid_request")

a = fx_upgrade("MUPNONE")
reject(a, "MUPNONE", dict(action="decide"), "upgrade missing accept -> 400 invalid_request", "invalid_request")
a = fx_upgrade("MUPSTR")
reject(a, "MUPSTR", dict(action="decide", accept="false"), "upgrade accept 'false' -> 400 invalid_request", "invalid_request")
a = fx_upgrade("MUPMIS")
reject(a, "MUPMIS", dict(action="decide", accept=True, tileId=6), "upgrade tileId mismatch -> 400 invalid_tile", "invalid_tile")
a = fx_upgrade("MUPTYP")
reject(a, "MUPTYP", dict(action="decide", accept=True, tileId="7"), "upgrade tileId '7' -> 400 invalid_tile", "invalid_tile")
a = fx_upgrade("MUPBOOL")
reject(a, "MUPBOOL", dict(action="decide", accept=True, tileId=True), "upgrade tileId True -> 400 invalid_tile", "invalid_tile")
a = fx_upgrade("MUPOK")
s = state(a, "MUPOK")
cash0 = s["state"]["players"][0]["cash"]
r = post(a, "action", code="MUPOK", ver=s["ver"], action="decide", accept=True)
q = state(a, "MUPOK")
check("upgrade valid accept=True -> 200 & level 2 & cost paid & turn passed",
      r.status_code == 200 and q["state"]["tiles"][7].get("level") == 2
      and q["state"]["players"][0]["cash"] == cash0 - 10
      and q["state"]["pending"] is None and q["state"]["turnIdx"] == 1)

a = fx_takeover("MTONONE")
reject(a, "MTONONE", dict(action="decide"), "takeover missing accept -> 400 invalid_request", "invalid_request")
a = fx_takeover("MTOSTR")
reject(a, "MTOSTR", dict(action="decide", accept="false"), "takeover accept 'false' -> 400 invalid_request", "invalid_request")
a = fx_takeover("MTOMIS")
reject(a, "MTOMIS", dict(action="decide", accept=True, tileId=6), "takeover tileId mismatch -> 400 invalid_tile", "invalid_tile")
a = fx_takeover("MTOTYP")
reject(a, "MTOTYP", dict(action="decide", accept=True, tileId="7"), "takeover tileId '7' -> 400 invalid_tile", "invalid_tile")
a = fx_takeover("MTOBOOL")
reject(a, "MTOBOOL", dict(action="decide", accept=True, tileId=True), "takeover tileId True -> 400 invalid_tile", "invalid_tile")
a = fx_takeover("MTOOK")
s = state(a, "MTOOK")
cash0 = s["state"]["players"][0]["cash"]
r = post(a, "action", code="MTOOK", ver=s["ver"], action="decide", accept=True)
q = state(a, "MTOOK")
check("takeover valid accept=True -> 200 & owner changed & cost paid & turn passed",
      r.status_code == 200 and q["state"]["tiles"][7].get("owner") == 0
      and q["state"]["players"][0]["cash"] == cash0 - 50
      and q["state"]["pending"] is None and q["state"]["turnIdx"] == 1)

a = fx_island("MIBNONE")
reject(a, "MIBNONE", dict(action="decide"), "islandBail missing accept -> 400 invalid_request", "invalid_request")
a = fx_island("MIBSTR")
reject(a, "MIBSTR", dict(action="decide", accept="false"), "islandBail accept 'false' -> 400 invalid_request", "invalid_request")
a = fx_island("MIBINT")
reject(a, "MIBINT", dict(action="decide", accept=1), "islandBail accept 1 -> 400 invalid_request", "invalid_request")
a = fx_island("MIBDEC")
s = state(a, "MIBDEC")
r = post(a, "action", code="MIBDEC", ver=s["ver"], action="decide", accept=False)
q = state(a, "MIBDEC")
check("islandBail explicit decline -> 200 & rest one turn & turn passed",
      r.status_code == 200 and q["state"]["players"][0]["islandTurns"] == 1
      and q["state"]["pending"] is None and q["state"]["turnIdx"] == 1)
a = fx_island("MIBPAY")
s = state(a, "MIBPAY")
r = post(a, "action", code="MIBPAY", ver=s["ver"], action="decide", accept=True)
q = state(a, "MIBPAY")
check("islandBail accept=True -> 200 & paid bail & moved to start tile",
      r.status_code == 200 and q["state"]["players"][0]["islandTurns"] == 0
      and q["state"]["players"][0]["pos"] == 0 and q["state"]["pending"] is None)

print(f"{sum(checks)}/{len(checks)} PASS")
raise SystemExit(0 if all(checks) else 1)
