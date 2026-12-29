"""Build public/members.js: every member, their 119th committees, and whether they return.

Rosters come from unitedstates/congress-legislators, departures and 120th leaders from
Foundry's tracker; statuses in public/data.js win. Fails if returning + new members do
not add up to the 120th's party totals, or if a page roster differs from
tools/sen_dems_120.json (Senate Democrats' 120th assignments, Dec 29 release). Run: python3 tools/build_members.py [cache_dir]
"""
import html, json, pathlib, re, subprocess, sys, unicodedata
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / ".cache")
CL = "https://unitedstates.github.io/congress-legislators/"
OLD = "https://raw.githubusercontent.com/unitedstates/congress-legislators/%s/committee-membership-current.yaml"
OLD_SHA = "97261713f5dcd1b846050130cea77eded642268b"  # Nov 4, 2026: the last roster with the members who left early
FOUNDRY = "https://foundrypublicaffairs.com/resources/120th-congress/"
LEFT_EARLY = {"H001104": ("Jon Husted", "S", "R", "OH"), "A000383": ("Alan Armstrong", "S", "R", "OK"),
              "B000825": ("Lauren Boebert", "H", "R", "CO-04"), "G000585": ("Jimmy Gomez", "H", "D", "CA-34")}
PAGE_IDS = dict(zip("sen-commerce hou-ec sasc hasc sapp happ sbank hfac sfrc sst hrules china hogr ssci hpsci sjud hjud hsgac hhs enr".split(),
                    "SSCM HSIF SSAS HSAS SSAP HSAP SSBK HSFA SSFR HSSY HSRU HSZS HSGO SLIN HLIG SSJU HSJU SSGA HSHM SSEG".split()))
# 56-44 and 260-175 at the election, less Blackburn's unnamed successor and the House seat Morrison vacates.
SEATS_120 = {"S": {"D": 56, "R": 43}, "H": {"D": 259, "R": 175}}


def fetch(url, name):
    f = CACHE / name
    if not f.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-sfL", "--max-time", "60", "-A", "Mozilla/5.0", "-o", str(f), url], check=True)
    return f.read_text(encoding="utf8", errors="replace")


def norm(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r",? (jr|sr|ii|iii|iv)\.?$", "", s.strip())
    return re.sub(r"[^a-z -]", "", s).strip()


def same_person(a, b):
    """Same surname and compatible first names: 'Raúl Ruiz' and 'Raul Ruiz'."""
    a, b = norm(a).split(), norm(b).split()
    return a[-1] == b[-1] and (a[0][0] == b[0][0] or a[0] in b or b[0] in a)


def seat(state, district):
    return f"{state}-{int(district):02d}" if int(district) else f"{state}-AL"


legs = json.loads(fetch(CL + "legislators-current.json", "leg.json"))
now = yaml.safe_load(fetch(CL + "committee-membership-current.yaml", "cur.yaml"))
old = yaml.safe_load(fetch(OLD % OLD_SHA, "old.yaml"))
comms = [c for c in yaml.safe_load(fetch(CL + "committees-current.yaml", "com.yaml"))]
cell = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
tables = [[[cell(x) for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)] for r in re.findall(r"<tr.*?</tr>", t, flags=re.S)]
          for t in re.findall(r"<table.*?</table>", fetch(FOUNDRY, "foundry.html"), flags=re.S)]
house_lead, sen_lead = [t[1:] for t in tables if t[0][0] == "Committee"]
new_sen = next(t[1:] for t in tables if t[0][0] == "State")
new_house = next(t[1:] for t in tables if t[0][0] == "District")

src = (ROOT / "public/data.js").read_text()
PAIRS = json.loads(src.split("const PAIRS = ")[1].split(";\nconst COMMITTEES")[0])
DEMS_120 = json.loads((ROOT / "tools/sen_dems_120.json").read_text())
PAGE = json.loads(src.split("const COMMITTEES = ")[1].rstrip().rstrip(";"))
key_of = {v: k for k, v in PAGE_IDS.items()}
pair_of = {p[c]: p["id"] for p in PAIRS for c in "SH" if c in p}

