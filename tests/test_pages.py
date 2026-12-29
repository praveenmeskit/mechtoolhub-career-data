import json, tempfile, unittest, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from prepare_pages import stage
class PagesTest(unittest.TestCase):
    def test_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)
            counts=stage(ROOT/"data/careers.json",output)
            data=json.loads((ROOT/"data/careers.json").read_text())
            self.assertEqual(counts,tuple(sum(r.get("kind")==kind for r in data["listings"]) for kind in ("internships","jobs")))
            self.assertEqual(set(p.name for p in output.iterdir()),{"careers.json","index.html",".nojekyll"})
            self.assertEqual(json.loads((output/"careers.json").read_text()),json.loads((ROOT/"data/careers.json").read_text()))
            self.assertIn("MechToolHub career data",(output/"index.html").read_text())
    def test_workflow(self):
        workflow=(ROOT/".github/workflows/daily-careers.yml").read_text()
        self.assertIn("30 2 * * *",workflow)
        self.assertIn("actions/deploy-pages@v4",workflow)
        self.assertIn("scripts/prepare_pages.py",workflow)
        self.assertNotIn("netlify deploy",workflow.lower())
        self.assertNotIn("api.netlify.com",workflow.lower())
        self.assertNotIn("NETLIFY_AUTH_TOKEN",workflow)
        copy=ROOT/"DAILY_WORKFLOW_COPY.txt"
        if copy.exists(): self.assertEqual(workflow,copy.read_text())
if __name__=="__main__":unittest.main()
