import unittest
from skynet_runtime.bench import _constant_clips
from skynet_runtime.sync_review import report
from pilots.drift_detector import inspect_markers


class ClipOffsets(unittest.TestCase):
    def test_rounding_ties_require_even_ticks_at_both_ends(self):
        for motion,possible in (([100,202],True),([101,201],False),([100,201],True)):
            self.assertEqual(_constant_clips([100,201],motion,[0,2],True,False),possible)

    def test_only_one_error_across_all_clips(self):
        speech=[100,200,300,400,500,600]
        self.assertTrue(_constant_clips(speech,[100,200,323,405,505,605],[0,3,6],True,True))
        self.assertFalse(_constant_clips(speech,[100,200,323,405,526,605],[0,3,6],True,True))

    def test_repeated_edits_fractional_grid_and_isolated_bad_marker(self):
        for rate in (25,50,59.94,90,120,165,240):
            for interval in (83.5,100,125):
                times=[1000+4800*c+interval*i for c in range(4) for i in range(5)]
                for sign in (-1,1):
                    for position in (0,4,5,11,19):
                        for spike in (0,1.0,1000/rate):
                            markers=[round(x+1000/rate*(.32+sign*(i//5)/3))
                                     for i,x in enumerate(times)]
                            markers[position]+=spike
                            result=inspect_markers(times,markers,rate,allow_bad_marker=True)
                            self.assertIsNot(result["progressive"],True)

    def test_owner_facing_measurement_requires_more_than_one_tick_of_evidence(self):
        speech=[1000+12000*j+100*i for j in range(2) for i in range(7)]
        motion=[round(x+(.32-2*(i//7))*1000/240) for i,x in enumerate(speech)]
        motion[0]+=1
        data="/sync 240\n"+" ".join(map(str,speech))+"\n"+" ".join(map(str,motion))
        self.assertIn("точные",report(data))

    def test_real_slope_survives_irregular_clock_and_bad_marker(self):
        for rate in (24,60,120,240):
            for sign in (-1,1):
                times=[1000+2750*j+101.5*i for j in range(3) for i in range(11)]
                motion=[round(x+sign*3*(x-times[0])/(times[-1]-times[0])*1000/rate) for x in times]
                motion[16]+=1000/rate
                measured=inspect_markers(times,motion,rate,allow_bad_marker=True)
                self.assertIs(measured["progressive"],True)

    def test_bad_odd_tick_can_be_interior_to_a_block_of_tied_extrema(self):
        for rate in (50,60,120,240):
            for spacing in (83,99,101):
                for size in (5,6,9):
                    speech=[1000+4800*c+spacing*j for c in range(2) for j in range(size)]
                    for sign in (-1,1):
                        for index in range(len(speech)):
                            y=[round(t+.5+sign*10*(i//size)) for i,t in enumerate(speech)]
                            y[index]+=1 if y[index]==speech[index]+sign*10*(index//size) else -1
                            self.assertTrue(_constant_clips(speech,y,[0,size,len(y)],True,True))
                            result=inspect_markers(speech,y,rate,allow_bad_marker=True)
                            self.assertIsNot(result["progressive"],True)

    def test_half_tick_still_requires_two_errors_for_two_odd_ties(self):
        speech=[1000+83*i for i in range(8)]
        y=[round(t+.5) for t in speech]
        y[1]-=1
        y[3]-=1
        self.assertFalse(_constant_clips(speech,y,[0,8],True,True))
