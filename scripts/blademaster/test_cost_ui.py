"""Execute the staged cost addon with API stubs, not a running WoW client."""
import ctypes
import ctypes.util
from pathlib import Path
import unittest

ADDON = Path(__file__).resolve().parents[2] / "features/blademaster/client/ACBlademaster"
LIBRARY = ctypes.util.find_library("lua5.4")
STUBS = r'''
classEnabled, learned, energy, flat, multiplier = true, 2, 35, 0, 1
marks = { target = "player", focus = "party1" }
function nativeCost(id)
    local base = ({ [900002]=34, [903010]=40, [903011]=37 })[id] or 15
    return math.max(0, math.floor((base + flat) * multiplier))
end
function GetSpellInfo(id, book)
    if book then id = 900002 end
    if id == "Cross" then id = 900002 end
    local name = id == 900002 and "Cross" or "Other"
    return name, nil, "icon", nativeCost(id), false, 3, 0, 0, 5, id
end
function IsSpellKnown(id) return classEnabled and id == 900002 end
function GetNumTalentTabs() return 1 end
function GetNumTalents() return 1 end
function GetActiveTalentGroup() return 2 end
function GetTalentLink(tab,index,inspect,pet,group)
    assert(group==2 and inspect==false and pet==false)
    return "|Htalent:9523:1|h[Talent]|h"
end
function GetTalentInfo(tab,index,inspect,pet,group)
    assert(group==2 and inspect==false and pet==false)
    return "Talent", "icon", 9, 2, learned
end
function UnitDebuff(unit, index)
    if index == 1 and marks[unit] then
        return "Exposure", nil, "icon", 1, nil, 8, 5, marks[unit], false, false, 903000
    end
end
function UnitIsUnit(a, b) return a == b end
function UnitPower() return energy end
function IsUsableSpell() return energy >= nativeCost(900002), energy < nativeCost(900002) end
function IsUsableAction() return IsUsableSpell() end
function GetActionInfo(slot) return slot == 3 and "macro" or "spell", slot == 2 and 42 or (slot == 3 and 1 or 900002) end
function GetMacroSpell() return "Cross" end
function GetMacroBody() return "/cast [@focus] Cross" end
function SecureCmdOptionParse() return "Cross", "focus" end
nativeInfo, nativeSpellUsable, nativeActionUsable = GetSpellInfo, IsUsableSpell, IsUsableAction
local function icon()
    return { SetVertexColor=function(self,r,g,b) self.r,self.g,self.b=r,g,b end }
end
function button(slot) return { action=slot, icon=icon(), GetName=function() return "ActionButton1" end } end
ActionButton1 = button(1)
function ActionButton_UpdateUsable(b) b.icon:SetVertexColor(1,1,1) end
function hooksecurefunc(name, callback)
    local old = _G[name]
    _G[name] = function(...) old(...); callback(...) end
end
frame = { RegisterEvent=function() end, SetScript=function(self,event,callback) self.callback=callback end }
function CreateFrame() return frame end
ENERGY_COST = "%d Energy"
GameTooltip = { HookScript=function(self,event,callback) if event=="OnTooltipSetSpell" then self.callback=callback end end,
    GetSpell=function() return "Cross",900002 end, NumLines=function() return 2 end,
    GetName=function() return "GameTooltip" end }
GameTooltipTextLeft2 = { text="34 Energy", GetText=function(self) return self.text end,
    SetText=function(self,text) self.text=text end }
function talent(rank) learned=rank;frame.callback(frame,"PLAYER_TALENT_UPDATE") end
'''


@unittest.skipUnless(LIBRARY, "Optional liblua5.4 unavailable for addon API-stub checks")
class CostUITests(unittest.TestCase):
    def run_lua(self, assertions):
        lua = ctypes.CDLL(LIBRARY)
        lua.luaL_newstate.restype = ctypes.c_void_p
        lua.luaL_openlibs.argtypes = [ctypes.c_void_p]
        lua.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lua.luaL_loadstring.restype = ctypes.c_int
        lua.lua_pcallk.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_ssize_t, ctypes.c_void_p]
        lua.lua_pcallk.restype = ctypes.c_int
        lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        lua.lua_tolstring.restype = ctypes.c_char_p
        lua.lua_close.argtypes = [ctypes.c_void_p]
        state = lua.luaL_newstate()
        self.assertTrue(state)
        try:
            lua.luaL_openlibs(state)
            code = STUBS + (ADDON / "Data.lua").read_text() + (ADDON / "Cost.lua").read_text() + assertions
            result = lua.luaL_loadstring(state, code.encode())
            if result == 0:
                result = lua.lua_pcallk(state, 0, 0, 0, 0, None)
            if result:
                self.fail(lua.lua_tolstring(state, -1, None).decode())
        finally:
            lua.lua_close(state)

    def test_native_spell_and_secure_usable_apis_are_not_replaced(self):
        self.run_lua('assert(GetSpellInfo==nativeInfo and IsUsableSpell==nativeSpellUsable and IsUsableAction==nativeActionUsable)')

    def test_own_marker_and_rank_choose_exact_native_reference(self):
        self.run_lua('''
assert(ACBlademasterCost()==34)
talent(1); assert(ACBlademasterCost()==37)
marks.target="party1"; assert(ACBlademasterCost()==40)
marks.target="player"; talent(0); assert(ACBlademasterCost()==40)
talent(2); marks.focus="player"; marks.target="party1"
assert(ACBlademasterCost("focus")==34 and ACBlademasterCost("target")==40)
''')

    def test_cost_probes_preserve_current_native_modifiers_and_rounding(self):
        self.run_lua('''
talent(1); flat=-6; multiplier=0.5
assert(ACBlademasterCost()==15)
flat=-50; assert(ACBlademasterCost()==0)
''')

    def test_default_bar_color_reflects_real_cost_without_blocking_native_requests(self):
        self.run_lua('''
ActionButton_UpdateUsable(ActionButton1); assert(ActionButton1.icon.r==1)
marks.target="party1"
ActionButton_UpdateUsable(ActionButton1); assert(ActionButton1.icon.b==1 and ActionButton1.icon.r==0.5)
assert(IsUsableSpell(900002)) -- floor still allows the server to validate the actual target
local other=button(2); ActionButton_UpdateUsable(other);assert(other.icon.r==1)
classEnabled=false;ActionButton_UpdateUsable(ActionButton1);assert(ActionButton1.icon.r==1)
''')

    def test_simple_focus_macro_cost_is_independent_of_selected_target(self):
        self.run_lua('''
marks.target="party1";marks.focus="player"
local macro=button(3);ActionButton_UpdateUsable(macro);assert(macro.icon.r==1)
marks.focus="party1";ActionButton_UpdateUsable(macro);assert(macro.icon.r==0.5)
''')

    def test_tooltip_replaces_only_the_recognized_energy_line(self):
        self.run_lua('''
talent(1);GameTooltip.callback(GameTooltip);assert(GameTooltipTextLeft2.text=="37 Energy")
GameTooltipTextLeft2.text="A different line";GameTooltip.callback(GameTooltip)
assert(GameTooltipTextLeft2.text=="A different line")
''')
