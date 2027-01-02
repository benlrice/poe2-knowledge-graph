# Changelog

## 0.5.1

- **Readings fixed**: "does not Contribute to Shock Chance" blocks shock instead of making it, "calculated from your base chance to" needs it, "immediately Freezing enemies" makes freeze, and "be inflicted with Bleeding" is about you.
- **`graph ask`** finds a node by the name of one of its choices, such as Far Shot.

## 0.5.0

The test characters are gone. The graph says what a piece affects and how; how much is a question for a real build, which the lab answers with `toggle`.

- **Removed**: the eleven test characters, every percentage, `graph pairs`, the `--bench` option, and `-b` and `-s` on `graph build`.
- **`graph ask`** starts with what the piece makes, causes, spends, needs, scales, lowers and blocks, then its closest partners: pieces where one makes what the other uses, rarer terms first.
- **`graph term`** puts pieces that are about little else first, and says how many more there are.
- **The page** shows the same two lists, and the 3D map is drawn from links alone.
- **Plain names**: what the engine calls `crit multiplier` or `cold resist` is now critical damage bonus or cold resistance, one term with the game's own. Names that only mean something inside the engine are gone.
- **Readings fixed**: cost efficiency is no longer something spent, "reduced maximum X" lowers X, "apply to X" needs X rather than making it, and "when Freezing a target" is not about you being frozen. A random sample of 130 links had about 4 wrong before these fixes.
- **Much faster**: building takes about 10 seconds where it took seven minutes, and the file is a quarter of the size.

## 0.4.0

Another round of questions: a random sample of 130 links had about 9 wrong. Each kind of mistake now has a test sentence.

- **Conversions**: what is converted is spent, not made. Eldritch Battery no longer "feeds" energy shield, and a skill that turns physical damage into lightning says so.
- **Set to zero** counts as `lowers`: Blood Magic no longer makes mana, and Chaos Inoculation no longer makes life.
- **Names that look like terms** are left alone: Spirit of the Owl, Body Armour, Attribute Requirements.
- **"On you"** is recognised after a duration or effect, as in "reduced Duration of Curses on you".
- **"Grants 10% increased X"** scales X, and "Skills which create X" need it, rather than making it.
- **Elemental Equilibrium** now needs the infusion it changes, so `graph path "Frost Bomb" --to Comet` goes through it.
- **Grand Spectrum** shows all three jewels. Only the Ruby was there.
- **`graph pairs`** lists pairs of pieces apart from a piece and a state to cause, and settings that do the same are one row.
- **`graph check`** puts settings with a source first and no longer asks what makes "equipped" or "projectile".
- **Two notables of one name** (Devastation, Strike True) keep their own numbers, and `graph ask` shows both.
- **Names of several words** work without quotes.

## 0.3.0

The findings of the 0.2.0 check that were still open.

- **New, versions of a unique**: 27 uniques drop in one of several versions, such as Morior Invictus with Spirit or with Life. Their text lists every version's lines, and `graph ask` shows what each version of a wearable one is worth. Uniques with more than 100 versions only give the number.
- **`graph pairs`** leaves out Barrage, Pounce, Mana Tempest, Mana Battery and Zerphi's Infamy, which Path of Building rates too high, and says so.
- **Warnings** for Mana Battery and Zerphi's Infamy.
- **Links**: amulets that grant one of many skills, sentences split over two lines, "generates 50% of its maximum Glory", "maximum Life and Energy Shield" and "cost more Spirit" are read.

## 0.2.0

An independent check read 238 links against the game text and found about one in five wrong. The kinds of mistake it named are fixed and tested sentence by sentence. Reading is still done by rules, so some links will be wrong: read the quoted line.

- **Armour Break** is no longer backwards: skills that use broken armour are listed as needing or spending it.
- **Reading**: "+N% to Cold Resistance", "when you gain", "Supports Skills which generate", "immune to", "chance to not consume" and terms that start a sentence are read as they are meant.
- **New, `lowers`**: reduced and less are shown apart from increases.
- **New, "on you"**: an ailment you suffer is kept apart from one you inflict.
- **Gems say what is missing**: the lines Path of Building has no rule for are quoted, and a gem like that is no longer called worthless.
- **Weapons** are compared with the rare only. Against an empty hand every caster weapon looked good.
- **Runes** are measured for the slot they sit in.
- **Repeatable**: two builds of the same version now give the same graph.
- **Supports of one family** are no longer paired, since they cannot be linked together.

## 0.1.0

Split out of poe2-skills.
