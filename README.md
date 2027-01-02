# Project Godhead

A custom client for worlds converted from your own ESO install. It uses none of the retail
program's code, never contacts ZeniMax, and ships no game data.

- `tools/export_world.py WORLD cache/WORLD` converts one world (terrain, ground textures, models, objects, place names).
  Needs numpy, `ESO_DEPOT` and an `OOZ_LIB` build of the open-source Oodle decoder.
- `tools/index_models.py`, `tools/index_animations.py`: name every model and animation in the depot (run once, in that order; about 5 minutes).
- `tools/export_creature.py cache/creatures bear=54812 ...`: export creatures by NPC number: body, skeleton, texture and clips. Clips are matched by bone names and bone lengths (median error under 3%).
- `tools/export_person.py cache/people content/people.json`: assemble people from body parts, garments, hair and skin. Needs an Oodle1 build, see `tools/native/oodle1_wrap.c`.
- `viewer.gd`: line up converted figures for a picture.
- `PLAY.bat [world]` starts the Project-Godhead server and the client (Godot 4.4.1) at the title screen.
- `content/300.json` holds our own NPC placement and dialogue for Eyevea. NPC names and roles: UESP, CC BY-SA 2.5.

## ESO's own interface

`tools/export_ui.py cache/ui` copies the interface out of your install (`game.mnf`): layouts, pictures, fonts and English words, about 110 MB. None of it
is in this repository, and none may be added. `scripts/eso_ui.gd` reads those layouts (templates, anchors, bars, frames, ESO's fonts) and
`scripts/hud.gd` builds the in-game display from them. Without `cache/ui` the client falls back to its plain display.
`scripts/front.gd` is the title screen, character selection and creation (`--front=1`). `tools/export_front.py cache` fetches race, class and
alliance pictures and texts, loading screens, and writes `cache/looks.json`; `tools/export_person.py cache/people cache/looks.json` then builds
80 fixed bodies (10 races, 2 sexes, 4 looks), used when `cache/people/looks.bin` is missing. Characters live on the local server; no account or password is asked for.
`--frontshot=PREFIX` pictures every screen, `--frontclick=PREFIX` clicks through them, both against a fresh server. `--debug=1` brings back
the corner text, `--uishot=PREFIX` saves pictures of the display.
The place behind them: `export_world.py 138 CACHE/138`, `export_fires.py CACHE 138`, `export_stage.py CACHE/138 CACHE/stage`. World 138, "Pregame", holds the field
with Ayleid ruins that ESO shows everybody since update 46; the scenes by alliance (to 2020) and by chapter (to 2025) are no longer in an installation.
Every tile of every world was searched for them in January 2027: gone. So only today's place is shown.
The camera we use there (47.1 degrees high, 2.92 m from the figure, 1.24 m up, looking 3.8 degrees down) was measured in a picture of the real screen, to a pixel or two.
Since then ESO's own numbers were found, and they are what should be used: table 178 has one record for each race and alliance (the race's record in table 78 names it at
74 Aldmeri Dominion, 78 Ebonheart Pact, 82 Daggerfall Covenant) with the figure's spot and heading, the camera's number, and where pet and mount stand; table 155 has the cameras
(offset, tilt, turn, 47 degrees, blur from 125 to 298 m). Pet and mount: their offset, turned by the figure's heading plus 180 degrees, added to its spot, then set on the ground.
With mouse and keyboard the pet has the first offset and the mount the second; with a gamepad the third and the fourth. Not understood yet: in the picture figure and mount stand
nearer to the camera than table 178 says, the figure by 0.7 m. The sun's direction comes from the figure's shadow in the picture.
The Body and Face pages (`scripts/chooser.gd`): `tools/export_looks.py` reads each race's lists (hair, adornments, markings, brows, colours, ages), heads and
sliders from the data tables, 690 things and about 140 MB; `scripts/looks.gd` puts a body together from them as it is asked for, and packs a whole
appearance into some 60 letters that the server keeps and sends to other players. Names, order and corners of the triangles follow the game's layouts
and its language files, checked against players' pictures of several years. Padlocks keep a value when Randomize is pressed.
Ours: which of ESO's 886 skies hangs over that field (185, the only one with clouds as new as the field), how strong its sun is (both after that picture; its clock stands at 13:13:13 in ESO's settings, and the sun follows from that), where exactly the figure stands, which skin picture goes with which build, and the mix of build and face poses.
Missing: voices, mounts and pets on the select screen (ESO shows the character's own; the rule is above), trying on gear while creating, add-ons and the cinematic in its menu.
`--pages=body,face` limits `--frontshot` to some pictures. Bar colours, text colours and what the compass shows (56.5 degrees to each side,
spaced by the sine of the angle) are the program's own.

## ESO's own interface code and players' addons (experimental)

`PLAY_ESO_UI.bat` (`--esoui=1`) runs ESO's interface program, read from your own install (`cache/ui/code`), and the addons in `AddOns/`, inside our client.
Needs lua-gdextension 0.6.1 LuaJIT (MIT, github.com/gilzoide/lua-gdextension) unpacked into `addons/`; newer builds need a newer Godot.
`lua/api.lua` is the list of functions ZeniMax documents, made by `tools/eso_api.py`; `lua/host.lua` supplies controls, events and saved settings;
`lua/game.lua` answers questions about the world; `scripts/addons.gd` loads and draws. An addon that hangs is stopped after 10 seconds and cannot reach files or programs.
The documentation names constants without their numbers. `tools/eso_api.py DOC constants.json` takes real ones: 8,053 came from
github.com/Baertram/IntelliJ_ESOUI_AutoCompletion (January 2025). Newer ones are only counted, until `tools/AmaranthProbe` (`/probe constants`) supplies them.
Missing so far: the bag's item list, compass markers, quest tracker, skills on the action bar (they work, unseen); trading and locks still use our own windows.
Picture test: `--esoui=1 --esoshot=PREFIX`. ESO's code, addons and the Lua library stay out of this repository.

## Numbers and names from ESO's data tables

`tools/eso_tables.py` writes `cache/stats/`: every table with ESO's own name, all 156,181 abilities (cast time, range, radius, cone, cost, duration,
damage and healing factors) and 11,033 scripted scenes (position, facing, cast). Names come from github.com/exyorha/ESOData (MIT).
Tooltip damage is `per_power` x weapon or spell damage + `per_resource` x magicka or stamina. Buff values are stored 1/0.66 higher than shown at level 50.
Also: quests with first step and rewards, objectives with targets and map markers, 48,000 marker positions, skill line experience, ranks and morphs,
every scene's stage directions (who does what after which cue), and with depot file `0x1000000` as last argument each NPC's posture and 33,310 animation names.
`tools/eso_places.py` then works out where people stand (2,184 people, 535 worlds) and which world a scene is in (5,011 of 11,033).
`ability_effects.csv`: what every ability does (type, damage type, what a bonus changes, which abilities it sets off and how: 2 with it, 4 each tick, 6 on a hit),
`buffs.csv`: 51 of the Major and Minor buffs and debuffs with their value, `sets.csv`: every bonus of all 717 item sets, as shown on a legendary champion 160 piece. Checks: damage type agrees with
the description in 39 of 39 abilities that name one; linked abilities exist in 138,316 of 138,369 cases. The bonus names outside ESO's own stat list were read off descriptions.
Not decoded: when a trigger fires (type RegisterTrigger), weapon damage, armor and trait values of single items, and how set bonuses shrink at lower level and quality.
`tools/anim_names.py ANFT Breton_M e_idlebartender` gives the clip file for any animation name, for people (all use `Breton_M`) and creatures (`Wolf02`, `Scamp` ...).
`tools/export_poses.py` (below) gives our people their own posture from those records.
In `people.json`, `"pose"` takes the posture from another NPC number, for people ESO lists in several states.

