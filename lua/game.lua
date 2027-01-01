-- What addons ask about the game, answered from the client's own state. F is refreshed every frame by host.tick from E:facts():
--   me {name race cls alliance gender level hp hpmax st stmax mg mgmax x y z yaw combat crouch sight dead zone place id}
--   foe {name hp hpmax hostile level dist} or nothing, gold, room {used, size}, bag [{id name kind text count value}],
--   quests [{name text count need done story}], talk {who text answers}, ask {name action}
local E, host, api = ...
local G, call_ = _G, host.call
local F = { me = {}, bag = {}, quests = {}, room = { 0, 0 }, gold = 0 }
local C = api.constants
local HP, ST, MG = C.COMBAT_MECHANIC_FLAGS_HEALTH, C.COMBAT_MECHANIC_FLAGS_STAMINA, C.COMBAT_MECHANIC_FLAGS_MAGICKA

-- people -------------------------------------------------------------------------------
local function unit(tag) if tag == "player" then return F.me elseif tag == "reticleover" then return F.foe elseif tag == "interact" and F.talk then return { name = F.talk.who } end end
local function of(name, key, other) G[name] = function(tag) local u = unit(tag) local v = u and u[key] if v == nil then return other end return v end end
function DoesUnitExist(tag) return unit(tag) ~= nil end
of("GetUnitName", "name", "") of("GetRawUnitName", "name", "") of("GetUnitRace", "race", "") of("GetUnitClass", "cls", "") of("GetUnitLevel", "level", 1) of("GetUnitEffectiveLevel", "level", 1) of("GetUnitAlliance", "alliance", 0)
of("GetUnitGender", "gender", C.GENDER_MALE) of("GetUnitZone", "zone", "") of("IsUnitInCombat", "combat", false) of("IsUnitDead", "dead", false) of("GetUnitCaption", "caption", "") of("GetUnitDisplayName", "account", "")
function IsUnitPlayer(tag) return tag == "player" end
function IsUnitOnline(tag) return tag == "player" end
function IsUnitDeadOrReincarnating(tag) return IsUnitDead(tag) end
function GetUnitType(tag) return tag == "player" and C.UNIT_TYPE_PLAYER or unit(tag) and C.UNIT_TYPE_MONSTER or C.UNIT_TYPE_INVALID end
function GetUnitReaction(tag) local u = unit(tag) if tag == "player" then return C.UNIT_REACTION_PLAYER_ALLY end return u and (u.hostile and C.UNIT_REACTION_HOSTILE or C.UNIT_REACTION_NEUTRAL) or C.UNIT_REACTION_DEFAULT end
function GetUnitReactionColor(tag) local u = unit(tag) if u and u.hostile then return 0.85, 0.19, 0.19 end return 0.77, 0.76, 0.62 end
function GetUnitReactionColorType() return 0 end
function IsUnitAttackable(tag) local u = unit(tag) return u ~= nil and u.hostile == true end
function GetUnitPower(tag, kind)
    local u = unit(tag)
    if not u then return 0, 0, 0 end
    local a, b = "hp", "hpmax"
    if kind == ST then a, b = "st", "stmax" elseif kind == MG then a, b = "mg", "mgmax" elseif kind ~= HP then return 0, 0, 0 end
    return u[a] or 0, u[b] or 0, u[b] or 0
