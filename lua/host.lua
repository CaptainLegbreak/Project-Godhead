-- ESO's addon world, on top of the client. Addons (and ESO's own interface files) see the functions ZeniMax documents; this file supplies
-- them. scripts/addons.gd is the other half: E draws controls, reads files and knows the game. An addon can reach neither E nor the disk.
local E, api = ...
local cost = {}
if E:get_meta("profile", false) then  -- where the time goes, for tests
    local real, watch = E, os.clock
    E = setmetatable({}, { __index = function(t, k) local f = function(_, ...) local t0 = watch() local r = real[k](real, ...) local c = cost[k] or { 0, 0 } cost[k] = c c[1] = c[1] + watch() - t0 c[2] = c[2] + 1 return r end rawset(t, k, f) return f end })
end
local type, tostring, tonumber, pairs, ipairs, select, unpack, pcall, floor = type, tostring, tonumber, pairs, ipairs, select, unpack, pcall, math.floor
local G, loadstring, newproxy, xpcall = _G, loadstring, newproxy, xpcall
local host = { doubts = {}, missing = {}, errors = {} }

-- what does not exist here yet ---------------------------------------------------------
local BLANK = { b = false, n = 0, s = "", x = nil }
local function answer(kinds)
    local n = #kinds
    if n == 0 then return end
    local r = {}
    for i = 1, n do r[i] = BLANK[kinds:sub(i, i)] end
    return unpack(r, 1, n)
end
local function stub(name, kinds, where)
    local function f(...)
        local k = where .. name
        host.missing[k] = (host.missing[k] or 0) + 1
        return answer(kinds)
    end
    return f
end

if debug.sethook and not E:get_meta("patient", false) then  -- an addon that never comes back is stopped instead of freezing the game
    local hook, watch = debug.sethook, os.clock
    host.guard = function(f)
        local t0 = watch()
        hook(function() if watch() - t0 > 10 then hook() error("stopped: it ran for more than 10 seconds", 2) end end, "", 1000000)
        return function() hook() end
    end
end
local function report(err)
    err = tostring(err)
    local n = host.errors[err]
    host.errors[err] = (n or 0) + 1
    if not n then E:say("error", err) end
end
local function trace(e) return tostring(e) .. "\n" .. host.traceback("", 2):sub(1, 900) end
local depth = 0
local function call(f, ...)  -- one addon's mistake stays its own
    local n, a = select("#", ...), { ... }
    depth = depth + 1
    local free = depth == 1 and host.guard and host.guard()
    local ok, r, r2 = xpcall(function() return f(unpack(a, 1, n)) end, trace)
    depth = depth - 1
    if free then free() end
    if not ok then report(r) return nil end
    return r, r2
end
host.traceback, host.call = debug.traceback, call

-- controls -----------------------------------------------------------------------------
-- What an addon holds is an opaque value, as in ESO. Behind it: el (the drawn thing), on (its handlers) and any fields the addon adds.
local back, known = setmetatable({}, { __mode = "k" }), {}
local CT = {}
for k, v in pairs(api.constants) do if k:sub(1, 3) == "CT_" then CT[k:sub(4)] = v end end
local KIND = { TopLevelControl = "TOPLEVELCONTROL", Control = "CONTROL", Label = "LABEL", Texture = "TEXTURE", Button = "BUTTON", StatusBar = "STATUSBAR", Backdrop = "BACKDROP",
    EditBox = "EDITBOX", Scroll = "SCROLL", Slider = "SLIDER", Cooldown = "COOLDOWN", Line = "LINE", Tooltip = "TOOLTIP", TextBuffer = "TEXTBUFFER", ColorSelect = "COLORSELECT",
    Compass = "COMPASS", MapDisplay = "MAPDISPLAY", TextureComposite = "TEXTURECOMPOSITE", Polygon = "POLYGON", Canvas = "CANVAS", Vector = "VECTOR", DebugText = "DEBUGTEXT" }
local TAG = {}
for tag, ct in pairs(KIND) do TAG[CT[ct] or ct] = tag end
local OBJECT = { Label = "LabelControl", Texture = "TextureControl", Button = "ButtonControl", StatusBar = "StatusBarControl", Backdrop = "BackdropControl", EditBox = "EditControl",
    Scroll = "ScrollControl", Slider = "SliderControl", Cooldown = "CooldownControl", Line = "LineControl", Tooltip = "TooltipControl", TextBuffer = "TextBufferControl",
    ColorSelect = "ColorSelectControl", Compass = "CompassDisplayControl", MapDisplay = "MapDisplayControl", TextureComposite = "TextureCompositeControl", Polygon = "PolygonControl", Canvas = "CanvasControl",
    TopLevelControl = "TopLevelWindow", Vector = "VectorControl", DebugText = "DebugTextControl" }
local M, class = {}, {}  -- methods every control has; methods by kind of control
local function methods(tag)
    local c = class[tag]
    if c and c.done then return c end
    c = c or {}
    class[tag] = c
    for _, o in ipairs { OBJECT[tag] or "Control", "Control" } do
        for name, kinds in pairs(api.objects[o] or {}) do
            if not c[name] then c[name] = M[name] or stub(name, kinds, tag .. ":") end
        end
    end
    for name, f in pairs(M) do if not c[name] then c[name] = f end end
    c.done = true
    return c
end
local function extend(tag) class[tag] = class[tag] or {} return class[tag] end

local function wrap(el, tag)
    if el == nil then return nil end
    local id = E:id(el)
    local c = known[id]
    if c then return c end
    c = newproxy(true)
    tag = tag or el.kind
    local s = { el = el, id = id, tag = tag, on = {}, own = {}, hid = not el.visible }
    local mt, own = getmetatable(c), s.own
    setmetatable(own, { __index = function(_, k) local cls = methods(tag) setmetatable(own, { __index = cls }) return cls[k] end })
    mt.__index, mt.__newindex = own, own
    mt.__tostring = function() return "control " .. tostring(el.title) end
    back[c], known[id] = s, c
    return c
end
local function S(c) local s = back[c] if not s then error("a control was expected", 3) end return s end
host.wrap = wrap
local root = wrap(E:screen(), "Control")
back[root].screen = true

-- handlers: control:SetHandler("OnClicked", f, "who"). Several can sit on one event under different names.
local watching = { OnUpdate = {}, OnEffectivelyShown = {}, OnEffectivelyHidden = {} }
local function run(c, event, ...)
    local s = back[c]
    local list = s and s.on[event]
    if not list then return end
    if #list == 1 then return call(list[1].f, c, ...) end
    local copy = {}
    for i, h in ipairs(list) do copy[i] = h.f end
    for _, f in ipairs(copy) do call(f, c, ...) end
