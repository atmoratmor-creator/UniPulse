import unittest
from datetime import datetime

from backend.clarifications import author_question, record_reply, reply_revision
from backend.demo_history import prefill_demo_history
from backend.engine import analyze
from backend.evaluation import evaluate
from backend.public import confirmable_case, pulse, similar_cases
from backend.seed_campus import add_campus_examples
from backend.semantics import availability
from backend.workflow import (allowed, case_status, move, notification_targets,
                              report_targets, resolution_round, tracking_view)


def source(identifier, text, building="1", stamp="2026-12-10T09:00"):
    return {"id": identifier, "text": text, "building": building, "room": "305",
            "at": stamp, "precise": True, "raw_time": stamp, "channel": "Веб-форма",
            "received_at": stamp + ":00"}


class WorkflowTests(unittest.TestCase):
    def test_match_exposes_only_a_public_open_case_with_same_location(self):
        state = analyze([source("first", "В аудитории пропал интернет.")], [])
        state["participation_salt"] = "test-key"
        group = state["groups"][0]
        candidate = confirmable_case(state, group)
        matches = similar_cases(state, source("draft", "Ноутбуки не подключаются к сети."))
        self.assertEqual(matches[0]["reference"], candidate["reference"])
        self.assertNotIn("anchor", matches[0])
        self.assertEqual(similar_cases(state, source("draft", "Интернет пропал.", building="2")), [])
        for status in ("review", "active", "resolved"):
            move(group, status, "2026-12-10T09:01:00", "it")
        self.assertIsNone(confirmable_case(state, group))

    def test_negative_feedback_notifies_its_role_without_changing_status(self):
        report = source("A", "В аудитории сломался компьютер.") | {"request_id": "submission"}
        state = analyze([report], [{"id": "D12", "name": "ИТ", "category": "", "action": "", "scope": ""}])
        group = state["groups"][0]
        for status in ("review", "active", "resolved"):
            move(group, status, "2026-12-10T09:01:00", "it")
        stage = resolution_round(group)
        state["reports"][0]["resolution_feedback"] = [
            {"round": stage, "answer": "still_broken", "at": "2026-12-10T09:02:00"}]
        items = [item for key, item in notification_targets(state).items() if key.startswith("feedback-")]
        self.assertEqual([item["role"] for item in items], ["it"])
        self.assertEqual(case_status(group), "resolved")
        self.assertEqual(tracking_view(state, state["reports"][0], *report_targets(state))["followup"]["answer"], "still_broken")

    def test_demo_history_updates_only_untouched_seed_cases(self):
        old = "2026-12-01T10:00"
        records = [source(f"sample-{i}", "Сломался компьютер.", stamp=old) for i in range(60)]
        live = source("web-live", "Пропал интернет.", stamp=old) | {"request_id": "live"}
        reports = [row | {"index": index} for index, row in enumerate([*records, live])]
        groups = [{"id": f"g-{i}", "members": [i], "reviewed": False} for i in range(len(reports))]
        state = {"reports": reports, "groups": groups, "questions": []}
        move(groups[0], "review", "2026-12-01T12:00:00", "it")
        prefill_demo_history(state, records, datetime.fromisoformat("2026-12-10T10:00"))
        self.assertEqual({case_status(group) for group in groups}, {"new", "review", "active", "resolved", "declined"})
        self.assertEqual(groups[0]["events"], [{"status": "review", "at": "2026-12-01T12:00:00", "role": "it"}])
        self.assertNotIn("events", groups[-1])
        for group in groups[1:-1]:
            times = [event["at"] for event in group.get("events", [])]
            self.assertEqual(times, sorted(times))
            self.assertTrue(all(old < time <= "2026-12-10T10:00" for time in times))

    def test_decline_requires_reason_and_keeps_staff_note_private(self):
        state = analyze([source("A", "В аудитории сломался компьютер.")], [])
        group = state["groups"][0]
        move(group, "review", "2026-12-10T09:01:00", "it")
        with self.assertRaises(ValueError):
            move(group, "declined", "2026-12-10T09:02:00", "it")
        move(group, "declined", "2026-12-10T09:02:00", "it", "Служебный текст", reason="unconfirmed")
        view = tracking_view(state, state["reports"][0], *report_targets(state))
        self.assertEqual(view["status"], "declined")
        self.assertEqual(view["timeline"][-1]["reason"], "Проблема не подтвердилась при проверке.")
        self.assertNotIn("Служебный текст", str(view))
        move(group, "review", "2026-12-10T09:03:00", "it")
        self.assertEqual(case_status(group), "review")

    def test_distinct_roles_and_personal_tracking(self):
        report = source("A", "В аудитории сломался компьютер.")
        state = analyze([report], [{"id": "D12", "name": "ИТ", "category": "", "action": "", "scope": ""}])
        group = state["groups"][0]
        self.assertTrue(allowed(state, group, "it"))
        self.assertTrue(allowed(state, group, "admin"))
        self.assertFalse(allowed(state, group, "social"))
        self.assertEqual(case_status(group), "new")
        with self.assertRaises(ValueError):
            move(group, "resolved", "2026-12-10T09:03:00", "it")
        for minute, status in enumerate(("review", "active", "resolved"), start=1):
            move(group, status, f"2026-12-10T09:0{minute}:00", "it", "Служебный текст")
        tracked = tracking_view(state, state["reports"][0], *report_targets(state))
        self.assertEqual([event["status"] for event in tracked["timeline"]], ["new", "review", "active", "resolved"])
        self.assertNotIn("Служебный текст", str(tracked))

    def test_closed_case_stays_closed_when_a_similar_report_arrives(self):
        state = analyze([source("A", "Пропал интернет.")], [])
        original = state["groups"][0]
        for status in ("review", "active", "resolved"):
            move(original, status, "2026-12-10T09:00:30", "it")
        updated = analyze([source("B", "Пропала сеть Wi-Fi.", stamp="2026-12-10T09:02")], [], previous=state)
        self.assertEqual([group["members"] for group in updated["groups"]], [[0], [1]])
        self.assertEqual([case_status(group) for group in updated["groups"]], ["resolved", "new"])

    def test_in_progress_group_preserves_status_when_it_grows(self):
        state = analyze([source("A", "Пропал интернет.")], [])
        group = state["groups"][0]
        move(group, "review", "2026-12-10T09:01:00", "it")
        move(group, "active", "2026-12-10T09:02:00", "it")
        updated = analyze([source("B", "Пропала сеть Wi-Fi.", stamp="2026-12-10T09:04")], [], previous=state)
        self.assertEqual(updated["groups"][0]["members"], [0, 1])
        self.assertEqual(case_status(updated["groups"][0]), "active")
        tracking = tracking_view(updated, updated["reports"][1], *report_targets(updated))
        self.assertEqual([event["status"] for event in tracking["timeline"]], ["new", "active"])

    def test_ambiguous_location_requires_clarification(self):
        state = analyze([source("A", "Пропал Wi-Fi."), source("B", "В аудитории пропала сеть.", "2"),
                         source("C", "Не работает интернет.", "")], [])
        self.assertEqual({tuple(group["members"]) for group in state["groups"]}, {(0,), (1,)})
        self.assertEqual(state["questions"][0]["field"], "building")
        tracking = tracking_view(state, state["reports"][2], *report_targets(state))
        self.assertEqual(tracking["status"], "review")

    def test_english_network_report_joins_russian_report_from_the_same_room(self):
        first = source("RU", "В аудитории 305 пропал интернет.", building="1")
        second = source("EN", "The internet went down in Building 1, room 305.", building="") | {"room": ""}
        state = analyze([first, second], [])
        self.assertEqual(state["reports"][1]["building"], "Корпус 1")
        self.assertEqual(state["reports"][1]["room"], "305")
        self.assertEqual(state["groups"][0]["members"], [0, 1])

    def test_named_buildings_keep_existing_groups_and_offer_campus_in_filters(self):
        state = analyze([source("A", "Пропал Wi-Fi.", "1"),
                         source("B", "В главном корпусе в аудитории 305 нет интернета.", ""),
                         source("C", "Пропала сеть Wi-Fi.", "Old Main Building")], [])
        self.assertEqual([group["members"] for group in state["groups"]], [[0, 1], [2]])
        now = datetime.fromisoformat("2026-12-10T09:30")
        dashboard = pulse(state, now, 7, "Главный корпус")
        self.assertEqual(dashboard["total"], 2)
        self.assertEqual(dashboard["buildings"][-1], {"name": "Кампус", "count": 0})

        updated = analyze([source("D", "В кампусе в аудитории 305 пропал интернет.", "")], [], previous=state)
        self.assertEqual(updated["reports"][-1]["building"], "Кампус")
        self.assertEqual(pulse(updated, now, 7, "Campus")["total"], 1)

    def test_campus_demo_reports_preserve_existing_cases_and_are_added_once(self):
        state = analyze([source("A", "Пропал Wi-Fi.")], [])
        original = state["groups"][0].copy()
        reference = datetime.fromisoformat("2026-12-11T16:00")
        self.assertEqual(add_campus_examples(state, reference), 9)
        self.assertEqual(add_campus_examples(state, reference), 0)
        self.assertEqual(state["groups"][0], original)
        self.assertEqual(len(state["reports"]), 10)
        summary = pulse(state, reference, 7, "Кампус")
        self.assertEqual(summary["total"], 9)
        self.assertTrue(all(summary["statuses"].values()))
        self.assertEqual(summary["repeated"], 1)

    def test_author_answer_preserves_pending_status_and_notifies_administrator(self):
        state = analyze([source("A", "Пропал Wi-Fi."), source("B", "В аудитории пропала сеть.", "2"),
                         source("C", "Не работает интернет.", "") | {"request_id": "student"}], [])
        question = state["questions"][0]
        question["choices"].append({"value": "Чужая служебная заметка", "anchors": [1]})
        self.assertEqual(set(author_question(question)["choices"]), {"Корпус 1", "Корпус 2"})
        timestamp = "2026-12-10T09:01:00"
        with self.assertRaises(ValueError):
            record_reply(state, question, "Чужая служебная заметка", "", timestamp)
        self.assertTrue(record_reply(state, question, "Корпус 2", "", timestamp))
        self.assertFalse(record_reply(state, question, "Корпус 2", "", timestamp))
        tracking = tracking_view(state, state["reports"][2], *report_targets(state))
        self.assertEqual(tracking["clarification"]["answer"], {"value": "Корпус 2", "at": timestamp})
        self.assertEqual(tracking["status"], "review")
        self.assertIsNone(question["decision"])
        self.assertEqual({tuple(group["members"]) for group in state["groups"]}, {(0,), (1,)})
        self.assertEqual(notification_targets(state)["clarification-C-1"]["role"], "admin")
        self.assertTrue(record_reply(state, question, "other", " 3 ", timestamp))
        self.assertEqual(reply_revision(question), 2)
        self.assertEqual(author_question(question)["answer"]["value"], "Корпус 3")

    def test_evaluation_reports_both_correct_and_mismatched_pairs(self):
        result = evaluate([])
        self.assertEqual(len(result["rows"]), 34)
        self.assertEqual(result["links_expected"], result["links_correct"] + len(result["missed_links"]))
        self.assertEqual(result["links_suggested"], result["links_correct"] + len(result["wrong_links"]))
        self.assertEqual(result["questions_expected"], 3)
        self.assertEqual(result["routes_ok"], sum(row["route_ok"] for row in result["rows"]))

    @unittest.skipUnless(availability() == "model", "Требуется MiniLM")
    def test_model_identifies_paraphrase_without_keyword(self):
        state = analyze([source("A", "Сломался проектор, не выводит изображение на экран."),
                         source("B", "Не удаётся показать презентацию, картинка на стене исчезла.")], [])
        self.assertEqual(state["mode"], "model")
        self.assertFalse(state["reports"][1]["explicit"])
        self.assertEqual(state["groups"][0]["members"], [0, 1])


if __name__ == "__main__":
    unittest.main()