end
-- the first few percent of what the character sheet asks; the rest shows as 0
function GetPlayerStat(k) local m = F.me if k == C.STAT_HEALTH_MAX then return m.hpmax or 0 elseif k == C.STAT_STAMINA_MAX then return m.stmax or 0 elseif k == C.STAT_MAGICKA_MAX then return m.mgmax or 0 end return 0 end
function GetUnitPowerInfo(tag, i) local k = 2 ^ ((i or 1) - 1) local a, b, c = GetUnitPower(tag, k) if b == 0 then return nil end return k, a, b, c end
function GetUnitStealthState(tag) if tag ~= "player" or not F.me.crouch then return C.STEALTH_STATE_NONE end return F.me.sight and F.me.sight > 0 and C.STEALTH_STATE_DETECTED or C.STEALTH_STATE_HIDDEN end
function AreUnitsEqual(a, b) return a == b end
function GetUnitNameHighlightedByReticle() return F.foe and F.foe.name or "" end
function IsGameCameraUnitHighlightedAttackable() return F.foe ~= nil and F.foe.hostile == true end
function GetDisplayName() return "@" .. (F.me.account or "Local") end
function GetCurrentCharacterId() return tostring(F.me.id or 1) end
function GetNumCharacters() return 1 end
function GetCharacterInfo() local m = F.me return m.name or "", m.gender or 0, m.level or 1, 0, 0, m.alliance or 0, tostring(m.id or 1), 0 end
function GetUnitWorldPosition(tag) local u = tag == "player" and F.me if not u or not u.x then return 0, 0, 0, 0 end return F.me.zone_id or 0, math.floor(u.x * 100), math.floor(u.y * 100), math.floor(u.z * 100) end
GetUnitRawWorldPosition = GetUnitWorldPosition
function GetMapPlayerPosition(tag) if tag ~= "player" then return 0, 0, 0, false, false end local m = F.me return (m.x or 0) / (m.width or 1), (m.z or 0) / (m.width or 1), m.yaw or 0, true, false end
function GetPlayerCameraHeading() return F.me.yaw or 0 end
function GetWorldName() return "Amaranth" end
function GetMaxLevel() return 50 end
function IsPlayerActivated() return F.me.name ~= nil end
function IsGameCameraActive() return true end
function GetUIPlatform() return C.UI_PLATFORM_PC or 0 end
function GetPlayerActiveZoneName() return F.me.zone or "" end
function GetPlayerActiveSubzoneName() return F.me.place or "" end
function GetPlayerLocationName() return F.me.place ~= "" and F.me.place or F.me.zone or "" end
function GetMapName() return F.me.zone or "" end
function GetZoneNameByIndex() return F.me.zone or "" end
function GetUnitZoneIndex() return 1 end
function GetCurrentMapZoneIndex() return 1 end
function GetZoneId() return F.me.zone_id or 0 end

-- money and things ---------------------------------------------------------------------
function GetCurrentMoney() return F.gold or 0 end
function GetCurrencyAmount(kind) return kind == C.CURT_MONEY and F.gold or 0 end
function GetCarriedCurrencyAmount(kind) return kind == C.CURT_MONEY and F.gold or 0 end
function GetMaxPossibleCurrency() return 2000000000 end
function IsCurrencyValid(kind) return kind ~= C.CURT_NONE and kind ~= nil end
function CanCurrencyBeStoredInLocation(kind, where) return kind == C.CURT_MONEY and where == C.CURRENCY_LOCATION_CHARACTER end
function GetCurrencyName(kind, one) return kind == C.CURT_MONEY and "Gold" or "" end
local function thing(bag, slot) if bag == C.BAG_BACKPACK and slot then return F.bag[slot + 1] end end
local function icon(q) return "amaranth/" .. q.id end
local TYPE = { potion = "ITEMTYPE_POTION", tool = "ITEMTYPE_LOCKPICK", trophy = "ITEMTYPE_TRASH" }
function GetBagSize(bag) return bag == C.BAG_BACKPACK and F.room[2] or 0 end
GetBagUseableSize = GetBagSize
function GetNumBagUsedSlots(bag) return bag == C.BAG_BACKPACK and #F.bag or 0 end
function GetNumBagFreeSlots(bag) return GetBagSize(bag) - GetNumBagUsedSlots(bag) end
function CheckInventorySpaceSilently(n) return GetNumBagFreeSlots(C.BAG_BACKPACK) >= (n or 1) end
function HasItemInSlot(bag, slot) return thing(bag, slot) ~= nil end
function GetItemName(bag, slot) local q = thing(bag, slot) return q and q.name or "" end
function GetSlotStackSize(bag, slot) local q = thing(bag, slot) return q and q.count or 0, 200 end
function GetItemTotalCount(bag, slot) return (GetSlotStackSize(bag, slot)) end
function GetItemInfo(bag, slot)
    local q = thing(bag, slot)
    if not q then return "", 0, 0, false, false, C.EQUIP_TYPE_INVALID, 0, 0, 0 end
    local good = q.kind == "trophy" and q.value < 20 and C.ITEM_DISPLAY_QUALITY_TRASH or C.ITEM_DISPLAY_QUALITY_NORMAL
    return icon(q), q.count, q.value, true, false, C.EQUIP_TYPE_INVALID, 0, good, good