people = {}
for m in legs:
    t = m["terms"][-1]
    n = m["name"].get("official_full") or f'{m["name"]["first"]} {m["name"]["last"]}'
    ch = "S" if t["type"] == "sen" else "H"
    party = {"Democrat": "D", "Republican": "R"}.get(t["party"]) or {"Democrat": "D", "Republican": "R"}[t.get("caucus") or "Republican"]
    people[m["id"]["bioguide"]] = dict(n=n, last=m["name"]["last"], ch=ch, p=party, seat=t["state"] if ch == "S" else seat(t["state"], t["district"]), k="ret", note="", c=[])
for b, (n, ch, p, s) in LEFT_EARLY.items():
    assert b not in people, b
    people[b] = dict(n=n, last=n.split()[-1], ch=ch, p=p, seat=s, k="leave", note="", c=[])

# Page rows -> people, by state or district and surname.
rows, page_status, bad = {}, {}, []
for key, c in PAGE.items():
    for p in "DR":
        for name, st, kind, note in c[p]:
            if kind == "new":
                continue  # matched once the arrivals are in
            kind = "ret" if kind == "off" else kind
            sur = norm(re.sub(r"^([A-Z]\. ?)+", "", name))
            hit = [b for b, x in people.items() if x["ch"] == c["chamber"] and norm(x["n"]).endswith(sur) and x["seat"].split("-")[0] == st.split("-")[0]
                   and (c["chamber"] == "S" or x["seat"] == st)]
            if len(hit) != 1:
                bad.append((key, name, st, [(x["n"], x["seat"]) for x in people.values() if x["ch"] == c["chamber"] and norm(x["n"]).endswith(sur) and x["seat"][:2] == st[:2]]))
                continue
            rows.setdefault(key, {})[name] = hit[0]
            page_status.setdefault(hit[0], []).append((kind, note))

if bad:
    raise SystemExit("page rows with no matching member:\n" + "\n".join(map(str, bad)))


def find(name, ch, state=None, nick=False):
    sur = [b for b, x in people.items() if x["ch"] == ch and norm(x["n"]).split()[-1] == norm(name).split()[-1] and (not state or x["seat"][:2] == state)]
    exact = [b for b in sur if norm(people[b]["n"]) == norm(name)]
    hit = exact or [b for b in sur if same_person(people[b]["n"], name)] or (sur if nick else [])
    assert len(hit) <= 1, (name, [people[h]["n"] for h in hit])
    return hit[0] if hit else None


def departed(cellname, ch, state):
    return find(re.sub(r" \([A-Z]\)$", "", cellname), ch, state, nick=True)


# Departures from the tracker, then the page's own statuses on top.
STATES = dict(zip("Alabama Alaska Illinois Iowa Kansas Kentucky Louisiana Maine Michigan Minnesota Mississippi Montana New_Hampshire North_Carolina Ohio Oklahoma South_Carolina Texas Wyoming".split(),
                  "AL AK IL IA KS KY LA ME MI MN MS MT NH NC OH OK SC TX WY".split()))
arrivals = []
for state, name, party, gone in new_sen:
    st = STATES[state.replace(" ", "_")]
    b = departed(gone, "S", st)
    assert b, gone
    people[b]["k"], people[b]["note"] = "leave", "Leaves the Senate"
    if not find(name, "S", st):
        arrivals.append((name, "S", party, st, gone))
arrivals.append(("Kelly Morrison", "S", "D", "MN", "Amy Klobuchar (D)"))
for b in (find("Amy Klobuchar", "S"), find("Marsha Blackburn", "S")):
    people[b]["k"] = "leave"
STAYS = ("Moved to", "Ran in UT-2", "Ran in TX-37")
for dist, name, party, gone, why in new_house:
    st, d = (dist.split()[0], 0) if "at-large" in dist else dist.split("-")
    b = departed(gone, "H", st)
    if not b:
        print("no current member for", dist, gone, why)
    if b and not why.startswith(STAYS):
        people[b]["k"], people[b]["note"] = "leave", why
    if not find(name, "H", st):
        arrivals.append((name, "H", party, seat(st, d), gone))
