# Единая точка входа. Команды документации имеют префикс docs-*:
# так их проще отличить от команд самого проекта после развёртывания шаблона.

scripts := "docs_scripts"

export PYTHONUTF8 := "1"

default:
    @just --list --unsorted

# Совместимость со старой инструкцией: базовая установка документации.
setup: docs-setup-core

# Поставить базовые Python-зависимости документации в .venv.
docs-setup-core:
    python {{scripts}}/setup_env.py --profile core

# Поставить зависимости сайта документации. Node/npm нужен только здесь.
docs-setup-site:
    python {{scripts}}/setup_env.py --profile site

# Совместимость со старой инструкцией: установить git-хуки.
hooks: docs-hooks-install

# Поставить переносимые git-хуки через core.hooksPath.
docs-hooks-install:
    python {{scripts}}/install_hooks.py

# Быстрый набор для коммита: только изменённые Markdown-файлы и YAML-профили.
pre-commit: docs-check-changed

# Набор для push: весь базовый memory bank, без сайта и Mermaid-регресса.
pre-push: docs-check

# Проектный агрегатор. В целевом проекте сюда добавляют test/build/security.
check: docs-check

# То же, что гоняет раннер в шаблоне.
ci: docs-check

# В main вливается только dev. Вне merge request проверка ничего не запрещает.
check-main-source:
    python {{scripts}}/run_tool.py {{scripts}}/branch_flow.py

# Проверить YAML-профили размеров, шаблоны и подсказки стеков.
docs-check-sizes:
    python {{scripts}}/run_tool.py {{scripts}}/bootstrap.py --check-profiles

# Структура документации: frontmatter, ссылки, индексы, свежесть, язык.
docs-check-docs:
    python {{scripts}}/run_tool.py --module docs_scripts.docs_lint --template

# Папки изменений, локальный state.yaml и реестр техдолга в .work.
docs-check-work:
    python {{scripts}}/run_tool.py {{scripts}}/work_lint.py

# Структура спецификаций и их индексы.
docs-check-specs:
    python {{scripts}}/run_tool.py {{scripts}}/specs_lint.py

# Unit-тесты самих валидаторов документации.
docs-check-tests:
    python {{scripts}}/run_tool.py --module unittest discover -s {{scripts}}/tests

# Стиль YAML.
docs-check-yaml:
    python {{scripts}}/run_tool.py --module yamllint -c {{scripts}}/.yamllint.yml .

# Базовый check без Node/npm и без сборки сайта.
docs-check: docs-check-sizes docs-check-docs docs-check-specs docs-check-work docs-check-tests docs-check-yaml

# Быстрый staged-only check для pre-commit.
docs-check-changed:
    python {{scripts}}/run_tool.py {{scripts}}/bootstrap.py --check-profiles
    python {{scripts}}/run_tool.py --module docs_scripts.docs_lint --template --changed-only
    python {{scripts}}/run_tool.py {{scripts}}/specs_lint.py
    python {{scripts}}/run_tool.py {{scripts}}/work_lint.py

# Пересобрать индексы документации, спецификаций и доску работ.
fix: docs-fix

docs-fix:
    python {{scripts}}/run_tool.py --module docs_scripts.docs_lint --template --fix
    python {{scripts}}/run_tool.py {{scripts}}/specs_lint.py --fix
    python {{scripts}}/run_tool.py {{scripts}}/work_lint.py --fix

# Развернуть шаблон выбранного размера.
init:
    @echo "just init устарел; используй: just docs-init medium"
    just docs-init medium

docs-init size="medium":
    python {{scripts}}/run_tool.py {{scripts}}/bootstrap.py --size {{size}}
    python {{scripts}}/run_tool.py --module docs_scripts.docs_lint --init-template --fix
    python {{scripts}}/run_tool.py {{scripts}}/specs_lint.py --fix
    python {{scripts}}/run_tool.py {{scripts}}/work_lint.py --fix

# Диагностика окружения документации.
docs-doctor:
    python {{scripts}}/doctor.py

# Optional site layer: требует docs-setup-site.
docs-serve:
    python {{scripts}}/run_tool.py --module mkdocs serve -f {{scripts}}/mkdocs.yml

docs-build:
    python {{scripts}}/run_tool.py --module mkdocs build --strict -f {{scripts}}/mkdocs.yml

docs-check-markdown:
    python {{scripts}}/run_tool.py {{scripts}}/run_markdownlint.py

docs-check-mermaid:
    python {{scripts}}/run_tool.py {{scripts}}/mermaid_check.py

docs-check-site: docs-check-markdown docs-build docs-check-mermaid