end
function GetItemType(bag, slot) local q = thing(bag, slot) return q and C[TYPE[q.kind] or ""] or C.ITEMTYPE_NONE, 0 end
function GetItemSellValueWithBonuses(bag, slot) local q = thing(bag, slot) return q and q.value or 0 end
function GetItemInstanceId(bag, slot) local q = thing(bag, slot) return q and HashString(q.id) or nil end
function GetItemId(bag, slot) return GetItemInstanceId(bag, slot) or 0 end
function GetItemUniqueId(bag, slot) return GetItemInstanceId(bag, slot) end
function GetItemDisplayQuality(bag, slot) return (select(9, GetItemInfo(bag, slot))) end
GetItemFunctionalQuality = GetItemDisplayQuality
function GetItemFilterTypeInfo(bag, slot) local q = thing(bag, slot) if q and q.kind == "potion" then return C.ITEMFILTERTYPE_CONSUMABLE end return C.ITEMFILTERTYPE_MISCELLANEOUS end
function GetItemLink(bag, slot) local q = thing(bag, slot) return q and ("|H1:item:" .. HashString(q.id) .. ":" .. q.id .. "|h[" .. q.name .. "]|h") or "" end
local function linked(link) local id = tostring(link):match("item:%d+:([^|]+)") for _, q in ipairs(F.bag) do if q.id == id then return q end end end
function GetItemLinkName(link) local q = linked(link) return q and q.name or "" end
function GetItemLinkIcon(link) local q = linked(link) return q and icon(q) or "" end
function GetItemLinkFlavorText(link) local q = linked(link) return q and q.text or "" end
function GetItemLinkValue(link) local q = linked(link) return q and q.value or 0 end
function IsItemUsable(bag, slot) local q = thing(bag, slot) return q ~= nil and q.kind == "potion", false end
function UseItem(bag, slot) local q = thing(bag, slot) if q then E:deed("use", q.id) end end
function IsProtectedFunction() return false end

-- quests -------------------------------------------------------------------------------
local function quest(i) return F.quests[i] end
function GetNumJournalQuests() return #F.quests end
function IsValidQuestIndex(i) return quest(i) ~= nil end
function GetJournalQuestInfo(i)
    local q = quest(i)
    if not q then return "", "", "", 0, "", false, false, 0, false, 0, 0 end
    return q.name, q.story or "", q.text, 0, "", q.done, true, F.me.level or 1, false, C.QUEST_TYPE_NONE, C.ZONE_DISPLAY_TYPE_NONE or 0
end
function GetJournalQuestName(i) local q = quest(i) return q and q.name or "" end
function GetJournalQuestLevel() return F.me.level or 1 end
function GetJournalQuestType() return C.QUEST_TYPE_NONE end
function GetJournalQuestIsComplete(i) local q = quest(i) return q ~= nil and q.done end
function GetJournalQuestLocationInfo() return F.me.zone or "", "", 1, 0 end
function GetJournalQuestStartingZone() return 1 end
function GetJournalQuestZoneStoryZoneId() return F.me.zone_id or 0 end
function GetJournalQuestNumSteps(i) return quest(i) and 1 or 0 end
function GetJournalQuestStepInfo(i) local q = quest(i) return q and q.text or "", C.QUEST_STEP_VISIBILITY_HINT and nil, C.QUEST_STEP_COMPARISON_TYPE_AND or 0, "", q and 1 or 0 end
function GetJournalQuestNumConditions(i) return quest(i) and 1 or 0 end
function GetJournalQuestConditionInfo(i)
    local q = quest(i)
    if not q then return "", 0, 0, false, false, false, false, 0 end
    local n = math.max(1, q.need or 0)
    return q.text .. ((q.need or 0) > 1 and (": %d / %d"):format(q.count, q.need) or ""), q.count or 0, n, false, q.done, false, true, 0
