"""Client-overlay regressions, optionally against the owner's collected files."""
import hashlib
from functools import reduce
import operator
import os
from pathlib import Path
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

from build_interface import build, inspect_executable, once, PROFILE, class_button_xml, relayout_class_buttons
from collect_client import INTERFACE_FILES

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


class InterfaceGuardTests(unittest.TestCase):
    def test_unknown_executable_and_ambiguous_patch_anchors_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unreviewed"):
            inspect_executable(b"MZ-unreviewed")
        for text in ("absent", "anchor anchor"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                once(text, "anchor", "changed")


class ClassButtonLayoutTests(unittest.TestCase):
    def test_native_scale_hitboxes_stay_between_class_label_and_customization(self):
        root = ET.fromstring('<Ui>' + class_button_xml() + '</Ui>')
        self.assertEqual([int(b.get('id')) for b in root], list(range(1, 12)))
        for parent_scale in (0.75, 1, 1080/768, 2):
            rectangles = []
            for button in root:
                self.assertEqual(float(button.get('scale', '1')), 1)
                anchor = button.find('./Anchors/Anchor')
                self.assertEqual(anchor.get('relativeTo'), 'CharacterCreateConfigurationFrame')
                self.assertEqual(anchor.get('point'), 'TOP')
                self.assertEqual(anchor.get('relativePoint'), 'TOP')
                x, top = float(anchor.get('x')), -float(anchor.get('y'))
                self.assertLessEqual(abs(x) + 58/2, 128)
                self.assertGreaterEqual(top, 456 + 7)
                self.assertLessEqual(top + 38 + (58-38)/2, 560)
                rectangles.append(((x-19)*parent_scale, (x+19)*parent_scale,
                                   top*parent_scale, (top+38)*parent_scale))
            for i, a in enumerate(rectangles):
                for b in rectangles[i+1:]:
                    overlap = min(a[1],b[1]) > max(a[0],b[0]) and min(a[3],b[3]) > max(a[2],b[2])
                    self.assertFalse(overlap, (a,b))

    def test_repair_keeps_controls_before_and_after_the_class_group(self):
        old = ''.join(f'<CheckButton name="CharacterCreateClassButton{i}" inherits="CharacterCreateClassButtonTemplate" id="{i}" scale="0.8"><Anchors><Anchor point="TOP" x="0" y="-578.75"/></Anchors></CheckButton>' for i in range(1,12))
        prefix='<Ui><Frame name="CharacterCreateConfigurationFrame"><Frames>'
        suffix='<Frame name="CharacterCustomizationButtonFrame1"/></Frames></Frame></Ui>'
        repaired=relayout_class_buttons(prefix+old+suffix, expected_count=11)
        self.assertEqual(repaired, prefix+class_button_xml()+suffix)
        with self.assertRaises(ValueError):
            relayout_class_buttons(prefix+old.replace('</CheckButton><CheckButton','</CheckButton><Frame/><CheckButton',1)+suffix,expected_count=11)


@unittest.skipUnless(os.environ.get("BLADEMASTER_CLIENT_INPUT"), "Set BLADEMASTER_CLIENT_INPUT for real UI checks")
class ActualInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = Path(os.environ["BLADEMASTER_CLIENT_INPUT"])
        cls.output = cls.root / "first"
        cls.before = {name: hashlib.sha256((cls.source / name).read_bytes()).hexdigest() for name in PROFILE}
        cls.report = build(cls.source, cls.output)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_all_eleven_buttons_are_unique_and_stay_inside_existing_panel(self):
        tree = ET.parse(self.output / INTERFACE_FILES[1])
        buttons = [e for e in tree.iter() if re.fullmatch(r"CharacterCreateClassButton\d+", e.get("name", ""))]
        self.assertEqual([int(e.get("id")) for e in buttons], list(range(1, 12)))
        positions = []
        for button in buttons:
            anchor = next(e for e in button.iter() if e.tag.endswith("}Anchor"))
            scale = float(button.get("scale", "1"))
            x, y = float(anchor.get("x")), float(anchor.get("y"))
            # Include the 58px inherited shadow when checking horizontal bounds.
            self.assertLessEqual(abs(x) + 58 * scale / 2, 128)
            positions.append((x, y))
        self.assertEqual(len(set(positions)), 11)
        self.assertEqual(len({y for x, y in positions}), 2)

    def test_only_required_ui_files_are_output_and_originals_are_preserved(self):
        self.assertEqual(set(self.report["output_sha256"]), set(INTERFACE_FILES[:4]))
        self.assertFalse((self.output / "WoW.exe").exists())
        for name in PROFILE:
            self.assertEqual(hashlib.sha256((self.source / name).read_bytes()).hexdigest(), self.before[name])
        for name in INTERFACE_FILES[:4]:
            original = (self.source / name).read_bytes()
            changed = (self.output / name).read_bytes()
            self.assertIn(b"\r\n", changed)
            self.assertNotIn(b"\n", changed.replace(b"\r\n", b""))
            if name == INTERFACE_FILES[2]:
                self.assertTrue(changed.startswith(original))

    def test_version_and_existing_glue_patch_are_detected_without_modification(self):
        executable = self.report["executable"]
        self.assertEqual(executable["version"], [3, 3, 5, 12340])
        self.assertTrue(executable["large_address_aware"])
        self.assertEqual(executable["custom_gluexml_signature"], "already_present")
        self.assertFalse(executable["modified"])
        self.assertFalse(self.report["runtime_verified"])

    def test_determinism_and_existing_output_rejected(self):
        self.assertEqual(build(self.source, self.root / "second"), self.report)
        with self.assertRaises(ValueError):
            build(self.source, self.output)

    def test_modified_input_rejected_before_output(self):
        source = self.root / "modified"
        source.mkdir()
        for name in (*PROFILE, "manifest.json"):
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((self.source / name).read_bytes())
        (source / INTERFACE_FILES[0]).write_bytes(b"modified")
        destination = self.root / "must-not-exist"
        with self.assertRaisesRegex(ValueError, "Unreviewed input"):
            build(source, destination)
        self.assertFalse(destination.exists())

    @unittest.skipIf(LuaRuntime is None, "Optional lupa.lua51 is not installed")
    def test_lua51_enumeration_handles_new_class_and_race_restriction(self):
        lua = LuaRuntime()
        lua.globals().bit = lua.table_from({"bor": lambda *values: reduce(operator.or_, values, 0)})
        lua.execute('''
            strupper = string.upper;
            function FillLocalizedClassList(list, female) list.BLADEMASTER = "Мастер клинка" end
            function RegisterStaticConstants(list) end
            function message(text) error(text) end
            CharacterCreate = { selectedRace = 1 };
            function IsRaceClassValid(race, index) return race == 1 or index ~= 11 end
            for i = 1, 11 do
                local button = {};
                function button:Show() self.shown = true end
                function button:Hide() self.shown = false end
                function button:Enable() self.enabled = true end
                function button:Disable() self.enabled = false end
                function button:GetNormalTexture() return _G["CharacterCreateClassButton"..i.."NormalTexture"] end
                function button:GetPushedTexture() return _G["CharacterCreateClassButton"..i.."PushedTexture"] end
                _G["CharacterCreateClassButton"..i] = button;
                for _, suffix in ipairs({"NormalTexture", "PushedTexture", "DisableTexture"}) do
                    local texture = {};
                    function texture:SetTexCoord(a,b,c,d) assert(d); self.coords = {a,b,c,d} end
                    function texture:SetDesaturated(value) self.desaturated = value end
                    function texture:SetVertexColor(r,g,b) self.color = {r,g,b} end
                    function texture:Hide() self.shown = false end
                    function texture:Show() self.shown = true end
                    _G["CharacterCreateClassButton"..i..suffix] = texture;
                end
            end
        ''')
        for name in (INTERFACE_FILES[3], INTERFACE_FILES[2], INTERFACE_FILES[0]):
            lua.execute((self.output / name).read_bytes().decode("utf-8"))
        lua.execute('''
            assert(MAX_CLASSES == 11 and MAX_CLASSES_PER_RACE == 11);
            assert(RAID_CLASS_COLORS.BLADEMASTER.r == 217/255);
            assert(LOCALIZED_CLASS_NAMES_MALE.BLADEMASTER == "Мастер клинка");
            assert(CLASS_INFO_BLADEMASTER0 and CLASS_BLADEMASTER_FEMALE);
            local args = {};
            for _, token in ipairs({"WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST",
                                    "DEATHKNIGHT", "SHAMAN", "MAGE", "WARLOCK", "DRUID", "BLADEMASTER"}) do
                table.insert(args, token); table.insert(args, token); table.insert(args, 1);
            end
            CharacterCreateEnumerateClasses(unpack(args));
            assert(CharacterCreate.numClasses == 11);
            assert(CharacterCreateClassButton11.shown and CharacterCreateClassButton11.enabled);
            assert(CharacterCreateClassButton11NormalTexture.coords);
            CharacterCreate.selectedRace = 2;
            CharacterCreateEnumerateClasses(unpack(args));
            assert(not CharacterCreateClassButton11.enabled);
            assert(CharacterCreateClassButton11.tooltip == BLADEMASTER_DISABLED);
            assert(CharacterCreateClassButton1.enabled);
        ''')


if __name__ == "__main__":
    unittest.main()
