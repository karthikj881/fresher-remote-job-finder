import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scam_filter import check_job_text, classify_location, evaluate_job
from storage import JobStore

CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


class TestScamFilterAndScoring(unittest.TestCase):
    def test_blocks_paid_course_scam(self):
        res = check_job_text(
            "Complete our mandatory paid course (Rs. 4,999 registration fee) for guaranteed placement after course. DM on WhatsApp only.",
            title="Software Developer Intern",
            company="TechEdu Academy",
            config=CONFIG,
        )
        self.assertTrue(res["is_blocked"])
        self.assertEqual(res["verdict"], "SCAM_OR_PAID_COURSE")
        self.assertLess(res["trust_score"], 40)
        self.assertTrue(len(res["red_flags"]) >= 1)

    def test_blocks_typing_and_mlm_scams(self):
        res = check_job_text(
            "Earn Rs 2500 per day typing and form filling job! No skills needed, investment required to activate ID.",
            title="Easy Work From Home",
            company="FastCash Jobs",
            config=CONFIG,
        )
        self.assertTrue(res["is_blocked"])
        self.assertTrue(len(res["red_flags"]) >= 1)

    def test_blocks_mercor_and_ai_gig_platforms(self):
        for comp in ("Mercor", "Outlier AI", "Alignerr", "DataAnnotation.tech", "Remotasks"):
            res = check_job_text(
                "Join our global team to evaluate responses on flexible hours.",
                title="Software Engineer",
                company=comp,
                config=CONFIG,
            )
            self.assertTrue(res["is_blocked"], f"Expected {comp} to be blocked")
            self.assertEqual(res["verdict"], "BLOCKED_PLATFORM_OR_PROJECT")

    def test_blocks_ai_trainer_project_listing(self):
        res = check_job_text(
            "We need a freelance AI contributor to perform RLHF model evaluation on task-based pay.",
            title="AI Trainer - Python",
            company="SomeNewLab",
            config=CONFIG,
        )
        self.assertTrue(res["is_blocked"])

    def test_keeps_legit_fresher_remote_job(self):
        job = {
            "id": "abc123",
            "source": "Himalayas",
            "title": "Junior Customer Support Specialist",
            "company": "Acme Cloud Software",
            "url": "https://himalayas.app/companies/acme/jobs/junior-support",
            "location": "Worldwide",
            "employment_type": "Part Time",
            "seniority": "Entry-level",
            "salary": "$20/hr",
            "tags": ["Customer Support", "SaaS"],
            "published_at": "2026-12-28",
            "description": (
                "We are looking for a friendly entry-level Customer Support Specialist "
                "to help our global customers via email and chat. 0-1 years experience welcome, "
                "we provide full paid onboarding and training. 20 hours per week, flexible schedule. "
                "Standard interview process through our official career portal."
            ),
        }
        ev = evaluate_job(job, CONFIG)
        self.assertFalse(ev["is_blocked"])
        self.assertGreaterEqual(ev["trust_score"], 85)
        self.assertGreaterEqual(ev["fit_score"], 80)
        self.assertTrue(ev["is_fresher_friendly"])
        self.assertEqual(ev["employment_type"], "part_time")
        self.assertEqual(ev["location_eligibility"], "worldwide")
        self.assertEqual(ev["category"], "support_ops")

    def test_filters_senior_roles_for_fresher_profile(self):
        job = {
            "id": "sen1",
            "source": "Remotive",
            "title": "Senior Staff Backend Engineer",
            "company": "BigCorp",
            "url": "https://remotive.com/remote-jobs/sen1",
            "location": "Worldwide",
            "employment_type": "full_time",
            "salary": "$180k",
            "tags": ["Python"],
            "published_at": "2026-12-28",
            "description": "Requires 8+ years of distributed systems experience leading teams. " * 6,
        }
        ev = evaluate_job(job, CONFIG)
        self.assertTrue(ev["is_blocked"])
        self.assertTrue(ev["is_senior"])

    def test_disclaimer_and_reimbursement_not_false_positive(self):
        res1 = check_job_text(
            "We never ask candidates for application fees during our hiring process.",
            title="Paid Search Associate Planner",
            company="EVERSANA",
            config=CONFIG,
        )
        self.assertFalse(res1["is_blocked"])
        res2 = check_job_text(
            "Benefits include company-paid certification fee reimbursement for engineers.",
            title="Associate Structural Engineer",
            company="Atwell, LLC",
            config=CONFIG,
        )
        self.assertFalse(res2["is_blocked"])

    def test_blocks_volunteer_title(self):
        res = check_job_text(
            "Help manage our cloud servers for experience.",
            title="Intern System Administrator (Volunteer)",
            company="ExampleOrg",
            config=CONFIG,
        )
        self.assertTrue(res["is_blocked"])

    def test_startup_tier_and_zero_exp_scoring(self):
        startup_job = {
            "id": "st1",
            "source": "Himalayas",
            "title": "QA Testing & Playwright Intern",
            "company": "Rezifi",
            "url": "https://himalayas.app/companies/rezifi/jobs/qa",
            "location": "India",
            "employment_type": "Intern",
            "seniority": "Entry-level",
            "salary": "₹20,000/mo",
            "tags": ["QA", "Python"],
            "description": "0-1 years experience welcome. Work on Python, Playwright, browser testing, and REST APIs at our fast-growing startup. Full mentorship provided for freshers.",
        }
        ev = evaluate_job(startup_job, CONFIG)
        self.assertEqual(ev["company_tier"], "startup_mid")
        self.assertTrue(ev["is_zero_exp_friendly"])
        self.assertIn("playwright", ev["matched_skills"])
        self.assertIn("python", ev["matched_skills"])

        mnc_exp_job = {
            "id": "mnc1",
            "source": "Greenhouse (Direct)",
            "title": "Support Engineer 2",
            "company": "Twilio",
            "url": "https://boards.greenhouse.io/twilio/1",
            "location": "India",
            "employment_type": "Full Time",
            "tags": [],
            "description": "Requires 3+ years of experience supporting enterprise APIs and distributed cloud platforms. " * 4,
        }
        ev2 = evaluate_job(mnc_exp_job, CONFIG)
        self.assertEqual(ev2["company_tier"], "mnc_enterprise")
        self.assertFalse(ev2["is_zero_exp_friendly"])
        self.assertTrue(ev2["is_experienced_role"])
        self.assertGreaterEqual(ev2["required_years"], 3)

    def test_location_classification(self):
        self.assertEqual(classify_location("India"), "india_ok")
        self.assertEqual(classify_location("USA, UK, India, Canada"), "india_ok")
        self.assertEqual(classify_location("Anywhere in the World"), "worldwide")
        self.assertEqual(classify_location("APAC"), "apac")
        self.assertEqual(classify_location("USA Only"), "restricted")
        self.assertEqual(classify_location("Berlin"), "restricted")
        self.assertEqual(classify_location("Worldwide", title="General Virtual Assistant (Mexico)"), "restricted")
        self.assertEqual(classify_location("Morocco"), "restricted")

    def test_sqlite_dedup_and_status_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "test.db"
            store = JobStore(db)
            job = {
                "id": "j1",
                "source": "Jobicy",
                "title": "Junior QA Analyst",
                "company": "BrightApps",
                "url": "https://example.com/1",
                "location": "Worldwide",
                "employment_type": "full_time",
                "tags": ["QA"],
                "description": "Entry level QA analyst testing web apps for bugs with automated and manual testing tools. Paid role with benefits and mentorship.",
            }
            ev = evaluate_job(job, CONFIG)
            dup = dict(ev, id="j2", source="RemoteOK")
            s1 = store.upsert_jobs([ev, dup], {})
            self.assertEqual(s1["unique"], 1)
            self.assertEqual(s1["new"], 1)

            store.set_status("j1", "saved")
            s2 = store.upsert_jobs([ev], {})
            self.assertEqual(s2["new"], 0)
            saved = store.list_jobs()
            self.assertEqual(saved[0]["user_status"], "saved")


if __name__ == "__main__":
    unittest.main()
