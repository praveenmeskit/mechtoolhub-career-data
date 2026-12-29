import datetime as dt
import sys, unittest, json
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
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
class TestExpandedSources(unittest.TestCase):
    def src(self,provider="smartrecruiters",board="Test"):
        return {"id":provider+":"+board.lower(),"provider":provider,"board":board,"company":"Example"}
    def test_ashby_public_secondary_india_and_private_exclusion(self):
        s=self.src("ashby","example")
        r={"title":"Mechanical Engineering Intern","location":"Singapore","address":{"postalAddress":{"addressCountry":"SG"}},"secondaryLocations":[{"location":"Bengaluru","address":{"addressCountry":"IN"}}],"jobUrl":"https://jobs.ashbyhq.com/example/example-id","employmentType":"Intern","publishedAt":"2026-12-29T12:00:00Z","isListed":True}
        n=u.normalized(s,r)
        self.assertEqual(n["kind"],"internships");self.assertEqual(n["location"],"Bengaluru");self.assertEqual(n["region"],"India")
        self.assertEqual(n["posted"],"2026-12-29");self.assertIsNone(n["deadline"])
        self.assertIsNone(u.normalized(s,{**r,"isListed":False}))
        self.assertIsNone(u.normalized(s,{**r,"secondaryLocations":[]}))
    def test_workable(self):
        s=self.src("workable","example")
        r={"title":"Engineering Intern","city":"Pune","state":"Maharashtra","country":"India","shortcode":"ABC","shortlink":"https://apply.workable.com/example/j/ABC/","employment_type":"Internship","description":"Applicants should be pursuing a degree in mechanical engineering and be interested in CAD.","published_on":"2026-12-29"}
        n=u.normalized(s,r);self.assertEqual(n["kind"],"internships");self.assertEqual(n["source"],"workable")
        self.assertEqual(n["location"],"Pune, Maharashtra, India");self.assertIsNone(n["deadline"])
        self.assertIsNone(u.normalized(s,{**r,"country":"Pakistan","city":"Hyderabad"}))
        self.assertIsNone(u.normalized(s,{**r,"title":"Mechanical Engineer - Maintenance (Saudi Arabia)"}))
        self.assertIsNone(u.normalized(s,{**r,"title":"Marketing Intern"}))
    def test_smart_country_pagination_and_details(self):
        s=self.src()
        generic={"id":"1","name":"Graduate Intern","location":{"city":"Jaipur","country":"in"},"releasedDate":"2026-12-29","typeOfEmployment":{"label":"Intern"}}
        mech={"id":"2","name":"Mechanical Engineer","location":{"city":"Pune","country":"IN"}}
        wrong={"id":"3","name":"Mechanical Engineer","location":{"city":"Delhi","region":"New York","country":"US"}}
        noise={"id":"4","name":"Software Intern","location":{"city":"Hyderabad","country":"IN"}}
        calls=[]
        def fake(url,detail=False):
            calls.append((url,detail))
            if detail:
                self.assertTrue(url.endswith("/1"))
                return {"jobAd":{"sections":{"qualifications":{"text":"Mechanical engineering students with CAD experience."}}}}
            q=parse_qs(urlsplit(url).query); self.assertIn(q["country"][0].lower(),["in"])
            self.assertNotIn("q",q)
            return {"totalFound":4,"content":[generic,mech] if q["offset"]==["0"] else [wrong,noise]}
        with patch.object(u,"get_json",side_effect=fake):
            rows=u.fetch_board(s)
        self.assertEqual(len(rows),4)
        result=u.merge({"listings":[]},[s],[(rows,None)],"2026-12-29")
        self.assertEqual(len(result["listings"]),2)
        self.assertEqual(result["meta"]["indiaInternships"],1);self.assertEqual(result["meta"]["indiaJobs"],1)
        self.assertEqual(len(calls),3);self.assertTrue(any(x[1] for x in calls))
    def test_greenhouse_description_and_location(self):
        s=self.src("greenhouse")
        r={"id":2,"title":"Engineering Internship","location":{"name":"Bengaluru, Karnataka"},"absolute_url":"https://job-boards.greenhouse.io/test/jobs/2","content":"Students of mechanical engineering with knowledge of CAD and manufacturing processes"}
        self.assertEqual(u.normalized(s,r)["kind"],"internships")
        self.assertIsNone(u.normalized(s,{**r,"location":{"name":"Delhi, New York, USA"}}))
        self.assertIsNone(u.normalized(s,{**r,"title":"Software Internship"}))
        self.assertIsNone(u.normalized(s,{**r,"content":"University students with a business degree"}))
    def test_lever_multilocation(self):
        s=self.src("lever")
        r={"id":"A","text":"Mechanical Design Engineer","categories":{"location":"Toronto","allLocations":["Toronto","Mumbai, Maharashtra"]},"country":"CA","hostedUrl":"https://jobs.lever.co/example/A"}
        self.assertEqual(u.normalized(s,r)["location"],"Mumbai, Maharashtra")
    def test_ashby_workable_fetch(self):
        for provider,host in (("ashby","api.ashbyhq.com"),("workable","www.workable.com")):
            with patch.object(u,"get_json",return_value={"jobs":[{"id":"1","isListed":True}]}) as f:
                self.assertEqual(len(u.fetch_board(self.src(provider))),1)
                self.assertEqual(urlsplit(f.call_args.args[0]).hostname,host)
            with patch.object(u,"get_json",return_value={"error":"not found"}):
                with self.assertRaises(ValueError):u.fetch_board(self.src(provider))
    def test_expiry_failsafe_and_deduplication(self):
        src=self.src(); old={"listings":[]}
        raw={"id":"777","name":"Mechanical Intern","location":{"city":"Mumbai","country":"IN"}}
        prior=u.merge(old,[src],[([raw,raw],None)],"2026-12-29")
        self.assertEqual(len(prior["listings"]),1)
        old_foreign={**prior["listings"][0],"region":"International","location":"Dubai","id":"foreign","url":"https://example.com/foreign"}
        prior["listings"].append(old_foreign)
        self.assertEqual(len(u.merge(prior,[src],[([],"timeout")],"2026-12-30")["listings"]),1)
        self.assertEqual(u.merge(prior,[src],[([],None)],"2026-12-30")["listings"],[])
    def test_v54_industrial_and_software_filter(self):
        self.assertIsNone(u.discipline("Robotics Software Engineer","Robotics",""))
        self.assertIsNotNone(u.discipline("Mechanisation Engineer","",""))
        self.assertTrue(u.INTERN.search("Industrial Trainee - Mechanical"))
    def test_sources(self):
        data=json.loads((u.ROOT/"scripts/career_sources.json").read_text())
        self.assertGreaterEqual(len(data),76);self.assertEqual(len({s["id"] for s in data}),len(data))
        self.assertEqual({s["provider"] for s in data},set(u.HOSTS))
        self.assertGreaterEqual(sum("evidence" in s for s in data),48)
        self.assertTrue(all(u.allowed(s["evidence"]) for s in data if "evidence" in s))
if __name__=="__main__":unittest.main()
