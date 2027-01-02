"""A knowledge graph of Path of Exile 2: what each piece makes, spends and needs, and its measured impact.

Runs on the build lab of github.com/benlrice/poe2-skills, which brings the Path of Building engine:

  python skills/poe2-build-lab/scripts/pob.py graph --help      from the skills, which fetch this project themselves
  python graph.py --lab PATH/TO/poe2-build-lab/scripts --help   from a copy of this project

The graph is built on your computer from Path of Building's data, in about three minutes, and is not part of this project.
"""
import argparse, collections, hashlib, itertools, json, os, re, sqlite3, subprocess, sys, tempfile, time

VERSION = "0.4.0"
NEEDS_API = 1
HERE = os.path.dirname(os.path.abspath(__file__))


def use(lab):
    """Take the engine from a build lab: its switchboard runs every measurement."""
    sys.path.insert(0, os.path.abspath(lab))
    try:
        import switchboard
    except ImportError:
        sys.exit(f"{lab} is not the scripts folder of poe2-build-lab, or it is older than 1.0.1-17.")
    if switchboard.API != NEEDS_API:
        sys.exit(f"This graph needs switchboard version {NEEDS_API} and the lab has {switchboard.API}. Update the older of the two.")
    for name in ("ENGINES", "LUA", "MAKE", "POB", "TOGGLE", "WORKERS", "jobs_for", "many", "rows_from", "run", "share"):
        globals()[name] = getattr(switchboard, name)


# ------------------------------------------------------------------ the graph
SCHEMA = """
create table node(id integer primary key, kind text, name text, place text, text text, unread text, level text, assumes text);
create table concept(id integer primary key, name text unique, about text);
create table link(node int, rel text, concept int, how text, source text);   -- rel: makes, causes, spends, needs, scales, lowers, blocks, mentions. source: text, engine, stat, tag
create table bench(name text primary key, skill text, damage real, health real, file text);
create table impact(bench text, side text, kind text, place text, name text, node int, damage real, health real, how text, waits text, unread text, note text, own_damage real, own_health real);   -- own: a unique against an empty slot, so the item it replaces does not count
create table pair(bench text, a int, b int, a_name text, b_name text, a_damage real, b_damage real, damage real, extra real, health real, extra_health real, how text);
create table meta(key text, value text);
"""
FORMS = {"frozen": "freeze", "freezing": "freeze", "ignited": "ignite", "shocked": "shock", "shocking": "shock", "chilled": "chill", "poisoned": "poison", "bleeding": "bleeding", "electrocuted": "electrocution", "electrocute": "electrocution",
         "critical hit": "critical hits", "critically hit": "critical hits", "crit": "critical hits", "cursed": "curses", "curse": "curses", "marked": "mark", "pinned": "pin", "stunned": "stun", "heavy stunned": "heavy stun", "dazed": "daze",
         "parry": "parried", "impaled": "impale", "maimed": "maim", "hindered": "hinder", "slowed": "slow", "slows": "slow", "leeched": "leech", "culled": "culling strike", "cull": "culling strike", "warcry": "warcries", "blinded": "blind",
         "exposed": "exposure", "elemental exposure": "exposure", "fully broken armour": "armour break", "break armour": "armour break", "breaks armour": "armour break", "broken armour": "armour break", "armour broken": "armour break", "offering skill": "offerings",
         "withered": "withered", "wither": "withered", "withering": "withered", "can wither": "withered", "wither effect": "withered", "intimidated": "intimidate", "consumes corpse": "corpses", "corpse": "corpses", "remnant": "remnants", "triggers": "trigger", "triggered": "trigger", "banner": "banner skills", "banners": "banner skills", "companion": "companions", "minion": "minions",
         "totem": "totems", "aftershock": "aftershocks", "fissure": "fissures", "grenade": "grenades", "herald": "herald skills", "heralds": "herald skills", "armour fully broken": "armour break", "crit recently": "critical hits", "have exposure": "exposure", "infusion": "elemental infusions", "dex": "dexterity", "str": "strength", "int": "intelligence", "removable frenzy charge": "frenzy charge", "removable power charge": "power charge", "removable endurance charge": "endurance charge", "enemy in presence": "presence", "fire exposure": "exposure", "cold exposure": "exposure", "lightning exposure": "exposure"}