end
local followed = 1
function GetNumTracked() return #F.quests end
function GetTrackedByIndex(i) return C.TRACK_TYPE_QUEST, i, 0 end
function GetTrackedIsAssisted(_, i) return i == math.min(followed, #F.quests) end
function GetIsTracked(_, i) return quest(i) ~= nil end
function SetTrackedIsAssisted(_, i, on) if on then followed = i host.fire("EVENT_QUEST_CONDITION_COUNTER_CHANGED", i) end return true end

-- talking and what the crosshair is on ------------------------------------------------------
function GetGameCameraInteractableActionInfo() local a = F.ask if not a or not a[1] then return nil, nil, false, false, 0, nil, nil, false end return a[2], a[1], a[3] == true, false, C.ADDITIONAL_INTERACT_INFO_NONE or 0, nil, nil, false end
function GetChatterData() if not F.talk then return "", 0, false end return F.talk.text, #F.talk.answers, true end
function GetChatterGreeting() return F.talk and F.talk.text or "" end
function GetChatterOption(i) if F.talk and F.talk.answers[i] then return F.talk.answers[i], C.CHATTER_START_TALK or 0, 0, false, false, 0, 0 end return "Goodbye.", C.CHATTER_GOODBYE or 0, 0, false, false, 0, 0 end
function SelectChatterOption(i) E:deed("answer", tostring(i - 1)) end
function EndInteraction() E:deed("part", "") return true end
function GetInteractionType() return F.talk and C.INTERACTION_CONVERSATION or C.INTERACTION_NONE end
function GetAllUnitAttributeVisualizerEffectInfo() end

function GetOfferedQuestShareIds() end  -- nobody is offering anything
function GetIncomingFriendRequestInfo() return "", 0, "" end

-- colours ------------------------------------------------------------------------------
local TEXT, POWER = {}, { [HP] = { "722323", "da3030" }, [MG] = { "003683", "4ec7f4" }, [ST] = { "016964", "04966c" } }
for k, v in pairs(C) do local n = k:match("^INTERFACE_TEXT_COLOR_(.+)$") if n then TEXT[v] = n end end
local function hex(s) return tonumber(s:sub(1, 2), 16) / 255, tonumber(s:sub(3, 4), 16) / 255, tonumber(s:sub(5, 6), 16) / 255, 1 end
local QUALITY = { [0] = "c3c3c3", "ffffff", "2dc50e", "3a92ff", "a02ef7", "eeca2a", "ff8200" }
function GetInterfaceColor(kind, field)
    if kind == C.INTERFACE_COLOR_TYPE_TEXT_COLORS then return hex(E:colour(TEXT[field] or "NORMAL")) end
    if kind == C.INTERFACE_COLOR_TYPE_POWER_START then return hex((POWER[field] or POWER[HP])[1]) end
    if kind == C.INTERFACE_COLOR_TYPE_POWER_END or kind == C.INTERFACE_COLOR_TYPE_POWER then return hex((POWER[field] or POWER[HP])[2]) end
    if kind == C.INTERFACE_COLOR_TYPE_ITEM_QUALITY_COLORS then return hex(QUALITY[field] or "ffffff") end
    if kind == C.INTERFACE_COLOR_TYPE_CURRENCY then return hex("ffffff") end
    if kind == C.INTERFACE_COLOR_TYPE_CON_COLORS then return hex("d6d41f") end
    return hex("c5c29e")
end
function GetItemQualityColor(q) return hex(QUALITY[q] or "ffffff") end
function FormatTimeSeconds(s) s = math.max(0, math.floor(s or 0)) if s >= 3600 then return ("%d:%02d:%02d"):format(s / 3600, s / 60 % 60, s % 60), 1 end return ("%d:%02d"):format(s / 60, s % 60), 1 end
function GetTimeString() return os.date("%H:%M:%S") end
function GetDateStringFromTimestamp(t) return os.date("%m/%d/%Y", t) end
function GetFormattedTime() return tonumber(os.date("%H%M%S")) end
function ZoUTF8StringLength(s) return select(2, tostring(s):gsub("[^\128-\191]", "")) end
local SETTINGS = {}
for _, k in ipairs { "RESOURCE_NUMBERS", "SHOW_FRAMERATE", "SHOW_LATENCY", "SHOW_AVA_NOTIFICATIONS", "SHOW_NOVICE_HUB" } do if C["UI_SETTING_" .. k] then SETTINGS[C.SETTING_TYPE_UI .. "/" .. C["UI_SETTING_" .. k]] = "0" end end
function GetSetting(a, b) return SETTINGS[a .. "/" .. b] or "1" end
function SetSetting(a, b, v) SETTINGS[a .. "/" .. b] = tostring(v) end
function ResetSettingToDefault() end

-- keys: which key does what, by ESO's names for the actions
local KEYS = { UI_SHORTCUT_PRIMARY = "E", UI_SHORTCUT_SECONDARY = "R", UI_SHORTCUT_TERTIARY = "X", UI_SHORTCUT_QUATERNARY = "F", UI_SHORTCUT_NEGATIVE = "ALT", UI_SHORTCUT_EXIT = "ALT", DIALOG_PRIMARY = "E", DIALOG_SECONDARY = "R", DIALOG_NEGATIVE = "ALT", GAME_CAMERA_INTERACT = "E",
    TOGGLE_INVENTORY = "I", TOGGLE_JOURNAL = "J", ASSIST_NEXT_TRACKED_QUEST = "T", ACTION_BUTTON_9 = "Q", ACTION_BUTTON_3 = "1", ACTION_BUTTON_4 = "2", ACTION_BUTTON_5 = "3", ACTION_BUTTON_6 = "4", ACTION_BUTTON_7 = "5", ACTION_BUTTON_8 = "R", GAME_CAMERA_GAMEPAD_CHARGE = "E" }
local function key(action) local k = KEYS[action] return k and C["KEY_" .. k] or C.KEY_INVALID or 0 end
function GetHighestPriorityActionBindingInfoFromNameAndInputDevice(action) return key(action), 0, 0, 0, 0 end
GetHighestPriorityActionBindingInfoFromName = GetHighestPriorityActionBindingInfoFromNameAndInputDevice
local NAME = {}
for k, v in pairs(C) do local n = k:match("^KEY_([%w]+)$") if n and not NAME[v] then NAME[v] = #n == 1 and n or n:sub(1, 1) .. n:sub(2):lower() end end
function GetKeyName(code) return NAME[code] or "" end
function host.press(name, down)  -- a key of the keyboard went down or up while a window is open
    if not KEYBIND_STRIP then return false end
    for action, k in pairs(KEYS) do
        if k == name and action:find("^UI_SHORTCUT") and call_(down and KEYBIND_STRIP.TryHandlingKeybindDown or KEYBIND_STRIP.TryHandlingKeybindUp, KEYBIND_STRIP, action) then return true end
    end
    return false
end

-- telling addons what changed ----------------------------------------------------------
local was = {}
local function changed(key, v) if was[key] ~= v then local old = was[key] was[key] = v return true, old end return false end
local function power(tag, u, kind, a, b)
    local now, most = u and u[a], u and u[b]
    if now and changed(tag .. kind, now * 10000 + most) then host.fire("EVENT_POWER_UPDATE", tag, 1, kind, now, most, most) end
end
return function(f)
    F = f
    F.me, F.bag, F.quests, F.room, F.gold = F.me or {}, F.bag or {}, F.quests or {}, F.room or { 0, 0 }, F.gold or 0
    if not F.me.name then return end
    power("player", F.me, HP, "hp", "hpmax") power("player", F.me, ST, "st", "stmax") power("player", F.me, MG, "mg", "mgmax")
    if changed("foe", F.foe and F.foe.key) then host.fire("EVENT_RETICLE_TARGET_CHANGED") end
    power("reticleover", F.foe, HP, "hp", "hpmax")
    if changed("combat", F.me.combat) then host.fire("EVENT_PLAYER_COMBAT_STATE", F.me.combat) end
    if changed("crouch", GetUnitStealthState("player")) then host.fire("EVENT_STEALTH_STATE_CHANGED", "player", was.crouch) end
    if changed("dead", F.me.dead) and was.dead ~= nil then host.fire(F.me.dead and "EVENT_PLAYER_DEAD" or "EVENT_PLAYER_ALIVE") host.fire("EVENT_UNIT_DEATH_STATE_CHANGED", "player", F.me.dead) end
    local g, old = changed("gold", F.gold)
    if g and old then host.fire("EVENT_MONEY_UPDATE", F.gold, old, 0) host.fire("EVENT_CURRENCY_UPDATE", C.CURT_MONEY, C.CURRENCY_LOCATION_CHARACTER, F.gold, old, 0) end
    if changed("bag", F.bag_key) then host.fire("EVENT_INVENTORY_FULL_UPDATE") end
    if changed("quests", F.quests_key) then host.fire("EVENT_QUEST_LIST_UPDATED") end
    if changed("place", GetPlayerLocationName()) then host.fire("EVENT_ZONE_CHANGED", F.me.zone, F.me.place, true, 0, 0) end
    local who = F.talk and F.talk.who .. F.talk.text .. table.concat(F.talk.answers, "|")
    if changed("talk", who) then if who then host.fire("EVENT_CHATTER_BEGIN", #F.talk.answers, 0) else host.fire("EVENT_CHATTER_END") end end
end