end
function M.SetHandler(c, event, f, who, order, target)
    local s = S(c)
    who = who or ""
    local list = s.on[event] or {}
    for i, h in ipairs(list) do if h.who == who then table.remove(list, i) break end end
    if f then
        if order == api.constants.CONTROL_HANDLER_ORDER_BEFORE then table.insert(list, 1, { f = f, who = who }) else list[#list + 1] = { f = f, who = who } end
        E:listen(s.el, event)
    end
    s.on[event] = #list > 0 and list or nil
    if watching[event] then watching[event][c] = s.on[event] and true or nil end
end
function M.GetHandler(c, event, who)
    for _, h in ipairs(S(c).on[event] or {}) do if h.who == (who or "") then return h.f end end
end
local compiled = {}
local function compile(code, event, name)  -- the Lua inside <OnClicked> and the like
    local args = api.handlers[event] or "self"
    local key = args .. code
    if not compiled[key] then
        local f, err = host.loadstring("return function(...) local " .. args .. " = ... " .. code .. "\nend", "@" .. (name or "") .. ":" .. event)
        if not f then report(err) return nil end
        compiled[key] = f()
    end
    return compiled[key]
end

-- making controls: E hands back every new control, children before their parent
local function dress(list)
    if list == nil then return nil end
    local n, made = list:size(), {}
    for i = 0, n - 1 do
        local q = list[i]
        local c = wrap(q[0])
        made[i + 1] = c
        local on = q[1]
        for j = 0, on:size() - 1, 2 do
            local event, who = on[j]:match("^(.-):(.*)$")  -- handlers with different names live side by side, the same name replaces
            local f = compile(on[j + 1], event, q[2])
            if f then M.SetHandler(c, event, f, who) end
        end
    end
    for i = 1, n do run(made[i], "OnInitialized") end
    return made[n]
end
local function parent_el(p) if p == nil then return E:screen() end return S(p).el end
local function full(name, parent)  -- "$(parent)Name" works in Lua too
    if name and name:find("$(", 1, true) then name = name:gsub("%$%(parent%)", parent and M.GetName(parent) or "") end
    return name
end
local function create(tag, name, parent)
    name = full(name, parent)
    if name and name ~= "" and E:find(name) then error("Failed to create control '" .. name .. "'. Duplicate name.", 3) end
    return wrap(E:make(tag, name or "", parent_el(parent)), tag)
end
local function virtual(name, parent, template, suffix)
    name = full((name or "") .. tostring(suffix or ""), parent)
    if name ~= "" and E:find(name) then error("Failed to create control '" .. name .. "'. Duplicate name.", 3) end
    local list = E:grow(template, name, parent_el(parent))
    if list == nil then error("No virtual control called '" .. tostring(template) .. "'", 3) end
    return dress(list)
end

-- places and sizes
local POINT = {}
for _, p in ipairs { "TOPLEFT", "TOP", "TOPRIGHT", "LEFT", "CENTER", "RIGHT", "BOTTOMLEFT", "BOTTOM", "BOTTOMRIGHT" } do POINT[api.constants[p]] = p end
function M.SetAnchor(c, point, to, rel, x, y, only)
    local s = S(c)
    if type(to) == "string" then to = G[to] end
    E:anchor(s.el, POINT[point] or "TOPLEFT", to and not S(to).screen and S(to).el or nil, to and S(to).screen or false, POINT[rel or point] or "TOPLEFT", x or 0, y or 0,
        only == api.constants.ANCHOR_CONSTRAINS_X and "X" or only == api.constants.ANCHOR_CONSTRAINS_Y and "Y" or "")
    s.points = s.points or {}
    s.points[#s.points + 1] = { point, to, rel or point, x or 0, y or 0, only or api.constants.ANCHOR_CONSTRAINS_XY }
end
function M.ClearAnchors(c) local s = S(c) s.points = nil E:unanchor(s.el) end
function M.SetAnchorFill(c, to) M.ClearAnchors(c) M.SetAnchor(c, G.TOPLEFT, to, G.TOPLEFT) M.SetAnchor(c, G.BOTTOMRIGHT, to, G.BOTTOMRIGHT) end
function M.SetSimpleAnchorParent(c, x, y) M.ClearAnchors(c) M.SetAnchor(c, G.TOPLEFT, nil, G.TOPLEFT, x, y) end
function M.SetSimpleAnchor(c, to, x, y) M.ClearAnchors(c) M.SetAnchor(c, G.TOPLEFT, to, G.TOPLEFT, x, y) end
function M.GetNumAnchors(c) return E:anchors(S(c).el):size() end
function M.GetAnchor(c, i)
    local a = E:anchor_at(S(c).el, i or 0)
    if a == nil then return false, 0, nil, 0, 0, 0, api.constants.ANCHOR_CONSTRAINS_XY end
    return true, G[a[0]], a[1] ~= nil and wrap(a[1]) or M.GetParent(c), G[a[2]], a[3], a[4], a[5] == "X" and G.ANCHOR_CONSTRAINS_X or a[5] == "Y" and G.ANCHOR_CONSTRAINS_Y or G.ANCHOR_CONSTRAINS_XY
end
function M.SetDimensions(c, w, h) E:size(S(c).el, w or 0, h or 0) end
function M.SetWidth(c, w) E:size(S(c).el, w or 0, nil) end
function M.SetHeight(c, h) E:size(S(c).el, nil, h or 0) end
function M.SetDimensionConstraints(c, a, b, x, y) E:limits(S(c).el, a or 0, b or 0, x or 0, y or 0) end
local function rect(c) return E:rect(S(c).el) end
function M.GetScreenRect(c) local r = rect(c) return r.x, r.y, r.z, r.w end
function M.GetLeft(c) return rect(c).x end
function M.GetTop(c) return rect(c).y end
function M.GetRight(c) return rect(c).z end
function M.GetBottom(c) return rect(c).w end
function M.GetWidth(c) local r = rect(c) return r.z - r.x end
function M.GetHeight(c) local r = rect(c) return r.w - r.y end
function M.GetDimensions(c) local r = rect(c) return r.z - r.x, r.w - r.y end
function M.GetDesiredWidth(c) return S(c).el.want.x end
function M.GetDesiredHeight(c) return S(c).el.want.y end
function M.GetCenter(c) local r = rect(c) return (r.x + r.z) / 2, (r.y + r.w) / 2 end
function M.IsPointInside(c, x, y, l, t, r_, b) local r = rect(c) return x >= r.x + (l or 0) and x <= r.z + (r_ or 0) and y >= r.y + (t or 0) and y <= r.w + (b or 0) end
local function attribute(name, key, words)  -- settings the drawing side keeps as ESO's own XML words
    M["Set" .. name] = function(c, v) E:attr(S(c).el, key, words and words[v] or tostring(v)) S(c)[key] = v end
end
attribute("ResizeToFitDescendents", "resizeToFitDescendents")
attribute("ExcludeFromResizeToFitExtents", "excludeFromResizeToFitExtents")
function M.GetResizeToFitDescendents(c) return E:get_attr(S(c).el, "resizeToFitDescendents") == "true" end
function M.SetResizeToFitPadding(c, w, h) E:padding(S(c).el, w or 0, h or 0) end

-- the tree
function M.GetName(c) return S(c).screen and "GuiRoot" or S(c).el.title end
function M.GetId(c) return S(c).id end
function M.GetType(c) return CT[KIND[S(c).tag] or "CONTROL"] or 0 end
function M.GetParent(c)  -- remembered here, because this is asked very often
    local s = S(c)
    if s.screen then return nil end
    if not s.up then local p = E:parent(s.el) s.up = p == nil and root or wrap(p) end
    return s.up
end
function M.GetOwningWindow(c) local at = c while true do local p = M.GetParent(at) if p == nil or p == root then return at end at = p end end
function M.SetParent(c, p) S(c).up = p or root E:adopt(S(c).el, parent_el(p)) end
function M.GetNumChildren(c) return E:kids(S(c).el) end
function M.GetChild(c, i) return wrap(E:kid(S(c).el, i - 1)) end
function M.GetNamedChild(c, n) return wrap(E:find(M.GetName(c) .. n)) end
function M.IsChildOf(c, p) local at = M.GetParent(c) while at do if at == p then return true end at = M.GetParent(at) end return false end
function M.GetControlTemplate() return nil end

-- showing
local function shown(c)
    while c do
        local s = back[c]
        if s.hid then return false end
        c = s.up or M.GetParent(c)
    end
    return true
end
function M.IsControlHidden(c) return S(c).hid end
function M.IsHidden(c) return not shown(c) end
function M.SetHidden(c, hide)
    local s = S(c)
    hide = hide and true or false
    if hide == s.hid then return end
    local up = M.GetParent(c)
    local seen, was = up == nil or shown(up), {}
    if seen then  -- only what sits inside can change
        for _, event in ipairs { "OnEffectivelyShown", "OnEffectivelyHidden" } do
            for w in pairs(watching[event]) do if w == c or M.IsChildOf(w, c) then was[w] = shown(w) end end
        end
    end
    s.hid = hide
    E:show(s.el, not hide)
    run(c, hide and "OnHide" or "OnShow", hide)
    for w, before in pairs(was) do
        local now = shown(w)
        if now ~= before then run(w, now and "OnEffectivelyShown" or "OnEffectivelyHidden", not now) end
    end
end
function M.SetAlpha(c, a) E:alpha(S(c).el, a or 1) end
function M.GetControlAlpha(c) return S(c).el.modulate.a end
function M.GetAlpha(c) local a, at = 1, c while at and at ~= root do a = a * S(at).el.modulate.a at = M.GetParent(at) end return a end
function M.SetScale(c, k) S(c).scale = k E:scale(S(c).el, k or 1) end
function M.GetScale(c) return S(c).scale or 1 end
function M.SetMouseEnabled(c, on) S(c).mouse = on and true or false E:mouse(S(c).el, on and true or false) end
function M.IsMouseEnabled(c) return S(c).el.mouse_filter ~= 2 end
local LAYER, TIER = {}, {}
for name, v in pairs(api.constants) do if name:sub(1, 3) == "DL_" then LAYER[v] = name:sub(4) elseif name:sub(1, 3) == "DT_" then TIER[v] = name:sub(4) end end
function M.SetDrawLayer(c, v) S(c).layer = v E:order(S(c).el, "layer", LAYER[v] or "CONTROLS") end
function M.SetDrawTier(c, v) S(c).tier = v E:order(S(c).el, "tier", TIER[v] or "LOW") end
function M.SetDrawLevel(c, v) S(c).level = v E:order(S(c).el, "level", tostring(v or 0)) end
function M.GetDrawLayer(c) return S(c).layer or G.DL_CONTROLS end
function M.GetDrawTier(c) return S(c).tier or G.DT_LOW end
function M.GetDrawLevel(c) return S(c).level or 0 end
function M.StartMoving(c) E:drag(S(c).el, true) end
function M.StopMovingOrResizing(c) E:drag(S(c).el, false) run(c, "OnMoveStop") end
function M.SetMovable(c, on) S(c).move = on E:mouse(S(c).el, true) end
for _, n in ipairs { "SetClampedToScreen", "SetClampedToScreenInsets", "SetHitInsets", "SetKeyboardEnabled", "SetMouseWheelEnabled", "SetAllowBringToTop", "SetTopmost", "BringWindowToTop", "SetInheritAlpha", "SetInheritScale",
    "SetPixelRoundingEnabled", "SetTextureReleaseOption", "SetAutoRectClipChildren", "SetShaderEffectType", "SetDesaturation", "Destroy" } do M[n] = function() end end

-- words
local L = extend("Label")
function L.SetText(c, t) S(c).el.words = E:words(t == nil and "" or tostring(t)) local s = S(c) if s.on.OnTextChanged then run(c, "OnTextChanged") end end
function L.GetText(c) return S(c).el.words end
function L.SetFont(c, f) E:font(S(c).el, f or "ZoFontGame") end
function L.GetFont(c) return S(c).el.face end
function L.GetFontHeight(c) return E:font_height(S(c).el) end
function L.GetStringWidth(c, t) return E:text_size(S(c).el, t or "", 0).x end
function L.GetTextDimensions(c) local v = E:text_size(S(c).el, nil, S(c).el.want.x) return v.x, v.y end
function L.GetTextWidth(c) return (L.GetTextDimensions(c)) end
function L.GetTextHeight(c) return (select(2, L.GetTextDimensions(c))) end
function L.GetNumLines(c) return math.max(1, floor(L.GetTextHeight(c) / math.max(1, L.GetFontHeight(c)) + 0.5)) end
function L.WasTruncated() return false end
local ACROSS = { [api.constants.TEXT_ALIGN_LEFT] = "LEFT", [api.constants.TEXT_ALIGN_CENTER] = "CENTER", [api.constants.TEXT_ALIGN_RIGHT] = "RIGHT" }
local DOWN = { [api.constants.TEXT_ALIGN_TOP] = "TOP", [api.constants.TEXT_ALIGN_CENTER] = "CENTER", [api.constants.TEXT_ALIGN_BOTTOM] = "BOTTOM" }
function L.SetHorizontalAlignment(c, v) S(c).across = v E:attr(S(c).el, "horizontalAlignment", ACROSS[v] or "LEFT") end
function L.SetVerticalAlignment(c, v) S(c).down = v E:attr(S(c).el, "verticalAlignment", DOWN[v] or "TOP") end
function L.GetHorizontalAlignment(c) return S(c).across or G.TEXT_ALIGN_LEFT end
function L.SetMaxLineCount(c, n) E:attr(S(c).el, "maxLineCount", tostring(n)) end
function L.SetWrapMode(c, v) E:attr(S(c).el, "wrapMode", v == G.TEXT_WRAP_MODE_ELLIPSIS and "ELLIPSIS" or "TRUNCATE") end
function L.SetModifyTextType(c, v) E:attr(S(c).el, "modifyTextType", v == G.MODIFY_TEXT_TYPE_UPPERCASE and "UPPERCASE" or "NONE") end
local function color(c, r, g, b, a) S(c).color = { r or 1, g or 1, b or 1, a or 1 } E:tint(S(c).el, r or 1, g or 1, b or 1, a or 1) end
local function get_color(c) local t = S(c).el.tint return t.r, t.g, t.b, t.a end
L.SetColor, L.GetColor = color, get_color
local B = extend("Button")
for k, f in pairs(L) do if not k:find("Color") then B[k] = f end end

-- pictures and bars
local T = extend("Texture")
T.SetColor, T.GetColor = color, get_color
function T.SetTexture(c, f) S(c).file = f E:picture(S(c).el, f or "") end
function T.GetTextureFileName(c) return S(c).file or E:get_attr(S(c).el, "textureFile") end
function T.SetTextureCoords(c, l, r, t, b) E:coords(S(c).el, l or 0, r or 1, t or 0, b or 1) end
function T.GetTextureCoords(c) local u = S(c).el.uv return u.position.x, u.position.x + u.size.x, u.position.y, u.position.y + u.size.y end
function T.SetTextureRotation(c, a, x, y) E:turn(S(c).el, a or 0, x or 0.5, y or 0.5) end
function T.SetBlendMode(c, v) E:blend(S(c).el, v == G.TEX_BLEND_MODE_ADD) end
function T.GetTextureFileDimensions(c) local v = E:picture_size(S(c).el) return v.x, v.y end
function T.IsTextureLoaded() return true end
function T.SetGradientColors(c, _, r, g, b, a) color(c, r, g, b, a) end
local P = extend("StatusBar")
for k, f in pairs(T) do P[k] = f end
function P.SetMinMax(c, a, b) local s = S(c) s.min, s.max = a or 0, b or 1 P.SetValue(c, s.value or s.min) end
function P.GetMinMax(c) return S(c).min or 0, S(c).max or 1 end
function P.SetValue(c, v)
    local s = S(c)
    local a, b = s.min or 0, s.max or 1
    v = math.max(a, math.min(b, v or a))
    local new = v ~= (s.value or 0)
    s.value = v
    E:value(s.el, b > a and (v - a) / (b - a) or 0)
    if new then run(c, "OnValueChanged", v) end
end
function P.GetValue(c) return S(c).value or S(c).min or 0 end
function P.SetGradientColors(c, r, g, b, a, r2, g2, b2, a2) E:ramp(S(c).el, r, g, b, a or 1, r2 or r, g2 or g, b2 or b, a2 or 1) end
local D = extend("Backdrop")
function D.SetCenterColor(c, r, g, b, a) E:backdrop(S(c).el, "centerColor", r, g, b, a or 1) end
function D.SetEdgeColor(c, r, g, b, a) E:backdrop(S(c).el, "edgeColor", r, g, b, a or 1) end
function D.SetCenterTexture(c, f) E:part(S(c).el, "Center", "file", f or "") end
function D.SetEdgeTexture(c, f, w, h, size) E:part(S(c).el, "Edge", "file", f or "") E:part(S(c).el, "Edge", "edgeSize", tostring(size or h or 1)) end
function D.SetInsets(c, l, t, r, b) for k, v in pairs { left = l, top = t, right = r, bottom = b } do E:part(S(c).el, "Insets", k, tostring(v)) end end

-- buttons, boxes to type in, sliders, scrolling
for name, key in pairs { Normal = "normal", Pressed = "pressed", MouseOver = "mouseOver", Disabled = "disabled" } do
    B["Set" .. name .. "Texture"] = function(c, f) E:part(S(c).el, "Textures", key, f or "") end
    B["Set" .. name .. "FontColor"] = function(c, r, g, b, a) if name == "Normal" then E:tint(S(c).el, r, g, b, a or 1) end end
end
function B.SetState(c, v, lock)
    local s = S(c)
    s.state, s.lock = v, lock
    E:button(s.el, v == G.BSTATE_DISABLED or v == G.BSTATE_DISABLED_PRESSED, v == G.BSTATE_PRESSED or v == G.BSTATE_DISABLED_PRESSED)
end
function B.GetState(c) return S(c).state or G.BSTATE_NORMAL end
function B.SetEnabled(c, on) B.SetState(c, on and G.BSTATE_NORMAL or G.BSTATE_DISABLED) end
function B.IsEnabled(c) return S(c).state ~= G.BSTATE_DISABLED end
function B.EnableMouseButton() end
function B.GetLabelControl(c) return c end
local X = extend("EditBox")
for k, f in pairs(L) do X[k] = f end
function X.SetText(c, t) E:type(S(c).el, tostring(t == nil and "" or t)) end
function X.GetText(c) return E:typed(S(c).el) end
function X.TakeFocus(c) E:focus(S(c).el, true) end
function X.LoseFocus(c) E:focus(S(c).el, false) end
function X.HasFocus(c) return E:has_focus(S(c).el) end
function X.Clear(c) X.SetText(c, "") end
local V = extend("Slider")
function V.GetThumbTextureControl(c) local s = S(c) if not s.thumb then s.thumb = create("Texture", "", c) end return s.thumb end
V.SetMinMax, V.GetMinMax, V.SetValue, V.GetValue = P.SetMinMax, P.GetMinMax, P.SetValue, P.GetValue
for _, k in ipairs { 'SetMinMax', 'SetValue' } do local f = V[k] V[k] = function(c, a, b) return f(c, tonumber(a) or 0, tonumber(b)) end end
function V.SetValueStep(c, v) S(c).step = v end
function V.GetValueStep(c) return S(c).step or 1 end
local Q = extend("Scroll")
function Q.SetHorizontalScroll(c, x) S(c).sx = x E:scroll(S(c).el, x or 0, S(c).sy or 0) end
function Q.SetVerticalScroll(c, y) S(c).sy = y E:scroll(S(c).el, S(c).sx or 0, y or 0) end
function Q.GetScrollOffsets(c) return S(c).sx or 0, S(c).sy or 0 end
function Q.GetScrollExtents(c) local v = E:extents(S(c).el) return v.x, v.y end
-- a tooltip is a box that text is added to
local I = extend("Tooltip")
function I.ClearLines(c) S(c).lines = {} E:tip(S(c).el, "") end
function I.AddLine(c, t) local s = S(c) s.lines = s.lines or {} s.lines[#s.lines + 1] = tostring(t or "") E:tip(s.el, table.concat(s.lines, "\n")) end
function I.SetOwner(c, o, point, x, y, rel) M.ClearAnchors(c) if o then M.SetAnchor(c, point, o, rel, x, y) end end
function I.GetOwner() return nil end
-- a chat window's lines
local W = extend("TextBuffer")
function W.AddMessage(c, t) E:say("chat", tostring(t)) end

-- animation ----------------------------------------------------------------------------
local playing, clock = {}, 0
local A, AK = {}, {}
local ANIM = {}
for k, v in pairs(api.constants) do if k:sub(1, 10) == "ANIMATION_" and not k:find("PLAYBACK") then ANIM[v] = k:sub(11) end end
local function linear(p) return p end
GetUIMouseDeltas = function() return 0, 0 end
local step = {
    ALPHA = function(a, p) if a.control and a.a0 then M.SetAlpha(a.control, a.a0 + (a.a1 - a.a0) * p) end end,
    SIZE = function(a, p) if a.control then if a.w1 then M.SetWidth(a.control, a.w0 + (a.w1 - a.w0) * p) end if a.h1 then M.SetHeight(a.control, a.h0 + (a.h1 - a.h0) * p) end end end,
    SCALE = function(a, p) if a.control and a.s1 then M.SetScale(a.control, a.s0 + (a.s1 - a.s0) * p) end end,
    TRANSLATE = function(a, p)
        if not a.control or not a.x1 then return end
        local ok, point, to, rel, x, y, only = M.GetAnchor(a.control, 0)
        if ok then M.ClearAnchors(a.control) M.SetAnchor(a.control, point, to, rel, a.x0 and a.x0 + (a.x1 - a.x0) * p or x, a.y0 and a.y0 + (a.y1 - a.y0) * p or y, only) end
    end,
    CUSTOM = function(a, p) if a.update then call(a.update, a, p) end end,
    COLOR = function(a, p) if a.control and a.c1 then local r = {} for i = 1, 4 do r[i] = a.c0[i] + (a.c1[i] - a.c0[i]) * p end a.control:SetColor(unpack(r)) end end,
}
AK.__index = function(a, k) return AK[k] or api.objects.AnimationObject[k] and stub(k, api.objects.AnimationObject[k], "Animation:") or nil end
setmetatable(AK, { __index = function(_, k)
    for o, list in pairs(api.objects) do if o:sub(1, 15) == "AnimationObject" and list[k] then local f = stub(k, list[k], "Animation:") rawset(AK, k, f) return f end end
end })
function AK.SetDuration(a, v) a.length = v end
function AK.GetDuration(a) return a.length end
function AK.SetEasingFunction(a, f) a.ease = f end
function AK.SetAnimatedControl(a, c) a.control = c end
function AK.GetAnimatedControl(a) return a.control end
function AK.GetTimeline(a) return a.line end
function AK.GetType(a) return a.type end
function AK.SetHandler(a, n, f) a.on[n] = f end
function AK.GetHandler(a, n) return a.on[n] end
function AK.SetEnabled(a, v) a.off = not v end
function AK.IsPlaying(a) return a.line:IsPlaying() end
function AK.SetAlphaValues(a, x, y) a.a0, a.a1 = x, y end
function AK.GetStartAlpha(a) return a.a0 or 0 end
function AK.GetEndAlpha(a) return a.a1 or 1 end
function AK.SetStartAlpha(a, v) a.a0 = v end
function AK.SetEndAlpha(a, v) a.a1 = v end
function AK.SetScaleValues(a, x, y) a.s0, a.s1 = x, y end
function AK.SetStartScale(a, v) a.s0 = v end
function AK.SetEndScale(a, v) a.s1 = v end
function AK.SetStartAndEndWidth(a, x, y) a.w0, a.w1 = x, y end
function AK.SetStartAndEndHeight(a, x, y) a.h0, a.h1 = x, y end
function AK.SetUpdateFunction(a, f) a.update = f end
function AK.SetColorValues(a, r, g, b, x, r2, g2, b2, y) a.c0, a.c1 = { r, g, b, x }, { r2, g2, b2, y } end
function AK.SetTranslateOffsets(a, x, y, x2, y2) a.x0, a.y0, a.x1, a.y1 = x, y, x2, y2 end
function AK.SetTranslateDeltas(a, dx, dy) local _, _, _, _, x, y = M.GetAnchor(a.control, 0) a.x0, a.y0, a.x1, a.y1 = x, y, x + dx, y + dy end
function AK.SetStartOffsetX(a, v) a.x0 = v end
function AK.SetEndOffsetX(a, v) a.x1 = v end
function AK.SetStartOffsetY(a, v) a.y0 = v end
function AK.SetEndOffsetY(a, v) a.y1 = v end

local Line = {}
setmetatable(Line, { __index = function(_, k) local q = api.objects.AnimationTimeline[k] if q then local f = stub(k, q, "Timeline:") rawset(Line, k, f) return f end end })
Line.__index = Line
local function timeline() return setmetatable({ list = {}, on = {}, at = 0, dir = 0, loops = 0, left = 0, calls = {} }, Line) end
local function insert(t, kind, control, delay)
    local a = setmetatable({ line = t, type = kind, step = step[ANIM[kind]], control = control, delay = delay or 0, length = 0, on = {}, ease = linear }, AK)
    t.list[#t.list + 1] = a
    return a
end
function Line.InsertAnimation(t, kind, c, delay) return insert(t, kind, c, delay) end
function Line.InsertCallback(t, f, delay) t.calls[#t.calls + 1] = { f = f, at = delay or 0 } end
function Line.GetNumAnimations(t) return #t.list end
function Line.GetAnimation(t, i) return t.list[i or 1] end
function Line.GetFirstAnimation(t) return t.list[1] end
function Line.GetLastAnimation(t) return t.list[#t.list] end
function Line.GetFirstAnimationOfType(t, k) for _, a in ipairs(t.list) do if a.type == k then return a end end end
function Line.InsertAnimationTimeline(t, delay) local q = timeline() t.subs = t.subs or {} t.subs[#t.subs + 1] = { t = q, delay = delay or 0 } return q end
function Line.GetAnimationTimeline(t, i) return t.subs and t.subs[i or 1] and t.subs[i or 1].t end
function Line.GetFirstAnimationTimeline(t) return Line.GetAnimationTimeline(t, 1) end
function Line.GetLastAnimationTimeline(t) return Line.GetAnimationTimeline(t, #(t.subs or {})) end
function Line.GetNumAnimationTimelines(t) return #(t.subs or {}) end
function Line.GetDuration(t) local n = 0 for _, q in ipairs(t.subs or {}) do n = math.max(n, q.delay + Line.GetDuration(q.t)) end for _, a in ipairs(t.list) do n = math.max(n, a.delay + a.length) end return n end
function Line.SetAnimationOffset(t, a, v) a.delay = v end
function Line.GetAnimationOffset(t, a) return a.delay end
function Line.SetAllAnimationOffsets(t, v) for _, a in ipairs(t.list) do a.delay = v end end
function Line.SetPlaybackType(t, kind, n) t.kind, t.loops = kind, n or 0 end
function Line.SetPlaybackLoopCount(t, n) t.loops = n end
function Line.SetHandler(t, n, f) t.on[n] = f end
function Line.GetHandler(t, n) return t.on[n] end
function Line.IsPlaying(t) return t.dir ~= 0 end
function Line.IsPlayingBackward(t) return t.dir < 0 end
function Line.GetProgress(t) local n = Line.GetDuration(t) return n > 0 and t.at / n or 1 end
function Line.GetFullProgress(t) return Line.GetProgress(t) end
function Line.ApplyAllAnimationsToControl(t, c) for _, a in ipairs(t.list) do a.control = c end end
local function apply(t)
    for _, q in ipairs(t.subs or {}) do if t.at >= q.delay then q.t.at = math.min(Line.GetDuration(q.t), t.at - q.delay) host.apply(q.t) end end
    for _, a in ipairs(t.list) do
        local p = a.length > 0 and math.max(0, math.min(1, (t.at - a.delay) / a.length)) or (t.at >= a.delay and 1 or 0)
        if a.step and not a.off and (t.at >= a.delay or a.began) then a.began = true a.step(a, a.ease and a.ease(p) or p) end
    end
end
host.apply = apply
local function finish(t, done)
    t.dir, playing[t] = 0, nil
    for _, a in ipairs(t.list) do a.began = nil if a.on.OnStop then call(a.on.OnStop, a, a.control, done) end end
    if t.on.OnStop then call(t.on.OnStop, t, done) end
end
local function go(t, dir)
    local was = t.dir
    t.dir, playing[t], t.left = dir, true, t.loops
    if was == 0 then
        if t.on.OnPlay then call(t.on.OnPlay, t) end
        for _, a in ipairs(t.list) do if a.on.OnPlay then call(a.on.OnPlay, a, a.control) end end
    end
    if Line.GetDuration(t) == 0 then apply(t) finish(t, true) end
end
function Line.PlayFromStart(t, from) t.at = from or 0 go(t, 1) end
function Line.PlayFromEnd(t) t.at = Line.GetDuration(t) go(t, -1) end
function Line.PlayForward(t) if t.at >= Line.GetDuration(t) and t.dir == 0 and Line.GetDuration(t) > 0 then return end go(t, 1) end
function Line.PlayBackward(t) if t.at <= 0 and t.dir == 0 then return end go(t, -1) end
function Line.PlayInstantlyToEnd(t, quiet) t.at = Line.GetDuration(t) apply(t) if not quiet then finish(t, true) else t.dir, playing[t] = 0, nil end end
function Line.PlayInstantlyToStart(t, quiet) t.at = 0 for _, a in ipairs(t.list) do a.began = true end apply(t) if not quiet then finish(t, true) else t.dir, playing[t] = 0, nil end end
function Line.Stop(t) if t.dir ~= 0 then finish(t, false) end end
Line.Pause = function(t) playing[t] = nil end
Line.Resume = function(t) if t.dir ~= 0 then playing[t] = true end end
local function animate(ms)
    local now = {}
    for t in pairs(playing) do now[#now + 1] = t end
    for _, t in ipairs(now) do
        local n, was = Line.GetDuration(t), t.at
        t.at = math.max(0, math.min(n, was + ms * t.dir))
        apply(t)
        for _, q in ipairs(t.calls) do if q.at > was and q.at <= t.at then call(q.f, t) end end
        if (t.dir > 0 and t.at >= n) or (t.dir < 0 and t.at <= 0) then
            local loops = t.kind == G.ANIMATION_PLAYBACK_LOOP or t.kind == G.ANIMATION_PLAYBACK_PING_PONG
            if loops and t.left ~= 1 then
                if t.left > 1 then t.left = t.left - 1 end
                if t.kind == G.ANIMATION_PLAYBACK_LOOP then t.at = t.dir > 0 and 0 or n else t.dir = -t.dir end
            else finish(t, true) end
        end
    end
end
local EASE = {}
local KINDS = { AlphaAnimation = "ALPHA", TranslateAnimation = "TRANSLATE", ScaleAnimation = "SCALE", SizeAnimation = "SIZE", TextureAnimation = "TEXTURE", CustomAnimation = "CUSTOM", ColorAnimation = "COLOR",
    TextureRotateAnimation = "TEXTUREROTATE", TextureSlideAnimation = "TEXTURESLIDE", ScrollAnimation = "SCROLL", Rotate3DAnimation = "ROTATE3D", Translate3DAnimation = "TRANSLATE3D", DesaturationAnimation = "DESATURATION" }
local fill
function fill(t, d, c)  -- a timeline described in XML
    local a = d.a or {}
    if a.inherits then for n in a.inherits:gmatch("%S+") do local up = E:animation(n) if up ~= nil then fill(t, host.plain(up), c) end end end
    if a.playbackType then t.kind = G["ANIMATION_PLAYBACK_" .. a.playbackType] end
    if a.loopCount then t.loops = tonumber(a.loopCount) or 0 end
    for _, q in ipairs(d.k or {}) do
        if q.tag == "Animations" then
            for _, x in ipairs(q.k or {}) do
                local v = x.a or {}
                local target = c
                if x.tag == "AnimationTimeline" then fill(Line.InsertAnimationTimeline(t, host.number(v.delay)), x, c) else
                if v.applyToChildControlName and c then target = M.GetNamedChild(c, v.applyToChildControlName) or c end
                local n = insert(t, G["ANIMATION_" .. (KINDS[x.tag] or "CUSTOM")] or -1, target, host.number(v.delay))
                n.step = step[KINDS[x.tag] or ""]
                n.length = host.number(v.duration)
                n.a0, n.a1 = v.startAlpha and host.number(v.startAlpha), v.endAlpha and host.number(v.endAlpha)
                n.s0, n.s1 = v.startScale and host.number(v.startScale), v.endScale and host.number(v.endScale)
                n.x0, n.x1, n.y0, n.y1 = host.number(v.startX), host.number(v.endX or v.startX), host.number(v.startY), host.number(v.endY or v.startY)
                n.w0, n.w1 = v.startWidth and host.number(v.startWidth), v.endWidth and host.number(v.endWidth)
                n.h0, n.h1 = v.startHeight and host.number(v.startHeight), v.endHeight and host.number(v.endHeight)
                if v.easingFunction then local f = v.easingFunction n.ease = function(p) local g = G[f] return g and g(p) or p end end
                for _, h in ipairs(x.k or {}) do
                    if h.t and h.tag == "UpdateFunction" then n.update = compile(h.t, "AnimationUpdate") elseif h.t then n.on[h.tag] = compile(h.t, "Animation" .. h.tag) end
                end
                end
            end
        elseif q.t then t.on[q.tag] = compile(q.t, "Timeline" .. q.tag) end
    end
end
local shared = {}
function GetOrCreateSynchronizingObject(name) if not shared[name] then local o = {} for k, q in pairs(api.objects.SynchronizingObject) do o[k] = stub(k, q, "SynchronizingObject:") end shared[name] = o end return shared[name] end
ANIMATION_MANAGER = setmetatable({}, { __index = function(_, k) return api.objects.AnimationManager[k] and stub(k, api.objects.AnimationManager[k], "ANIMATION_MANAGER:") end })
function ANIMATION_MANAGER:CreateTimeline() return timeline() end
function ANIMATION_MANAGER:CreateTimelineFromVirtual(name, c)
    local t, d = timeline(), E:animation(name)
    if d == nil then error("No animation called '" .. tostring(name) .. "'", 2) end
    fill(t, host.plain(d), c)
    return t
end
local AM = {}
for k, q in pairs(api.objects.AddOnManager) do AM[k] = stub(k, q, "AddOnManager:") end
function AM:GetNumAddOns() return E:addon_count() end
function AM:GetAddOnInfo(i) local n = E:addon_name(i - 1) return n, n, "", "", true, 2, false, false end
function AM:GetLoadOutOfDateAddOns() return true end
function GetAddOnManager() return AM end
function GetAnimationManager() return ANIMATION_MANAGER end

-- E hands over nested descriptions as Godot values; this makes ordinary tables of them
function host.plain(v)
    if type(v) ~= "userdata" then return v end
    local r = {}
    if E:is_list(v) then for i = 0, v:size() - 1 do r[i + 1] = host.plain(v[i]) end
    else local k = v:keys() for i = 0, k:size() - 1 do r[k[i]] = host.plain(v[k[i]]) end end
    return r
end
function host.number(v)
    if v == nil then return 0 end
    v = tostring(v)
    return tonumber(v) or tonumber(G[v:gsub("^%-", "")] or 0) * (v:sub(1, 1) == "-" and -1 or 1)
end

-- the managers -------------------------------------------------------------------------
local WM = {}
function WM:CreateControl(name, parent, ct) return create(TAG[ct] or "Control", name, parent) end
function WM:CreateTopLevelWindow(name) return create("TopLevelControl", name) end
function WM:CreateControlFromVirtual(name, parent, template, suffix) return virtual(name, parent, template, suffix) end
function WM:ApplyTemplateToControl(c, template) dress(E:lay(S(c).el, template)) end
function WM:GetControlByName(name, suffix) return wrap(E:find((name or "") .. (suffix or ""))) end
function WM:GetMouseOverControl() return wrap(E:under_mouse()) or root end
function WM:GetMouseFocusControl() return wrap(E:under_mouse()) end
function WM:GetFocusControl() return wrap(E:focused()) end
function WM:SetFocusByName(n) local c = WM:GetControlByName(n) if c and c.TakeFocus then c:TakeFocus() end end
function WM:SetHandler(...) return M.SetHandler(root, ...) end
function WM:GetHandler(...) return M.GetHandler(root, ...) end
function WM:GetUIMousePosition() local v = E:mouse_at() return v.x, v.y end
function WM:IsMouseOverWorld() return E:under_mouse() == nil end
function WM:CompareControlVisualOrder() return 0 end
for k, q in pairs(api.objects.WindowManager) do if not WM[k] then WM[k] = stub(k, q, "WINDOW_MANAGER:") end end
WINDOW_MANAGER = WM
GuiRoot = root
function GetEventManager() return EVENT_MANAGER end
function internalassert(ok, why) if not ok then host.doubts[tostring(why)] = true end return ok end  -- ESO checking its own tables; nothing an addon did
function GetWindowManager() return WM end
function CreateControl(name, parent, ct) return WM:CreateControl(name, parent, ct) end
function CreateTopLevelWindow(name) return WM:CreateTopLevelWindow(name) end
function CreateControlFromVirtual(...) return virtual(...) end
function ApplyTemplateToControl(c, t) WM:ApplyTemplateToControl(c, t) end
function host.font(desc)
    local f = {}
    function f:GetFontInfo() local a, b, c = desc:match("^([^|]*)|?([^|]*)|?(.*)$") return a, tonumber(b) or 18, c end
    return f
end
function CreateFont(name, desc) E:new_font(name, desc) G[name] = host.font(desc) G[name].SetFont = function(f, d) E:new_font(name, d) end return G[name] end
function GetUIMousePosition() return WM:GetUIMousePosition() end
function GetUIGlobalScale() return E:ui_scale() end
function MouseIsOver(c, l, t, r, b) if not back[c] then return false end local x, y = WM:GetUIMousePosition() return M.IsPointInside(c, x, y, l, t, r, b) end
MouseIsInside = MouseIsOver

local events, ticks = {}, {}
EVENT_MANAGER = {}
function M.RegisterForEvent(c, event, f) return EVENT_MANAGER:RegisterForEvent("~" .. S(c).id, event, f) end
function M.UnregisterForEvent(c, event) return EVENT_MANAGER:UnregisterForEvent("~" .. S(c).id, event) end
function M.AddFilterForEvent(c, event, ...) return EVENT_MANAGER:AddFilterForEvent("~" .. S(c).id, event, ...) end
function EVENT_MANAGER:RegisterForEvent(name, event, f, once)
    if event == nil or f == nil then return false end
    events[event] = events[event] or {}
    for _, h in ipairs(events[event]) do if h.name == name then return false end end
    table.insert(events[event], { name = name, f = f, once = once })
    return true
end
function EVENT_MANAGER:UnregisterForEvent(name, event)
    for i, h in ipairs(events[event] or {}) do if h.name == name then table.remove(events[event], i) return true end end
    return false
end
function EVENT_MANAGER:UnregisterForAllEvents(name) for e in pairs(events) do self:UnregisterForEvent(name, e) end end
function EVENT_MANAGER:AddFilterForEvent(name, event, ...)
    for _, h in ipairs(events[event] or {}) do if h.name == name then h.filter = { ... } return true end end
    return false
end
function EVENT_MANAGER:RegisterForUpdate(name, ms, f, once) if ticks[name] then return false end ticks[name] = { every = ms or 0, f = f, next = clock + (ms or 0), once = once } return true end
function EVENT_MANAGER:UnregisterForUpdate(name) local had = ticks[name] ~= nil ticks[name] = nil return had end
EVENT_MANAGER.RegisterForPostEffectsUpdate, EVENT_MANAGER.UnregisterForPostEffectsUpdate = EVENT_MANAGER.RegisterForUpdate, EVENT_MANAGER.UnregisterForUpdate
function EVENT_MANAGER:RegisterForAllEvents() end
local function passes(h, a)  -- the filters that matter here: whose unit it is
    local f = h.filter
    for i = 1, f and #f or 0, 2 do
        if f[i] == G.REGISTER_FILTER_UNIT_TAG and a[1] ~= f[i + 1] then return false end
        if f[i] == G.REGISTER_FILTER_UNIT_TAG_PREFIX and tostring(a[1]):sub(1, #f[i + 1]) ~= f[i + 1] then return false end
        if f[i] == G.REGISTER_FILTER_POWER_TYPE and a[3] ~= f[i + 1] then return false end
    end
    return true
end
function host.fire(name, ...)
    local event = type(name) == "string" and api.constants[name] or name
    local list, a = events[event], { ... }
    if not list then return 0 end
    local n = 0
    for _, h in ipairs { unpack(list) } do
        if passes(h, a) then
            if h.once then EVENT_MANAGER:UnregisterForEvent(h.name, event) end
            n = n + 1
            call(h.f, event, ...)
        end
    end
    return n
end
local facts, seen = nil, {}
function host.play(f) facts = f end
function host.know()  -- the bag and the quests are only copied again when they changed
    if not facts then return end
    local f = host.plain(E:facts(seen.bag_key or "", seen.quests_key or ""))
    for _, k in ipairs { "bag", "quests" } do if f[k] then seen[k], seen[k .. "_key"] = f[k], f[k .. "_key"] else f[k], f[k .. "_key"] = seen[k], seen[k .. "_key"] end end
    call(facts, f)
end
function host.tick(dt)
    clock = clock + dt * 1000
    host.know()
    animate(dt * 1000)
    local due = {}
    for name, t in pairs(ticks) do if clock >= t.next then due[#due + 1] = name end end
    for _, name in ipairs(due) do
        local t = ticks[name]
        if t then
            t.next = math.max(t.next + t.every, clock)
            if t.once then ticks[name] = nil end
            call(t.f, clock)
        end
    end
    due = {}
    for c in pairs(watching.OnUpdate) do due[#due + 1] = c end
    for _, c in ipairs(due) do if shown(c) then run(c, "OnUpdate", clock / 1000) end end
end
function host.emit(id, event, ...)
    local c = known[id]
    if not c then return end
    local s = back[c]
    if event == "OnClicked" and s.state == G.BSTATE_DISABLED then return end
    if event == "OnMouseDown" and s.move then M.StartMoving(c) elseif event == "OnMouseUp" and s.move then M.StopMovingOrResizing(c) end
    run(c, event, ...)
end

-- words --------------------------------------------------------------------------------
EsoStrings = EsoStrings or {}
function GetString(id, n)
    if type(id) == "string" then id = G[id .. (n ~= nil and tostring(n) or "")] end
    return EsoStrings[id] or ""
end
local function article(s) return s:gsub("%^.*$", "") end  -- "sword^n": the letters after ^ are for grammar
local function shape(how, v)
    local s = article(tostring(v))
    for f in how:gmatch("%a") do
        if f == "t" then s = s:gsub("(%a)([%w']*)", function(a, b) return a:upper() .. b end)
        elseif f == "C" then s = s:gsub("^%l", string.upper)
        elseif f == "Z" then s = s:upper()
        elseif f == "z" then s = s:lower()
        elseif f == "a" or f == "A" then s = (f == "A" and "A" or "a") .. (s:find("^[aeiouAEIOU]") and "n " or " ") .. s
        elseif f == "R" then local r, x = "", tonumber(s) or 0 for _, q in ipairs { { 10, "X" }, { 9, "IX" }, { 5, "V" }, { 4, "IV" }, { 1, "I" } } do while x >= q[1] do r, x = r .. q[2], x - q[1] end end s = r
        elseif f == "i" then local x = tonumber(s) or 0 s = s .. ((x % 100 >= 11 and x % 100 <= 13) and "th" or ({ "st", "nd", "rd" })[x % 10] or "th") end
    end
    return s
end
function LocalizeString(text, ...)
    local a = { ... }
    if type(text) == "number" then text = GetString(text) end
    return (tostring(text or ""):gsub("<<(.-)>>", function(q)
        local how, n, rest = q:match("^(.-):?(%d+)(.*)$")
        if not n then return "" end
        local v = a[tonumber(n)]
        if v == nil then return "" end
        local forms = rest:match("^%[(.*)%]$")
        if forms then
            local list = {}
            for f in (forms .. "/"):gmatch("(.-)/") do list[#list + 1] = f end
            local x = tonumber(v) or 0
            local f = #list == 3 and (x == 0 and list[1] or x == 1 and list[2] or list[3]) or (x == 1 and list[1] or list[2] or list[1])
            return (f:gsub("%$d", tostring(v)))
        end
        return shape(how, v)
    end))
end
SLASH_COMMANDS = setmetatable({}, { __newindex = function(t, k, v) rawset(t, k, v) end })
function host.command(line)
    local name, rest = line:match("^(%S+)%s*(.*)$")
    local f = name and SLASH_COMMANDS[name:lower()]
    if f then call(f, rest) return true end
    return false
end
function d(...) for i = 1, select("#", ...) do E:say("chat", tostring((select(i, ...)))) end end
function df(f, ...) d(f:format(...)) end

-- time, files, language ----------------------------------------------------------------
function GetGameTimeMilliseconds() return E:ms() end
function GetFrameTimeMilliseconds() return floor(clock) end
function GetFrameTimeSeconds() return clock / 1000 end
function GetGameTimeSeconds() return E:ms() / 1000 end
function GetFrameDeltaTimeSeconds() return E:delta() end
GetFrameDeltaTimeMilliseconds = function() return E:delta() * 1000 end
function GetTimeStamp() return E:unix() end
function GetSecondsSinceMidnight() return E:unix() % 86400 end
function GetFramerate() return E:fps() end
function GetAPIVersion() return 101051 end
function GetCVar(n) return ({ ["language.2"] = "en", ["Language.2"] = "en", LastPlatform = "Live" })[n] or "" end
function IsConsoleUI() return false end
function IsInGamepadPreferredMode() return false end
function GetMinUICanvasWidth() return 1280 end
function GetMinUICanvasHeight() return 720 end
local lower, upper = string.lower, string.upper
function LocaleAwareToLower(s) return (lower(s)) end
function LocaleAwareToUpper(s) return (upper(s)) end
function GetDigitGroupingSize() return 3 end
function GetSetting_Bool() return false end
function LoadString(s, name) return host.loadstring(s, name) end
function PlaySound() end
function StringToId64(s) return tonumber(s) or 0 end
function Id64ToString(n) return tostring(n) end
function CompareId64s(a, b) return a < b and -1 or a > b and 1 or 0 end
function IsPrivateFunction() return false end
function IsProtectedFunction() return false end
function IsTrustedFunction() return true end
function CallSecureProtected(name, ...) local f = G[name] if f then return true, f(...) end return false end
function BitAnd(a, b) return bit.band(a, b) end
function BitOr(a, b) return bit.bor(a, b) end
function BitXor(a, b) return bit.bxor(a, b) end
function BitNot(a) return bit.bnot(a) end
function BitLShift(a, b) return bit.lshift(a, b) end
function BitRShift(a, b) return bit.rshift(a, b) end
function HashString(s) local h = 5381 for i = 1, #s do h = (h * 33 + s:byte(i)) % 4294967296 end return h end
function SecurePostHook(t, name, f)
    if type(t) == "string" then t, name, f = G, t, name end
    local old = t[name]
    t[name] = function(...) local r = { old(...) } f(...) return unpack(r) end
end
function ReloadUI() E:reload() end

-- addons -------------------------------------------------------------------------------
function host.run_file(path, code)
    local f, err = host.loadstring(code, "@" .. path)
    if not f then report(err) return false end
    local before = 0
    for _ in pairs(host.errors) do before = before + 1 end
    call(f)
    local after = 0
    for _ in pairs(host.errors) do after = after + 1 end
    return after == before
end
function host.build(tree, file) for i = 0, tree:size() - 1 do dress(tree[i]) end end
local function write(v, pad, out)
    local t = type(v)
    if t == "table" then
        out[#out + 1] = "{\n"
        for k, x in pairs(v) do
            local tk, tx = type(k), type(x)
            if (tk == "string" or tk == "number") and (tx == "table" or tx == "string" or tx == "number" or tx == "boolean") then
                out[#out + 1] = pad .. "    [" .. (tk == "string" and ("%q"):format(k) or tostring(k)) .. "] = "
                write(x, pad .. "    ", out)
                out[#out + 1] = ",\n"
            end
        end
        out[#out + 1] = pad .. "}"
    elseif t == "string" then out[#out + 1] = ("%q"):format(v)
    elseif t == "number" then out[#out + 1] = v ~= v and "0" or v == math.huge and "math.huge" or v == -math.huge and "-math.huge" or ("%.17g"):format(v)
    else out[#out + 1] = tostring(v) end
end
function host.saved(names)  -- the text of a SavedVariables file
    local out = {}
    for n in names:gmatch("%S+") do
        if G[n] ~= nil then out[#out + 1] = n .. " =\n" write(G[n], "", out) out[#out + 1] = "\n" end
    end
    return table.concat(out)
end
function host.summary()
    local list = {}
    for k, n in pairs(host.missing) do list[#list + 1] = { k, n } end
    table.sort(list, function(a, b) return a[2] == b[2] and a[1] < b[1] or a[2] > b[2] end)
    local out = {}
    for i, q in ipairs(list) do out[i] = q[1] .. " " .. q[2] end
    return table.concat(out, "\n")
end
function host.costs() local o = {} for k, c in pairs(cost) do o[#o + 1] = ("%7.2f s %7d  %s"):format(c[1], c[2], k) end table.sort(o, function(a, b) return a > b end) return table.concat(o, "\n") end
function host.scene(name)
    if not SCENE_MANAGER then return end
    if name == "gameMenuInGame" and not SCENE_MANAGER:IsShowingBaseScene() then call(function() SCENE_MANAGER:ShowBaseScene() end) else call(function() SCENE_MANAGER:Toggle(name) end) end
end
local ui = false
function SetGameCameraUIMode(on) on = on and true or false if on ~= ui then ui = on E:cursor(on) host.fire("EVENT_GAME_CAMERA_UI_MODE_CHANGED") end end
function IsGameCameraUIModeActive() return ui end
function host.absent()
    local out = {}
    for k, n in pairs(host.undefined) do out[#out + 1] = n .. " " .. k end
    table.sort(out, function(a, b) return tonumber(a:match('%d+')) > tonumber(b:match('%d+')) end)
    return table.concat(out, '\n')
end
function host.get(name) return G[name] end

-- anything not defined above: a constant, a control by its name, or a function that is only documented
-- ESO's Lua has typed records that ours does not; plain tables do the same work
local function plainer(code)
    if not code:find(" : Matrix33", 1, true) and not code:find("hstructure", 1, true) then return code end
    code = code:gsub("hstructure%s+%w+(.-)\nend", function(body) return (body:gsub("[^\n]", "")) .. "\n" end)
    return (code:gsub("hmake%s+%w+", ""):gsub("([%w_]+) : %u[%w_]*", "%1"))
end
host.loadstring = function(code, name) code = plainer(code) if code:byte(1) == 27 then return nil, "compiled code is not allowed" end return loadstring(code, name) end
G.loadstring, G.load, G.dofile, G.loadfile, G.require, G.module, G.package, G.collectgarbage_ = nil, nil, nil, nil, nil, nil, nil, nil
G.debug, G.io, G.jit, G.ffi, G.newproxy = { traceback = host.traceback }, nil, nil, nil, nil
G.os = { time = function() return E:unix() end, date = os and os.date or function() return "" end, clock = function() return E:ms() / 1000 end, rawclock = function() return E:ms() end }
for _, k in ipairs { "AABB", "Basis", "Transform3D", "Transform2D", "Projection", "Plane", "Quaternion", "Vector2", "Vector2i", "Vector3", "Vector3i", "Vector4", "Vector4i", "Rect2", "Rect2i", "PackedVector4Array", "PackedColorArray",
    "PackedVector3Array", "PackedVector2Array", "PackedStringArray", "PackedFloat64Array", "PackedFloat32Array", "PackedInt64Array", "PackedInt32Array", "PackedByteArray", "Array", "Dictionary", "Signal", "Callable",
    "RID", "NodePath", "StringName", "Color", "Variant", "VariantClass", "Object", "String", "typeof", "bool", "int", "float" } do G[k] = nil end  -- the engine is not for addons
local undefined = {}
host.undefined = undefined
setmetatable(G, { __index = function(_, k)
    if type(k) ~= "string" then return nil end
    local v = api.constants[k]
    if v == nil then
        local q = api.functions[k]
        if q then v = stub(k, q, "") end
    end
    if v == nil then  -- a font by its name, and settings that are not documented
        local font = E:font_text(k)
        if font ~= "" then v = host.font(font) elseif k:find("^MAX_") or k:find("_MAX_LENGTH$") then v = 255
        elseif k:find("^GRAPHICS_SETTING_") or k:find("^UNIT_TYPE_") or k:find("^LOOT_TYPE_") or k:find("^STORE_FAILURE_") then host.extra = (host.extra or 5000) + 1 v = host.extra end
    end
    if v ~= nil then rawset(G, k, v) return v end
    local el = E:find(k)
    if el ~= nil then return wrap(el) end
    undefined[k] = (undefined[k] or 0) + 1
    return nil
end })
return host
