import datetime as dt
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import update_careers as u
class TestRefresh(unittest.TestCase):
    def test_greenhouse(self):
        src={"id":"greenhouse:test","provider":"greenhouse","board":"test","company":"Example"}
        rows=[{"id":1,"title":"Mechanical Engineering Intern","location":{"name":"Jaipur, Rajasthan"},"absolute_url":"https://job-boards.greenhouse.io/test/jobs/1","updated_at":"2026-12-29T16:00:00Z"},{"id":2,"title":"Marketing Intern","absolute_url":"https://job-boards.greenhouse.io/test/jobs/2"}]
        result=u.merge({"listings":[]},[src],[(rows,None)],"2026-12-29")
        self.assertEqual(len(result["listings"]),1)
        r=result["listings"][0];self.assertEqual(r["kind"],"internships");self.assertEqual(r["region"],"India");self.assertIsNone(r["deadline"]);self.assertEqual(r["lastChecked"],"2026-12-29")
        failed=u.merge(result,[src],[([], "network error")],"2026-12-30")
        self.assertEqual(failed["listings"][0]["status"],"stale")
        self.assertEqual(u.merge(failed,[src],[([],None)],"2026-12-30")["listings"],[])
        self.assertEqual(u.merge(failed,[src],[([], "network error")],"2027-01-15")["listings"],[])
    def test_smartrecruiters(self):
        src={"id":"smartrecruiters:test","provider":"smartrecruiters","board":"Test","company":"Example"}
        r=u.normalized(src,{"id":"7440001","name":"Graduate Engineer Trainee","location":{"city":"Pune","country":"IN"},"releasedDate":"2026-12-28T01:00:00Z","department":{"label":"Mechanical Engineering"}},today="2026-12-29")
        self.assertEqual(r["level"],"Graduate / entry level");self.assertEqual(r["url"],"https://jobs.smartrecruiters.com/Test/7440001")
        self.assertEqual(r["posted"],"2026-12-28");self.assertEqual(r["region"],"India")
    def test_lever(self):
        src={"id":"lever:test","provider":"lever","board":"test","company":"Example"}
        r=u.normalized(src,{"id":"a","text":"Mechanical Design Engineer","categories":{"location":"Bengaluru"},"hostedUrl":"https://jobs.lever.co/test/a","createdAt":1798490000000})
        self.assertEqual(r["kind"],"jobs");self.assertEqual(r["region"],"India")
    def test_dates(self):
        self.assertFalse(u.keep({"deadline":"2026-12-28","lastSeen":"2026-12-29"},"2026-12-29"))
        self.assertTrue(u.keep({"deadline":"2027-02-01","sourceId":"manual:notice","lastSeen":"2026-12-29"},"2027-01-20"))
        self.assertFalse(u.keep({"sourceId":"manual:notice","lastSeen":"2026-12-29"},"2027-01-20"))
if __name__=="__main__":unittest.main()
