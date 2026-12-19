"""Read-only access to the mock campus records in data/."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any


class CampusData:
    def __init__(self, students: list[dict[str, Any]], timetable: dict[str, Any]) -> None:
        self._students = {s["student_id"]: s for s in students}
        self._courses: dict[str, str] = dict(timetable.get("courses", {}))
        self._exams: list[dict[str, Any]] = list(timetable.get("exams", []))

    @classmethod
    def from_dir(cls, data_dir: Path) -> CampusData:
        students = json.loads((data_dir / "students.json").read_text(encoding="utf-8"))
        timetable = json.loads((data_dir / "timetable.json").read_text(encoding="utf-8"))
        return cls(students["students"], timetable)

    def student_ids(self) -> list[str]:
        return sorted(self._students)

    def get_student(self, student_id: str) -> dict[str, Any] | None:
        student = self._students.get(student_id)
        return deepcopy(student) if student else None

    def course_name(self, course_code: str) -> str:
        return self._courses.get(course_code, course_code)

    def exams_for(self, course_codes: list[str]) -> list[dict[str, Any]]:
        wanted = set(course_codes)
        exams = [deepcopy(e) for e in self._exams if e["course_code"] in wanted]
        for exam in exams:
            exam["course"] = self.course_name(exam["course_code"])
        return sorted(exams, key=lambda e: (e["date"], e["session"]))

    def exam_date(self, course_code: str, exam_type: str | None = None) -> date | None:
        for exam in self._exams:
            if exam["course_code"] == course_code and exam_type in (None, exam["type"]):
                return date.fromisoformat(exam["date"])
        return None
