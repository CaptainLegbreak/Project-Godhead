# Independent Region world prototype

This branch extends the three-role stand-in client flow with a small authoritative
world. It is an original local protocol for Godhead research. It does not implement
retail ESO Region messages, coordinate units, maps, collision, or combat.

## Flow

1. The Character role checks that the selected character belongs to the connected
   account and issues a random, single-use handoff pair, valid for 60 seconds.
2. Region `0x0100` consumes that pair and associates the connection with its
   character. A replay or unknown pair gets a negative acknowledgment.
3. The stand-in client sends `0x7001` with three signed 32-bit integer coordinates.
   Region validates a maximum 10-unit change per axis per update and persists the
   position in SQLite. These local bounds are only test controls; they are not a
   velocity model.
4. The stand-in client polls `0x7002` for positions of online characters in the
   same zone. Connections are removed from the online set when they close.

The `world_positions` table uses the existing character ID as a foreign key, so a
deleted character's position is removed by SQLite cascade. The account and world
state share the same SQLite database. No extracted game data is stored.

## Reproduce

```sh
python -m unittest discover -s tests -p test_world_e2e.py -v
python -m unittest discover -s tests -v
python tools/fake_role_client.py
```

The dedicated tests use two simultaneous Region clients, confirm each can see the
other's state, reject handoff replay and a large move, verify account ownership,
then restart the orchestrator and read the persisted position. The full suite also
exercises the earlier character and transport behavior.

## Limits

`0x7001` and `0x7002` are reserved here only for the independent client. Polling
provides a simple synchronization baseline; later updates can add tick scheduling,
movement time budgets, collision, interest management, and push replication. A
server bound to a LAN interface currently has no authentication or encryption, so
the stand-in protocol should only be run on a trusted LAN.

## First-login spawn

`ESO_WORLD_SPAWN=x,y,z` (or `Config(spawn=(x, y, z))`) sets where a character
stands the first time it enters. Later logins use the saved position. The
independent Amaranth client treats one Region unit as 0.1 m, so the 10-unit limit
is one metre per update.

## Numbered worlds and shared creatures

These messages are an independent local design, not retail opcodes. Numbers are big-endian and
positions are signed 32-bit, 0.1 m.

| Opcode | Request | Reply after the leading ok byte |
|---|---|---|
| `0x7003` | `u32` world number | position, then `u16` count of (`u16` id, type, name, `u8` hostile, `u16` health) |
| `0x7004` | empty | own `u16` health, `u8` life counter, `u8` flags (1 held in place, 2 and 4 together 0-2 for unseen / nearly seen / hunted, 8 out of breath, 16 the spike traps are out), `u8` news counter (ask for the journal when it changes), `u8` stamina, `u8` things counter (ask `0x700A` again when it changes), position; players (`u64` id, name, position, `u8` flags: 1 down, 2 crouched, 4 blocking, 8 weapon out, 16 sprinting, 32 charging, 64 rolling, 128 fishing, `u8` blow counter, plus 64 for a heavy attack or 128 for a bash, `u8` race in the order of `eso_accounts.RACES`, `u8` sex * 16 + look); creatures (`u16` id, position, `i16` yaw in mrad, `u16` health, `u8` state, plus 16 while Off Balance and 32 while something of yours lies on the body, `u8` attack counter, `u8` move, and during a warning the marked `i32` x and z) |
| `0x7005` | `u16` creature id, 0 for a blow at the air, `u8` 1 if heavy | `u16` damage dealt, 0 for a miss |
| `0x700A` | none | locks: `u8` count, names; chests: `u16` count, each `u16` id, position, `u8` lock, `u8` 0 locked / 1 being picked / 2 open; traders: `u16` count, each name, `u8` count of wares, each id, name, text, `u16` price |
| `0x700B` | `u8` verb, `u16` number, item id, person's name | `u8` verb, `u8` 1 if it worked, text or reason, three `u16` |
| `0x7009` | `u8` 1 dodge roll, 2 break free | `u8` 1 if there was the stamina for it |
| `0x7006` | `u8` stance: 1 crouched, 2 blocking, 4 weapon out, 8 sprinting, 16 charging a heavy attack | `u8` 1 |
| `0x7007` | `u8` 1 to agree with what was just offered, else 0; `str` name of somebody within 8 m | `str` words (empty: nothing special), `str` reply the player may give |
| `0x7008` | empty | `u32` gold; quests (`str` id, `str` name, `str` step, `u8` stage, `u16` bits of the things done, `u16` count, `u16` needed, `u8` done, spots as `i32` x, z); names worth talking to; news since the last look; bag; things a quest asks for here (`str` quest, name, verb, look, `u8` number, `i32` x, y, z; number 255 is a quest to be read) |

