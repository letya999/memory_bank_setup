#!/usr/bin/env python3
"""Проверка папок изменений в .work: схема state.yaml, связи, согласованность.

Запуск:
    python tools/work_lint.py           проверить
    python tools/work_lint.py --fix     отформатировать state.yaml и пересобрать доску
    python tools/work_lint.py --format github   аннотации для GitHub Actions

Статусом изменения является зона (todo, in-progress, done), а не поле в файле.
Проверки следят, чтобы содержимое папки соответствовало зоне, в которой она лежит.

Код возврата 1, если есть хотя бы одна ошибка.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
    from ruamel.yaml import YAML as RoundTripYAML
except ImportError:  # pragma: no cover
    print("Нужны PyYAML и ruamel.yaml: pip install -r requirements-docs.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".work"
ZONES = ("todo", "in-progress", "done")
TEMPLATE = "TEMPLATE-CHG"

CHANGE_DIR_RE = re.compile(r"^CHG-(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*$")
TASK_ID_RE = re.compile(r"^T-\d{2}$")
STAGE_ID_RE = re.compile(r"^S-\d{2}$")
TASK_STATUSES = {"todo", "in_progress", "blocked", "done", "cancelled"}
CHECK_VALUES = {None, "pass", "fail"}

# Ожидаемый порядок ключей. Файл читают глазами, и произвольный порядок делает
# диффы шумными. Это проверка, а не автоправка: переставить ключи, не сломав
# привязку комментариев, надёжнее руками.
KEY_ORDER = [
    "id", "title", "owner", "branch", "spec", "created", "updated",
    "plan_frozen", "plan_reviewed_by", "stages", "blockers", "checks",
]
TASK_KEY_ORDER = ["id", "title", "status", "depends_on", "verify"]

BOARD_START = "<!-- НАЧАЛО ДОСКИ: таблица ниже генерируется, руками не править -->"
BOARD_END = "<!-- КОНЕЦ ДОСКИ -->"


@dataclass
class Issue:
    level: str
    path: Path
    code: str
    message: str


@dataclass
class Change:
    zone: str
    path: Path
    state: dict
    tasks_total: int = 0
    tasks_done: int = 0
    task_ids: set[str] = field(default_factory=set)


class WorkLinter:
    def __init__(self, fix: bool) -> None:
        self.fix = fix
        self.issues: list[Issue] = []
        self.changes: list[Change] = []

    def error(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue("error", path, code, message))

    def warn(self, path: Path, code: str, message: str) -> None:
        self.issues.append(Issue("warning", path, code, message))

    # -- обход -----------------------------------------------------------

    def run(self) -> None:
        if not WORK.exists():
            return

        for zone in ZONES:
            zone_dir = WORK / zone
            if not zone_dir.exists():
                continue
            for path in sorted(p for p in zone_dir.iterdir() if p.is_dir()):
                self.check_change(zone, path)

        self.check_unique_ids()

        if self.fix:
            self.write_board()
        else:
            self.check_board()

    def check_change(self, zone: str, path: Path) -> None:
        if not CHANGE_DIR_RE.match(path.name):
            self.error(
                path, "WK001",
                "имя папки не по форме CHG-NNN-краткое-название в kebab-case",
            )

        state_path = path / "state.yaml"
        if not state_path.exists():
            self.error(path, "WK002", "нет state.yaml")
            return
        if not (path / "change.md").exists():
            self.error(path, "WK003", "нет change.md")

        try:
            state = yaml.safe_load(state_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            self.error(state_path, "WK004", f"YAML не разбирается: {exc}")
            return
        if not isinstance(state, dict):
            self.error(state_path, "WK004", "state.yaml должен быть отображением")
            return

        change = Change(zone=zone, path=path, state=state)
        self.check_schema(state_path, change)
        self.check_identity(state_path, change)
        self.check_tasks(state_path, change)
        self.check_artifacts(path, change)
        self.check_zone_rules(state_path, change)
        self.changes.append(change)

        self.check_key_order(state_path, state)
        if self.fix:
            self.format_state(state_path)

    # -- проверки --------------------------------------------------------

    def check_schema(self, path: Path, change: Change) -> None:
        required = ["id", "title", "owner", "branch", "spec", "created", "updated",
                    "plan_frozen", "stages", "checks"]
        for key in required:
            if key not in change.state:
                self.error(path, "WK010", f"нет обязательного поля: {key}")

        for key in ("created", "updated"):
            value = change.state.get(key)
            if value is None:
                continue
            if isinstance(value, dt.date):
                continue
            try:
                dt.date.fromisoformat(str(value))
            except ValueError:
                self.error(path, "WK011", f"{key} не является датой ГГГГ-ММ-ДД: {value}")

        checks = change.state.get("checks")
        if isinstance(checks, dict):
            for name, value in checks.items():
                if value not in CHECK_VALUES:
                    self.error(
                        path, "WK012",
                        f"checks.{name} должно быть null, pass или fail, а не {value!r}",
                    )
        elif checks is not None:
            self.error(path, "WK012", "checks должно быть отображением")

    def check_identity(self, path: Path, change: Change) -> None:
        folder_id = change.path.name.split("-")[0] + "-" + change.path.name.split("-")[1]
        state_id = str(change.state.get("id", ""))
        if state_id and state_id != folder_id:
            self.error(
                path, "WK020",
                f"id в state.yaml ({state_id}) не совпадает с именем папки ({folder_id})",
            )

        branch = change.state.get("branch")
        if branch:
            if state_id and state_id.lower() not in str(branch).lower():
                self.error(
                    path, "WK021",
                    f"имя ветки не содержит идентификатор изменения: {branch}",
                )
        elif change.zone != "todo":
            self.error(path, "WK022", "изменение вне todo обязано иметь ветку")

        spec = change.state.get("spec")
        if spec:
            if not (ROOT / str(spec)).exists():
                self.error(path, "WK023", f"постановка не найдена: {spec}")

    def check_tasks(self, path: Path, change: Change) -> None:
        stages = change.state.get("stages")
        if not isinstance(stages, list) or not stages:
            self.error(path, "WK030", "нет ни одного этапа в stages")
            return

        declared: set[str] = set()
        depends: list[tuple[str, str]] = []

        for stage in stages:
            if not isinstance(stage, dict):
                self.error(path, "WK031", "этап должен быть отображением")
                continue
            stage_id = str(stage.get("id", ""))
            if not STAGE_ID_RE.match(stage_id):
                self.error(path, "WK032", f"идентификатор этапа не по форме S-NN: {stage_id!r}")

            tasks = stage.get("tasks") or []
            if not isinstance(tasks, list):
                self.error(path, "WK033", f"tasks этапа {stage_id} должно быть списком")
                continue

            for task in tasks:
                if not isinstance(task, dict):
                    self.error(path, "WK034", "задача должна быть отображением")
                    continue
                task_id = str(task.get("id", ""))
                if not TASK_ID_RE.match(task_id):
                    self.error(path, "WK035", f"идентификатор задачи не по форме T-NN: {task_id!r}")
                if task_id in declared:
                    self.error(path, "WK036", f"идентификатор задачи повторяется: {task_id}")
                declared.add(task_id)

                status = task.get("status")
                if status not in TASK_STATUSES:
                    self.error(
                        path, "WK037",
                        f"{task_id}: недопустимый статус {status!r}, "
                        f"разрешены {', '.join(sorted(TASK_STATUSES))}",
                    )
                if not str(task.get("title", "")).strip():
                    self.error(path, "WK038", f"{task_id}: пустой заголовок")
                if not str(task.get("verify", "")).strip():
                    self.error(
                        path, "WK039",
                        f"{task_id}: не указано, чем проверяется выполнение. "
                        f"Задача без способа проверки не считается выполнимой",
                    )

                for dep in task.get("depends_on") or []:
                    depends.append((task_id, str(dep)))

                change.tasks_total += 1
                if status == "done":
                    change.tasks_done += 1
                elif status == "cancelled":
                    change.tasks_total -= 1

        change.task_ids = declared

        for task_id, dep in depends:
            if dep not in declared:
                self.error(path, "WK040", f"{task_id} зависит от несуществующей задачи {dep}")
            if dep == task_id:
                self.error(path, "WK041", f"{task_id} зависит от самой себя")

        for blocker in change.state.get("blockers") or []:
            if not isinstance(blocker, dict):
                self.error(path, "WK042", "элемент blockers должен быть отображением")
                continue
            task_id = str(blocker.get("task", ""))
            if task_id and task_id not in declared:
                self.error(path, "WK043", f"блокер ссылается на несуществующую задачу {task_id}")
            if not str(blocker.get("need", "")).strip():
                self.error(
                    path, "WK044",
                    f"блокер задачи {task_id} без поля need: непонятно, что снимет блокировку",
                )

    def check_artifacts(self, path: Path, change: Change) -> None:
        artifacts = path / "artifacts"
        if not artifacts.exists():
            return
        stage_ids = {
            str(s.get("id"))
            for s in (change.state.get("stages") or [])
            if isinstance(s, dict)
        }
        for item in sorted(artifacts.glob("*.md")):
            if item.name == "README.md":
                continue
            m = re.match(r"^(S-\d{2})-", item.name)
            if not m:
                self.warn(
                    item, "WK050",
                    "имя артефакта не начинается с идентификатора этапа S-NN",
                )
            elif m.group(1) not in stage_ids:
                self.error(
                    item, "WK051",
                    f"артефакт ссылается на этап {m.group(1)}, которого нет в state.yaml",
                )

    def check_zone_rules(self, path: Path, change: Change) -> None:
        """Содержимое папки должно соответствовать зоне, в которой она лежит."""
        zone = change.zone
        frozen = bool(change.state.get("plan_frozen"))
        reviewer = change.state.get("plan_reviewed_by")

        if zone == "todo" and frozen:
            self.warn(
                path, "WK060",
                "план заморожен, но изменение всё ещё в todo. Перенеси в in-progress",
            )

        if zone in ("in-progress", "done"):
            if not frozen:
                self.error(
                    path, "WK061",
                    f"изменение в {zone}, но план не заморожен. "
                    f"Реализация начинается от замороженного плана",
                )
            if not reviewer:
                self.error(
                    path, "WK062",
                    "план не проверен. Проверку делает не автор и в отдельной сессии",
                )
            elif str(reviewer) == str(change.state.get("owner")):
                self.error(
                    path, "WK063",
                    "план проверен собственным автором. Модель защищает своё решение, "
                    "и проверка в той же сессии этого не снимает",
                )

        if zone == "done":
            unfinished = [
                t for t in self.iter_tasks(change.state)
                if t.get("status") not in ("done", "cancelled")
            ]
            if unfinished:
                ids = ", ".join(str(t.get("id")) for t in unfinished)
                self.error(path, "WK064", f"изменение в done, но задачи не закрыты: {ids}")

            checks = change.state.get("checks") or {}
            pending = [k for k, v in checks.items() if v is None]
            failed = [k for k, v in checks.items() if v == "fail"]
            if pending:
                self.error(
                    path, "WK065",
                    f"изменение в done, но проверки не отмечены: {', '.join(sorted(pending))}",
                )
            if failed:
                self.error(
                    path, "WK066",
                    f"изменение в done с упавшими проверками: {', '.join(sorted(failed))}",
                )

            change_md = path / "change.md"
            if change_md.exists() and "{{" in change_md.read_text(encoding="utf-8"):
                self.error(
                    path, "WK067",
                    "изменение в done, но в change.md остались незаполненные плейсхолдеры",
                )

            if change.state.get("blockers"):
                self.error(path, "WK068", "изменение в done с незакрытыми блокерами")

    def check_unique_ids(self) -> None:
        seen: dict[str, Path] = {}
        for change in self.changes:
            cid = str(change.state.get("id", change.path.name))
            if cid in seen:
                self.error(
                    change.path, "WK070",
                    f"идентификатор {cid} уже занят: {seen[cid].relative_to(ROOT)}. "
                    f"Уникальность идентификатора и есть изоляция параллельных работ",
                )
            seen[cid] = change.path

    # -- доска -----------------------------------------------------------

    def board_rows(self) -> list[str]:
        rows = []
        order = {"in-progress": 0, "todo": 1, "done": 2}
        for change in sorted(self.changes, key=lambda c: (order[c.zone], c.path.name)):
            s = change.state
            spec = s.get("spec")
            spec_cell = f"`{Path(str(spec)).stem}`" if spec else "-"
            progress = f"{change.tasks_done}/{change.tasks_total}" if change.tasks_total else "-"
            rel = change.path.relative_to(WORK).as_posix()
            rows.append(
                f"| [{s.get('id', '?')}]({rel}/change.md) | {s.get('title', '')} | "
                f"{change.zone} | {s.get('owner', '')} | {progress} | {spec_cell} | "
                f"`{s.get('branch') or '-'}` |"
            )
        return rows

    def render_board(self) -> str:
        header = [
            "| CHG | Что делаем | Зона | Кто | Готово | Спека | Ветка |",
            "| --- | ---------- | ---- | --- | ------ | ----- | ----- |",
        ]
        rows = self.board_rows()
        if not rows:
            rows = ["| - | сейчас работ нет | - | - | - | - | - |"]
        return "\n".join([BOARD_START, "", *header, *rows, "", BOARD_END])

    def board_bounds(self, text: str) -> tuple[int, int] | None:
        start = text.find(BOARD_START)
        end = text.find(BOARD_END)
        if start == -1 or end == -1 or end < start:
            return None
        return start, end + len(BOARD_END)

    def write_board(self) -> None:
        index = WORK / "index.md"
        if not index.exists():
            return
        text = index.read_text(encoding="utf-8")
        bounds = self.board_bounds(text)
        if not bounds:
            self.error(index, "WK080", "в index.md нет маркеров доски")
            return
        start, end = bounds
        index.write_text(text[:start] + self.render_board() + text[end:], encoding="utf-8")

    def check_board(self) -> None:
        index = WORK / "index.md"
        if not index.exists():
            return
        text = index.read_text(encoding="utf-8")
        bounds = self.board_bounds(text)
        if not bounds:
            self.error(index, "WK080", "в index.md нет маркеров доски")
            return
        start, end = bounds
        if text[start:end].strip() != self.render_board().strip():
            self.error(
                index, "WK081",
                "доска разошлась с состоянием изменений. Запусти work_lint.py --fix",
            )

    # -- форматирование --------------------------------------------------

    def check_key_order(self, path: Path, state: dict) -> None:
        actual = [k for k in state if k in KEY_ORDER]
        expected = [k for k in KEY_ORDER if k in state]
        if actual != expected:
            self.warn(
                path, "WK013",
                f"порядок ключей отличается от ожидаемого: {', '.join(expected)}",
            )
        for stage in state.get("stages") or []:
            if not isinstance(stage, dict):
                continue
            for task in stage.get("tasks") or []:
                if not isinstance(task, dict):
                    continue
                actual = [k for k in task if k in TASK_KEY_ORDER]
                expected = [k for k in TASK_KEY_ORDER if k in task]
                if actual != expected:
                    self.warn(
                        path, "WK014",
                        f"{task.get('id')}: порядок ключей задачи отличается от "
                        f"{', '.join(expected)}",
                    )

    def format_state(self, path: Path) -> None:
        """Канонический вид YAML: отступ 2, блочный стиль, комментарии на месте.

        Round-trip через ruamel, а не пересборка через safe_dump: safe_dump теряет
        привязку комментариев к строкам, а комментарий, уехавший к другому ключу,
        вреднее неровного отступа.
        """
        rt = RoundTripYAML()
        rt.preserve_quotes = True
        rt.indent(mapping=2, sequence=4, offset=2)
        rt.width = 100

        original = path.read_text(encoding="utf-8")
        try:
            data = rt.load(original)
        except Exception as exc:  # ruamel бросает свои типы ошибок
            self.error(path, "WK005", f"не удалось переформатировать: {exc}")
            return

        import io
        buf = io.StringIO()
        rt.dump(data, buf)
        new = buf.getvalue()
        if new != original:
            path.write_text(new, encoding="utf-8")

    @staticmethod
    def iter_tasks(state: dict):
        for stage in state.get("stages") or []:
            if isinstance(stage, dict):
                for task in stage.get("tasks") or []:
                    if isinstance(task, dict):
                        yield task

    # -- вывод -----------------------------------------------------------

    def report(self, fmt: str) -> int:
        errors = [i for i in self.issues if i.level == "error"]
        warnings = [i for i in self.issues if i.level == "warning"]

        if fmt == "github":
            for issue in self.issues:
                rel = issue.path.relative_to(ROOT)
                kind = "error" if issue.level == "error" else "warning"
                print(f"::{kind} file={rel},title={issue.code}::{issue.message}")
        else:
            for issue in sorted(self.issues, key=lambda i: (str(i.path), i.code)):
                rel = issue.path.relative_to(ROOT)
                mark = "ОШИБКА " if issue.level == "error" else "warning"
                print(f"{mark} {rel} [{issue.code}] {issue.message}")
            print()
            print(f"Изменений: {len(self.changes)}, "
                  f"ошибок: {len(errors)}, предупреждений: {len(warnings)}")
        return 1 if errors else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true",
                        help="отформатировать state.yaml и пересобрать доску")
    parser.add_argument("--format", choices=["text", "github"], default="text")
    args = parser.parse_args()

    linter = WorkLinter(fix=args.fix)
    linter.run()
    return linter.report(args.format)


if __name__ == "__main__":
    sys.exit(main())