# Doggett retired, but Casar (already in the House) took his seat, so the tracker has no row for him.
b = find("Lloyd Doggett", "H", "TX")
people[b]["k"], people[b]["note"] = "leave", "Retired"
for b, st in page_status.items():
    kinds = {k for k, _ in st}
    assert len(kinds) == 1, (people[b]["n"], st)
    if people[b]["k"] != st[0][0]:
        print("tracker and page differ:", people[b]["n"], people[b]["k"], people[b]["note"], "->", st[0])
    people[b]["k"] = st[0][0]
    if st[0][0] == "leave":
        people[b]["note"] = max((n for _, n in st), key=len) or people[b]["note"]
for name, ch, party, s, gone in arrivals:
    note = "Replaces " + re.sub(r" \([A-Z]\)$", "", gone)
    b = find(name, "H", s[:2]) if ch == "S" else None
    if b:  # a House member moving to the Senate keeps one entry
        people[b]["note"] = ("Appointed to the Senate" if name == "Kelly Morrison" else "Elected to the Senate")
        people[b]["k"] = "leave"
        people[b]["up"] = True
    else:
        people["new:" + s + name] = dict(n=name, last=name.split()[-1], ch=ch, p=party, seat=s, k="new", note=note, c=[])

# Senate Democrats' 120th rosters: the release and the page must name the same people.
def senator(name, st):
    hit = [b for b, x in people.items() if (x["ch"] == "S" and x["k"] != "leave" or x.get("up")) and x["p"] == "D"
           and x["seat"][:2] == st and norm(x["n"]).endswith(norm(name).split()[-1])]
    assert len(hit) == 1, (name, st, hit)
    return hit[0]
next_c = {i: [senator(n, st) for n, st in v] for i, v in DEMS_120.items()}
for key, c in PAGE.items():
    for p in "DR":
        for name, st, kind, note in c[p]:
            if kind == "new":
                rows[key][name] = senator(name, st)
    if PAGE_IDS[key] in next_c:
        page = {rows[key][n] for n, _, kind, note in c["D"] if kind in ("ret", "new") and note != "Ex officio"}
        assert page == set(next_c[PAGE_IDS[key]]), (key, page ^ set(next_c[PAGE_IDS[key]]))

# Totals for the 120th must match the election result.
tot = {"S": {"D": 0, "R": 0}, "H": {"D": 0, "R": 0}}
NONVOTING = {"DC", "PR", "GU", "VI", "AS", "MP"}
for x in people.values():
    if x["seat"][:2] in NONVOTING:
        continue
    if x["k"] != "leave":
        tot[x["ch"]][x["p"]] += 1
    elif x.get("up"):
        tot["S"][x["p"]] += 1
print("120th totals", tot)

# Assignments.
roll = {}
def add(bid, ci, r119=""):
    return roll.setdefault((bid, ci), [ci, r119, "", []])
def role(t):
    t = t or ""
    return "Chair" if t.startswith(("Chair", "Cochair")) else "Ranking" if t.startswith("Rank") else "Vice chair" if t.startswith("Vice") else ""
MCOMM, cindex = [], {}
for c in comms:
    i = c.get("thomas_id")
    lists = {"": now.get(i, [])}
    subs = [s for s in c.get("subcommittees", []) if now.get(i + s["thomas_id"])]
    if not lists[""] and not subs:
        continue
    n = re.sub(r"^(House|Senate) (Permanent )?(Select |Special )?Committee on (the )?", lambda m: m[1] + " ", c["name"]).replace("House House", "House")
    n = "House China Select Committee" if i == "HSZS" else re.sub(r"^United States ", "", n)
    ci = cindex[i] = len(MCOMM)
    MCOMM.append([n, pair_of.get(key_of.get(i), 0), [s["name"][0].upper() + s["name"][1:] for s in subs]])
    for src_y, only in ((now, None), (old, LEFT_EARLY)):
        for m in src_y.get(i, []):
            if only is None or m["bioguide"] in only:
                add(m["bioguide"], ci, role(m.get("title")))
        for si, s in enumerate(subs):
            for m in src_y.get(i + s["thomas_id"], []):
                if (only is None or m["bioguide"] in only) and m.get("title") != "Ex Officio":
                    add(m["bioguide"], ci)[3].append([si, role(m.get("title"))])