One server holds any number of worlds, and each character keeps a position per world. Creatures
think ten times a second while someone is in their world. The server decides hits, damage, death
and respawn. It limits how far a player moves per update but does not yet check walls, how often
updates arrive, or which way an attacker faces.

- `ESO_WORLD_CONTENT`: folder with `N.json`, whose `creatures` list has `type`, `pos` in metres and
  optional `name`, `hostile`, `health`, `damage`, `reach`.
- `ESO_WORLD_DATA`: folder with `N/spawn.txt` (`x,y,z` in 0.1 m) and `N/nav.bin` (`NAV1`, then
  little-endian `i16 x, i16 z, i32 y` per walkable 1 m cell). Without a grid, creatures walk
  straight and keep their height. These files are made locally and do not belong in this repository.

## Creature behaviour

`kinds.json` beside the world content files holds what a type shares: `kin`, `run`, `stroll`,
`roam`, `stand_off` (archers), `polite` (stops for people) and `moves`. A creature's own entry wins,
and may add a `route` of `[x, z]` points to patrol. See the top of `server/eso_creatures.py` for move shapes.

- Standing players are noticed at 12 m; crouched ones at 10 m in front, 5 m to the side, not from behind.
- Kin within 10 m join a fight, spread around the target and take turns with special moves.
- A special move warns first. Blocking halves damage; a blocked heavy attack leaves the creature
  off balance for 2 s. A bash (strike while blocking) stops moves marked `interrupt`.
- After being held in place a player cannot be held again for 5 s.
- A creature that loses its target runs home healed and cannot be hurt on the way.

This is our own design, informed by public descriptions of how such games play. It is not retail server code.
### Stamina

100 points. Prices are ESO's own, as a share of a bare level 50 bar.

| Action | Price | Rules |
|---|---|---|
| Dodge roll | 34 | One second in which nothing hits, except marked areas. A third more each time within 4 s |
| Break free | 45 | Ends a hold; nothing holds you for 7 s |
| Block | 15 per hit | At 0 the guard is down until 10 are back. Nothing comes back while the button is held |
| Bash | 6 | |
| Sprint, sneak | 4 and 2 per second | Only while moving |

