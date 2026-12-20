import unittest
from unittest.mock import Mock,patch
from skynet_runtime import improvement as imp, text_lab as lab, text_examples as data


class Improvement(unittest.TestCase):
    def setUp(self):
        lab.experiment.cache_clear()
        self.addCleanup(lab.experiment.cache_clear)

    def test_candidate_selected_from_observed_errors(self):
        model,report = lab.experiment()
        self.assertTrue(report["cycle"]["approved"])
        self.assertIsInstance(model,imp.Supplement)
        self.assertIn("Русский",imp.summary(report["cycle"]))
        self.assertEqual(model.targets,["tender","video"])
        alternate = dict(report,candidate=dict(errors={"prices":9,"video":2,"other":15}))
        variant,topics = imp.propose(model.base,alternate,tuple(lab.samples(data.TRAIN)))
        self.assertEqual(topics,["prices","video"])
        self.assertNotEqual(variant.extra.centers,model.extra.centers)
        self.assertEqual(imp.propose(model.base,dict(report,candidate=dict(errors={})),())[1],[])

    def test_abstention_only_and_target_only(self):
        old,new = Mock(),Mock()
        variant = imp.Supplement(old,new,["video"])
        old.predict.return_value = "content"
        self.assertEqual(variant.predict("example",.2),"content")
        new.predict.assert_not_called()
        old.predict.return_value = ""
        new.predict.return_value = "cart"
        self.assertEqual(variant.predict("example",.2),"")
        new.predict.return_value = "video"
        self.assertEqual(variant.predict("example",.2),"video")

    def test_veto_regression_or_tie_even_with_global_gain(self):
        rows = [("video","ролик"),("","другое"),("video","movie"),("","unknown")]
        def result(n,fp=0,wrong=0):
            return dict(correct=n,false=fp,wrong=wrong)
        for scores in ((result(4),result(3),result(1),result(5)),
                       (result(3),result(3),result(2),result(2)),
                       (result(2),result(4,1),result(1),result(2)),
                       (result(2),result(3),result(3),result(4,0,1))):
            with patch.object(lab,"score",side_effect=scores):
                self.assertFalse(imp.compare(None,None,0,rows)[1])

    def test_no_overlap_or_unbalanced_control(self):
        for invalid in ({"video":data.TRAIN["video"]},{"video":("исключительно один язык",)}):
            lab.experiment.cache_clear()
            with patch.object(imp,"CONTROL",invalid),self.assertLogs("skynet",level="WARNING"):
                model,report = lab.experiment()
                self.assertTrue(report["cycle_error"])
                self.assertIsInstance(model,lab.Classifier)

    def test_reject_keeps_base_and_reuses_cached_work(self):
        with patch.object(imp,"compare",return_value=({},False)) as check:
            model,report = lab.experiment()
            self.assertIsInstance(model,lab.Classifier)
            self.assertFalse(report["cycle"]["approved"])
            self.assertIs(model,lab.experiment()[0])
            check.assert_called_once()

    def test_control_labels_do_not_change_training(self):
        model,_ = lab.experiment()
        lab.experiment.cache_clear()
        with patch.object(imp,"compare",return_value=({},True)),patch.object(imp,"CONTROL",{"":("unseen answer",)}):
            other,_ = lab.experiment()
        self.assertEqual(other.extra.centers,model.extra.centers)
        self.assertEqual(other.targets,model.targets)
