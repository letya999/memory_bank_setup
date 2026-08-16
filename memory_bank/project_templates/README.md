# {{PROJECT_NAME}}

{{ОДНО_ПРЕДЛОЖЕНИЕ_О_НАЗНАЧЕНИИ}}

Memory bank отделяет текущее устройство проекта, требования, историю решений и временную работу.
Рабочие правила и команды находятся в [AGENTS.md](AGENTS.md).

## Структура

```text
.
├── AGENTS.md                     правила и маршруты для AI-агентов
├── CLAUDE.md                     только дополнения для Claude Code
├── README.md                     человеческая карта проекта
├── QUICKSTART.md                 первый запуск
├── SECURITY.md                   сообщение об уязвимостях
├── docs/                         как проект устроен сейчас
│   ├── product/
│   ├── architecture/
│   ├── engineering/
│   ├── operations/
│   ├── documentation/
│   └── adr/                      почему приняты решения
├── specs/
│   ├── spec-template.md
│   ├── active/                   действующие требования
│   └── archive/                  прежние требования
└── .work/
    ├── index.md                  общая доска изменений
    ├── change-template/          plan.md и state.yaml
    ├── task-template.md          заготовка optional-задачи
    ├── todo/
    ├── in-progress/
    ├── done/
    └── tech-debt/
```

Внутри изменения всегда есть `plan.md` и `state.yaml`. Если одного плана недостаточно, можно
добавить `tasks/todo`, `tasks/in-progress` и `tasks/done`. Папка `artifacts/` создаётся только при
появлении реального файла; пустой заготовки для неё нет.

## Где искать ответ

| Вопрос | Где искать |
| ------ | ---------- |
| Как проект работает сейчас | `docs/` |
| Что система должна делать | `specs/active/` |
| Что требовалось раньше | `specs/archive/` |
| Почему принято решение | `docs/adr/` |
| Что делается сейчас | `.work/` |
