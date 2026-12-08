-- Own client UI support. Server is authoritative for the actual cast target.
-- No casts, protected attributes, spell learning or network messages are changed.
local D = ACBlademasterData
local info, actionUsable = GetSpellInfo, IsUsableAction
local rank = 0
local function enabled() return IsSpellKnown and IsSpellKnown(D.spell) end
local function isCross(value, book)
    if type(value) == "number" and not book then return value == D.spell end
    local name = info(value, book)
    return name ~= nil and name == info(D.spell)
end
local function refreshRank()
    rank = 0
    if not GetNumTalentTabs or not GetTalentLink or not GetTalentInfo or not GetNumTalents then return end
    local group = GetActiveTalentGroup and GetActiveTalentGroup() or 1
    for tab = 1, GetNumTalentTabs() or 0 do
        for index = 1, GetNumTalents(tab) or 0 do
            local link = GetTalentLink(tab, index, false, false, group)
            if link and tonumber(link:match("talent:(%d+):")) == D.talent then
                local _, _, _, _, learned = GetTalentInfo(tab, index, false, false, group)
                rank = math.min(2, math.max(0, learned or 0))
                return
            end
        end
    end
end
local function ownExposure(unit)
    for index = 1, 40 do
        local name, _, _, _, _, _, _, caster, _, _, id = UnitDebuff(unit, index)
        if not name then break end
        if id == D.exposure and caster and UnitIsUnit(caster, "player") then return true end
    end
    return false
end
local function cost(unit)
    local reference = D.probeFull
    if rank > 0 and ownExposure(unit or "target") then
        reference = rank == 1 and D.probeMid or D.spell
    end
    -- Probe spell flags equal A03's. Let the native client calculate current
    -- modifiers and integer rounding, instead of guessing percentage multipliers.
    local _, _, _, amount = info(reference)
    return amount and math.max(0, math.floor(amount))
end
local function actionCost(action)
    local kind, id = GetActionInfo(action)
    local unit = "target"
    if kind == "macro" and GetMacroSpell then
        local name = GetMacroSpell(id)
        if not name or not isCross(name) then return end
        if SecureCmdOptionParse and GetMacroBody then
            for line in (GetMacroBody(id) or ""):gmatch("[^\n]+") do
                local command = line:match("^/cast%s+(.+)")
                if command then
                    local spell, target = SecureCmdOptionParse(command)
                    if spell and isCross(spell) then unit = target or unit; break end
                end
            end
        end
    elseif kind ~= "spell" or not isCross(id) then
        return
    end
    return cost(unit)
end
-- Public read-only API for optional action-bar integrations. Native global
-- APIs stay intact so secure action handlers retain their original functions.
ACBlademasterCost = function(unit) if enabled() then return cost(unit or "target") end end
if ActionButton_UpdateUsable then
    hooksecurefunc("ActionButton_UpdateUsable", function(button)
        if not enabled() or not button.action then return end
        local amount = actionCost(button.action)
        local usable = actionUsable(button.action)
        if amount and usable and UnitPower("player", 3) < amount then
            local icon = button.icon or (button:GetName() and _G[button:GetName() .. "Icon"])
            if icon then icon:SetVertexColor(0.5, 0.5, 1) end
        end
    end)
end
local function tooltipCost(tooltip)
    if not enabled() or not ENERGY_COST then return end
    local name, second, third = tooltip:GetSpell()
    local id = type(second) == "number" and second or (type(third) == "number" and third)
    if name ~= info(D.spell) or (id and id ~= D.spell) then return end
    local _, _, _, nativeCost = info(D.spell)
    local owner = tooltip.GetOwner and tooltip:GetOwner()
    local actual = owner and type(owner.action) == "number" and actionCost(owner.action) or cost("target")
    if not nativeCost or not actual then return end
    local expected = string.format(ENERGY_COST, nativeCost)
    local previous = tooltip.__ACBM_costLine and _G[tooltip:GetName() .. "TextLeft" .. tooltip.__ACBM_costLine]
    if previous and previous:GetText() == tooltip.__ACBM_costText then
        tooltip.__ACBM_costText = string.format(ENERGY_COST, actual)
        previous:SetText(tooltip.__ACBM_costText)
        return
    end
    tooltip.__ACBM_costLine, tooltip.__ACBM_costText = nil, nil
    for index = 2, tooltip:NumLines() do
        local line = _G[tooltip:GetName() .. "TextLeft" .. index]
        local text = line and line:GetText()
        if text and text:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") == expected then
            line:SetText(string.format(ENERGY_COST, actual))
            tooltip.__ACBM_costLine, tooltip.__ACBM_costText = index, string.format(ENERGY_COST, actual)
            return
        end
    end
end
if GameTooltip then
    GameTooltip:HookScript("OnTooltipSetSpell", tooltipCost)
    GameTooltip:HookScript("OnTooltipCleared", function(tooltip)
        tooltip.__ACBM_costLine, tooltip.__ACBM_costText = nil, nil
    end)
end
local frame = CreateFrame("Frame")
for _, event in ipairs({ "PLAYER_LOGIN", "PLAYER_TALENT_UPDATE", "CHARACTER_POINTS_CHANGED",
    "ACTIVE_TALENT_GROUP_CHANGED", "PLAYER_TARGET_CHANGED", "PLAYER_FOCUS_CHANGED", "UPDATE_MOUSEOVER_UNIT",
    "UNIT_AURA", "UNIT_ENERGY", "SPELL_UPDATE_USABLE" }) do
    frame:RegisterEvent(event)
end
frame:SetScript("OnEvent", function(_, event, unit)
    if event == "UNIT_AURA" and unit ~= "player" and unit ~= "target"
        and unit ~= "focus" and unit ~= "mouseover" then return end
    if event == "UNIT_ENERGY" and unit ~= "player" then return end
    if event == "PLAYER_LOGIN" or event == "PLAYER_TALENT_UPDATE" or event == "CHARACTER_POINTS_CHANGED"
        or event == "ACTIVE_TALENT_GROUP_CHANGED" then refreshRank() end
    if not enabled() or not ActionButton_UpdateUsable then return end
    if GameTooltip and GameTooltip.IsShown and GameTooltip:IsShown() then tooltipCost(GameTooltip) end
    for _, prefix in ipairs({ "ActionButton", "MultiBarBottomLeftButton", "MultiBarBottomRightButton",
        "MultiBarLeftButton", "MultiBarRightButton" }) do
        for index = 1, 12 do
            local button = _G[prefix .. index]
            if button then ActionButton_UpdateUsable(button) end
        end
    end
end)
refreshRank()
