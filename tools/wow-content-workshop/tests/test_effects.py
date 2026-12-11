import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.effects import compile_recipe,texture
from wow_workshop.m2 import export,inspect_model
from wow_workshop.preview import decoded_mesh
from wow_workshop.timeline import samples,opacity,verify_rendered_curve

ROOT=Path(__file__).resolve().parents[1]

def recipe():return json.loads((ROOT/'recipes/slash.json').read_text())


class EffectTests(unittest.TestCase):
    def test_geometry_and_uv(self):
        mesh=compile_recipe(recipe())
        self.assertEqual(len(mesh['faces']),64)
        self.assertEqual(len(mesh['uv']),len(mesh['vertices']))
        self.assertEqual(mesh['uv'][0],[0,0]);self.assertEqual(mesh['uv'][-1],[1,1])
    def test_feather_edges_and_color(self):
        image=texture(compile_recipe(recipe())['texture'])
        self.assertEqual(image.getpixel((0,0))[3],0)
        self.assertEqual(image.getpixel((128,0))[3],0)
        self.assertGreater(image.getpixel((128,32))[3],80)
        self.assertEqual(image.getpixel((255,32))[3],0)
        red,green,blue,alpha=image.getpixel((128,32));self.assertLess(red,green);self.assertLess(green,blue)
    def test_invalid_recipe_rejected(self):
        for change in [dict(radius=-1),dict(width=5),dict(segments=10000),dict(angles_degrees=[0,360]),dict(duration_ms=0),dict(duration_ms=6000),dict(game_path='../overwrite.m2'),dict(rgba=[-1,0,1,1])]:
            value=recipe();value.update(change)
            with self.assertRaises(ValueError):compile_recipe(value)
        with self.assertRaises(ValueError):compile_recipe({'format':'wow-workshop.effect-recipe/1'})
    def test_opacity_and_uv_validation(self):
        value=recipe();value['opacity']=[[0,0],[450,2]]
        with self.assertRaises(ValueError):compile_recipe(value)
        mesh=compile_recipe(recipe());mesh['uv'].pop()
        from wow_workshop.mesh import validate
        with self.assertRaises(ValueError):validate(mesh)
    def test_native_roundtrip_keeps_varying_uv_and_alpha(self):
        with tempfile.TemporaryDirectory() as temp:
            mesh=compile_recipe(recipe());output=Path(temp)/'result';export(mesh,output)
            path=output/'assets'/mesh['game_path'];model,report=inspect_model(path)
            self.assertGreater(len(set(v.tex_coords for v in model.root.vertices)),10)
            self.assertEqual(report['sequences'][0]['duration_ms'],450)
            with Image.open(path.with_suffix('.blp')) as image:
                self.assertEqual(image.convert('RGBA').getpixel((128,0))[3],0)
                self.assertGreater(image.convert('RGBA').getpixel((128,32))[3],80)
            preview=decoded_mesh(path)
            self.assertTrue(all('texture_file' in m for m in preview['materials']))
            self.assertEqual(preview['uv'],[list(v.tex_coords) for v in model.root.vertices])
    def test_exact_timeline_duration_and_linear_values(self):
        times=samples(450,20);self.assertEqual(times,[0,50,100,150,200,250,300,350,400,450])
        self.assertEqual(sum(b-a for a,b in zip(times,times[1:])),450)
        self.assertEqual(opacity([[0,0],[100,1],[200,0]],50),.5)
        self.assertEqual(opacity([[0,0],[100,1],[200,0]],150),.5)
    def test_rendered_curve_validator_detects_invisible_and_wrong_timing(self):
        rows=[dict(expected_opacity=0,alpha_sum=0),dict(expected_opacity=1,alpha_sum=1000),dict(expected_opacity=.5,alpha_sum=500)]
        self.assertTrue(verify_rendered_curve(rows))
        rows[-1]['alpha_sum']=800
        with self.assertRaises(ValueError):verify_rendered_curve(rows)
        rows[1]['alpha_sum']=0
        with self.assertRaises(ValueError):verify_rendered_curve(rows)
    def test_short_peak_is_not_lost_between_uniform_samples(self):
        self.assertEqual(samples(20,20,[0,5,20]),[0,5,20])
        with self.assertRaises(ValueError):samples(500,20,list(range(33)))
    def test_preview_budget_refuses_unbounded_render(self):
        for duration,fps in [(0,20),(6000,20),(500,60),(500,0)]:
            with self.assertRaises(ValueError):samples(duration,fps)


if __name__=='__main__':unittest.main()
