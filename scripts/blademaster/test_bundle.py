"""Full loose candidate with real input data; no StormLib, build or game required."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from prepare_bundle import prepare, verify, inventory, checked_path, SQL_ORDER
from package_client import archive_files


class BundleGuards(unittest.TestCase):
    def test_existing_output_and_input_overlap_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'new directory'):
                prepare(root, root, root)
            with self.assertRaisesRegex(ValueError, 'inside source'):
                prepare(root, root, root / 'new')
            self.assertFalse((root / 'new').exists())
            for path in ('../outside', '/outside', 'C:/outside', 'a\\b'):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    checked_path(root, path)


@unittest.skipUnless(os.environ.get('BLADEMASTER_DBC_INPUT') and os.environ.get('BLADEMASTER_CLIENT_INPUT'),
                     'Set DBC and client input for full candidate checks')
class RealBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name) / 'candidate'
        cls.report = prepare(Path(os.environ['BLADEMASTER_DBC_INPUT']),
                             Path(os.environ['BLADEMASTER_CLIENT_INPUT']), cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_full_candidate_contains_matching_data_source_and_ordered_sql(self):
        report = verify(self.root)
        self.assertEqual(report, self.report)
        self.assertEqual(report['dbc_count'], 18)
        self.assertEqual(report['talent_nodes'], 81)
        self.assertFalse(report['cpp_compiled'])
        self.assertFalse(report['mpq_built'])
        self.assertEqual(report['sql_order'], ['server/sql/' + name for name in SQL_ORDER])
        self.assertTrue((self.root / 'source/features/blademaster/module/src/BlademasterDiversion.cpp').is_file())
        self.assertTrue((self.root / 'client/Interface/AddOns/ACBlademaster/Cost.lua').is_file())
        self.assertEqual(len(list((self.root / 'client/patch-content').rglob('*.dbc'))), 18)
        self.assertFalse(list(self.root.rglob('*.exe')))

    def test_mpq_input_composition_includes_talent_table_and_mandatory_cost_addon(self):
        ui = json.loads((self.root / 'client/interface-manifest.json').read_text(encoding='utf-8'))
        files = archive_files(self.root / 'server/dbc', self.root / 'client/patch-content', ui,
                              self.root / 'client/Interface/AddOns/ACBlademaster')
        self.assertEqual(len(files), 25)
        self.assertIn('DBFilesClient/talent.dbc', files)
        self.assertIn('Interface/AddOns/ACBlademaster/ACBlademaster.toc', files)
        self.assertTrue(all(path.is_file() for path in files.values()))

    def test_missing_addon_and_extra_nested_manifest_are_rejected(self):
        path = self.root / 'client/Interface/AddOns/ACBlademaster/Cost.lua'
        before = path.read_bytes()
        try:
            path.unlink()
            with self.assertRaisesRegex(ValueError, 'Missing, extra, changed'):
                verify(self.root)
        finally:
            path.write_bytes(before)
        extra = self.root / 'source/bundle-manifest.json'
        try:
            extra.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'Missing, extra, changed'):
                verify(self.root)
        finally:
            extra.unlink()

    def test_cross_contract_rejects_dbc_mix_even_when_outer_inventory_is_updated(self):
        path = self.root / 'client/patch-content/DBFilesClient/spell.dbc'
        manifest = self.root / 'bundle-manifest.json'
        before, original = path.read_bytes(), manifest.read_bytes()
        try:
            path.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
            report = json.loads(original)
            report['files'] = inventory(self.root)
            manifest.write_text(json.dumps(report), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'DBC mismatch'):
                verify(self.root)
        finally:
            path.write_bytes(before)
            manifest.write_bytes(original)
