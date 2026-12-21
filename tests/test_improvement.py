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
        def result(n,fp=0,wrong=0,missed=0):
            return dict(correct=n,false=fp,wrong=wrong,missed=missed)
        for scores in ((result(2,2),result(3,0,0,1),result(2),result(3)),
                       (result(4),result(3),result(1),result(5)),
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

    def test_support_uses_winning_center_and_distinct_words(self):
        base, extra = Mock(width=4), Mock(width=4)
        base.centers = {"video": {"film": 1}}
        extra.centers = {"video": {"film": 1, "clip": 1}}
        variant = imp.Corroborated(base, extra, ["video"])
        base.predict.return_value = "video"
        self.assertEqual(variant.predict("film clips", .2), "")
        extra.predict.assert_not_called()
        base.predict.return_value = ""
        extra.predict.return_value = "video"
        self.assertEqual(variant.predict("film film", .2), "")
        self.assertEqual(variant.predict("film " + "x"*450 + " clips", .2), "")
        self.assertEqual(variant.predict("film-clips", .2), "video")
        extra.predict.return_value = "cart"
        self.assertEqual(variant.predict("film clips", .2), "")

    def test_bilingual_support_audit_and_replay(self):
        from skynet_runtime import development, reproduce
        model, report = lab.experiment()
        self.assertIsInstance(model, imp.Corroborated)
        old = imp.Supplement(model.base, model.extra, model.targets)
        cycle = report["cycle"]
        for split in (data.VALIDATION, data.EXAM, imp.CONTROL, imp.AUDIT):
            scores, safe = imp.compare(old, model, report["threshold"],
                                       tuple(lab.samples(split)), allow_tie=True)
            self.assertTrue(safe)
            for lang, row in scores.items():
                self.assertEqual(row["before"]["missed"], row["after"]["missed"])
                if split is imp.CONTROL:
                    self.assertEqual(row["after"], cycle["scores"][lang]["after"])
                if split is imp.AUDIT:
                    self.assertEqual(row, cycle["audit"][lang])
                    self.assertLess(row["after"]["false"], row["before"]["false"])
        self.assertIn("двум словам", imp.summary(cycle))
        self.assertIsInstance(model, imp.OperationMatch)
        self.assertEqual(reproduce.reproduce(), [])
        self.assertEqual(development.select({"text_lab": report}), ("recall", 12))
        self.assertEqual(development.mentor_signal({"text_lab":report})["precision"],0)
        for word in ("восстановление файлов","proofread public notices","sales team coaching","file recovery service"):
            self.assertEqual(model.predict(word,report["threshold"]),"")

    def test_operation_gate_rejects_overlap_or_regression(self):
        from skynet_runtime import reproduce
        good,report=lab.experiment()
        self.assertIn("operation",report["cycle"])
        for row in report["cycle"]["operation"].values():
            self.assertEqual(row["after"]["missed"],row["before"]["missed"])
            self.assertLess(row["after"]["false"],row["before"]["false"])
        overlap=dict(imp.CHALLENGE,leads=imp.CALIBRATION["leads"])
        older=imp.Corroborated(good.base,good.extra,good.targets)
        label,title=next((older.predict(t,.2),t) for k,t in lab.samples(imp.CHALLENGE)
                         if not k and older.predict(t,.2) and not good.predict(t,.2))
        regression=dict(imp.CHALLENGE)
        regression[""]=tuple(t for t in regression[""] if t!=title)
        regression[label]+=(title,)
        for bad in (overlap,regression):
            lab.experiment.cache_clear()
            with patch.object(imp,"CHALLENGE",bad):
                model,prior=lab.experiment()
                self.assertIs(type(model),imp.Corroborated)
                self.assertEqual(len(reproduce.reproduce()),2)
                self.assertNotEqual(prior["digest"],report["digest"])

    def test_reject_support_on_overlap_or_language_regression_keeps_supplement(self):
        selected, report = lab.experiment()
        # A previously rejected single-word prediction becomes a true positive
        # on the modified audit. Losing it must veto the new rule.
        old = imp.Supplement(selected.base, selected.extra, selected.targets)
        threshold = report["threshold"]
        label, title = next((old.predict(t, threshold), t)
                            for k, t in lab.samples(imp.AUDIT)
                            if not k and not lab.rules(t) and old.predict(t, threshold)
                            and not selected.predict(t, threshold))
        changed = dict(imp.AUDIT)
        changed[""] = tuple(t for t in changed[""] if t != title)
        changed[label] += (title,)
        overlap = dict(imp.AUDIT, video=data.TRAIN["video"])
        for audit in (changed, overlap):
            lab.experiment.cache_clear()
            with patch.object(imp, "AUDIT", audit):
                model, reverted = lab.experiment()
                self.assertIs(type(model), imp.Supplement)
                self.assertEqual(model.predict(title, threshold), label)
                self.assertNotEqual(reverted["digest"], report["digest"])
                self.assertTrue(reverted["cycle"]["approved"])
                self.assertFalse(reverted["cycle"]["corroborated"])
                self.assertEqual(sum(r["after"]["false"] for r in
                                     reverted["cycle"]["scores"].values()), 4)
