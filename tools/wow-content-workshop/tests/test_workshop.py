import copy
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop import blp,mesh,m2
from wow_workshop.common import game_path
from wow_workshop.mpq import package,asset_files


class TextureTests(unittest.TestCase):
    def test_all_mips_independently_decoded(self):
        image=Image.new('RGBA',(64,64),(40,120,240,100))
        data=blp.encode(image);report=blp.inspect(data)
        self.assertEqual(len(report['levels']),7)
        with Image.open(io.BytesIO(data)) as decoded:
            pixel=decoded.convert('RGBA').getpixel((30,30))
        self.assertLess(max(abs(a-b) for a,b in zip(pixel,(40,120,240,100))),8)
    def test_alpha_preserved(self):
        image=Image.new('RGBA',(8,4),(255,255,255,0))
        for x in range(4,8):
            for y in range(4):image.putpixel((x,y),(255,255,255,255))
        data=blp.encode(image);blp.inspect(data)
        with Image.open(io.BytesIO(data)) as result:
            self.assertEqual(result.convert('RGBA').getpixel((0,0))[3],0)
            self.assertEqual(result.convert('RGBA').getpixel((7,0))[3],255)
    def test_non_power_of_two_refused(self):
        with self.assertRaises(ValueError):blp.encode(Image.new('RGBA',(60,64)))
    def test_truncated_or_overlapping_mips_refused(self):
        data=blp.encode(Image.new('RGBA',(64,64)))
        with self.assertRaises(ValueError):blp.inspect(data[:-1])
        broken=bytearray(data);struct.pack_into('<I',broken,24,1172)
        with self.assertRaises(ValueError):blp.inspect(broken)
    def test_icon_no_overwrite_or_silent_crop(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);source=folder/'image.png';Image.new('RGBA',(128,128)).save(source)
            blp.make_icon(source,folder/'icon')
            with self.assertRaises(FileExistsError):blp.make_icon(source,folder/'icon')
            Image.new('RGBA',(80,64)).save(source)
            with self.assertRaises(ValueError):blp.make_icon(source,folder/'other')
            self.assertFalse((folder/'other').exists())


class MeshTests(unittest.TestCase):
    def test_samples_have_valid_nonzero_triangles(self):
        for sample in [mesh.blade(),mesh.arc()]:self.assertIs(mesh.validate(sample),sample)
    def test_invalid_mesh_rejected(self):
        for mutation in [lambda x:x['vertices'].__setitem__(0,(float('nan'),0,0)),
                         lambda x:x['faces'][0].update(v=[0,0,1]),
                         lambda x:x['faces'][0].update(v=[0,1,100000]),
                         lambda x:x.update(game_path='../overwrite.m2'),
                         lambda x:x['animation'].update(opacity=[[0,1],[0,0]])]:
            sample=mesh.blade();mutation(sample)
            with self.assertRaises(ValueError):mesh.validate(sample)
    def test_paths_rejected(self):
        for path in ['/absolute','../escape','C:/client','a//b','a/./b','a/../b','','a\nfile','bad?.blp']:
            with self.assertRaises(ValueError):game_path(path)


class ModelTests(unittest.TestCase):
    def test_native_m2_and_skin_read_back(self):
        with tempfile.TemporaryDirectory() as temp:
            for name in ['blade','arc']:
                sample=getattr(mesh,name)();out=Path(temp)/name
                report=m2.export(sample,out);model=out/'assets'/sample['game_path']
                decoded,again=m2.inspect_model(model)
                self.assertEqual(again['version'],264)
                self.assertEqual(again['triangles'],len(sample['faces']))
                self.assertEqual(again['sequences'][0]['duration_ms'],sample['animation']['duration_ms'])
                self.assertEqual(list(decoded.root.texture_weights[0].values[0]),[round(v*32767) for t,v in sample['animation']['opacity']])
                self.assertFalse(report['game_verified'])
                with self.assertRaises(ValueError):m2.export(sample,out)
    def test_export_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            reports=[m2.export(mesh.arc(),Path(temp)/str(i)) for i in range(2)]
            self.assertEqual(reports[0]['files'],reports[1]['files'])
    def test_missing_skin_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'sample';m2.export(mesh.blade(),out);model=out/'assets'/mesh.blade()['game_path']
            model.with_name(model.stem+'00.skin').unlink()
            with self.assertRaises(ValueError):m2.inspect_model(model)
    def test_external_animation_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'sample';m2.export(mesh.blade(),out);path=out/'assets'/mesh.blade()['game_path']
            data=bytearray(path.read_bytes());count,offset=struct.unpack_from('<II',data,28)
            self.assertEqual(count,1);struct.pack_into('<I',data,offset+12,0)
            path.write_bytes(data)
            with self.assertRaises(ValueError):m2.inspect_model(path)
    def test_existing_character_formats_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'bad.m2';path.write_bytes(b'MD21'+bytes(400))
            with self.assertRaises(ValueError):m2.inspect_model(path)


class PatchTests(unittest.TestCase):
    def test_non_asset_and_case_collision_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'worldserver.exe').write_bytes(b'no')
            with self.assertRaises(ValueError):asset_files(root)
            (root/'worldserver.exe').unlink()
            (root/'a.blp').write_bytes(blp.encode(Image.new('RGBA',(4,4))))
            (root/'A.BLP').write_bytes(b'collision')
            # On case-insensitive filesystems the second write damages the same file:
            # both outcomes must be rejected before native library loading.
            with self.assertRaises(ValueError):asset_files(root)
    def test_missing_texture_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'sample';m2.export(mesh.blade(),root)
            for p in (root/'assets').rglob('*.blp'):p.unlink()
            with self.assertRaises(ValueError):asset_files(root/'assets')
    @unittest.skipUnless(os.environ.get('WOW_WORKSHOP_STORMLIB'),'Set native library path for MPQ roundtrip')
    def test_native_mpq_roundtrip_and_existing_output_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);m2.export(mesh.arc(),root/'model')
            report=package(root/'model/assets',root/'patch',Path(os.environ['WOW_WORKSHOP_STORMLIB']))
            self.assertEqual(len(report['files']),3)
            self.assertEqual(report['verified_locales'],[0,1049])
            self.assertFalse(report['dbc_sql_registration_included'])
            with self.assertRaises(ValueError):package(root/'model/assets',root/'patch',Path('missing'))


if __name__=='__main__':unittest.main()
