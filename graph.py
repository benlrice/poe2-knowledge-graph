"""A knowledge graph of Path of Exile 2: what each piece makes, spends, needs and affects.

Runs on the build lab of github.com/benlrice/poe2-skills, which brings the Path of Building engine:

  python skills/poe2-build-lab/scripts/pob.py graph --help      from the skills, which fetch this project themselves
  python graph.py --lab PATH/TO/poe2-build-lab/scripts --help   from a copy of this project

The graph is built on your computer from Path of Building's data, in under a minute, and is not part of this project.
"""
import argparse, collections, itertools, json, os, re, sqlite3, sys, time

VERSION = "0.5.1"
NEEDS_API = 1
HERE = os.path.dirname(os.path.abspath(__file__))


def use(lab):
    """Take the engine from a build lab: its switchboard runs the engine."""
    sys.path.insert(0, os.path.abspath(lab))
    try:
        import switchboard
    except ImportError:
        sys.exit(f"{lab} is not the scripts folder of poe2-build-lab, or it is older than 1.0.1-17.")
    if switchboard.API != NEEDS_API:
        sys.exit(f"This graph needs switchboard version {NEEDS_API} and the lab has {switchboard.API}. Update the older of the two.")
    for name in ("LUA", "jobs_for", "many", "rows_from", "run", "share"):
        globals()[name] = getattr(switchboard, name)


