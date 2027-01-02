# Reading the answers

- **makes, causes, spends, needs, scales, lowers, blocks** (causes: a hit of that damage type can do it; lowers: reduces it or gives less; blocks: stops the gain or the loss, or makes you immune) come from the game's wording, a skill's internal stats and the modifiers the engine reads. Wording can be misread, so read the piece's text (`graph ask` prints it) before building on a link.
- **A conversion spends what it turns and makes what it becomes**: Eldritch Battery spends energy shield and makes mana.
- **"on you"**, as in `shock on you`, is an ailment you suffer. The plain term is the one enemies suffer.
- **Glory, Combo and Energy** are separate pools: every skill fills and spends its own, so a shared term does not join two skills.
- **Impact** is the change when the piece is added alone, given as the middle and the range over the test characters. A wide range means it depends on the build: say on what.
- **A unique** is compared with an empty slot, so its own worth shows. `graph ask` adds the change against the plain rare it replaced; a weapon can only be compared that way.
- **PoB SETTINGS** lists what the engine assumes by itself, often a full stack, and what it leaves off: a banner measures as nothing until the build says it is placed. Set both to what the character really reaches, then measure.
- **Bonus from the pairing** is what two pieces do together beyond multiplying their separate gains. Near zero means they simply multiply. Negative means they compete for the same thing. `graph pairs` lists two pieces first, then a piece with a state such as Frozen: that gain is real only if the build causes the state.
- **Its versions**: some uniques drop with one of several lines. The main rows hold the default version; the versions block measures each choice alone, next to the lines every copy has.
- **PoB HAS NO RULE FOR** quotes the lines of a gem that the engine shows and does nothing with. The gem is worth at least what was measured, unless the line is a drawback.
- **Unknown** means Path of Building cannot read all of the text. It is never zero: judge that piece by its words.
- **Waits on** names a state the test character was not in. Its number is for the state being off.
- **`check`** reads joints from wording, so treat each line as a question to answer. Settings the build has a source for come first. Its settings use Path of Building's standard strength: a source proves the state can happen, and how strong or how often is for you to work out.
- **KNOWN GAP** marks what Path of Building gets wrong; the lab's `blind-spots.md` says how to handle each.

The test characters in `benches.lua` are instruments: one per way of dealing damage, with plain rare gear and no mana limit. A number measured there ranks pieces for that style. For the player's own character, measure the piece on it.

**Before you quote a number**, name the character it was measured on, and read the piece's own text behind any link you rely on.
