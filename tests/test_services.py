import unittest

from backend.assistant import department_stats, guide_student
from backend.certificates import advance_certificate, applicant_fields, certificate_view, make_certificate
from backend.engine import analyze
from backend.workflow import notification_targets


DEPARTMENTS = [{"id": key, "name": name, "category": "", "action": "", "scope": ""}
               for key, name in (("D11", "ИТ"), ("D12", "Сеть"), ("D04", "Документы"), ("D13", "Выплаты"))]


class ServiceTests(unittest.TestCase):
    def test_assistant_distinguishes_enrollment_request_from_access_failure(self):
        state = {"departments": DEPARTMENTS}
        failure = guide_student(state, "В e-Complex не могу зайти, мне нужна справка")
        self.assertEqual(failure["route"]["role"], "it")
        self.assertEqual(failure["link"], "#submit")
        enrollment = guide_student(state, "Мне нужна справка об обучении, как её найти в UComplex?")
        self.assertEqual(enrollment["route"]["role"], "dean")
        self.assertEqual(enrollment["link"], "#certificates")
        transcript = guide_student(state, "Справка с оценками за семестр")
        self.assertEqual(transcript["route"]["role"], "dean")
        self.assertEqual(transcript["link"], "#submit")

    def test_new_reports_still_notify_current_role_after_transfer(self):
        def seed(identifier):
            return {"id": identifier, "text": "Вой­ти в UComplex не могу, ошибка 503.", "building": "1",
                    "room": "305", "at": "2026-12-11T09:01", "raw_time": "", "precise": True,
                    "channel": "Веб-форма", "request_id": identifier, "received_at": "2026-12-11T09:01:05"}

        workspace = analyze([seed("first")], DEPARTMENTS)
        case = workspace["groups"][0]
        case.update(assigned_role="academic", assignments=[{"at": "2026-12-11T09:01:05", "prior_reports": 1}])
        workspace = analyze([seed("second")], DEPARTMENTS, workspace)
        items = notification_targets(workspace)
        self.assertNotIn("first", items)
        self.assertEqual(items["second"]["role"], "academic")
        self.assertEqual(department_stats(workspace, "it")["total"], 0)
        self.assertEqual(department_stats(workspace, "academic")["total"], 1)
        self.assertIsNone(department_stats(workspace, "academic")["certificates"])

    def test_certificate_review_required_and_public_view_has_no_tracking_code(self):
        request = {"id": "TEST", "student": "student-1", "status": "new", "created": "2026-12-11",
                   "tracking_code": "secret", "history": []}
        with self.assertRaises(ValueError):
            advance_certificate(request, "issued", "2026-12-11", "")
        advance_certificate(request, "review", "2026-12-11", "")
        advance_certificate(request, "issued", "2026-12-11", "")
        self.assertEqual(certificate_view(request)["label"], "Готова")
        self.assertNotIn("tracking_code", certificate_view(request))
        self.assertNotIn("student", certificate_view(request))
        self.assertEqual(certificate_view(request, staff=True)["student"]["name"], "Амина Примерова")

    def test_certificate_view_uses_form_details_and_selected_type(self):
        fields = applicant_fields("  Амина-Сара ", "Де ла Круз", "", " ИТ-24(1) ")
        entry = {"id": "TEST", "status": "new", "created": "2026-12-11", "history": [],
                 "applicant": fields, "certificate_type": "presentation"}
        public = certificate_view(entry)
        self.assertEqual(public["title"], "Справка об обучении по месту требования")
        self.assertNotIn("student", public)
        student = certificate_view(entry, staff=True)["student"]
        self.assertEqual(student["name"], "Де ла Круз Амина-Сара")
        self.assertEqual(student["group"], "ИТ-24(1)")
        self.assertEqual(student["patronymic"], "")
        advance_certificate(entry, "review", "2026-12-11", "")
        advance_certificate(entry, "issued", "2026-12-11", "")
        self.assertTrue(make_certificate(entry).startswith(b"%PDF-"))

    def test_certificate_form_rejects_empty_or_multiline_data(self):
        invalid = [("", "Примеров", "", "БИ-24"), ("Иван", "Примеров", "", " "), ("Иван\n", "Примеров", "", "БИ-24"),
                   ("Иван", "Примеров", "", "БИ-24\n2")]
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                applicant_fields(*fields)