# words that name a concept in the game's list but mean something ordinary in a sentence
PLAIN = {"limit", "maximum", "power", "more", "increased", "level", "hit damage", "duration skills", "damage types", "isolated", "map", "feral", "historic", "jade", "invoke", "conduit", "fortune", "matching", "missions", "total", "chance", "base", "quality", "skills", "strikes"}
INSTEAD = re.compile(r"\binstead of\s+(?:your\s+)?$", re.I)       # "Gain Power Charges instead of Frenzy Charges" wants the Frenzy Charges
NOT = re.compile(r"\b(?:cannot|can't|unable to|no longer|prevents?|never|not|don't|doesn't|without)\s+(?:\w+\s+){0,2}$", re.I)
PLUS = re.compile(r"(?:^|\b(?:grants?|have|has|gains?)\s)\s*[+-]?\(?-?[\d.]+(?:-[\d.]+\))?%? to (?:all |[A-Za-z]*aximum |Total |(?:Fire|Cold|Lightning|Chaos|Elemental|Strength|Dexterity|Intelligence)(?:,| and)? )*$|^\+[\d.]+ $")
MINUS = re.compile(r"(?:^|\s)-\(?[\d.]+(?:-[\d.]+\))?%? to [^;]*$")                    # "-(40-30)% to Lightning Resistance"
ROLL = re.compile(r"\d\)? to \(?[\d.-]+\)? (?:base |added |additional )?$")                       # "Adds 5 to 10 Fire Damage"
# "when you gain", "if it inflicts": the piece waits for that, whoever does it
WHEN = re.compile(r"\b(?:when(?:ever)?|if|after|once|(?:each|every) time|for (?:each|every)|per)\s+(?:(?:you|you've|it|they|this|that|supported|skills?|an?|the|enem(?:y|ies)|allies|ally|minions?|have|has|had|are|is|been|also)\s+){0,5}$", re.I)
SPENT = re.compile(r"\s*(?:is|are|was|were)?\s*(?:consumed|expended|spent|lost)\b|\s+you (?:consume|expend|spend)\b", re.I)
START = re.compile(r"^\s*(?:(?:your|you|placed|all|any|each|other|equipped|supported|allied|melee|ranged)\s+)*$", re.I)
IMMUNE = re.compile(r"\b(?:immune|immunity|unaffected)\b[^,;]*$|^\s*(?:you )?cannot be $", re.I)
MINE = re.compile(r"\b(?:while|when|if)\s+(?:you(?:'re| are| become| have been)\s+)?$", re.I)
FILLER = re.compile(r"^(?:[\s\d().%+-]|up to|your?|maximum|all|any?|a|additional|extra|more|of|the|to|one|its|their|(?:life|mana) and)*$", re.I)
# "Convert 100% of Energy Shield to Mana", "100% of Cold Damage Converted to Lightning Damage": the first is used up, the second is made
LOST = re.compile(r"\bconverts?\s+(?:\(?[\d.-]+\)?% of |all )?(?:your |maximum )*$", re.I)
TURNED = re.compile(r"\s*(?:Rating )?converted to\b", re.I)
INTO = re.compile(r"\bconvert(?:s|ed)?\b[^;]*\bto (?:maximum )?$", re.I)
WHICH = re.compile(r"(?:^\s*(?:[A-Z][\w-]* ){0,2}|\b(?:of|with|from|socket) (?:[A-Z][\w-]* ){0,2})(?:[Ss]kills|Spells|Attacks|Hits|Totems|Minions) (?:which|that) $")         # "Skills which create Fissures deal more damage"
ON_YOU = re.compile(r"(?:\s+(?:duration|inflicted))*\s+on you\b", re.I)
# ailments and the like, which the game also uses as verbs: "chance to Shock", "enemies you Freeze"
VERBS = {"shock", "ignite", "freeze", "chill", "poison", "bleeding", "electrocution", "daze", "maim", "withered", "wither", "stun", "heavy stun", "pin", "blind", "hinder", "slow", "intimidate", "impale", "curses"}
SUFFER = {"shock", "ignite", "freeze", "chill", "poison", "bleeding", "electrocution", "daze", "maim", "stun", "heavy stun", "pin", "blind", "hinder", "slow", "curses"}
GRANTS = {"parry": "Parry", "wither": "Withered", "withering presence": "Withered", "life remnants": "Remnants", "mana remnants": "Remnants", "war banner": "Banner Skills", "defiance banner": "Banner Skills", "dread banner": "Banner Skills", "arcane parry": "Parry"}       # skills whose whole use is the term
MAKES = r"gain|spawn|grant|generat|inflict|appl|creat|leav|caus|build|drop|regenerat|recover(?!y)|summon|trigger|produc|becom|convert|maintain"
SPENDS = r"consum|expend|spend|sacrific|remov|los[es]|detonat|extract|shatter|destroy"
NEEDS = r"per|while|if|against|when|whenever|each|from|with|near|to|during|on|until|by|have|has|of"
CUE = re.compile(rf"\b(?:(?P<makes>(?:{MAKES})\w*)|(?P<spends>(?:{SPENDS})\w*|requires?(?= (?:an? )?\d))|(?P<full>(?:have|at|reach\w*) (?:your )?maximum)|(?P<needs>{NEEDS})|(?P<lowers>reduced|less)|(?P<scales>increased|more|additional|extra|maximum))\b", re.I)
# terms the keyword list lumps together or leaves out
TERMS = ["frenzy charge", "power charge", "endurance charge", "fire infusion", "cold infusion", "lightning infusion", "elemental infusion", "flames of chayula", "glory", "runic ward", "attack speed", "cast speed", "projectile speed", "area of effect", "cooldown recovery", "life regeneration", "mana regeneration", "life flask", "mana flask"]
# the engine's own bookkeeping
SKIP = {"skill data", "can perform skill while moving", "skill movement speed", "enemy modifier", "minion modifier", "extra skill mod", "extra aura effect", "melee weapon range", "unarmed range", "show average damage", "dps multiplier", "ally modifier", "granted passive", "extra skill"}
# Path of Building reads these wrongly or only in part (references/blind-spots.md), so their numbers need a warning of their own
GAPS = {"impale": "PoB fixes Impale chance at 0, so anything that impales or extracts is worth more than it shows", "dark whispers": "PoB leaves out the curse magnitude from Dark Whispers", "squire": "PoB does not calculate the Squire",
        "subjugation": "PoB caps its exposure at 80%; the game stops at 50%", "coal stoker": "PoB skips \"all Elemental Resistances\" lines for it", "combo": "PoB needs Combo set by hand", "remnants": "PoB does not price remnants", "trigger": "PoB often cannot know how often a trigger fires", "glory": "PoB does not know how fast Glory builds",
        "barrage": "PoB gives every attack the repeats; its cooldown allows about one in five at best", "pounce": "PoB counts every minion you could have as standing by the marked enemy", "mana tempest": "PoB keeps the storm up all the time",
        "mana battery": "PoB keeps the storm up all the time; it starts with a Mana Flask and lasts 8 seconds", "zerphi's infamy": "PoB boosts every use; each one needs 50 Glory, which is 1,000 Life spent on other skills"}
# so much too high that they would fill any list of the best pairs
INFLATED = {"barrage", "pounce", "mana tempest", "mana battery", "zerphi's infamy"}
# a skill's internal stats name what it uses even where its text does not: War Banner's 100 Glory is only there
USES = {"glory": "glory", "frenzy_charge": "frenzy charge", "power_charge": "power charge", "endurance_charge": "endurance charge", "power_or_endurance_charge": "endurance charge", "cold_infusion": "cold infusion", "fire_infusion": "fire infusion", "lightning_infusion": "lightning infusion",
        "freeze": "freeze", "shock": "shock", "ignite": "ignite", "chill": "chill", "maim": "maim", "parried": "parried", "parry": "parried", "corpse": "corpses", "rage": "rage", "fully_broken_armour": "armour break", "armour_break": "armour break", "darkness": "darkness", "ward": "runic ward",
        "combo": "combo", "poison": "poison", "life_flask": "life flask", "mana_flask": "mana flask", "blood_loss": "blood loss"}
NAMED = "|".join(sorted(USES, key=len, reverse=True))
STAT = [re.compile(rf"(?:^|_)(?:consum(?:e|es|ing)|requires|spend(?:s|ing)?)_(?:(?!to_|as_|on_)[a-zA-Z0-9%+]+_){{0,4}}?({NAMED})s?(?:_|$)"), re.compile(rf"(?:^|_)({NAMED})s?_(?:consumed|spent|consumption)(?:_|$)")]
# every skill fills its own pool, so one skill's gain never feeds another skill
PRIVATE = {"glory", "combo", "energy"}
# words almost every piece touches: real links, but the last ones worth showing
BROAD = {"melee", "strike", "attacks", "spells", "debuffs", "buffs", "allies", "hit", "damage", "life", "mana", "armour", "evasion", "energy shield", "fire damage", "cold damage", "lightning damage", "chaos damage", "physical damage", "dual wielding", "resistances", "critical hits"}
# what a hit does by itself, by its damage type
INHERENT = {"shock": "Lightning", "ignite": "Fire", "chill": "Cold", "freeze": "Cold"}
# one word that stands for several
ANY = {"elemental infusions": ("cold infusion", "fire infusion", "lightning infusion"), "elemental infusion": ("cold infusion", "fire infusion", "lightning infusion"), "elemental ailments": ("shock", "ignite", "chill", "freeze"), "charges": ("frenzy charge", "power charge", "endurance charge")}
# worth nothing until something uses it, unlike a curse or exposure
STOCK = {"frenzy charge", "power charge", "endurance charge", "cold infusion", "fire infusion", "lightning infusion", "glory", "combo", "parried", "corpses", "armour break", "runic ward", "darkness", "remnants"}
TAGS = {"SkillConsumesParried": ("spends", "parried"), "SkillConsumesFreeze": ("spends", "freeze"), "SkillConsumesIgnite": ("spends", "ignite"), "SkillConsumesShock": ("spends", "shock"), "GeneratesRemnants": ("makes", "remnants")}


def words(name):
    """An engine name as words: FrenzyCharge becomes frenzy charge."""
    return re.sub(r"\s+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|_", " ", name)).strip().lower()


