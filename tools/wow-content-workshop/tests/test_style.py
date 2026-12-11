import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop import mesh
from wow_workshop.style import profile,mesh_review,icon_metrics,icon_sheet


class StyleTests(unittest.TestCase):
    def test_budget_is_explicitly_not_engine_limit(self):
        self.assertIn('not Blizzard',profile()['budgets_are'])
    def test_small_mesh_never_certifies_style(self):
        result=mesh_review(mesh.blade(),'weapon')
        self.assertEqual(result['budget_status'],'within_project_budgets')
        self.assertFalse(result['style_verified']);self.assertTrue(result['manual_review_required'])
    def test_effect_lifetime_and_geometry_warnings(self):
        model=mesh.arc();model['animation']['duration_ms']=2000;model['animation']['opacity'][-1][0]=2000
        model['faces']=model['faces']*5
        result=mesh_review(model,'effect')
        self.assertEqual(result['budget_status'],'review_required')
        self.assertEqual(len(result['warnings']),2)
    def test_texture_budget_does_not_modify_source(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'large.png';Image.new('RGB',(1024,512)).save(path);before=path.read_bytes()
            result=mesh_review(mesh.blade(),'weapon',[path])
            self.assertTrue(result['warnings']);self.assertEqual(path.read_bytes(),before)
    def test_transparent_and_flat_icon_flagged(self):
        self.assertIn('Little or no visible content',icon_metrics(Image.new('RGBA',(64,64)))['warnings'])
        self.assertTrue(icon_metrics(Image.new('RGBA',(64,64),(30,40,50,255)))['warnings'])
    def test_thin_transparent_subject_flags_composition(self):
        image=Image.new('RGBA',(64,64))
        for y in range(8,56):
            for x in range(30,34):image.putpixel((x,y),(200,180,120,255))
        self.assertIn('Transparent artwork occupies little of the icon; review composition',icon_metrics(image)['warnings'])
    def test_sheet_records_originals_without_editing_them(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'icon.png';Image.new('RGBA',(128,128),(40,120,240,255)).save(source);before=source.read_bytes()
            result=icon_sheet([source],root/'review')
            self.assertFalse(result['style_verified']);self.assertFalse(result['artwork_modified'])
            self.assertEqual(source.read_bytes(),before)
            with Image.open(root/'review/comparison.png') as image:self.assertEqual(image.size,(816,222))
            self.assertEqual(result['entries'][0]['native32']['size'],[32,32])
            self.assertEqual(result['entries'][0]['native64']['size'],[64,64])
            with self.assertRaises(FileExistsError):icon_sheet([source],root/'review')
    def test_invalid_category_and_rectangular_icon_rejected(self):
        with self.assertRaises(ValueError):mesh_review(mesh.blade(),'unknown')
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'not_square.png';Image.new('RGB',(128,64)).save(source)
            with self.assertRaises(ValueError):icon_sheet([source],Path(temp)/'review')
            self.assertFalse((Path(temp)/'review').exists())


if __name__=='__main__':unittest.main()
