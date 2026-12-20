#!/usr/bin/env python3
"""Regression tests for production gestures without touching an input device."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"extension/bin"))
from hero_input import HeroPointer


class Controls(unittest.TestCase):
    def setup_pointer(self, phase):
        self.events=[]
        self.p=HeroPointer(lambda x,y:self.events.append(("move",x,y)),
                           lambda b,v:self.events.append(("button",b,v)),
                           lambda t:None,map_action=lambda name:self.events.append(("action",name)))
        self.p.scene(phase=="battle",0,phase)
        self.p.move_game(100,100)
        self.events.clear()

    def feed(self,t,kind,point,button=1):
        self.assertTrue(self.p.feed(kind,button,point,t,round(t*1000)))

    def tap(self,t,point):
        self.feed(t,4,point)
        self.feed(t+.05,5,point)

    def aim(self):
        self.feed(1,4,(300,300))
        self.feed(1.05,6,(350,330))
        self.feed(1.1,5,(350,330))

    def test_map_aim_two_taps_same_game_point(self):
        self.setup_pointer("map")
        self.aim()
        self.assertEqual(self.p.pointer,(150,130))
        self.tap(2,(401,330))
        self.assertEqual(self.p.confirm_left,1)
        self.tap(4,(351,350))
        self.assertEqual(self.p.confirm_left,0)
        self.assertEqual(self.events,[("move",150,130)]+[("button",1,True),("button",1,False)]*2)

    def test_battle_single_tap_and_wheel_noise(self):
        self.setup_pointer("battle")
        self.feed(1,4,(300,300))
        self.feed(1.05,6,(350,330))
        self.feed(1.06,4,(2,2),5)
        self.feed(1.07,5,(2,2),5)
        self.feed(1.1,5,(350,330))
        self.tap(2,(400,330))
        self.assertEqual(self.p.pointer,(150,130))
        self.assertIsNone(self.p.confirm_at)
        self.assertEqual(self.events,[("move",150,130),("button",1,True),("button",1,False)])

    def test_direct_tap_and_rmb_release_outside(self):
        self.setup_pointer("menu")
        self.tap(1,(200,220))
        self.feed(2,4,(767,25))
        self.feed(2.4,6,(660,130))
        self.feed(2.7,5,(660,130))
        self.assertEqual(self.events,[("move",200,220),("button",1,True),("button",1,False),("button",3,True),("button",3,False)])

    def test_map_pan_ignores_small_moves(self):
        self.setup_pointer("map")
        self.feed(1,4,(300,300))
        self.feed(1.25,6,(312,310))
        self.feed(1.3,5,(314,310))
        self.assertEqual(self.events,[])
        self.feed(2,4,(300,300))
        self.feed(2.25,6,(332,300))
        self.feed(2.3,5,(332,300))
        self.assertEqual(self.events,[("move",300,300),("button",2,True),("move",348,300),("button",2,False)])

    def test_fixed_camera_and_zoom_do_not_move_pointer(self):
        self.setup_pointer("map")
        self.tap(1,(710,25))
        self.tap(2,(710,100))
        self.tap(3,(770,65))
        self.tap(4,(680,63))
        self.assertEqual(self.events,[("action","track_hero"),("action","in"),("action","reset")])
        self.assertEqual(self.p.pointer,(100,100))


if __name__=="__main__":
    unittest.main()
