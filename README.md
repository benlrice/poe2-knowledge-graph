# PoE2 knowledge graph

What affects what in Path of Exile 2, by how much, and how. Every gem, support, unique, passive, ascendancy node, rune, modifier and base is linked to what it makes, spends and needs, and its impact is measured with Path of Building's own engine on eleven test characters.

It is built **on your computer** in about three minutes. This project holds the builder, not the data.

## Use it

**With [poe2-skills](https://github.com/benlrice/poe2-skills)** there is nothing to install. The skills fetch a fixed version of this project the first time it is needed:

```
python skills/poe2-build-lab/scripts/pob.py graph build
python skills/poe2-build-lab/scripts/pob.py graph term Rage
```

**From a copy of this project**, point it at the lab in a copy of the skills, 1.0.1-17 or newer, after running its `pob.py setup`:

```
python graph.py --lab ../poe2-skills/skills/poe2-build-lab/scripts build
```

It needs Python 3.9 or newer. The engine comes from the lab.

| Question | Command |
|---|---|
| What makes Rage, and what spends it? | `term Rage` |
| What does this piece do, and what goes with it? | `ask "War Banner"` |
| Which pairs beat the sum of their parts? | `pairs --bench spell` |
| How does one piece lead to another? | `path "Engage" --to "Eviscerate"` |
| Does my whole build join up? | `check -b build.xml -s state.lua` |
| Let me look around | `view -o poe2-graph.html` |
| Open it in Gephi | `export -o poe2-graph.gexf` |

[docs/reading.md](docs/reading.md) explains what the answers mean and where they are weak. Read it before trusting a number.

## The page

`view` writes one page with a search box, a flat view of what feeds a piece and what it feeds, and a 3D map. The 3D map loads [3d-force-graph](https://github.com/vasturiano/3d-force-graph) (MIT) from jsDelivr, at one version whose fingerprint the page checks. Everything else works offline.

## Files

| File | Holds |
|---|---|
| `graph.py` | the builder, the questions and the command line |
| `entities.lua` | lists everything Path of Building knows |
| `benches.lua` | the test characters |
| `graph.html` | the page `view` fills in |

Changes go through pull requests: run `python tests/test_reading.py` and `python tests/test_graph.py --lab PATH` first. When a sentence is read wrongly, add it to `tests/test_reading.py` before changing a rule.

Not affiliated with Grinding Gear Games or Path of Building. Numbers are estimates until checked in the game.
