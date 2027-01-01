"""How game wording is read: python tests/test_reading.py (no engine needed, a second). Each row is a sentence and the link it must give."""
import os, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import graph

CASES = [
    ("Consume Fully Broken Armour on targets to fire a nova", "spends", "armour break"),
    ("Hitting an enemy with Fully Broken Armour applies Sundered Armour", "needs", "armour break"),
    ("Break Armour equal to (2-4)% of Physical Damage dealt", "makes", "armour break"),
    ("Fully Breaking Armour with Supported Skills causes affected targets to take more damage", "needs", "armour break"),
    ("Supported Skills cannot Break Armour", "blocks", "armour break"),
    ("Cannot Support Skills that Consume Broken Armour", "mentions", "armour break"),
    ("+(20-30)% to Cold Resistance", "makes", "cold resistance"),
    ("+(35-50)% to Fire and Cold Resistances", "makes", "cold resistances"),
    ("+(40-60) to maximum Energy Shield", "makes", "energy shield"),
    ("Aura grants +328 to Total Maximum Energy Shield", "makes", "energy shield"),
    ("+1 to Maximum Power Charges", "scales", "power charge"),
    ("Deals 425 to 638 Physical Damage", "makes", "physical damage"),
    ("Gain 10% of Physical Damage as Extra Cold Damage", "needs", "physical damage"),
    ("Gain 10% of Physical Damage as Extra Cold Damage", "makes", "cold damage"),
    ("40% increased Critical Damage Bonus if you've gained a Power Charge Recently", "needs", "power charge"),
    ("(30-50)% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge", "needs", "frenzy charge"),
    ("(30-50)% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge", "makes", "frenzy charge"),
    ("Allies in your Presence Regenerate 5 Rage per second if you have gained Rage Recently", "makes", "rage"),
    ("Allies in your Presence Regenerate 5 Rage per second if you have gained Rage Recently", "needs", "rage"),
    ("Allies in your Presence Regenerate 5 Rage per second", "needs", "presence"),
    ("100% more Damage if a Power Charge was Consumed", "needs", "power charge"),
    ("3% increased Attack damage per Glory consumed for 6 seconds", "needs", "glory"),
    ("Consumes a Power Charge on use", "spends", "power charge"),
    ("Spells which do not already consume Power Charges consume a Power Charge if able to deal 40% more Damage", "spends", "power charge"),
    ("20% chance to not remove Frenzy Charges", "blocks", "frenzy charge"),
    ("Supports Skills which generate Power Charges", "needs", "power charge"),
    ("Supports any Skill that Hits, causing it to inflict Exposure when it inflicts Ignite", "makes", "exposure"),
    ("Supports any Skill that Hits, causing it to inflict Exposure when it inflicts Ignite", "needs", "ignite"),
    ("Generating a Frenzy Charge with Supported Skills provides a Buff", "needs", "frenzy charge"),
    ("20% increased Life Recovery from Flasks", None, "flasks makes"),
    ("Immune to Freeze", "blocks", "freeze on you"),
    ("Used when you become Frozen", "needs", "freeze on you"),
    ("30% increased Damage while Ignited", "needs", "ignite on you"),
    ("50% more Damage against Ignited Enemies", "needs", "ignite"),
    ("10% chance to Wither on Hit for 4 seconds", "makes", "withered"),
    ("20% increased chance to Shock", "scales", "shock"),
    ("Banner Skills have 15% increased Aura Magnitudes", "needs", "banner skills"),
    ("Your placed Banners periodically thrust Earthen protrusions from the ground", "needs", "banner skills"),
    ("Minions deal 10% increased Damage", "needs", "minions"),
    ("Grants Skill: Level (1-20) Spear Throw", None, "spears makes"),
    ("Grants Skill: Parry", "makes", "parried"),
    ("Grants Skill: Level 18 Withering Presence", "makes", "withered"),
    ("Grants up to your maximum Rage on use", "makes", "rage"),
    ("-- Defiance Banner", None, "banner skills needs"),
    ("20% reduced Rage cost", "lowers", "rage"),
    ("Gain Power Charges instead of Frenzy Charges", "needs", "frenzy charge"),
    ("Gain 5 Rage on Melee Hit", "makes", "rage"),
    ("No Inherent loss of Rage", "blocks", "rage"),
    ("Remove Ignite on you when you use a Mana Flask", "blocks", "ignite on you"),
    ("Causes Enemies to Explode, for 10% of their Life as Physical Damage", "makes", "physical damage"),
    ("37 to 709 base Physical Damage", "makes", "physical damage"),
    ("Skills have +5 to Rage cost", "spends", "rage"),
    ("This Skill cannot cause Meta Skills to generate Rage", "blocks", "rage"),
    ("A random Skill generates 50% of its maximum Glory when your Marks Activate", "makes", "glory"),
    ("Lose 3% of maximum Life and Energy Shield when you use a Chaos Skill", "spends", "energy shield"),
    ("Gain (4-6)% of maximum Mana as Extra maximum Energy Shield", "makes", "energy shield"),
    ("Creates a Swarm of Withering Bloatflies every few seconds", "makes", "withered"),
    ("Supported Minions deal more damage, but cost significantly more Rage", "spends", "rage"),
    ("Grants Skill: Life Remnants", "makes", "remnants"),
    ("30% increased Damage (version: Energy Shield)", None, "energy shield mentions"),
    ("Requires 100 Glory to use", "spends", "glory"),
]
db = sqlite3.connect(":memory:"); db.executescript(graph.SCHEMA)
terms = "Rage Glory Flasks Spears Shields Presence Exposure Ignite Freeze Shock Withered Minions Parried Remnants".split() + ["Cold Resistance", "Fire Resistance", "Energy Shield", "Physical Damage", "Cold Damage", "Banner Skills", "Armour Break"]
words = graph.Concepts(db, [dict(kind="concept", name=t, text="a game term") for t in terms])
failed = 0
for text, rel, term in CASES:
    found = {(r, words.fold(c)) for r, c, _ in words.read(text)}
    ok = (rel, words.fold(term)) in found if rel else (term.split(" ")[-1], words.fold(" ".join(term.split(" ")[:-1]))) not in found
    if not ok:
        failed += 1
        print("FAIL ", text, "| wanted", rel, term, "| read", sorted(found))
print(f"{failed} failed" if failed else f"everything agrees ({len(CASES)} sentences)")
sys.exit(bool(failed))