## Levels and equipment

The character page (C from the bag) and the worn items beside the bag use ESO's own layouts. `tools/loot.py` reads each item's place, damage,
armor and model from the item tables, `tools/export_icons.py CACHE/ui CACHE/139` fetches every item's own picture, and
`tools/export_weapons.py CACHE/weapons NUMBER ...` the weapon models (`"look"` in `loot.json`). Worn weapons show on the player and on others.
Worn armor shows too: `tools/export_wardrobe.py CACHE/people CACHE/139/loot.json CACHE/139/quests.json` converts every piece once per sex,
in ESO's own dye, and `scripts/tailor.gd` fits the pieces to the race and build when they are put on. That needs player bodies converted by
the current `export_person.py` with `"undressed": 1` in `looks.json` (`export_front.py` writes it).
Bows and staves shoot where the cross points, as far as 28 metres; `loot.py` writes `cache/weapons/staves.json`, for a staff is held and swung
in a way of its own. The character screen shows it too. `--gear=ITEM,ITEM` checks wearing through the server; `tools/fitting.gd` takes pictures of outfits.

## Skills

K opens ESO's skills window. Click a skill and then a place on the bar, or point at it and press 1-5 or R; right-click takes one off the bar.
In the world 1-5 and R cast. `tools/skills.py TABLES LANG CACHE/stats CACHE/skills.json CLIPS.txt` follows every class and weapon skill through
ESO's records and writes what it costs, how far it reaches and a list of parts (a blow, healing, a shield, a stun, a named effect ...) with
strength, size, duration and rhythm; the server carries those out. `tools/export_clips.py FOLDER $(cat CLIPS.txt)`
fetches the moves (move its two files to `CACHE/people/skills.json` and `.bin`), `tools/export_icons.py CACHE/ui CACHE/139 CACHE/skills.json` the pictures. 162 skills; of their 486 forms only Expunge
and Hexproof do nothing (there is nothing yet to be freed of) and say so in the window. Helpers - familiars, twilights, bears, netches, skeletons,
menders, shades - are the monsters ESO's records name, with their own attacks; a second cast of one that stays shows its trick. Their bodies:
`export_creature.py CACHE/creatures familiar=32362 petclannfear=32374 twilight=33023 petbear=75599 netch=75292 mender=88571` (the familiar
takes the moves of `scamp`, which has the same skeleton). Costs, strengths, ranges, times and needed
ranks are ESO's. Ours: how fast lines grow, the width of blows "in front of you", how much a helper can take, gates that work like a blink, the numbers put into
ESO's descriptions (the files do not say which blank wants which). What shines is ESO's for 449 of the forms: `tools/effects.py TABLES LANG
CACHE/stats CACHE/skills.json CACHE/foes.json CACHE/effects.json PICTURES.txt SOUNDS.txt` follows a skill to its emitters (picture, frames, rate, life, speed, size, colours) and
`tools/export_effects.py CACHE/fx $(cat PICTURES.txt)` fetches their pictures; run the first once more after that. `scripts/fx.gd` plays them on the
bones they name. What the numbers mean was read off their values, so size, spread and drag may be off. Left out: effects made of models, those that
bend the light, and the older kind in files of their own; where nothing is left, `scripts/skills.gd` still shows a light in the colour of the damage,
and what flies to a target is always ours. `--castshot=DIR --skills=ID,ID` pictures
skills at work; the test player learns and uses them too, and fights with a bow or staff it finds when told `--with=bow`.

