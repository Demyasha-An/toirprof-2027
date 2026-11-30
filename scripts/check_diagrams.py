#!/usr/bin/env python3
"""Проверка комплекта UML-диаграмм на полноту и целостность.

Запуск: python scripts/check_diagrams.py
Выход: 0 — всё на месте, 1 — есть проблемы.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = ROOT / "docs" / "diagrams"

REQUIRED = {
    "use-case": {
        "min_png": 50_000,
        "min_pdf": 5_000,
        "actors": ["Администратор", "Инженер", "Мастер", "Бригад", "Руководитель"],
        "min_usecases": 20,
    },
    "activity-work-order": {
        "min_png": 50_000,
        "min_pdf": 5_000,
        "keywords": ["Начало", "Создана", "Назначена", "В работе", "Выполнена", "Закрыта"],
    },
    "activity-maintenance": {
        "min_png": 50_000,
        "min_pdf": 5_000,
        "keywords": ["ТО", "график", "Периодичность"],
    },
    "class-diagram": {
        "min_png": 100_000,
        "min_pdf": 5_000,
        "classes": [
            "Role", "Workshop", "User", "Equipment", "EquipmentStatusHistory",
            "MaintenanceType", "MaintenanceSchedule", "WorkOrder", "WorkOrderMaterial",
            "Material", "Crew", "CrewMember", "OperationLog", "WorkOrderCounter",
        ],
    },
}


def fail(problems: list[str], msg: str) -> None:
    problems.append(msg)
    print(f"  FAIL {msg}")


def ok(msg: str) -> None:
    print(f"  ok   {msg}")


def check_file(path: Path, min_size: int, problems: list[str]) -> None:
    if not path.exists():
        fail(problems, f"нет файла {path.name}")
    elif path.stat().st_size < min_size:
        fail(problems, f"{path.name}: {path.stat().st_size} байт < {min_size}")
    else:
        ok(f"{path.name}: {path.stat().st_size // 1024} КБ")


def main() -> int:
    problems: list[str] = []
    if not DIAGRAMS.exists():
        print(f"Нет каталога {DIAGRAMS}")
        return 1

    for name, spec in REQUIRED.items():
        print(f"[{name}]")
        puml = DIAGRAMS / f"{name}.puml"
        if not puml.exists():
            fail(problems, f"нет {name}.puml")
            continue
        text = puml.read_text(encoding="utf-8")

        check_file(DIAGRAMS / f"{name}.png", spec["min_png"], problems)
        if (DIAGRAMS / f"{name}.pdf").exists():
            check_file(DIAGRAMS / f"{name}.pdf", spec["min_pdf"], problems)

        for actor in spec.get("actors", []):
            if actor.lower() not in text.lower():
                fail(problems, f"{name}: нет актора «{actor}»")
        for kw in spec.get("keywords", []):
            if kw.lower() not in text.lower():
                fail(problems, f"{name}: нет элемента «{kw}»")
        for cls in spec.get("classes", []):
            if not re.search(rf"\bclass\s+{cls}\b", text):
                fail(problems, f"{name}: нет класса {cls}")

        if "min_usecases" in spec:
            count = len(re.findall(r"^\s*usecase\s+", text, re.MULTILINE))
            if count < spec["min_usecases"]:
                fail(problems, f"{name}: {count} use cases < {spec['min_usecases']}")
            else:
                ok(f"{count} use cases")

        if "classes" in spec:
            count = len(re.findall(r"^\s*class\s+\w+", text, re.MULTILINE))
            ok(f"{count} классов")

    print()
    if problems:
        print(f"Проблем: {len(problems)}")
        return 1
    print("Все диаграммы на месте и соответствуют требованиям.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
