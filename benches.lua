-- Test characters for `pob.py graph`: one per way of dealing damage, so an effect is measured where it can work. They are instruments, not builds to play.
-- BENCH is set by the caller. Each: class, ascendancy, weapons, armour kind, skill, part, config.
local hit = { enemyIsBoss = "Pinnacle", conditionCritRecently = true }
BENCHES = {
	slam = { "Warrior", "Titan", { "Two Hand Mace" }, "Armour", "Earthquake", 2 },
	strike = { "Monk", "Invoker", { "Quarterstaff" }, "Evasion", "Ice Strike" },
	spear = { "Huntress", "Amazon", { "Spear", "Buckler" }, "Evasion", "Glacial Lance", 2 },
	sword = { "Duelist", "Master at Arms", { "One Hand Sword", "Tower Shield" }, "Armour", "Charged Slash" },
	bow = { "Ranger", "Deadeye", { "Bow", "Quiver" }, "Evasion", "Lightning Arrow" },
	poison = { "Ranger", "Pathfinder", { "Bow", "Quiver" }, "Evasion", "Poisonburst Arrow" },
	crossbow = { "Mercenary", "Witchhunter", { "Crossbow" }, "Armour", "Explosive Shot" },
	spell = { "Sorceress", "Stormweaver", { "Staff" }, "EnergyShield", "Arc" },
	ignite = { "Witch", "Infernalist", { "Staff" }, "EnergyShield", "Fireball" },
	chaos = { "Witch", "Lich", { "Staff" }, "EnergyShield", "Essence Drain", 2 },
	minion = { "Witch", "Infernalist", { "Sceptre", "Focus" }, "EnergyShield", "Skeletal Arsonist" },
}
local b = assert(BENCHES[BENCH], "no bench " .. tostring(BENCH))
-- the strongest ordinary base of a type this level can wear
local function base(kind, stat) local best, score for id, x in pairs(B.data.itemBases) do local name = x.name or id if x.type == kind and not x.hidden and not name:find("Runeforged") and not name:find("Runemastered") and (x.req and x.req.level or 0) <= 80 then
		local w, a = x.weapon, x.armour local v = w and ((w.PhysicalMax or 0) + (w.PhysicalMin or 0)) * (w.AttackRateBase or 1) or a and (a[stat .. "BaseMax"] or a[stat] or 0) or 0 v = v * 100 + (x.req and x.req.level or 0)
		local ok, it = pcall(Item, "Rarity: RARE\nBench\n" .. name .. "\nImplicits: 0") if ok and it.base == x and (not score or v > score or v == score and name < best) then best, score = name, v end end end if not best then error("no base for " .. kind) end return best end
Start(b[1], b[2])
local res = { { "Fire", "Cold" }, { "Cold", "Lightning" }, { "Lightning", "Fire" } } local turn = 0
local function rare(slot, kind, extra) turn = turn % 3 + 1 local r = res[turn] Put(slot, "Rarity: RARE\nBench " .. slot .. "\n" .. kind .. "\nImplicits: 0\n" .. (extra or string.format("+38%% to %s Resistance\n+38%% to %s Resistance", r[1], r[2]))) end
rare("Weapon 1", base(b[3][1], "Armour"), " ")
if b[3][2] then rare("Weapon 2", base(b[3][2], b[4]), b[3][2] ~= "Quiver" and "+38% to Fire Resistance" or " ") end
rare("Helmet", base("Helmet", b[4])) rare("Body Armour", base("Body Armour", b[4])) rare("Gloves", base("Gloves", b[4])) rare("Boots", base("Boots", b[4]), "30% increased Movement Speed\n+38% to Cold Resistance\n+38% to Lightning Resistance")
rare("Belt", "Utility Belt") local main = ({ Armour = "Strength", Evasion = "Dexterity", EnergyShield = "Intelligence" })[b[4]]
rare("Ring 1", "Amethyst Ring", "+38% to Fire Resistance\n+30 to " .. main) rare("Ring 2", "Amethyst Ring", "+38% to Cold Resistance\n+30 to " .. main) rare("Amulet", "Stellar Amulet", "+45 to Spirit\n+22 to all Attributes")
CONFIG = b[7] or hit SetConfig(CONFIG)
Skill{ b[5], quality = 20, count = 4 } Main(b[5], 1, b[6]) Settle()
if Damage(Out()) == 0 and b[6] then Main(b[5]) end
local how = { roll = 0.5, weight = 0.7 }
Fill("Weapon 1", 82, how) Grow(40, 0.8) BestSupports(b[5], 2)
for _, s in ipairs{ "Weapon 2", "Amulet", "Ring 1", "Ring 2", "Gloves", "Helmet", "Body Armour", "Boots", "Belt" } do if Worn(s) then Fill(s, 82, how) end end
Grow(math.max(0, Budget() - Used() - 25), 0.7) local sockets = Used() Jewels(20, "Ruby", how) BestSupports(b[5], 4) FitAttributes() Settle()