class Concepts:
    def __init__(self, db, entities):
        self.db, self.ids = db, dict(db.execute("select name, id from concept"))
        for e in entities:
            if e["kind"] == "concept":
                self.get(e["name"].lower(), e["text"])
        for name in TERMS:
            self.get(name)
        for form, name in list(FORMS.items()):
            self.get(name)
        # only the game's own terms are read from text, not the engine's names for its conditions
        own = {n for n, in db.execute("select name from concept where about != ''")} | set(TERMS) | set(FORMS.values())
        forms = {n for n in self.ids if n in own and len(n) > 3 and n not in PLAIN} | set(FORMS)
        forms |= {n[:-1] for n in forms if n.endswith("s") and len(n) > 5} | {n + "s" for n in forms if not n.endswith("s")}
        # the game writes its own terms with capitals, which keeps "Power Charge" apart from ordinary words
        self.pattern = re.compile(r"\b(" + "|".join(re.escape(w.title().replace("'S", "'s").replace(" Of ", " of ").replace(" The ", " the ")) for w in sorted(forms, key=len, reverse=True)) + r")\b")

    def fold(self, name):
        name = name.lower()
        name = FORMS.get(name, name)
        if name not in self.ids:
            for other in (name + "s", name[:-1] if name.endswith("s") else name, FORMS.get(name.rstrip("s"), name)):
                if other in self.ids:
                    return other
        return name

    def get(self, name, about=""):
        name = self.fold(name)
        if name not in self.ids:
            self.ids[name] = self.db.execute("insert into concept(name, about) values (?, ?)", (name, about)).lastrowid
        return self.ids[name]

    def read(self, text):
        """(relation, term, clause) for each game term in a piece's text. tests/test_reading.py shows what each rule is for."""
        text = re.sub(r"Grants Skill: (?:Level \S+ )?([^;]*)", lambda m: "grants " + GRANTS[m[1].strip().lower()] if m[1].strip().lower() in GRANTS else "", text)
        text = re.sub(r"\b(?:Fully )?(?:Broken Armour|Armour (?:is |are )?(?:Fully )?Broken)\b", "Armour Break", text)
        text = re.sub(r"\b(?:Fully )?Break(s|ing)?\s+(?:an additional )?\(?[\d-]*\)?\s*(?:\d+% (?:increased|more) )?Armour\b", r"inflict\1 Armour Break", text)
        text = re.sub(r"\bOf The (?=[A-Z])", "of the ", text)
        text = re.sub(r"\binstead of (Fire|Cold|Lightning)(?= [;/]|\s*$)", r"instead of \1 Infusion", text) if "Infusion Remnants" in text else text
        for clause in re.split(r" ; |(?<=[a-z\d%])\. | / (?=[A-Z])|, (?=(?:and|but|causing|then)\b)", text):
            if clause.startswith("--"):
                continue        # the name of a part
            for m in self.pattern.finditer(clause):
                if " (version: " in clause[:m.start()]:
                    break           # the version's name, not what it does
                name = self.fold(m[1])
                if name == "spirit" and re.match(r"s? of (?:the )?[A-Z]", clause[m.end():]) or name == "armour" and clause[:m.start()].endswith("Body "):
                    continue        # Spirit of Ngamahu and Body Armour are not the resource or the stat
                rel = self.relation(clause, m, name)
                if rel.endswith(" mine"):
                    rel, name = rel[:-5], name + " on you"
                yield rel, name, clause.strip()[:220]

    def relation(self, clause, m, name):
        before, after = clause[:m.start()], clause[m.end():]
        if re.match(r"\s*(?:Cannot|Does not|Do not) support\b", clause, re.I):
            return "mentions"
        if name == "attributes" and re.match(r"\s+requirements?\b", after, re.I):
            return "mentions"
        if name in SUFFER and ON_YOU.match(after) and not re.search(r"\bremoves? (?:all |an? )?$", before, re.I):
            return ("blocks" if re.search(r"\bcannot\b[^,;]*$", before, re.I) else "lowers" if re.search(r"\b(?:reduced|less)\b[^,;]*$", before) else "makes" if re.search(r"\binflicts?\b[^,;]*$", before, re.I) else "needs") + " mine"
        if name in SUFFER and IMMUNE.search(before):
            return "blocks mine"
        if name in SUFFER and MINE.search(before) and re.search(r"(?:ed|en|ing)$", m[1]):
            return "needs mine"
        if name in SUFFER and re.match(r"(?:, [A-Z]\w+| and [A-Z]\w+)* on you\b", after) and re.search(r"\bremoves? (?:all |an? )?$", before, re.I):
            return "blocks mine"
        if re.search(r"\bloss of $", before):
            return "blocks"         # "No Inherent loss of Rage"
        if not re.match(r"\s+costs?\b", after):
            if LOST.search(before) and re.search(r"\bto\b", after) or TURNED.match(after):
                return "spends"
            if INTO.search(before):
                return "mentions" if re.search(r"\bRequirements to $", before) else "makes"
        if INSTEAD.search(before) or name == "presence" and re.search(r"\bin (?:your|their|its) $", before):
            return "needs"
        if name in VERBS and re.search(r"\bto $", before):
            return "scales" if re.search(r"\b(?:increased|more)\b[^,;]* to $", before) else "lowers" if re.search(r"\b(?:reduced|less)\b[^,;]* to $", before) else "makes"
        if name in VERBS and re.search(r"\byou $", before):
            return "needs"
        if PLUS.search(before) and not re.match(r"\s+costs?\b", after):
            return "lowers" if MINUS.search(before) else "scales" if re.search("aximum $", before) and (name in STOCK or name == "rage") else "makes"
        if ROLL.search(before) or re.search(r"\bas (?:[Ee]xtra )?$", before) and name.endswith("damage") or re.search(r"\bas [Ee]xtra (?:maximum )?$", before):
            return "makes"
        if re.search(r"\bcosts? (?:significantly )?(?:more )?$", before, re.I):
            return "spends"
        if re.match(r"\s*Triggered\b", m[1]) and re.search(r"\btimes $", before):
            return "needs"
        if SPENT.match(after) and not re.search(r"(?:reduced|less|no) $", before):
            return "needs" if re.search(r"\b(?:per|each|every|if|when|based on)\s+(?:[\w\d]+\s+){0,3}$", before) else "spends"
        if re.match(r"\s+costs?\b(?! efficiency)", after):
            return "lowers" if re.search(r"(?:reduced|less) $", before) else "spends"
        cues = list(CUE.finditer(before))
        near = cues[-1] if cues and m.start() - cues[-1].end() < 45 else None
        if not near:
            return "needs" if START.match(before) and re.match(r"\s+(?!does not|do not|cannot)[a-z]", after) else "blocks" if START.match(before) and re.match(r"\s+(?:does not|do not|cannot)", after) else "mentions"
        act = next((c for c in reversed(cues) if c.lastgroup in ("makes", "spends")), None)
        rel = {"full": "needs"}.get(near.lastgroup, near.lastgroup)
        # "grants 3 more X", "consumes all of your X": the verb decides over the filler words after it
        if act and act is not near and (FILLER.match(before[act.end():]) or rel in ("scales", "needs") and len(cues) > 1 and cues[-2] is act and m.start() - act.end() < 30 and near.group().lower() not in ("per", "while", "if", "when", "against", "on", "with", "from", "by") and not (rel == "scales" and re.search(r"%\s*$", before[:near.start()]))):
            rel, near = act.lastgroup, act
        if rel in ("makes", "spends"):
            lead = before[:near.start()]
            if re.search(r"\b(?:which|that) (?:doesn't|don't|does not|do not) $", lead):
                return "mentions"
            if WHICH.search(lead) or name == "allies" and not near.group().lower().startswith("summon"):
                return "needs"          # granting something to allies takes allies
            if re.match(r"\s*Supports\b[^,.;]*$", before):
                return "needs"          # "Supports Skills which generate X"
            if NOT.search(lead) or re.search(r"\bcannot cause\b[^,;]* to $", lead, re.I):
                return "mentions" if re.search(r"\balready\s+$", lead) else "blocks"
            if WHEN.search(lead) or re.search(r"\bwhile $", lead) or not lead.strip() and near.group().lower().endswith("ing"):
                return "needs"
            if re.search(r"\d\)?% of (?:your )?$", before) and re.match(r"\s*(?:taken )?as\b", after):
                return "needs"          # "Gain 10% of Physical Damage as Extra ..."
        return rel


