import copy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.class_drafts import catalog,compile_effect,interpolate,arm,ROOT,image_visibility
from wow_workshop.studies import study_times


class ClassDraftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.entries=catalog()['studies']
    def test_bindings_match_existing_class_registry(self):
        source=json.loads((ROOT.parents[1]/'features/blademaster/class-catalog.json').read_text())
        known={x['code']:x['spell_id'] for x in source['abilities']}
        known['T3_07']=902130
        known.update(T2_04=901115,T3_18=902185)
        self.assertEqual(len(self.entries),14)
        for entry in self.entries:
            self.assertEqual(entry['spell_id'],known[entry.get('binding_code',entry['code'])]);self.assertFalse(entry['gameplay_modified']);self.assertFalse(entry['game_animation_exported'])
    def test_contacts_preserve_single_hit_and_two_sweep_interval(self):
        by_code={x['code']:x for x in self.entries}
        self.assertEqual(len(by_code['A03']['storyboard_contact_ms']),1)
        sweep=by_code['A05'];self.assertEqual(sweep['server_event_ms'],[0,250])
        self.assertEqual(sweep['storyboard_contact_ms'][1]-sweep['storyboard_contact_ms'][0],250)
    def test_projectile_reference_speed(self):
        p=next(x for x in self.entries if x['code']=='A07')['projectile']
        self.assertEqual(p['distance']/(p['impact_ms']-p['release_ms'])*1000,p['speed']);self.assertEqual(p['speed'],50)
        entry=next(x for x in self.entries if x['code']=='A07')
        self.assertTrue({180,195,210,225,240}.issubset(study_times(entry)))
    def test_arm_reach_and_segment_lengths_over_every_study(self):
        for entry in self.entries:
            for t in range(0,entry['motion']['duration_ms']+1,20):
                pose=interpolate(entry['motion']['poses'],t);v=pose['direction'];length=sum(x*x for x in v)**.5;v=[x/length for x in v]
                for side,offset in [(1,.06),(-1,-.16)]:
                    shoulder=[side*.25,0,1.43];hand=[x+offset*y for x,y in zip(pose['grip'],v)];elbow=arm(shoulder,hand,side)
                    norm=lambda a,b:sum((x-y)**2 for x,y in zip(a,b))**.5
                    self.assertAlmostEqual(norm(shoulder,elbow),.4);self.assertAlmostEqual(norm(elbow,hand),.38)
    def test_event_and_effect_phase_times_are_rendered(self):
        for entry in self.entries:
            times=study_times(entry);self.assertEqual(times[0],0);self.assertEqual(times[-1],entry['motion']['duration_ms'])
            for t in entry['storyboard_contact_ms']:self.assertIn(t,times)
    def test_compound_geometry_and_uv(self):
        for entry in self.entries:
            mesh=compile_effect(entry)
            self.assertEqual(len(mesh['uv']),len(mesh['vertices']))
            self.assertLessEqual(len(mesh['faces']),256)
    def test_bad_transform_and_unreachable_hand_refused(self):
        entry=copy.deepcopy(self.entries[0]);entry['layers']=[dict(scale=-1)]
        with self.assertRaises(ValueError):compile_effect(entry)
        with self.assertRaises(ValueError):arm([0,0,0],[2,0,0],1)

    def test_cancel_active_group_preserves_passive_image(self):
        entry=next(x for x in self.entries if x['code']=='A08_CANCEL')
        self.assertEqual(sum(image_visibility(i,200)>0 for i in entry['images']),4)
        self.assertEqual([i['group'] for i in entry['images'] if image_visibility(i,650)>0],['passive'])
        self.assertTrue(all(image_visibility(i,0)==0 for i in entry['images']))

    def test_root_motion_interpolation_lands_at_reference_position(self):
        entry=next(x for x in self.entries if x['code']=='M01')
        self.assertEqual(interpolate(entry['motion']['poses'],175)['root'],[0,6,0])
        self.assertEqual(interpolate(entry['motion']['poses'],112.5)['root'],[0,1,.05])
        self.assertEqual(entry['leap']['distance']/(entry['leap']['landing_ms']-entry['leap']['takeoff_ms'])*1000,80)


if __name__=='__main__':unittest.main()