# ------------------------------------------------------------------ the graph
SCHEMA = """
create table node(id integer primary key, kind text, name text, place text, text text, unread text, level text, assumes text);
create table concept(id integer primary key, name text unique, about text);
create table link(node int, rel text, concept int, how text, source text);   -- rel: makes, causes, spends, needs, scales, lowers, blocks, mentions. source: text, engine, stat, tag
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
SKIP = {"skill data", "can perform skill while moving", "skill movement speed", "enemy modifier", "minion modifier", "extra skill mod", "extra aura effect", "melee weapon range", "unarmed range", "show average damage", "dps multiplier", "ally modifier", "granted passive", "extra skill", "jewel func", "jewel data", "extra aura", "gem property", "weapon data", "local effect", "all", "deal no damage", "keystone", "from nothing keystones", "explode mod", "{hand}attack"}
# the engine's short names in the game's words, so that both give one term
LONG = [(r"^(physical|fire|cold|lightning|chaos) (?:min|max)$", r"\1 damage"), (r"\bresist\b", "resistance"), (r"\bregen\b", "regeneration"), (r"^crit multiplier$", "critical damage bonus"), (r"^crit chance$", "critical hit chance"), (r"^(.*resistance) max$", r"maximum \1"), (r"^damage gain as (\w+)$", r"extra \1 damage"), (r"^loot rarity$", "item rarity")]
# Path of Building reads these wrongly or only in part (references/blind-spots.md), so their numbers need a warning of their own
GAPS = {"impale": "PoB fixes Impale chance at 0, so anything that impales or extracts is worth more than it shows", "dark whispers": "PoB leaves out the curse magnitude from Dark Whispers", "squire": "PoB does not calculate the Squire",
        "subjugation": "PoB caps its exposure at 80%; the game stops at 50%", "coal stoker": "PoB skips \"all Elemental Resistances\" lines for it", "combo": "PoB needs Combo set by hand", "remnants": "PoB does not price remnants", "trigger": "PoB often cannot know how often a trigger fires", "glory": "PoB does not know how fast Glory builds",
        "barrage": "PoB gives every attack the repeats; its cooldown allows about one in five at best", "pounce": "PoB counts every minion you could have as standing by the marked enemy", "mana tempest": "PoB keeps the storm up all the time",
        "mana battery": "PoB keeps the storm up all the time; it starts with a Mana Flask and lasts 8 seconds", "zerphi's infamy": "PoB boosts every use; each one needs 50 Glory, which is 1,000 Life spent on other skills"}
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
    name = re.sub(r"\s+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|_", " ", name)).strip().lower()
    for short, long in LONG:
        name = re.sub(short, long, name)
    return name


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
        if name in SUFFER and MINE.search(before) and re.search(r"(?:ed|en|ing)$", m[1]) and not (m[1].endswith("ing") and re.match(r"\s+(?:an?|the|(?:on )?targets?|enem\w+)\b", after)):
            return "needs mine"
        if name in SUFFER and re.match(r"(?:, [A-Z]\w+| and [A-Z]\w+)* on you\b", after) and re.search(r"\bremoves? (?:all |an? )?$", before, re.I):
            return "blocks mine"
        if name in SUFFER and re.search(r"\bto be inflicted with $", before):
            return "needs mine"
        if re.search(r"\bloss of $", before):
            return "blocks"         # "No Inherent loss of Rage"
        if not re.match(r"\s+costs?\b", after):
            if LOST.search(before) and re.search(r"\bto\b", after) or TURNED.match(after):
                return "spends"
            if INTO.search(before):
                return "mentions" if re.search(r"\bRequirements to $", before) else "makes"
        if re.search(r"\b(?:cannot|does not|doesn't) contribute to (?:the )?$", before, re.I):
            return "blocks"
        if re.search(r"\bcalculated from\b[^,;]*$", before):
            return "needs"          # "Chance to Poison is calculated from your base chance to inflict Bleeding"
        if name in SUFFER and re.search(r"\bimmediately $", before) and m[1].endswith("ing"):
            return "makes"
        if re.search(r"\b[Aa]pply to (?:your )?$", before):
            return "needs"          # "All bonuses apply to your Minions"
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
        if name != "efficiency" and re.search(r"\bcosts? (?:significantly )?(?:more )?$", before, re.I):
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
        if near.group().lower() == "maximum" and re.search(r"\b(?:reduced|less) $", before[:near.start()]):
            return "lowers"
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
    db.executescript("create index l1 on link(node); create index l2 on link(concept, rel); create index n1 on node(name);")
    return index


def label(r):
    """A setting by the words Path of Building shows for it."""
    return re.sub(r"\s*:?\s*$", "", r.text) + " (setting)" if r.kind == "config" and r.text else re.sub(r"#\d+$", "", r.name)


def build(a, work):
    started = time.time()
    ents = entities(run(os.path.join(HERE, "entities.lua"), os.path.join(LUA, "blank.xml"), None))
    part = a.db + ".part"
    if os.path.exists(part):
        os.remove(part)
    db = sqlite3.connect(part)
    store(db, ents)
    db.commit()
    print(f"{len(ents)} pieces, {db.execute('select count(*) from link').fetchone()[0]} links", flush=True)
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
    hit = db.execute("select id, kind, name from node where kind in ('ascendancy', 'notable') and ' ; ' || lower(text) || ' ; ' like ?", (f"% ; {name.lower()} ; %",)).fetchone()
    if hit:         # one option of a node that offers a choice, such as Far Shot
        return hit
    sys.exit(f"nothing is called {name}; try `graph term {name}`")


def reach(db):
    """How many pieces touch each term. Rare terms say more about two pieces than common ones."""
    return dict(db.execute("select concept, count(distinct node) from link group by concept"))


def joined(db, node):
    """Everything a maker and a user of one term tie to this piece: {other: [(its part, term)]}. Terms half the game touches say nothing about a pair."""
    touch, names = reach(db), dict(db.execute("select id, name from concept"))
    gem = db.execute("select kind from node where id = ?", (node,)).fetchone()[0] == "gem"
    ties = collections.defaultdict(set)
    for rel, c in db.execute("select distinct rel, concept from link where node = ? and rel in ('makes', 'needs', 'spends')", (node,)).fetchall():
        if touch[c] > 900:
            continue
        apart = "and n.kind != 'gem'" if gem and names[c] in PRIVATE else ""        # every skill fills its own pool
        for side, others in (("feeds it", ("makes",)),) if rel != "makes" else (("is fed by it", ("needs", "spends")),):
            marks = ",".join("?" * len(others))
            for other, in db.execute(f"select distinct l.node from link l join node n on n.id = l.node where l.concept = ? and l.rel in ({marks}) and n.id != ? and n.kind not in ({ASIDE}) {apart}", (c, *others, node)):
                ties[other].add((side, c))
    return ties, touch, names


ASIDE = "'concept', 'small', 'modifier', 'monster', 'quest'"


def partners(db, node, limit):
    """The pieces with the most, and the rarest, terms in common: one makes what the other uses."""
    ties, touch, names = joined(db, node)
    worth = lambda t: sum((0.1 if names[c] in BROAD else 1) / touch[c] ** 0.5 for _, c in t)
    about = {i: (kind, name) for i, kind, name in db.execute("select id, kind, name from node")}
    best, seen = [], set()
    for other, t in sorted(ties.items(), key=lambda x: (-worth(x[1]), about[x[0]][1])):
        kind, name = about[other]
        plain = re.sub(r" [IVX]+$", "", name)        # one row for the tiers of a support
        if plain in seen or all(names[c] in BROAD for _, c in t):
            continue
        seen.add(plain); best.append((name, kind, sorted((side, names[c]) for side, c in t)))
    return best[:limit], len(best)


def neighbours(db, node, limit):
    """Pieces around each term of this one: what feeds it, what it feeds, what spends the same thing. Pieces about little else come first."""
    touch, names, mine = reach(db), dict(db.execute("select id, name from concept")), collections.defaultdict(set)
    gem = db.execute("select kind from node where id = ?", (node,)).fetchone()[0] == "gem"
    for rel, c in db.execute("select distinct rel, concept from link where node = ?", (node,)):
        mine[rel].add(c)
    out = []
    for title, rels, other in (("fed by", ("needs", "spends"), ("makes",)), ("feeds", ("makes",), ("needs", "spends")), ("rivals for", ("spends",), ("spends",))):
        for c in sorted({c for r in rels for c in mine[r]}, key=lambda c: (names[c] in BROAD, touch[c])):
            if touch[c] > 900 or names[c] in BROAD and len(out) > 5:
                continue
            marks = ",".join("?" * len(other))
            apart = "and n.kind != 'gem'" if gem and names[c] in PRIVATE else ""
            hits = db.execute(f"""select n.kind, n.name, (select count(distinct concept) from link where node = n.id) as width from link l join node n on n.id = l.node
                where l.concept = ? and l.rel in ({marks}) and n.id != ? and n.kind not in ({ASIDE}) {apart} group by n.kind, n.name order by width, n.name""", (c, *other, node)).fetchall()
            if hits:
                out.append((title, names[c], len(hits), hits[:limit]))
    return out


RELS = ("makes", "causes", "spends", "needs", "scales", "lowers", "blocks")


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
    print("== what it does")
    done = collections.defaultdict(set)
    for rel, c in db.execute("select distinct l.rel, c.name from link l join concept c on c.id = l.concept where l.node = ? and l.rel != 'mentions'", (node,)):
        done[rel].add(c)
    for rel in filter(done.get, RELS):
        print(f"{rel}\t{'; '.join(sorted(done[rel]))}")
    if not done:
        print("no term found in its text: read it")
    best, total = partners(db, node, a.top)
    print(f"== closest partners, by what one makes and the other uses: {total}")
    for other, k, ties in best:
        print(f"{other}\t{k}\t" + "; ".join(f"{side}: {', '.join(t for _, t in group)}" for side, group in itertools.groupby(ties, key=lambda x: x[0])))
    for title, term, count, hits in neighbours(db, node, a.top):
        print(f"== {title} {term}: {count} pieces"); print("; ".join(f"{n} ({k})" for k, n, _ in hits))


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
    for rel in RELS:
        rows = db.execute("""select n.kind, n.name, max(l.how), (select count(distinct concept) from link where node = n.id) as width from link l join node n on n.id = l.node where l.concept = ? and l.rel = ? and n.kind not in ('concept', 'small', 'modifier', 'monster') group by n.kind, n.name order by width, n.name""", (hit[0], rel)).fetchall()        # pieces about little else come first
        print(f"== {rel} it: {len(rows)}")
        for kind, name, how, _ in rows[:a.top]:
            print(f"{name}\t{kind}\t{how[:150]}")
        if len(rows) > a.top:
            print(f"and {len(rows) - a.top} more: --top {len(rows)} shows them all")


def one_of(names):
    """Settings that do the same, such as Chilled and Chilled Ground, as one."""
    names = sorted(set(names), key=lambda n: (not n.startswith("Is the enemy"), len(n), n))
    return names[0] + (f", or {len(names) - 1} more settings that do the same" if len(names) > 1 else "")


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
    data = dict(private=sorted(PRIVATE), broad=sorted(BROAD), nodes=nodes, terms=terms, links=links, start=a.name or "Frenzy Charge", meta=dict(db.execute("select key, value from meta")))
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
    """The whole graph as a GEXF file, for Gephi and other graph programs. Colour and filter there by kind."""
    import xml.etree.ElementTree as ET
    root = ET.Element("gexf", xmlns="http://gexf.net/1.3", version="1.3")
    body = ET.SubElement(root, "graph", defaultedgetype="directed")
    for side, names in (("node", [("kind", "string")]), ("edge", [("relation", "string")])):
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
        add(nodes, "node", [kind], id=f"n{i}", label=name)
        kept.add(i)
    for i, name in db.execute("select id, name from concept where id in (select concept from link where rel != 'mentions')").fetchall():
        add(nodes, "node", ["term"], id=f"t{i}", label=name)
    count = 0
    for node, rel, c in db.execute("select distinct node, rel, concept from link where rel != 'mentions'").fetchall():
        if node in kept:
            ends = (f"n{node}", f"t{c}") if rel in ("makes", "scales", "blocks") else (f"t{c}", f"n{node}")
            add(edges, "edge", [rel], id=count, source=ends[0], target=ends[1], weight=1); count += 1
    out = a.out or "poe2-graph.gexf"
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)
    print(f"{out}: {os.path.getsize(out) / 1e6:.1f} MB, {len(kept)} pieces, {count} links")


QUESTIONS = {"ask": ask, "term": term, "path": path, "check": check, "view": view, "export": gephi}


def main(argv=None, lab=None, work=None):
    p = argparse.ArgumentParser(prog="graph", description="What affects what in Path of Exile 2, and how.")
    if not lab:
        p.add_argument("--lab", required=True, help="the scripts folder of poe2-build-lab")
    s = p.add_subparsers(dest="what", required=True)

    def add(name, text, *flags):
        c = s.add_parser(name, help=text, description=text)
        c.add_argument("--db", help="another graph file")
        if "name" in flags:
            c.add_argument("name", nargs="+")
        if "top" in flags:
            c.add_argument("--top", type=int, default=8)
        if "out" in flags:
            c.add_argument("-o", "--out")
        return c

    add("build", "read the whole game and write the graph, under a minute")
    add("ask", "one piece: what it does, its closest partners, what feeds it and what it feeds", "name", "top")
    add("term", "one game term, such as Rage: what makes, causes, spends, needs or blocks it", "name", "top")
    add("path", "the chain of makes and needs from one piece to another", "name").add_argument("--to", required=True, nargs="+")
    c = add("check", "a whole build: joints with one side missing, and settings that are off although the build can cause them")
    c.add_argument("-b", "--build", required=True); c.add_argument("-s", "--state")
    s.add_parser("guide", help="how to read the answers, and where they are weak")
    add("view", "write a page to search, click and fly through", "out").add_argument("name", nargs="*", help="the piece or term to open on")
    add("export", "write a GEXF file for Gephi and similar programs", "out")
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
        sys.exit("No graph yet. Run `graph build` first; it takes under a minute.")
    QUESTIONS[a.what](sqlite3.connect(a.db), a)


if __name__ == "__main__":
    main()