2.1 come back per second, three times that when nothing hunts you and the last hit was 5 s ago (our own guess; ESO's factor is unknown).

Magicka is a second bar of the same size with the same regeneration; ultimate goes up to 500, by 3 a second for 9 s after each blow with the weapon.

A heavy attack has to be charged, which the server times from the stance message, and gives back 19: stamina, or magicka from a staff. How long,
how hard and how far depends on the weapon (`"blows"` in `skills.json`): a sword 0.75 s and 2.67 times a light one, a bow 1.35 s and 4.6 times
at 28 m. What flies takes its time (40 m/s), so the damage of a shot is not in the answer to the strike.
A blocked heavy attack or an interrupted cast leaves a creature Off Balance for 7 s, and then immune for 15 s. A heavy attack in that time deals 70% more, gives back 70% more and knocks it down.

### Bag, loot, trade and locks

`items.json` in the content folder holds items, what each kin drops, the four locks and what each role sells. `chests` in a world's file lists where chests can appear, `chests_out` how many are there at once.

- **Bag:** 60 places, stacks of 200. Every change to bag and purse is one transaction. New characters get the `starter` items once.
- **Loot:** everybody who hit a creature gets their own. It lies on the body for the 30 s until the creature returns. Verb 1 takes everything of yours within 6 m. What does not fit stays there.
- **Trade:** a person whose role is in `wares` sells those and buys everything at its value. The price is three times the value.
- **Draughts:** one every 45 s, also across a reconnect.
- **Locks:** verb 2 takes a lock for one player and returns its name, tenths of a second, the chance to force it and the picks left. Verb 3 says the pins are set, 4 that a pick broke, 5 forces the lock, 6 leaves. A blow, walking off or the clock end the hold. An opened chest goes after 8 s; another appears 10 minutes later, at least 60 m from any player.
- Verbs 7, 8 and 9 use, sell and buy. Selling with no item id sells all trophies.
- **Trust:** the pins are played on the client. The server checks who holds the lock and the time taken, not each pin. Good enough at home, not for a public server.

The journal (`0x7008`) ends with `u16` places used, `u16` places, and the bag: `u16` count, each an item: id, name, kind, text, place it is worn, weapon or weight, then `u16` count, value, level, damage, armor, model. After the quest things comes the character: `u8` level, `u32` experience into it, `u32` needed, `u16` attribute points left, `u16` skill points earned, `u16` each for health and stamina (100 is a bare character), weapon damage, armor, points in health, magicka and stamina, 1000 x blow strength, 1000 x share armor takes off, then `u8` count of worn things, each its place and an item.

Not covered yet: line of sight for noticing; allies healing or shielding each other.

Choosing the world a character is already in changes nothing. Wounds, a defeat and cooldowns follow a
character to another world and through a reconnect, with time away counting as rest. They are kept in
memory, so a server restart clears them. A held player can fall but not walk. The server log names each
world's creature count and warns when its content or walk grid is missing.

### Levels and equipment

`eso_growth.py` holds experience, attribute points and what is worn. Experience per level and per quest, points per level, what a point is
worth, and the damage (stat + 10.5 x weapon) and armor (660 per percent, 50% at most) sums are ESO's as recorded on UESP. Damage and armor
of each item and level come from the operator's own tables (`"scale"` in `loot.json`). Like ESO, foes grow with the player, so levels only
help through points, skills and better gear. Ours: experience for a kill (6% of a quest, more for tougher foes), quests all counted as "standard",
the first two levels' quest experience, a shield's armor, and how hard an ordinary blow lands (14-22 of a foe's 140).

Deeds `wear` (item), `strip` (place) and `grow` (how many, on what). Armor cannot be changed in a fight, weapons can. Each player in `0x7004` ends with nine `u16`: the models in the main and off hand, on head, shoulders, chest, hands, waist, legs and feet,
and a `u32`, the skill cast last (0 after a weapon attack).

### Skills

`eso_skills.py` carries out `skills.json` from the data folder, which the operator's own files are turned into: lines with the experience each
rank needs, and skills as lists of parts. A part says what (`hit`, `heal`, `shield`, `buff`, `bonus`, `stun`, `root`, `snare`, `knockback`, `off`,
`restore`, `block`, `cap`, `hide`, `struck`, `summon`, `rage`, `storm`, `raise`), where (`target`, `self`, `around`, `ground`), how strongly, how wide, for how long and how often. Without the
file nobody has skills and everything else works.

- **Learning:** one point a level and one for three skyshards. `learn` (0, or 1 and 2 for a morph; the skill) and `slot` (place 0-5; the skill, 0 for none). Place 5 is for ultimates.
- **Growing:** a tenth of a character's experience goes to the line of each skill on the bar, to the skill, and to the line of the weapon in hand (ours). A skill can morph at rank IV.
- **Casting:** `skill` (place; "creature x y z"). The server checks weapon, cost, range, target and one second between casts, and works off what comes later by a timetable.
- **Worth:** a strength of 1 is 360 of a foe's 140-400 hit points (ours, so that a light attack is 18) and 136 for a player's 100. Critical hits 10%, half as much again.
- **Helpers:** `summon` adds a creature (numbers from 60000) that follows its owner, strikes what the owner strikes, draws foes and can be killed; its `blows` say how far, how hard and how often. `again` is what a second cast does while it is there. `struck` waits for the next blow at the caster; `storm` replaces weapon attacks for 25 ultimate each.
- Named effects have the values players measured; resistance and flat damage are turned into percent for an ordinary fight. An area reaches six foes.

The own record in `0x7004` goes on after the counter of things with `u8` magicka, `u16` ultimate, `u8` shield, `u8` speed in percent, `u16` heat,
`u32` bounty, `u16` the guard who has stopped you, `u8` seconds left to answer. The message ends with `u8` patches of ground, each `i32` x, y, z,
`u16` radius, `u8` 1 harm or 2 healing; then `u8` helpers and `u8` whether Overload is on, and for each helper `u16` number, `u64` owner, `u16` health,
its look and name. The journal ends with the class, `u16` points left, `u8` skyshards found, the lines (`u8` count, `u16` id, `u32`
experience), what is known (`u16` count, `u32` id, `u8` morph or rank less one, `u32` experience) and six `u32` for the bar.

### Crime

`eso_justice.py`. Picking a safebox's lock, taking what is in it, robbing a thieves trove and opening a stolen shipment are thefts. One costs 17 gold if
somebody sees it: anybody within 15 m with a clear view, 3 m if the thief crouches. Creatures with `"law": true` are guards. They stop whoever has a
bounty and wait 20 s: `pay` takes the bounty and everything stolen, `flee`, silence and walking off make a fugitive, whom they kill on sight and
then rob. They cannot be hurt. Heat fades within a minute, a bounty by 5 every 3 minutes, away or not. Stolen things have `~` at the end of their
id; merchants refuse them. The thresholds (166 and 334 of 500) and the 3 minutes are ESO's; the price, the fading and the distances are ours.

People with `"citizen": "Farmer"` (what they are, shown to a thief) and `"pocket": 1` to 3 (how hard) in the content file live in the world as
creatures: they hurt nobody, run from whoever strikes them, and come back. The list of creatures a world sends says 2 instead of 1 for them in the
hostile byte. Who they are is what players logged as neutral. `eye` with a creature's number tells what somebody crouched behind it can hope for:
a word when it cannot be tried (`Aware`, `Too Far`, `Suspicious`, `Empty`), else the chance now (high byte) and in the good moment (low byte), tenths of
a second until that moment and how long it lasts. `pocket` tries. The odds, waits, tries and number of things are ESO's (GlobalJusticeDataDef, and
UESP's table agrees); how long somebody stays suspicious is our reading of that record. A failure is always noticed. What pockets hold is ours: valuables
players logged from homes on the island. Striking a citizen is assault (50), killing one murder (150, if anybody else sees it); both make a
fugitive at once, as in ESO, but the sums are ours. What a body holds is stolen goods. Walking into houses is no crime in ESO, so it is none here.
Not there: clemency, fences, killing livestock (players logged Bleakrock's as friendly).

### Spike traps

`"spikes"` in the content file lists the middles of the traps. They come out for 2 s and stay in for 2 s; whoever stands within 2.5 m as they do loses 35% of
their health, is held for 0.75 s, 25% slower for 5 s and does not heal for 6 s: ESO's abilities 21940 to 21943. That they never stop is from UESP. The 2 s in are
ours. Bit 16 of the own flags tells whether they are out.

### Fishing, troves and safeboxes

Fishing holes and thieves troves are two more kinds of find; `"safeboxes"` in the content file are chests whose every spot is filled and whose
state in the things message has 4 added. Deed `cast` (hole, bait) answers with the milliseconds until a bite and how long the fish stays on;
`reel` in that time brings a catch (1), later the bait is lost (2), earlier nothing happens (0). `catch` (creature) takes a butterfly or
torchbug. A `box` item is opened with `use` and gives what its `"holds"` table says. How often things turn up comes from the operator's log
of loot. Ours: 6-20 s until a bite, 3 s to react, 6-10 catches to a hole, wrong bait eaten half of the time, Perfect Roe in 1 of 100 fish.

## Quests and gold

Quests come from `quests.json` in the content folder and from `ESO_WORLD_DATA/N/quests.json` (converted from a player's own files);
`server/eso_quests.py` describes the format. Steps are `visit`, `kill`, `use` (take, open or burn things, in any order) and `talk`; a talk step naming several people is a choice. Everybody who hit a creature gets
credit for it. Each step is one database transaction that only succeeds from the step before, so a reward is
paid once even if the client repeats itself, the connection drops or the server forgets it has paid.
People may stand somewhere only during part of a quest, for each player separately, and a creature may wait until a player
reaches a certain step. A quest can also be read off a fallen enemy.

## Doors and places below ground

`doors.json` in a world's data folder lists doors as `{id, ends: [{pos, yaw, to, in}]}`. The deed `door` with a door's number moves a
player who stands at one end to the other. The life counter in the state goes up, so the client jumps instead of walking there, and
whatever hunted the player gives up. Rooms and caves lie deep under the same land, so `nav_below.bin` is a second walk grid: a creature
uses it when its home is on that floor. Quest places may carry a height (`y`), so one is not reached from the land above it.