## Stealing

Safeboxes, thieves troves and what is in stolen shipments belong to somebody. Whoever is seen there gets a bounty, shown on ESO's own meter; guards then
walk up and want it paid, and their words are ESO's (`"law"` in `cache/talk.json`). `--crime=pay` or `--crime=flee` checks it through the server.

Crouched behind somebody neutral, E picks a pocket; wait for the chance to turn green. The odds are ESO's. Struck, such people run, and whoever is seen
at it is a fugitive. `--crime=pocket`, `murder` and `spikes` (the traps of the Last Rest: ESO's plates and spikes, 49 to a plate is ours) check those.
The island has no outlaws refuge, so what is stolen cannot be sold here.

## Fishing, troves, safeboxes and open books

`tools/finds.py` also puts fishing holes into the water between the places where anglers stood in the log, and reads ESO's table of book pages
(picture, margins, font and colour for each kind of book). `tools/loot.py` adds what holes, troves, safeboxes, sacks, butterflies and plants
gave. Models: `export_prop.py CACHE/props m919365=919365 m58974=58974 m19162=19162` (trove, safebox, rod); moves: `export_clips.py CACHE/people
+add FishCast=128813 FishIdle=128817:loop FishCatch=128815 FishReel=128819:loop FishLose=544979`; pages: `export_icons.py`.
E casts with the bait for that water, or the one chosen in the bag; press E again when the rod bends. The rings on the water are ours, ESO's
effect is not read yet. `--fish=3` checks all of it through the server.

## ESO's own quests and conversations

`tools/local_quests.py TABLES LANG content/real_quests.json content/people.json cache/139` writes `cache/139/quests.json` for the server and
`cache/talk.json` for the client: offers page by page with the player's replies, steps, goals, places, endings, greetings and every question a person
answers, all from your own files. What leads from one step to the next exists only on ZeniMax's servers; `content/real_quests.json` supplies it, with
the gold, as record numbers. Eight Bleakrock quests play from start to finish: Tracking the Game, Underfoot, Dangerous Webs, Lost on Bleakrock,
At Frost's Edge, The Frozen Man, What Waits Beneath and Hozzin's Folly. Their markers agree with where 237 logged playthroughs were (UESP's location log). The pay is ESO's own: gold per level and size from its quest settings (Bleakrock counts as level 4), and the named rewards.
In `content/N.json` a person with `"when": {"quest", "from", "to", "thing"}` stands there only during that part of a quest, for each player separately;
a creature with `"called": {"quest", "stage"}` comes only when a player reaches that step. People marked `"real": true` stand where ESO puts them.
`tools/eso_doors.py TABLES.pkl LANG.pkl 139 cache/139` writes the doors (rooms and caves lie deep under the same land), and
`--world=139 --offline=1 --bake=1 --below=1 --out=cache/139/nav_below.bin` maps where creatures can walk down there. `cache/139/nav_above.bin`, made
the same way with `--from=` on each of Skyshroud's high platforms, is for those who guard the runestones up there. `--door=all --offline=1` tries every door.
The foes' moves have their own there too: they shine while winding up, when let go and where they land (`--castshot=DIR --foes=Scamp:1`).

What one hears is ESO's (`scripts/sound.gd`): `content/sounds.json` says which of its names is played when, such as `"swing_sword":
"WHOOSH1&SWORD1HAND"`, and `tools/export_sounds.py CACHE/sound SOUNDS.txt content/sounds.json` finds the files in the operator's own game and turns
them into ogg (needs ffmpeg; move the `sounds.json` it leaves there up to `CACHE/`). `tools/surfaces.py TABLES LANG CACHE/139` writes what ground and
models are made of, for the steps, and which weapon is a sword or an axe. Steps are heard when a foot of the picture comes down. Ours: which
air belongs to snow and to caves, how often and where an animal is heard, and which voice (a Nord's) people groan with. Not there: the
people's battle cries, which the game keeps in a compressed form of its own. The game menu (Esc) has ESO's settings window with its Audio and Camera pages (`scripts/settings.gd`, `scripts/options.gd`).
`--hear=FILE.wav` records what comes out and lists what was played.

Cave mouths are holes in the ground: chunk 7 of a ground tile is a mask (16 bits per square), written to `holes.json` by `export_world.py`.
The lights are ESO's own (`lights.json`, `scripts/lamps.gd`): place, colour, strength, reach, sharpness, share by day, dusk and night, and flicker stand behind the things in
each tile of a world, and they fade as in ESO's shaders, (1 - distance / reach) ^ sharpness. The nearest 64 are lit (16 on old graphics cards); an oval reach is made round, and the
few spotlights are left out. Some of them are no lamps but the sun falling in through a window: they throw the window's pattern on the floor while the sun stands on that side.
Old graphics cards show a plain round patch instead. `export_world.py N cache/N --again` adds them, and the right sky, to a world converted before, in seconds. A world's sky comes from its weather: table 50 (zone) -> 46 (its sheet) ->
148 (four kinds of weather, each with a sky, an effect and how likely it is) -> 135 (sky). The likeliest is shown; weather does not change yet. Bleakrock's entry is a stand-in without a sun, so its sky is our choice.
Ours still: the dim light and the fog indoors, for what links a cave to one of ESO's 1,666 moods for the inside (table 146) has not been found. Every table was searched for a column that only
holds numbers of moods, and by hand: triggers (75), rooms (92; field 14 of a placed thing says which room it is in), regions (63), ambiences (53), maps (72), skies, lights, the placed things and their models.
Flames, smoke, sparks, drifting snow, spray and the gate to Oblivion are ESO's as well (`cache/N/effects.json`, `tools/export_fires.py`, `scripts/fires.gd`,
`shaders/particle.gdshaderinc`): each model's record names them, and how often, how long, how big, how fast and in what colour comes from ESO's own particle files.
After converting a world run `export_fires.py cache N`, with the same settings as `export_world.py`. Ours: how the air stirs sparks, and that an effect is as big on
every model. Not there: shimmering air, effects made of whole models, and the marks over fishing holes, skyshards and pure water, which have not been found.
Grass and small plants are ESO's: `tools/export_grass.py cache N` reads which one grows in each cell of a metre and a half, and how big it is, from the ground tiles
(`grass.bin`), and `scripts/grass.gd` plants them round the player. They sway, turn to the watcher and sink away between 30 and 60 metres as in ESO's shader.
Ours: where inside its cell a plant stands. Bleakrock has 8,556 of them, nearly all frosted grass.
`tools/foes.py TABLES LANG cache/foes.json NPC_NUMBER ...` writes how each foe really fights: its attacks with wind-up, wait, reach, angle and whether
a bash stops them. Server and client use it by the creature's name, over `content/kinds.json`; a spawn marked `"tuned": true` keeps its own numbers.
For Bleakrock: 14000 19086 24495 25153 24262 24385 24431 24395 53851 24372 24340 24341 1870 24338. Health follows the strength class in the record, with
values players measured (UESP). How hard a blow lands, a few shapes, and which clip goes with which attack are still ours.
A creature with `"called": {"by": KIN}` comes when one of that kin summons it; `"fooled"` names the part of a quest during which it takes the player for a friend.
The island's main story (A Beginning at Bleakrock, The Missing of Bleakrock, Sparking the Flame, Escape from Bleakrock) changes who stands where. Anybody or
anything placed in `content/139.json` can carry `"when"`: a part of a quest, a list of which any will do, or `{"all": [...]}`. Creatures and fires can too, and with
`"once": true` a creature runs its route a single time. `"npc": NUMBER` makes one placement greet and stand the way that ESO record does, so somebody can sit
hurt at a gate and wait at a tomb later. ESO's: every word, the order of the steps, the spots of the goals, the soldiers' looks and attacks. From UESP's log: where the
soldiers and the villagers stand. Ours: where it burns and how high, the villagers' exact places at the tomb, how long the refugees take, and that the village is itself again once
one has escaped, since the next island is not built. The story ends on the boat; in ESO its last words are spoken in Dhalmora.
`--stage=q4002:3,q3995:99` with `--shots` shows the world at those points. `--offline=1 --reach=x,y,z:x,y,z` checks that one can walk from one place to another,
on foot, over any number of storeys, never through walls.

Nothing on the island is invented where ESO has something. Greetings change with the story, from ESO's own greeting tables; the files do not say
whose table is whose, so `"voices"` in `content/real_quests.json` does. People ESO gives no words cannot be spoken to. `tools/loot.py TABLES LANG LOOT.csv cache/139`
writes what creatures and chests drop, counted from UESP's log of what players looted and brought down to a beginner's level. Still ours: what merchants
sell (ESO's servers know), how much a potion heals here, and the four skills Weapons, Blocking, Stealth and Lockpicking.

Everything on the island can be reached on foot, and all twelve quests were played that way by a test player (`scripts/walker.gd`) that walks, climbs, jumps,
swims, fights foes at full strength, drinks, loots and dresses like anybody else. `--world=139 --offline=1 --walkable=1` writes `cache/139/walk.bin`, the ground a
person really fits on (about 4 minutes); `tools/reachable.py cache/139 content/139.json` lists what lies off it; `tools/trim_nav.py cache/139 content/139.json` then takes
the creatures' ground out of the walls. `--quest=1 --only=q3995 --foot=1` plays a quest online, `--offline=1 --goto=all` visits every place there is, `--goto=x,y,z;x,y,z`
walks between places and `--floors=x0,x1,z0,z1,y` prints the floor heights. The Battered Chest in Orkey's Hollow stands on an ice pillar where ESO's data puts it: one jumps there.
Hollows below sea level that the sea does not reach are dry land. Needles and twigs don't stop anybody, trunks do. Players step up to 0.55 m without a jump (ours).

Skyshards, books, bookshelves and gathering nodes share one system. `tools/find_spots.py` finds the places in UESP's location log, `tools/finds.py` adds them to the
content file and writes `cache/139/finds.json` (names, items, models, book texts: keep it local), and `tools/export_prop.py cache/props mN=N ...` exports the models.
How many nodes are grown at once, how soon others come up and how much one gives are ours. `--finds=all --offline=1` checks every spot; `--finds=3` tries three of each kind.
`locks` in `content/N.json` names the part of a quest from which a door opens (the way out is always free); `doors` adds doors the tables do not hold.
The portal in Hozzin's Folly is one: its place in the mine and its look are our own guess. So are the arms of the skeletons.
Test: `--quest=1 --only=q3988 --glide=0.3` plays one through and prints what is said.

## Checks
```
godot --headless --path . --fixed-fps 60 -- --world=300 --walk=1     # stand at every wayshrine
godot --headless --path . -- --world=139 --fight=1                   # fight the first hostile creature (needs a server)
godot --headless --path . -- --nettest=5000 --dx=0.4 --name=Aila     # needs a running Godhead server
```

## Not done yet
Race-specific face shapes (everyone but Khajiit and Argonians shares one face per sex), moving fingers and faces, music and speech,
low-detail distance meshes, and one server process holding several worlds (each world uses its own save file for now).
`cache/` is converted game data: keep it local, never commit it.

## Shared creatures

Online, the server owns creatures, fights, health and death; the client draws what it reports and
sends hits. Without a server nothing fights: the rules exist once, in Godhead's `eso_creatures.py`.
Creatures come from `content/N.json`. They walk on `cache/N/nav.bin`, which `PLAY.bat` makes on
first start; after moving a creature, delete that file or run Godot with `--world=N --bake=1`, and restart the server.

Checks against a running server: `--fight=1` (attack), `--fight=watch` (look on from a second
client), `--fight=lose` (stand still and die).

## Bal Foyen, the second land

World 140 is made like the first, nearly all of it from the same tools: `export_world.py 140`, `eso_doors.py`, `surfaces.py`, then `--bake=1` and `--walkable=1`,
`crowd_spots.py`, `find_spots.py`, `chest_spots.py`, `finds.py` and `trim_nav.py` with UESP's location log of that zone. Its quests stand in `content/real_quests_140.json`
(run `local_quests.py` for world 139 first, then for 140: one `talk.json` holds both). If By Sea, then Crossroads, where one chooses between Breaking the Tide at the docks and
Zeren in Peril at the fort; and Salt of the Earth, Finding the Family, Unorthodox Tactics and The Bard of Hounds. Warning Davon's Watch is left out: it ends in Stonefalls.
ESO's: every word, step and marker, who gives what, and the looks. From UESP's log: where people, soldiers, foes, finds and chests are. Ours: how many foes, that nobody walks ahead
to show the way, the size of the attacks on docks and fort, and `sea_level` 93 in `cache/140/world.json`, told from where docks float, foam and shells lie. Ponds have no water yet.
`"onward"` in `content/139.json` takes a player over when Escape from Bleakrock ends. `"shrines"` are the wayshrines: E there opens the map to travel. The server keeps which ones a character knows and where they stand in each land.

## The map

M opens ESO's own map: its pictures, the towns and dungeons with a map of their own, and every place with its sign. `tools/export_map.py CACHE 139 140 300` takes
them from your install in a few seconds (`CACHE/N/map.json`, `CACHE/ui/maps`). Wheel: nearer or farther, drag: move, right click: from a town or cave to the land, click on a
sign: into the town or cave, F: a mark of one's own, which the compass shows too. Beside it stand the quests (a click follows one) and the lands. At a wayshrine E opens it to travel: known wayshrines
shine, a click asks and goes, also to another land. Places appear once one has come near; the server keeps which (the deed `place`, table `found`).
ESO's: pictures, positions, names, signs, the size of window and signs, ten steps of zoom. A sign stays hollow until the quests ESO lists for that place are done, and the compass shows places from 250 metres. Ours: 45 metres count as near, and when the
town's map opens by itself. Not there: the map of all Tamriel, paying to travel from anywhere, filters and key. A land without `map.json` keeps the list at its wayshrines.
Checks: `python3 server/test_places.py`, and `--mapshot=PREFIX --glide=1.2` with a server walks past every place and takes pictures.

## Races

`tools/export_person.py` shapes one shared body into each race with the game's own shaping rigs (files 127349
male, 127345 female). Each holds 125 labelled poses such as `Altmer::face::Handsome` and `Orc::body::Muscular`.
In `content/people.json` set `race` (Altmer, Argonian, Bosmer, Breton, Dunmer, Imperial, Khajiit, Nord, Orc, Redguard),
`face` and `build`. Khajiit and Argonians also need their own head part (3 and 2). Fingers and lips follow the
bones each part lists itself. `tools/lineup.tscn` draws a studio line-up to check the result.

## People from the game's own records

`content/people.json` now only needs an NPC number: `"maesa": {"npc": 24361}`. `tools/npc_look.py` follows it through
the depot (table 8 NPC -> 6 -> 7 body lists, 136 look, 124 outfit, 88 garments, 81 colours) for race, sex, build,
face, hair, beard, skin tone, clothes and dyes. Where the game allows several options, the NPC number picks one, so
a person always looks the same here. Still approximate: which pose sits at which corner of the face and build
triangles, the 26 fine face sliders, eye colour, face markings and wrinkles (read, not drawn), and how a skin tone is
blended. Where people stand and what they say is ours; names and roles come from UESP (CC BY-SA).

`content/kinds.json` sets how each type behaves: speeds, who helps whom, special moves. The server and the client both read it.
Movement follows the program: jump 5.8 m/s, gravity 14.6, run 6.706, sprint 10.06, backwards at most 4.359, swimming 0.6 of that, wading 0.75, a body 0.3 m thick and 1.9 m high,
slopes up to 54 degrees. One faces where the camera looks and steps forwards, sideways or back. `--moves=1 --offline=1` measures it. Other players are shown the same way: each client sends where its player looks and whether they jump, fall or swim
(`--moves=1 --watch=60` online shows oneself as the others see one). Who lands faster than 14 metres a second is hurt: ESO's program reports a share, the speed out of 56 or the height plus 14 out of 80,
whichever is less; that this is the share of full health one loses is ours, since ESO's server decides it.
The sky (`scripts/sky.gd`) runs by ESO's clock with its two moons and its weather: kinds and likelihoods per region, drawn beforehand for 30 days. Rain, snow, dust and lightning (`scripts/rain.gd`) move by the program's own rules; `--hour=13 --weather=3` shows one kind for a picture. A change takes 10 s (ours); wet ground, splashes and their sounds are missing.
`tools/sound_trees.py CACHE content/sounds.json`, after `export_sounds.py`, reads how ESO puts each sound together: which files at once or in turn, how loud, high and late, how each fades with distance, how long it takes to come in and go, and the mix of its own for what the player does. What plays there is ESO's then, not ours. The volume sliders are shares as in ESO, and while somebody speaks the rest steps back by ESO's own curves.
The mount on the character screen: `tools/export_creature.py CACHE/creatures mount=78344,Idle=71010` (Sorrel Horse; who owns what is up to the server).
Controls are the ones ESO starts with (read from the program): Shift sprint, Ctrl sneak, C character, V own eyes, Num Lock runs on; F9 flies and End walks instead of running (ours; ESO gives walking no key), Q or the same direction twice to dodge, click to attack, hold and let go for a heavy attack,
right mouse button block, click while blocking to bash (or to break free when held). The green bar is stamina: all of these cost some.
Block an enemy's heavy blow and it is Off Balance: that is the moment for a heavy attack. Red ground is about to be hit, and a dodge
does not help there unless it takes you out of it.
E takes loot, opens chests, talks and trades. I opens the bag, 1 and 2 drink a healing draught or a draught of vigor.
A lock has five pins, by the program's own rules (`scripts/things.gd`): choose one with the mouse, hold the click, let go while it shakes. Too early and it springs back; too long and it starts anew and wears the pick,
which breaks after about seven of these. Merchants: double click or E, right click to buy several; what one sold can be bought back until one leaves the game.
Offline play keeps the older, simpler creature behaviour: no special moves, group help or patrols.

`tools/export_clips.py cache/people Sneak=527975:loop SneakIdle=309713:loop Sneak2=139279:loop SneakIdle2=139275:loop SneakB=658157:loop SneakIdleB=560381:loop Block=36653:loop Block1=1750:loop Block2=1786:loop BlockS=1726:loop BlockB=262901:loop Out1=1998 Away1=1996 OutS=55946 AwayS=55918 Out2=2002 Away2=2001 AwayB=33705 OutF=46900 AwayF=46899 IdleF=734845:loop RunF=50545:loop WalkF=72635:loop SprintF=527737:loop SneakF=527975:loop SneakIdleF=309713:loop BlockF=233199:loop BashF=170449 SwingF=2656799 ChargeF=176959+176961 HoldF=176967:loop SmashF=176963 SwingB=186777+186771+254655 ChargeB=186949+186943 HoldB=186947:loop SmashB=186953 Idle1=1755:loop Idle2=1788:loop IdleB=46580:loop Run1=179729:loop Run2=47926:loop RunB=47927:loop Walk1=181231:loop Walk2=53774:loop WalkB=187151:loop Attack=738121+738129+738123@0.6 Swing1=606893+606897+606901@0.6 Swing2=609711+609719+609713@0.6 Shoot=624001 Pick=1153275:loop Drink=638845 Pickup=3259231 RollF=263117 RollB=263385 RollL=263589 RollR=263587 Charge1=607037+607029 Hold1=607033:loop Smash1=607039+607031@0.8 Charge2=609697+609689 Hold2=609693:loop Smash2=609699+609691@0.8 Bash1=57592 BashS=254373 Bash2=58618 BashB=262897 Sprint=1931:loop Sprint@F=609463:loop Sprint1=527737:loop Sprint2=135799:loop SprintB=138489:loop Tired=806843:loop Dash=1929:loop Dash@F=544277:loop RunBack=694199:loop RunLeft=631219:loop RunRight=631221:loop RunFL=527419:loop RunFR=527421:loop RunBL=527423:loop RunBR=527425:loop RunBack1=176703:loop RunLeft1=178047:loop RunRight1=178089:loop RunBack2=182025:loop RunLeft2=182031:loop RunRight2=182037:loop RunBackB=188433:loop RunLeftB=188457:loop RunRightB=188459:loop RunBackF=307285:loop RunLeftF=307291:loop RunRightF=307297:loop Stroll=1945:loop JumpUp=1927 InAir=1925:loop Landing=1922 LandingRun=1923 Falling=1911:loop FallLand=1909 JumpUpA=528887 InAirA=528883:loop LandingA=239197 LandingRunA=528321 FallingA=529411:loop FallLandA=529337 Swim=95104:loop SwimSlow=95105:loop SwimIdle=95103:loop SwimBack=95678:loop SneakBack=527967:loop SneakLeft=528031:loop SneakRight=527971:loop WalkBack=1946:loop WalkLeft=693391:loop WalkRight=693393:loop WalkBackA=312597:loop WalkLeftA=312605:loop WalkRightA=177723:loop`
writes the animations all people share beyond the basic set. The numbers are not picked by eye: `cache/stats/moves.csv` (from
`tools/eso_tables.py`) lists, for each weapon stance, which clip ESO plays for idle, walk, run, block, sneak and so on, for men and for
women. `X@F` is what a woman plays for `X`.

`tools/export_poses.py content/people.json cache/stats cache/people cache/weapons` gives everybody their own ESO posture: how they stand,
their fidgets, their walk and what they hold (a mug, a hammer, a rake). People whose record names no posture have ESO's standard stand.

Weapons stay sheathed until a fight (`scripts/arms.gd`): one-handed ones on the left hip, two-handed ones, bows and shields on the back.
`tools/export_weapons.py cache/weapons 361 362 363 364 285 283 293 492 356 1116 1117 527 495 517` converts the ones we use, and
`"arms": [numbers]` in `content/kinds.json` or on one person says who carries what. Z draws or puts away by hand.

E talks, E again agrees, walking away declines, J opens the journal. `content/quests.json` is for quests of one's own and is empty: every quest
on the island is ESO's. Quests, gold and skills need the server. Headless checks: `--quest=1 --only=q3988` plays a quest,
`--quest=look` prints the journal, `--fall=1` drops the player under the world, `--where=1` lists the floors around each person.

`tools/crowd_spots.py` finds where NPCs stand from the location log a person can download from UESP's log viewer.
Checked on eight people recorded in 3D it is 1 to 3.5 m off. It gives no heights: `--bake=1 --from=x,y,z --radius=2000 --out=FILE`
maps the walkable ground for it, and `--where=1` shows who ended up on the wrong storey.

`content/items.json` holds items, drops, locks and wares (our own writing); `scripts/things.gd` shows them. Loot, bag, chests and trade need the server.
`tools/export_prop.py cache/props chest=168531` converts the treasure chest with its own opening motion.
`tools/chest_spots.py` finds where chests appear from the same UESP location log. `--chests=1 --offline=1` checks that every spot leaves room to stand,
`--loot=NAME` plays kill, loot, lock, sell, buy and drink through the server with that trader.

## Light and materials

The world is lit the way the real game lights it, in shaders of our own (`shaders/light.gdshaderinc` has the formulas). `tools/export_world.py` brings over, from your own installation, each model's surface-detail, shine and two-layer blending pictures, its true normals and corner colours, the painted ground tint, and skies: sun, sky, fog and cloud colours for day, dusk and night plus the reflection picture.

Also in shaders of our own, each after what the real one does: banks of mist and low cloud (two running pictures on a bent sheet, thin at the rims and near solid things), pictures that run or glow by the hour,
small bumps on top of a model's own, soft edges where see-through things meet solid ones, shafts of sunlight (`rays.gdshader`) and the last sharpening (`crisp.gdshader`). How strong the shafts are comes with each of ESO's
skies; the blur of what is far away on the character screens is our own value. Worlds exported before this: `tools/refresh_looks.py CACHE/WORLD ...` and then `export_world.py N CACHE/N --again` add what is new without exporting them again. Not done yet: reflections of the scene in water,
distortion and the glass-like effect materials.

- A game day lasts 20955 seconds, like the real one. `--hour=12` holds the clock.
- The sun's path is ESO's: a circle 65 degrees high at noon, 15 below the ground at midnight; full day while it is above 45 degrees, dusk and dawn between 30 and 5, full night from 10 below. Its light comes from higher up than the sun itself.
- The camera is ESO's: 2 to 10 metres behind (2.5 at first), half a metre a notch, then through one's own eyes; 50 degrees high unless the settings say otherwise; one count of the mouse turns it 0.002 radians sideways and 0.0015 up, times the look speed (0.85 at first); beside the shoulder, the less the further back. Twice the same key within 185 ms is a dodge.
- Our own choices, not the game's: how fast the clouds drift, the ripples on the water, and extra general light in caves until lamps are lights.
- Colours are shown as they are, without a film curve, and haze adds its light and hides only the share ESO names: both checked against players' pictures.
- ESO's simplest pictures (DXT1) can have holes, which Vulkan would paint black in Godot. `tools/cutouts.py FOLDER` gives them a real see-through part; the exporters do it themselves.
- A sky's haze has a start, an end, how much it hides, and a lower and an upper edge, in that order. Until January 2027 the last three were mixed up here, so every sky was too hazy high up.
- The size of a ground picture (table 41) is not in metres: a 3 is 4.36 m, measured by matching ESO's own stones with a picture of the real screen. Where a pattern begins is not known, so stones lie elsewhere than in the game, except on the character screen.
- Clouds lie on ESO's own sky dome, the model SKY_DAY_DomeTemplate001 (124459): one layer flat overhead, a band that goes round twice and one that goes round four times. Its rings are in `shaders/sky.gdshader`. Every layer has a switch in the sky's record, and some are off. The fourth, special layer is not shown yet.
- ESO's only colour table for everyday use (607447) changes nothing at all, so there is no colour grading to copy. Two others belong to special states.
- ESO's lamps throw no shadows of their own.
- Some models carry others: a portal's frame its swirl, for one. `tools/attached.py` finds them, and `tools/export_world.py` puts them in their places.
- Before anything is added that the real game has: look for it in the game's code and tables first, and do what they do. Only what the real server would send may be made up.
- Judge looks with Forward+, not with OpenGL: the latter adds lights up differently and hides such faults.
- People, clothes, hair, creatures and weapons have all three pictures ESO has of each: colour, bumps and shine, and the models' own normals. Dyes change the shine as well (table 81: +45 the shine's colour, +57 glow, +61 how sharp, +65 rim): that is what tells cloth from steel. Caches from before keep working, they just stay flat; `tools/skin_creatures.py OLD NEW` brings creatures up to date without touching their moves.
- People speak with ESO's own voices: `tools/export_speech.py CACHE content content/real_quests.json content/real_quests_140.json` finds the recording of every line that can be shown (`tools/voice_files.py` tells how) and writes `cache/speech`. `tools/export_music.py CACHE` brings the music of each land, for fights, caves, the title screen and death. Both need `$WW2OGG`, the folder of a built ww2ogg (github.com/hcs64/ww2ogg, not part of this). What happens between two pieces is ESO's own list of 449 rules: fading or waiting for the beat, the last chord of a fight, a minute of silence between two exploring pieces. Intro Music and Combat Music are in the settings. Ours, because the server decides it: `CAVE` music in every cave, when an exploring piece makes way for the next (after one round), and which; that a fight's music waits 4 seconds for the next blow. Remarks people make in passing are matched, too (tables 94 and 26), but not used yet.
- Start it with Vulkan or Direct3D 12 (the usual way). In the simple OpenGL way sunlit snow turns all white and water black; `renderer.txt` says which one ran.
- ESO's correction of the whole picture (levels, contrast, saturation per place, `colorcorrection`) is not done: bright snow facing the sun can still burn out. The skies (table 135) hold no numbers for it. What they do name, at +625, is a sun flare: table 158, a list of up to ten spots with picture, place on the line through the sun, size and colour; not drawn yet. ESO works out its weather in the client, from the clock: a region has four kinds, each with a likelihood, and there is a new draw every hour of the game.
- It draws with Forward+ and falls back to OpenGL on graphics cards without Vulkan.