def entities(lines):
    out = []
    for f in lines:
        if f[0] == "ENT":
            f += [""] * (8 - len(f))
            out.append(dict(assumes="", stats=[], kind=f[2], name=f[3], place=f[4], text=f[5], unread=f[6], level=f[7], mods=[], tags=[]))
        elif f[0] == "MOD":
            out[-1]["mods"].append(f[2:6] + [""] * (4 - len(f[2:6])))
        elif f[0] == "STAT":
            out[-1]["stats"] += f[2].split(" ")
        elif f[0] == "ASSUME":
            out[-1]["assumes"] = f[2]
        elif f[0] == "TYPE":
            out[-1]["tags"].append(f[2])
    return out


def shape(line):
    """A modifier line without its numbers."""
    return re.sub(r"[+-]?\(?-?\d[\d.]*(?:-\d[\d.]*)?\)?", "#", re.sub(r"\((?:has this kind|[A-Z][\w' ]+)\)$", "", line).strip()).lower()


def store(db, ents):
    db.executescript(SCHEMA)
    words_of = Concepts(db, ents)
    index = {}
    for i, e in enumerate(ents, 1):
        e["id"] = i
        db.execute("insert into node values (?,?,?,?,?,?,?,?)", (i, e["kind"], e["name"], e["place"], e["text"], e["unread"], e["level"], e["assumes"]))
        index.setdefault((e["kind"], e["name"].lower()), i)
        index.setdefault((e["kind"], e["name"].lower(), e["text"]), i)        # two notables are called Devastation
        if e["kind"] == "modifier":
            index.setdefault(("shape", e["place"].split(" ")[0], shape(e["name"])), i)
        if e["kind"] == "rune":
            index.setdefault(("rune", e["name"].lower(), e["place"].lower()), i)        # a rune does something else in each slot
        links = set()
        if e["kind"] != "monster":
            for rel, name, clause in words_of.read(e["text"].split(" ; ", 1)[-1] if e["kind"] == "unique" else e["text"]):        # a unique starts with its base
                if e["kind"] != "concept" or name != words_of.fold(e["name"]):
                    links.add((rel, words_of.get(name), clause, "text"))
        for name, how, value, needs in e["mods"]:
            plain = words(name.replace("Condition:", "").replace("Multiplier:", ""))
            if plain in SKIP or not plain:
                continue
            if how == "OVERRIDE" and plain.endswith(" doubled"):
                plain, how = plain[:-8], "MORE"
            turn = re.match(r"(Skill)?(\w+)ConvertTo(\w+)$", name)
            if turn:        # a skill's own conversion needs the damage it starts from; a passive's uses up the stat
                start, end = words(turn[2]), words(turn[3])
                end += next((kind for kind in (" damage", " max res", " res") if start.endswith(kind.strip())), "")
                links |= {("needs" if turn[1] else "spends", words_of.get(start), f"{name} {how} {value}", "engine"), ("makes", words_of.get(end), f"{name} {how} {value}", "engine")}
            lower = value.startswith("-") or how == "OVERRIDE" and (value == "0" or name == "Life")        # "You have no Spirit", "Maximum Life is 1"
            if not turn:
                links.add(("lowers" if lower else "makes" if how in ("BASE", "FLAG", "LIST", "OVERRIDE") else "scales", words_of.get(plain), f"{name} {how} {value}", "engine"))
            for need in filter(None, needs.split(",")):
                if not need.startswith("T:") and need[2:] != "nil":
                    links.add(("needs", words_of.get(words(need[2:])), f"{name} {how} {value} reads {need[2:]}", "engine"))
        for stat in e["stats"]:
            if not re.search(r"cannot|not_consume|skip|avoid|retain", stat):
                for m in filter(None, (p.search(stat) for p in STAT)):
                    links.add(("spends", words_of.get(USES[m[1]]), "internal stat: " + stat, "stat"))
        for term, element in INHERENT.items():
            if e["kind"] == "gem" and "Hit" in e["tags"] and element in e["place"]:
                links.add(("causes", words_of.get(term), f"{element.lower()} hits", "tag"))
        for tag in e["tags"]:
            if tag in TAGS:
                links.add((TAGS[tag][0], words_of.get(TAGS[tag][1]), tag, "tag"))
        db.executemany("insert into link values (?,?,?,?,?)", [(i, rel, c, how, src) for rel, c, how, src in links])
    db.executescript("create index l1 on link(node); create index l2 on link(concept, rel); create index n1 on node(name); create index i1 on impact(node); create index p1 on pair(a); create index p2 on pair(b);")
    return index


def node_of(index, r):
    name = re.sub(r"#\d+$", "", r.name).lower()        # two pieces of one name
    if r.kind == "rune":
        return index.get(("rune", name, r.text.lower()), index.get(("rune", name)))
    if r.kind in ("skill", "main"):
        return index.get(("gem", name))
    if r.kind == "otherclass":
        return index.get(("ascendancy", re.sub(r" \([^()]*\)$", "", name)))
    if r.kind in ("mod", "desecrated", "corruption"):
        files = {"mod": ("Item", "Jewel"), "desecrated": ("Desecrated",), "corruption": ("Corruption",)}[r.kind]
        return next((index[k] for f in files if (k := ("shape", f, shape(r.name))) in index), None)
    if r.kind == "version":
        return index.get(("unique", name.split(" (")[0]))
    if r.kind == "item":
        return index.get(("unique", name.split(",")[0]))
    return index.get((r.kind, name, r.text.replace(" (no anoint)", "")), index.get((r.kind, name)))


def label(r):
    """A setting by the words Path of Building shows for it."""
    return re.sub(r"\s*:?\s*$", "", r.text) + " (setting)" if r.kind == "config" and r.text else re.sub(r"#\d+$", "", r.name)


PARTNERS = {"notable", "ascendancy", "keystone", "support", "skill", "unique", "config", "otherclass"}


def partners(rows, limit=2400):
    """Which pairs are worth measuring: the strongest with each other, and every piece that needs something with the pieces that give it."""
    rows = [r for r in rows if r.side == "on" and r.kind in PARTNERS and r.dps > -60 and r.note != "main skill lost"]
    ident = lambda r: f"{r.kind}|{r.place}|{r.name}"
    best = sorted(rows, key=lambda r: -r.dps)[:40]
    tier = lambda r: re.sub(r" [IVX]+$", "", r.name)        # two tiers of one support cannot be linked together
    pairs = {tuple(sorted((ident(a), ident(b)))) for i, a in enumerate(best) for b in best[:i] if tier(a) != tier(b)}
    needs, gives = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows:
        for v in filter(None, r.needs.split(",")):
            needs[v].append(r)
        for v in filter(None, r.gives.split(",")):
            gives[v].append(r)
    for v in needs:
        give = gives.get(v, [])
        # a name half the game gives, such as maximum mana, still links, but only through its strongest givers
        want = sorted(needs[v], key=lambda r: (not r.waits, -abs(r.dps) - abs(r.ehp)))[:14]
        for a in want:
            for b in sorted(give, key=lambda r: -abs(r.dps) - abs(r.ehp))[:14]:
                if a is not b and tier(a) != tier(b):
                    pairs.add(tuple(sorted((ident(a), ident(b)))))
    return sorted(pairs, key=lambda p: hashlib.md5("\t".join(p).encode()).hexdigest())[:limit]