served = set(roll)  # (member, committee) pairs that exist in the 119th

# Leaders for the 120th.
def lead_id(ch, name):
    k = re.sub(r"\W+", " ", name.lower().replace("permanent select committee on ", "").replace("select committee on ", "").replace("special committee on ", "")).strip()
    hit = [i for i in cindex for c in comms if c.get("thomas_id") == i and (i.startswith("J") if k.startswith("joint") else c["type"] == ("senate" if ch == "S" else "house"))
           and re.sub(r"\W+", " ", c["name"].lower()).strip().endswith(k)]
    assert len(hit) == 1, (name, hit)
    return hit[0]
for ch, table in (("H", house_lead), ("S", sen_lead)):
    for cname, *leaders in table:
        i = lead_id(ch, cname)
        for who, word in zip(leaders, ("Chair", "Ranking")):
            page = PAGE.get(key_of.get(i))
            if who.startswith("To be named"):
                if not page:
                    continue
                b, exp = rows[key_of[i]][page["ranking120" if word == "Ranking" else "chair120"]], True
            else:
                b, exp = find(who.split(" (")[0], ch, re.search(r"([A-Z]{2})\)", who)[1]), "expected" in who
                assert b, who
                if page:
                    assert b == rows[key_of[i]][page["ranking120" if word == "Ranking" else "chair120"]], (cname, who)
            add(b, cindex[i])[2] = word + (" (expected)" if exp else "")
for word, f in (("Chair", "chair120"), ("Ranking", "ranking120")):
    add(rows["china"][PAGE["china"][f]], cindex["HSZS"])[2] = word + " (if renewed)"
for (b, ci), a in sorted(roll.items(), key=lambda kv: kv[0][1]):
    if b in people:
        people[b]["c"].append(a)
    else:
        raise SystemExit(f"unknown member {b}")

# Members with 120th rosters: 120th roles move to that list, and the 119th list keeps only 119th seats.
for b in {b for v in next_c.values() for b in v}:
    lead = {a[0]: a[2] for a in people[b]["c"] if a[2]}
    for key, c in PAGE.items():
        if any(rows[key].get(n) == b and note == "Ex officio" for n, _, _, note in c["D"]):
            lead.setdefault(cindex[PAGE_IDS[key]], "Ex officio")
    cis = [cindex[i] for i, v in next_c.items() if b in v]
    people[b]["next"] = sorted(([ci, lead.get(ci, "")] for ci in {*cis, *lead}), key=lambda a: (not a[1], MCOMM[a[0]][0]))
    people[b]["c"] = [[a[0], a[1], "", a[3]] for a in people[b]["c"] if (b, a[0]) in served]

order = sorted(people, key=lambda b: (norm(people[b]["last"]), people[b]["n"]))
idx = {b: i for i, b in enumerate(order)}
out = [[x["n"], x["ch"], x["p"], x["seat"], x["k"], x["note"], x["c"]] + ([x["next"]] if "next" in x else []) for x in (people[b] for b in order)]
j = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
(ROOT / "public/members.js").write_text(
    "// Built by tools/build_members.py; do not edit. MEMBERS: [name, chamber, party, seat, ret|leave|new, note, [[MCOMM index, 119th role, 120th role, [[subcommittee index, role]...]]...], [[MCOMM index, 120th role]...] if the 120th roster is out].\n"
    f"const MCOMM = {j(MCOMM)};\nconst MEMBERS = [\n" + ",\n".join(map(j, out)) + "\n];\n"
    "// Name on a committee page -> MEMBERS index.\n"
    f"const MROWS = {j({k: {n: idx[b] for n, b in v.items()} for k, v in rows.items()})};\n")
print(len(out), "members;", len(MCOMM), "committees")
if tot != SEATS_120:
    raise SystemExit(f"totals differ from {SEATS_120}")
