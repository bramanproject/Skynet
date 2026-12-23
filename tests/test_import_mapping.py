"""Ten paths through one local import editor. No submit control or remote page."""
import os
import unittest
from unittest.mock import patch
from urllib.parse import quote

from pilots import browser_desk
from pilots.import_mapping import rehearse


PAGE = """<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<select id="email"></select><select id="amount"></select><output></output>
<script>
const mode = location.hash.slice(1);
const address = document.querySelector('#email'), total = document.querySelector('#amount');
const labels = ['Сумма сделки','Город','E-mail'];
if(mode==='duplicate') labels.push('Почта');
if(mode==='missing') labels[0]='Дата';
for(const field of [address,total]){
  field.add(new Option('—',''));
  labels.forEach((s,i)=>field.add(new Option(s,String(i+1))));
}
if(mode==='disabled') total.options[1].disabled=true;
if(mode==='conflict') total.value='2';
if(mode==='resume'||mode==='complete') address.value='3';
if(mode==='complete') total.value='1';
function refresh(){
  document.querySelector('output').textContent=address.value && total.value ?
    (mode==='stale'?'1,3':address.value+','+total.value) : '';
}
address.onchange=()=>{
  if(mode==='reorder') total.append(total.options[1]);
  if(mode==='drift') total.options[2].text='Регион';
  if(mode==='lost') address.value='';
  refresh();
};
total.onchange=refresh;
refresh();
</script>"""

READ = """
function read(id) {
  const field=document.getElementById(id);
  return {selected:field.value, options:Array.from(field.options).slice(1).map(
    item=>[item.value,item.text,!field.disabled&&!item.disabled])};
}
return {email:read('email'),amount:read('amount'),
        preview:document.querySelector('output').textContent.split(',').filter(Boolean)};
"""


class ImportMapping(unittest.TestCase):
    def test_positions_are_not_column_ids(self):
        def snapshot(email="", amount="", reverse=False):
            rows = [["1", "Сумма", True], ["2", "Email", True]]
            return dict(email=dict(options=rows, selected=email),
                        amount=dict(options=rows[::-1] if reverse else rows, selected=amount),
                        preview=[email, amount] if email and amount else [])
        states = iter([snapshot(), snapshot("2", reverse=True), snapshot("2", "1", True)])
        actions = []
        self.assertEqual(rehearse(states.__next__, lambda *step: actions.append(step)), (2, 1))
        self.assertEqual(actions, [("email", 2), ("amount", 2)])

    def test_bad_evidence_does_not_trigger_a_click(self):
        for key in ("1", True, "0", "33", "1.0", " "):
            control = dict(options=[["1", "email", True], [key, "amount", True]], selected="")
            with self.assertRaises(ValueError):
                rehearse(lambda: dict(email=control, amount=control, preview=[]), self.fail)

    @unittest.skipUnless(browser_desk.driver() or os.getenv("RUNNER_OS") == "Linux",
                         "ChromeDriver unavailable")
    def test_ten_local_browser_paths(self):
        def fixture(call, element, folder):
            page = "data:text/html;charset=utf-8," + quote(PAGE, safe="")
            def read():
                return call("POST", "/execute/sync", {"script": READ, "args": []})

            def choose(field, position):
                actions.append((field, position))
                selector = f"#{field} option:nth-child({position+1})"
                call("POST", element(selector) + "/click", {})

            first, last = ("email", 3), ("amount", 1)
            for mode, expected, error in (
                ("reorder", [first, ("amount", 3)], None),
                ("resume", [last], None),
                ("complete", [], None),
                ("duplicate", [], "Ambiguous"),
                ("missing", [], "Missing"),
                ("conflict", [], "conflicting"),
                ("disabled", [], "unavailable"),
                ("lost", [first], "Unexpected change"),
                ("drift", [first], "Selectors disagree"),
                ("stale", [first, last], "Preview mismatch"),
            ):
                with self.subTest(mode=mode):
                    actions = []
                    # Force a new document even for drivers that reuse fragment URLs.
                    call("POST", "/url", {"url": "about:blank"})
                    call("POST", "/url", {"url": page + "#" + mode})
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            rehearse(read, choose)
                    else:
                        self.assertEqual(rehearse(read, choose), (3, 1))
                    self.assertEqual(actions, expected)
            return True

        with patch.object(browser_desk, "_test_product", fixture):
            self.assertTrue(browser_desk.inspect_product())