def bench_names():
    return re.findall(r"(?m)^\t(\w+) = \{ \"", open(os.path.join(HERE, "benches.lua"), encoding="utf8").read())


def make_bench(name, folder):
    """Builds a test character once; it is kept until benches.lua or the plan verbs change."""
    mark = hashlib.md5(b"".join(open(f, "rb").read() for f in (os.path.join(HERE, "benches.lua"), MAKE))).hexdigest()[:10]
    out = os.path.join(folder, f"{name}-{mark}.xml")
    if not os.path.exists(out):
        plan = os.path.join(folder, name + ".lua")
        open(plan, "w", encoding="utf8").write('BENCH = "%s" dofile([[%s]])' % (name, os.path.join(HERE, "benches.lua").replace("\\", "/")))
        with ENGINES:
            r = subprocess.run([sys.executable, POB, "new", plan, "-o", out, "--level", "90"], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=1500)
        if not os.path.exists(out):
            raise RuntimeError(f"bench {name}: " + (r.stderr or r.stdout)[-400:])
    return out


def measure(index, name, file, state=None):
    """Every switch and the promising pairs on one character: the rows to store."""
    base, rows, skipped = rows_from(many(jobs_for(file, state, "on") + jobs_for(file, state, "off")))
    if not base or base[0] <= 1:
        print(f"{name}: no damage, left out", flush=True)
        return None
    ids = {}
    for r in rows:
        if r.side == "on":
            ids[f"{r.kind}|{r.place}|{r.name}"] = (node_of(index, r), r)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "pairs.txt")
        chosen = partners(rows)
        open(path, "w", encoding="utf8", newline="\n").write("\n".join("\t".join(p) for p in chosen))
        kinds = ",".join(sorted(PARTNERS))
        done = many([lambda i=i: run(TOGGLE, file, state, "pairs", "on", kinds, f"{i}/{WORKERS}", path.replace("\\", "/"), MAKE) for i in range(1, WORKERS + 1)])
    pairs = []
    for f in (f for lines in done for f in lines if f[0] == "PAIR"):
        (na, a), (nb, b) = ids[f[1]], ids[f[2]]
        d, h = float(f[3]), float(f[4])
        extra = lambda ab, x, y: ((1 + ab / 100) / max(1e-6, (1 + x / 100) * (1 + y / 100)) - 1) * 100
        pairs.append((name, na, nb, label(a), label(b), a.dps, b.dps, d, extra(d, a.dps, b.dps), h, extra(h, a.ehp, b.ehp), f[5] if len(f) > 5 else ""))
    gone = {r.place: r for r in rows if r.side == "off" and r.kind == "item"}

    def own(r):
        """A unique's gain over an empty slot. A weapon is compared with the rare: without one a caster keeps casting, which would flatter every weapon."""
        was = gone.get(r.place) if r.kind in ("unique", "version") and not r.place.startswith("Weapon 1") else None
        if not was or was.dps < -95 or was.ehp < -95:
            return r.dps, r.ehp
        return (((1 + r.dps / 100) / (1 + was.dps / 100)) - 1) * 100, (((1 + r.ehp / 100) / (1 + was.ehp / 100)) - 1) * 100

    print(f"{name}: {base[2]}, {len(rows)} switches, {len(pairs)} pairs, {len(skipped)} skipped", flush=True)
    return (name, base[2], base[0], base[1], os.path.basename(file)), [(name, r.side, r.kind, r.place, label(r), node_of(index, r), r.dps, r.ehp, r.how, r.waits, r.unread, r.note, *own(r)) for r in rows], pairs


