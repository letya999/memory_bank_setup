# Как развернуть шаблон

Пять шагов от клона до рабочей документации проекта.

## 1. Скопировать

```bash
git clone https://github.com/{{OWNER}}/memory-bank-template my-project
cd my-project
python -c "import shutil; shutil.rmtree('.git', ignore_errors=True)"
git init
```

Либо кнопкой создания репозитория из шаблона на GitHub.

## 2. Поставить core-инструменты

```bash
just docs-setup-core
```

Нужны Python 3.12+ и [just](https://github.com/casey/just). Команда создаёт `.venv` и ставит
только базовые зависимости memory bank. Node/npm для этого не нужны.

Сайт документации ставится отдельно:

```bash
just docs-setup-site
```

## 3. Выбрать размер

```bash
just docs-init minimal
just docs-init medium
just docs-init maximum
```

Рекомендуемый default - `medium`.

Состав каждого размера лежит в YAML:

```text
memory_bank/sizes/minimal.yaml
memory_bank/sizes/medium.yaml
memory_bank/sizes/maximum.yaml
```

Команда копирует выбранное подмножество из `memory_bank/project_templates/` и удаляет только
управляемые файлы, которые есть в других размерах, но не входят в выбранный.

## 4. Заполнить

Начинай с `AGENTS.md`: команды, жёсткие правила и карта документов.

```bash
python -c "from pathlib import Path; print('\n'.join(str(p) for p in Path('.').rglob('*.md') if '{{' in p.read_text(encoding='utf-8')))"
```

Пока хоть один плейсхолдер остался, развёрнутый проект не считается готовым.

Удали то, чего у проекта нет. Пустая заглушка хуже отсутствующего файла: тратит контекст и ни на
что не отвечает.

## 5. Проверить

```bash
just docs-fix
just docs-check
```

Опционально:

```bash
just docs-hooks-install
just docs-check-site
```

## Дальше

Первое заметное изменение начинается с копии `.work/change-template/` в `.work/todo/`.

Статус изменения и задачи задаёт их папка. `state.yaml` хранит прогресс, доказательства и замечания
ревью. `tasks/` нужен только для параллельной работы или когда одного плана недостаточно.
