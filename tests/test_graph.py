"""Links, questions and the page: python tests/test_graph.py --lab PATH/TO/poe2-build-lab/scripts (after its `pob.py setup`; under a minute)."""
import argparse, os, re, sqlite3, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import graph

p = argparse.ArgumentParser(); p.add_argument("--lab", required=True)
LAB = os.path.abspath(p.parse_args().lab)
# what a piece does with a term, in the game's own words
LINKS = [("Engage", "makes", "frenzy charge"), ("Engage", "spends", "parried"), ("Resonance", "needs", "power charge"), ("Comet", "spends", "fire infusion"),
         ("Eviscerate", "spends", "frenzy charge"), ("Inner Rage", "makes", "rage"), ("Frost Bomb", "makes", "exposure"), ("Elemental Equilibrium", "makes", "cold infusion"),
         ("Elemental Equilibrium", "needs", "cold infusion"), ("Eldritch Battery", "spends", "energy shield"), ("Eldritch Battery", "makes", "mana"), ("Blood Magic", "lowers", "mana"), ("War Banner", "spends", "glory"), ("War Banner", "makes", "glory"), ("Orb of Storms", "causes", "shock"), ("Hammer of the Gods", "spends", "glory"), ("Walking Calamity", "needs", "rage")]
failed = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f": {detail}"))
    if not ok:
        failed.append(name)


def run(*args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "graph.py"), "--lab", LAB, *args], capture_output=True, text=True, encoding="utf8", timeout=900, env={**os.environ, "PYTHONUTF8": "1"})
    return r.stdout + r.stderr


with tempfile.TemporaryDirectory() as tmp:
    at = lambda name: os.path.join(tmp, name)
    built = run("build", "--bench", "none", "--db", at("g.db"))
    check("the graph is built", os.path.exists(at("g.db")), built[-600:])
    db = sqlite3.connect(at("g.db"))
    for name, rel, term in LINKS:
        node = graph.pick(db, name)[0]
        have = db.execute("select 1 from link l join concept c on c.id = l.concept where l.node = ? and l.rel = ? and c.name = ?", (node, rel, term)).fetchone()
        check(f"{name} {rel} {term}", have)
    kinds = dict(db.execute("select kind, count(*) from node group by kind"))
    check("every kind of piece is there", all(kinds.get(k, 0) > 10 for k in ("gem", "support", "unique", "notable", "keystone", "ascendancy", "rune", "modifier", "base", "concept")), kinds)
    text = db.execute("select text from node where name = 'Grand Spectrum'").fetchall()
    check("one unique on several bases keeps them all", len(text) == 1 and all(f"(version: {b})" in text[0][0] for b in ("Emerald", "Sapphire")), text)
    db.close()
    answer = run("path", "Frost", "Bomb", "--to", "Comet", "--db", at("g.db"))
    check("a path goes through the piece that changes one term into another", "Elemental Equilibrium makes fire infusion" in answer, answer[:400])
    answer = run("term", "Rage", "--db", at("g.db"))
    check("a term lists makers and spenders", re.search(r"== makes it: [1-9]", answer) and "== spends it" in answer, answer[:300])
    # a few measurements by hand: this build has none
    db = sqlite3.connect(at("g.db"))
    morior = graph.pick(db, "Morior Invictus")[0]
    row = lambda kind, name, d: ("slam", "on", kind, "Body Armour", name, morior, d, 0, "", "", "", "", d, 0)
    db.executemany(f"insert into impact values ({','.join('?' * 14)})", [row("unique", "Morior Invictus", 5), row("version", "Morior Invictus (Life)", 1), row("version", "Morior Invictus (Spirit)", 2)])
    db.execute("insert into bench(name) values ('slam')")
    db.executemany(f"insert into pair values ({','.join('?' * 12)})", [("slam", 1, 2, a, b, 0, 0, 60, x, 0, 0, "") for a, b, x in (("Pounce", "Wardbound Minions", 60), ("Herald of Ash", "Infernalist", 20), ("Is the enemy Chilled? (setting)", "Asphyxia's Wrath", 30), ("Is the enemy on Chilled Ground? (setting)", "Asphyxia's Wrath", 30))])
    db.commit(); db.close()
    answer = run("ask", "Morior Invictus", "--db", at("g.db"))
    check("each version of a unique has its own row, best first", "slam\tSpirit: damage +2.0%" in answer and "slam\tdamage +5.0%" in answer, answer[:900])
    answer = run("pairs", "--db", at("g.db"))
    check("best pairs leave out what PoB rates too high", "Herald of Ash" in answer and "Pounce +" not in answer and "left out" in answer, answer[:600])
    check("settings that do the same are one row, apart from the pairs of pieces", "or 1 more settings" in answer and answer.index("Herald of Ash") < answer.index("state the build has to cause") < answer.index("Asphyxia"), answer[:600])
    answer = run("ask", "Devastation", "--db", at("g.db"))
    check("two notables of one name are both shown", "additional Fissure" in answer and "Attack Area Damage" in answer, answer[:600])
    check("the guide prints", "# Reading the answers" in run("guide"))
    answer = run("ask", "War Banner", "--db", at("g.db"))
    check("a banner shows its Glory cost and the setting it needs", "Requires 100 Glory" in answer and "Banner Planted" in answer, answer[:500])
    subprocess.run([sys.executable, os.path.join(LAB, "pob.py"), "fetch", "--code", os.path.join(LAB, "..", "..", "..", "tests", "data", "code-90.txt"), "-o", at("b.xml")], capture_output=True)
    whole = run("check", "-b", at("b.xml"), "--db", at("g.db"))
    check("a whole build is checked", "== joined" in whole and "made by" in whole, whole[-300:])
    run("view", "--db", at("g.db"), "-o", at("v.html"))
    page = open(at("v.html"), encoding="utf8").read()
    check("the page holds its data and closes it once", page.count("</script>") == 2 and "__DATA__" not in page, page.count("</script>"))
    run("export", "--db", at("g.db"), "-o", at("g.gexf"))
    import xml.etree.ElementTree as ET
    check("the export is valid XML with nodes and edges", len(list(ET.parse(at("g.gexf")).getroot().iter("{http://gexf.net/1.3}edge"))) > 10000)
print(f"{len(failed)} failed" if failed else "everything agrees")
sys.exit(bool(failed))
