# Единая точка входа. Агент и человек запускают только эти команды, а не
# инструменты напрямую: пути к конфигам и флаги живут здесь, а не в головах.
#
# just            список команд
# just check      всё, что гоняет раннер

scripts := "docs_scripts"

# Инструменты читают файлы в UTF-8 независимо от локали системы. Без этого
# yamllint на Windows открывает файлы в cp1251 и падает на первой же кириллице.
export PYTHONUTF8 := "1"

# Список команд
default:
    @just --list --unsorted

# Установить зависимости документации
setup:
    python -m pip install -r {{scripts}}/requirements.txt

# Быстрый набор для pre-commit: секунды
pre-commit: lint-docs lint-work lint-md

# Набор для pre-push: до минуты
pre-push: check

# Всё, что гоняет раннер
check: lint-docs lint-work lint-md lint-yaml build-docs

# Поставить git-хуки, вызывающие те же цели
hooks:
    @echo "just pre-commit" > .git/hooks/pre-commit
    @echo "just pre-push" > .git/hooks/pre-push
    @chmod +x .git/hooks/pre-commit .git/hooks/pre-push
    @echo "хуки установлены"

# Структура документации: frontmatter, ссылки, индексы, свежесть, язык
lint-docs:
    python {{scripts}}/docs_lint.py --template

# Папки изменений в .work
lint-work:
    python {{scripts}}/work_lint.py

# Разметка markdown. Через npx, чтобы не требовать глобальной установки.
lint-md:
    npx --yes markdownlint-cli2 --config {{scripts}}/.markdownlint-cli2.jsonc "**/*.md"

# Стиль YAML
lint-yaml:
    python -m yamllint -c {{scripts}}/.yamllint.yml .

# Полный разбор диаграмм mermaid, требует @mermaid-js/mermaid-cli
lint-mermaid:
    python {{scripts}}/mermaid_check.py

# Пересобрать индексы, таблицы фаз и доску работ
# Работы пересобираются первыми: доска ссылается на папки изменений, и после
# удаления папки проверка ссылок в docs_lint упала бы на устаревшей доске,
# которую сама же и собирается починить.
fix:
    python {{scripts}}/work_lint.py --fix
    python {{scripts}}/docs_lint.py --template --fix

# Локальный просмотр сайта документации
docs:
    python -m mkdocs serve -f {{scripts}}/mkdocs.yml

# Сборка сайта, каталог назначения задан в mkdocs.yml
build-docs:
    python -m mkdocs build --strict -f {{scripts}}/mkdocs.yml

# Развернуть шаблон в рабочие файлы проекта
init:
    python {{scripts}}/bootstrap.py
    @just fix