def save(db, bench, rows, pairs):
    db.execute("insert or replace into bench values (?,?,?,?,?)", bench)
    db.executemany("insert into impact values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.executemany("insert into pair values (?,?,?,?,?,?,?,?,?,?,?,?)", pairs)
    db.commit()


def build(a, work):
    started = time.time()
    folder = os.path.join(work, "benches")
    os.makedirs(folder, exist_ok=True)
    ents = entities(run(os.path.join(HERE, "entities.lua"), os.path.join(LUA, "blank.xml"), None))
    part = a.db + ".part"
    if os.path.exists(part):
        os.remove(part)
    db = sqlite3.connect(part)
    index = store(db, ents)
    db.commit()
    print(f"{len(ents)} pieces, {db.execute('select count(*) from link').fetchone()[0]} links", flush=True)
    names = [] if a.bench == "none" else a.bench.split(",") if a.bench else bench_names()
    def one(name):
        try:
            return measure(index, name, make_bench(name, folder))
        except Exception as e:
            print(f"{name}: left out, {e}", flush=True)
    for done in many([lambda n=n: one(n) for n in names] + ([lambda: measure(index, "mine", a.build, a.state)] if a.build else [])):
        if done:
            save(db, *done)
    version = open(os.path.join(work, "pob", "manifest.xml"), encoding="utf8").read()
    db.executemany("insert into meta values (?,?)", [("engine", re.search(r'<Version[^>]*number="([^"]+)"', version)[1]), ("built", time.strftime("%Y-%m-%d"))])
    db.commit(); db.close()
    os.replace(part, a.db)
    print(f"{a.db}: {os.path.getsize(a.db) / 1e6:.0f} MB in {time.time() - started:.0f} s")


def pick(db, name):
    """The piece or term a name means. Pieces win over terms."""
    for sql in ("select id, kind, name from node where lower(name) = ? and kind not in ('concept', 'monster', 'small', 'modifier') order by kind", "select id, kind, name from node where lower(name) like ? and kind not in ('concept', 'monster', 'small') order by length(name)"):
        hit = db.execute(sql, (name.lower() if "like" not in sql else f"%{name.lower()}%",)).fetchall()
        if hit:
            return hit[0]
    sys.exit(f"nothing is called {name}; try `graph term {name}`")


def reach(db):
    """How many pieces touch each term. Rare terms say more about two pieces than common ones."""
    return dict(db.execute("select concept, count(distinct node) from link group by concept"))


def impact_of(db, node, bench=None):
    """The best slot or use on each test character, leaving out those it cannot be used on."""
    rows = db.execute("select bench, own_damage, own_health, how, waits, unread, damage, health, place from impact where node = ? and side = 'on' and kind not in ('main', 'version') and own_damage > -99 and note != 'main skill lost'" + (" and bench = ?" if bench else "") + " order by own_damage + own_health desc", (node, bench) if bench else (node,)).fetchall()
    seen = set()
    return sorted((r for r in rows if not (r[0] in seen or seen.add(r[0]))), key=lambda r: -r[1])


def middle(values):
    s = sorted(values)
    return s[len(s) // 2] if s else 0


def spread(db, node, bench=None):
    rows = impact_of(db, node, bench)
    if not rows:
        return "not measured"
    d, h = [r[1] for r in rows], [r[2] for r in rows]
    if max(map(abs, d + h)) < 0.3:
        unread, assumes = db.execute("select unread, assumes from node where id = ?", (node,)).fetchone()
        if "leaves off" in (assumes or ""):
            return "PoB leaves it off until the build sets: " + assumes.split("sets it: ", 1)[-1]
        return "unknown: PoB cannot read all of it" if unread or any(r[5] for r in rows) else "no effect measured" + (", waits on " + rows[0][4] if rows[0][4] else "")
    return f"damage {middle(d):+.0f}% ({min(d):+.0f} to {max(d):+.0f}), health {middle(h):+.0f}% on {len(rows)} test character(s)"


def neighbours(db, node, limit=8):
    """Pieces joined to this one: what feeds it, what it feeds, what spends the same thing."""
    touch, mine = reach(db), collections.defaultdict(set)
    gem = db.execute("select kind from node where id = ?", (node,)).fetchone()[0] == "gem"
    for rel, c in db.execute("select distinct rel, concept from link where node = ?", (node,)):
        mine[rel].add(c)
    names = dict(db.execute("select id, name from concept"))
    out = []
    for title, rels, other in (("fed by", ("needs", "spends"), ("makes",)), ("feeds", ("makes",), ("needs", "spends")), ("rivals for", ("spends",), ("spends",))):
        for c in sorted({c for r in rels for c in mine[r]}, key=lambda c: (names[c] in BROAD, touch[c])):
            if touch[c] > 900 or names[c] in BROAD and len(out) > 5:
                continue
            marks = ",".join("?" * len(other))
            apart = "and n.kind != 'gem'" if gem and names[c] in PRIVATE else ""
            hits = db.execute(f"""select n.id, n.kind, n.name, max(abs(coalesce(i.own_damage, 0)) + abs(coalesce(i.own_health, 0))) as size from link l join node n on n.id = l.node
                left join impact i on i.node = n.id and i.side = 'on' and i.kind not in ('main', 'version') and i.own_damage > -99 and i.note != 'main skill lost' where l.concept = ? and l.rel in ({marks}) and n.id != ? and n.kind not in ('concept', 'small', 'modifier', 'monster', 'quest') {apart}
                group by n.kind, n.name order by size desc""", (c, *other, node)).fetchall()
            if hits:
                out.append((title, names[c], len(hits), hits[:limit]))
    return out


def ask(db, a):
    node, kind, name = pick(db, a.name)
    tell(db, a, node, kind, name)
    for other, in db.execute("select id from node where kind = ? and name = ? and id != ?", (kind, name, node)).fetchall() if kind in ("notable", "keystone", "ascendancy") else ():
        print("\n-- another piece of the same name --"); tell(db, a, other, kind, name)


def tell(db, a, node, kind, name):
    text, unread, assumes = db.execute("select text, unread, assumes from node where id = ?", (node,)).fetchone()
    print(f"{name} ({kind})" + (" partly UNREAD by PoB" if unread == "1" else "")); print("  " + text[:700])
    if unread and unread != "1":
        print("  PoB HAS NO RULE FOR: " + unread[:400])
    if assumes:
        print("  PoB SETTINGS: it " + assumes)
    about = {c for c, in db.execute("select distinct c.name from link l join concept c on c.id = l.concept where l.node = ? and l.rel in ('makes', 'spends', 'needs', 'blocks', 'lowers')", (node,))} | {name.lower()}
    for gap in sorted(about & set(GAPS)):
        print("  KNOWN GAP: " + GAPS[gap])
    print("== measured impact, added alone")
    rows = impact_of(db, node, a.bench)
    if not rows:
        print("no test character could use it" if db.execute("select 1 from impact where node = ?", (node,)).fetchone() else "not measured")
    if kind == "unique" and rows:
        print("(a unique is compared with an empty slot, a weapon with the rare. What moved, and the last column, are against the rare it replaced)")
    for bench, d, h, how, waits, bad, rd, rh, place in rows:
        still = abs(d) < 0.3 and abs(h) < 0.3 and not how
        print(f"{bench}\t" + ("unknown: PoB cannot read all of it" if still and (bad or unread) else f"damage {share(d)}\thealth {share(h)}\t{how[:160]}") + (f"\twaits on {waits}" if waits else "") + (f"\t{place}: damage {share(rd)}, health {share(rh)} instead of the rare" if kind == "unique" else ""))
    versions = db.execute("select bench, name, own_damage, own_health, how from impact where node = ? and kind = 'version' and own_damage > -99" + (" and bench = ?" if a.bench else "") + " group by bench, name having max(own_damage + own_health) order by bench, own_damage + own_health desc", (node, a.bench) if a.bench else (node,)).fetchall()
    if versions:
        print("== its versions, each with only that choice on it")
        for bench, mine in itertools.groupby(versions, key=lambda r: r[0]):
            mine = list(mine)
            if max(r[2] for r in mine) - min(r[2] for r in mine) < 0.3 and max(r[3] for r in mine) - min(r[3] for r in mine) < 0.3:
                print(f"{bench}\tall {len(mine)} the same: damage {share(mine[0][2])}, health {share(mine[0][3])}"); continue
            print(f"{bench}\t" + "; ".join(f"{n[len(name) + 2:-1]}: damage {share(d)}, health {share(h)}" for _, n, d, h, _ in mine[:4]) + (f"; {len(mine) - 4} more below these" if len(mine) > 4 else ""))
    print("== more together than apart")
    shown = {}
    for bench, x, y, xd, yd, d, extra in db.execute("""select bench, a_name, b_name, a_damage, b_damage, damage, extra from pair where (a = ? or b = ?) and abs(extra) >= 1""" + (" and bench = ?" if a.bench else "") + " order by extra desc", (node, node) + ((a.bench,) if a.bench else ())):
        other, od, md = (y, yd, xd) if x.lower() == name.lower() else (x, xd, yd)
        setting = other.endswith(SETTING)
        shown.setdefault((bench, setting or other, *(round(v, 1) for v in (md, od, d, extra))), []).append(other)
    for (bench, _, md, od, d, extra), others in list(shown.items())[:a.top]:
        print(f"{bench}\t{one_of(others)}\talone {share(md)} and {share(od)}, together {share(d)}: {extra:+.1f}% from the pairing")
    for title, term, count, hits in neighbours(db, node, a.top):
        print(f"== {title} {term}: {count} pieces"); print("; ".join(f"{n} ({k}{f', {s:.0f}%' if s >= 1 else ''})" for _, k, n, s in hits))


def term(db, a):
    hit = db.execute("select id, name, about from concept where name = ? or name = ?", (FORMS.get(a.name.lower(), a.name.lower()), a.name.lower() + "s")).fetchone() or db.execute("select c.id, c.name, c.about from concept c join link l on l.concept = c.id where c.name like ? group by c.id order by count(*) desc", (f"%{a.name.lower()}%",)).fetchone()
    if not hit:
        sys.exit("no term like " + a.name)
    print(hit[1]); print("  " + hit[2][:600])
    if hit[1] in GAPS:
        print("  KNOWN GAP: " + GAPS[hit[1]])
    if hit[1] in PRIVATE:
        print("  Every skill fills its own pool: a skill below feeds only itself.")
    if db.execute("select 1 from concept where name = ?", (hit[1] + " on you",)).fetchone():
        print(f"  Below is {hit[1]} on enemies. For your own, ask `graph term \"{hit[1]} on you\"`.")
    for rel in ("makes", "causes", "spends", "needs", "scales", "lowers", "blocks"):
        rows = db.execute("""select n.id, n.kind, n.name, max(l.how) from link l join node n on n.id = l.node where l.concept = ? and l.rel = ? and n.kind not in ('concept', 'small', 'modifier', 'monster') group by n.kind, n.name""", (hit[0], rel)).fetchall()
        rows = sorted(((max([abs(x[1]) + abs(x[2]) for x in impact_of(db, r[0], a.bench)] or [0]), r) for r in rows), key=lambda x: (-x[0], x[1][2]))
        print(f"== {rel} it: {len(rows)}")
        for size, (node, kind, name, how) in rows[:a.top]:
            print(f"{name}\t{kind}\t{spread(db, node, a.bench)}\t{how[:150]}")


SETTING = " (setting)"


def one_of(names):
    """Settings that do the same, such as Chilled and Chilled Ground, as one."""
    names = sorted(set(names), key=lambda n: (not n.startswith("Is the enemy"), len(n), n))
    return names[0] + (f", or {len(names) - 1} more settings that do the same" if len(names) > 1 else "")


def pairs(db, a):
    """The strongest pairings on each test character: first two pieces, then a piece and a state the build has to cause."""
    for bench, in db.execute("select name from bench" + (" where name = ?" if a.bench else ""), (a.bench,) if a.bench else ()).fetchall():
        hidden, lists = set(), ({}, {})
        for x, y, xd, yd, d, extra in db.execute("select a_name, b_name, a_damage, b_damage, damage, extra from pair where bench = ? and damage > 3 and extra >= 1 order by extra desc", (bench,)):
            # one strong piece would fill the list with its partners; `graph ask` shows them all
            if {x.lower(), y.lower()} & INFLATED:
                hidden.update(n for n in (x, y) if n.lower() in INFLATED); continue
            if y.endswith(SETTING):
                x, y, xd, yd = y, x, yd, xd
            state = x.endswith(SETTING)
            lists[state].setdefault((state or x, y, *(round(v, 1) for v in (xd, yd, d, extra))), []).append(x)
        for title, rows in zip((bench, bench + ", with a state the build has to cause"), lists):
            print("== " + title)
            uses, left = collections.Counter(), a.top
            for (_, y, xd, yd, d, extra), others in rows.items():
                x = one_of(others)
                if not left or max(uses[x], uses[y]) >= 2:
                    continue
                uses.update((x, y)); left -= 1
                print(f"{extra:+.1f}%\t{x} + {y}\talone {share(xd)} and {share(yd)}, together {share(d)}")
        if hidden:
            print("(left out, because PoB rates them too high: " + ", ".join(sorted(hidden)) + ". `graph ask` shows their pairs)")


def path(db, a):
    """The shortest chain of makes and needs from one piece to another."""
    (start, _, first), (goal, _, last) = pick(db, a.name), pick(db, a.to)
    touch, names = reach(db), dict(db.execute("select id, name from concept"))
    gems = {i for i, in db.execute("select id from node where kind = 'gem'")}
    makes, wants, title = collections.defaultdict(set), collections.defaultdict(set), dict(db.execute("select id, name from node"))
    for node, rel, c in db.execute("select distinct l.node, l.rel, l.concept from link l join node n on n.id = l.node where l.rel in ('makes', 'needs', 'spends') and n.kind not in ('concept', 'small', 'modifier', 'monster', 'quest', 'base')"):
        if touch[c] <= 250:
            (makes[node] if rel == "makes" else wants[c]).add(c if rel == "makes" else node)
    seen, line = {start: None}, collections.deque([start])
    while line and goal not in seen:
        node = line.popleft()
        for c in sorted(makes[node], key=lambda c: touch[c]):
            for other in sorted(wants[c]):
                if other not in seen and not (names[c] in PRIVATE and node in gems and other in gems):
                    seen[other] = (node, c); line.append(other)
    if goal not in seen:
        sys.exit(f"no chain of makes and needs leads from {first} to {last}")
    steps, at = [], goal
    while seen[at]:
        before, c = seen[at]; steps.append(f"{title[before]} makes {names[c]}, which {title[at]} uses"); at = before
    print("\n".join(reversed(steps)))


def view(db, a):
    """One page to walk the graph by eye: search, click, filter. It holds its own data and needs no network."""
    keep = "kind not in ('concept', 'monster', 'small', 'modifier', 'quest')"
    nodes = {r[0]: [r[1], r[2], r[3][:900], r[4], r[5], r[6]] for r in db.execute(f"select id, kind, name, text, unread, place, assumes from node where {keep}")}
    links = [r for r in db.execute("select distinct node, rel, concept from link where rel not in ('mentions', 'causes')") if r[0] in nodes]
    used = {c for _, _, c in links}
    terms = {i: [n, about[:700], GAPS.get(n, "")] for i, n, about in db.execute("select id, name, about from concept") if i in used}
    top = {}
    for r in db.execute("select node, bench, round(own_damage, 1), round(own_health, 1), substr(how, 1, 140), waits, max(own_damage + own_health) from impact where side = 'on' and kind not in ('main', 'version') and node is not null and own_damage > -99 and note != 'main skill lost' group by node, bench"):
        if r[0] in nodes:
            top[r[0], r[1]] = r[:6]
    data = dict(private=sorted(PRIVATE), broad=sorted(BROAD), nodes=nodes, terms=terms, links=links, impact=list(top.values()), start=a.name or "Frenzy Charge", meta=dict(db.execute("select key, value from meta")),
                benches=db.execute("select name, skill from bench order by name").fetchall(),
                pairs=db.execute("select bench, a, b, a_name, b_name, round(a_damage, 1), round(b_damage, 1), round(damage, 1), round(extra, 1) from pair where extra >= 1 and damage > 1").fetchall())
    page = open(os.path.join(HERE, "graph.html"), encoding="utf8").read()
    # "<" cannot end the script early when it is written as an escape
    out = a.out or "poe2-graph.html"
    open(out, "w", encoding="utf8").write(page.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")))
    print(f"{out}: {os.path.getsize(out) / 1e6:.1f} MB, {len(nodes)} pieces, {len(terms)} terms")


def check(db, a):
    """One whole build against the graph: joints with one side missing, and the settings its numbers hang on."""
    base, rows, _ = rows_from(many(jobs_for(a.build, a.state, "off", ["item", "line", "ascendancy", "keystone", "notable", "support", "skill"]) + jobs_for(a.build, a.state, "on", ["config"])))
    words_of = Concepts(db, [])
    names, about = dict(db.execute("select id, name from concept")), dict(db.execute("select name, about from concept"))
    makes, wants = collections.defaultdict(set), collections.defaultdict(set)
    terms = set(TERMS) | {n for n, text in about.items() if text}

    everyday = {"recently", "presence", "chain", "intelligence", "strength", "dexterity", "spirit", "detonation time", "equipped", "efficiency", "projectile", "stun", "stuns", "heavy stun"}        # every hit builds up stun

    def take(piece, links):
        for rel, term, how in links:
            if term in terms and term not in BROAD and term not in everyday:
                if rel in ("makes", "causes"):
                    makes[term].add(piece + (f" ({how})" if rel == "causes" else ""))
                elif rel == "spends" or rel == "needs" and re.search(r"\b(?:per|while|if|against|when|requires?|have|reads)\b", how):
                    wants[term].add(piece)

    pieces = {(k, n.lower(), n) for k, n in [("gem", base[2])] + [(("unique" if r.kind == "item" else "gem" if r.kind == "skill" else r.kind), r.name.split(",")[0]) for r in rows if r.side == "off" and r.kind != "line"]}
    for kind, low, name in sorted(pieces):
        hit = db.execute("select id from node where kind = ? and lower(name) = ?", (kind, low)).fetchone()
        if hit:
            take(name, [(rel, names[c], how) for rel, c, how in db.execute("select rel, concept, how from link where node = ?", hit)])
    for r in rows:
        if r.side == "off" and r.kind == "line":
            take(f"{r.place}: {r.name}", [(rel, words_of.fold(term), clause) for rel, term, clause in words_of.read(r.name)])
    for whole, parts in ANY.items():
        for part in parts:
            makes[whole] |= makes.get(part, set())
            if whole in wants and part in makes:
                wants[part] |= wants[whole]
    makes = {t: s for t, s in makes.items() if s}
    show_set = lambda s: "; ".join(sorted(s)[:4]) + (f"; and {len(s) - 4} more" if len(s) > 4 else "")
    print(f"{base[2]}: damage {base[0]:,.0f}, effective health {base[1]:,.0f}")
    print("== needed, and nothing in the build makes it (an enemy, the map or you may: say which)")
    for t in sorted(set(wants) - set(makes)):
        print(f"{t}\t{show_set(wants[t])}")
    print("== made, and nothing in the build uses it")
    for t in sorted((set(makes) - set(wants)) & STOCK):
        print(f"{t}\t{show_set(makes[t])}")
    print("== joined")
    for t in sorted(set(makes) & set(wants)):
        print(f"{t}\tmade by {show_set(makes[t])}\tused by {show_set(wants[t])}")
    settings = sorted((r for r in rows if r.side == "on" and max(r.dps, r.ehp) >= 1), key=lambda r: -abs(r.dps) - abs(r.ehp))
    print("== settings that are off and would move the numbers: turn one on only with a source")
    lines = {}
    for r in settings:
        found = {words_of.fold(w) for _, w, _ in words_of.read(r.text.title())}
        source = set().union(*(makes[t] for t in found if t in makes)) if found else set()
        lines.setdefault((not source, "SOURCE: " + show_set(source) if source else "no source found in the build", share(r.dps), share(r.ehp)), []).append((label(r), r.name))
    for (_, source, d, h), same in sorted(lines.items(), key=lambda x: x[0][0]):        # the ones the build can cause come first
        first = one_of([n for n, _ in same])
        print(f"{d}\t{h}\t{next(k for n, k in same if first.startswith(n))}\t{first}\t{source}")
    print("A setting uses Path of Building's standard strength. A weak shock or a short buff is worth less.")


def gephi(db, a):
    """The whole graph as a GEXF file, for Gephi and other graph programs. Colour, size and filter there by kind, damage, health or helps."""
    import xml.etree.ElementTree as ET
    root = ET.Element("gexf", xmlns="http://gexf.net/1.3", version="1.3")
    body = ET.SubElement(root, "graph", defaultedgetype="directed")
    fields = [("kind", "string"), ("damage", "double"), ("health", "double"), ("helps", "integer")]
    for side, names in (("node", fields), ("edge", [("relation", "string")])):
        box = ET.SubElement(body, "attributes", {"class": side})
        for i, (name, kind) in enumerate(names):
            ET.SubElement(box, "attribute", id=str(i), title=name, type=kind)
    nodes, edges = ET.SubElement(body, "nodes"), ET.SubElement(body, "edges")
    # characters XML cannot hold are dropped
    safe = lambda s: re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd]", "", str(s))

    def add(box, tag, values, **more):
        at = ET.SubElement(ET.SubElement(box, tag, {k: safe(v) for k, v in more.items()}), "attvalues")
        for i, v in enumerate(values):
            if v is not None:
                ET.SubElement(at, "attvalue", {"for": str(i), "value": safe(v)})

    kept = set()
    for i, kind, name in db.execute("select id, kind, name from node where kind not in ('concept', 'monster', 'quest')").fetchall():
        rows = impact_of(db, i, a.bench)
        add(nodes, "node", [kind, round(middle([r[1] for r in rows]), 1) if rows else None, round(middle([r[2] for r in rows]), 1) if rows else None, sum(max(r[1], r[2]) > 1 for r in rows) if rows else None], id=f"n{i}", label=name)
        kept.add(i)
    for i, name in db.execute("select id, name from concept where id in (select concept from link where rel != 'mentions')").fetchall():
        add(nodes, "node", ["term"], id=f"t{i}", label=name)
    count = 0
    for node, rel, c in db.execute("select distinct node, rel, concept from link where rel != 'mentions'").fetchall():
        if node in kept:
            ends = (f"n{node}", f"t{c}") if rel in ("makes", "scales", "blocks") else (f"t{c}", f"n{node}")
            add(edges, "edge", [rel], id=count, source=ends[0], target=ends[1], weight=1); count += 1
    for x, y, extra in db.execute("select a, b, max(extra) from pair where extra >= 3 and a is not null and b is not null and a != b group by a, b").fetchall():
        add(edges, "edge", ["pair"], id=count, source=f"n{x}", target=f"n{y}", weight=round(1 + min(extra, 300) / 10, 2)); count += 1
    out = a.out or "poe2-graph.gexf"
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)
    print(f"{out}: {os.path.getsize(out) / 1e6:.1f} MB, {len(kept)} pieces, {count} links")


QUESTIONS = {"ask": ask, "term": term, "pairs": pairs, "path": path, "check": check, "view": view, "export": gephi}


def main(argv=None, lab=None, work=None):
    p = argparse.ArgumentParser(prog="graph", description="What affects what in Path of Exile 2, and by how much.")
    if not lab:
        p.add_argument("--lab", required=True, help="the scripts folder of poe2-build-lab")
    s = p.add_subparsers(dest="what", required=True)

    def add(name, text, *flags):
        c = s.add_parser(name, help=text, description=text)
        c.add_argument("--db", help="another graph file")
        if "name" in flags:
            c.add_argument("name", nargs="+")
        if "bench" in flags:
            c.add_argument("--bench", help="one test character")
        if "top" in flags:
            c.add_argument("--top", type=int, default=8)
        if "out" in flags:
            c.add_argument("-o", "--out")
        return c

    c = add("build", "measure everything and write the graph, about three minutes")
    c.add_argument("--bench", help="only these test characters, comma separated, or `none` for links without numbers")
    c.add_argument("-b", "--build", help="also measure this character, as `mine`"); c.add_argument("-s", "--state")
    add("ask", "one piece: its impact, its best partners, what feeds it and what it feeds", "name", "bench", "top")
    add("term", "one game term, such as Rage: what makes, causes, spends, needs or blocks it", "name", "bench", "top")
    add("pairs", "pieces that do more together than apart", "bench", "top")
    add("path", "the chain of makes and needs from one piece to another", "name").add_argument("--to", required=True, nargs="+")
    c = add("check", "a whole build: joints with one side missing, and settings that are off although the build can cause them")
    c.add_argument("-b", "--build", required=True); c.add_argument("-s", "--state")
    s.add_parser("guide", help="how to read the answers, and where they are weak")
    add("view", "write a page to search, click and fly through", "out").add_argument("name", nargs="*", help="the piece or term to open on")
    add("export", "write a GEXF file for Gephi and similar programs", "bench", "out")
    a = p.parse_args(argv)
    for k in {"name", "to"} & set(vars(a)):
        setattr(a, k, " ".join(getattr(a, k)))        # a name of several words works without quotes too
    if a.what == "guide":
        return print(open(os.path.join(HERE, "docs", "reading.md"), encoding="utf8").read())
    use(lab or a.lab)
    work = work or os.environ.get("POE2_LAB_DIR") or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share"), "poe2-build-lab")
    a.db = a.db or os.path.join(work, "graph.db")
    if a.what == "build":
        return build(a, work)
    if not os.path.exists(a.db):
        sys.exit("No graph yet. Run `graph build` first; it takes about three minutes.")
    QUESTIONS[a.what](sqlite3.connect(a.db), a)


if __name__ == "__main__":
    main()
