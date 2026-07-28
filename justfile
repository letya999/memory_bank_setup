# Единая точка входа. Агент и человек запускают только эти команды, а не
# инструменты напрямую: пути к конфигам и флаги живут здесь, а не в головах.
#
# Имя цели читается как действие: check- проверяет, fix- исправляет,
# build- собирает, docs - про сайт документации.

scripts := "docs_scripts"

# Инструменты читают файлы в UTF-8 независимо от локали системы. Без этого
# yamllint на Windows открывает файлы в cp1251 и падает на первой же кириллице.
export PYTHONUTF8 := "1"

# Список команд
default:
    @just --list --unsorted

# Поставить зависимости
setup:
    python -m pip install -r {{scripts}}/requirements.txt

# Поставить git-хуки, вызывающие те же цели
hooks:
    @echo "just pre-commit" > .git/hooks/pre-commit
    @echo "just pre-push" > .git/hooks/pre-push
    @chmod +x .git/hooks/pre-commit .git/hooks/pre-push
    @echo "хуки установлены"

# Быстрый набор для коммита: секунды
pre-commit: check-docs check-work check-markdown

# Набор для push: до минуты
pre-push: check

# Всё, что гоняет раннер
check: check-docs check-work check-markdown check-yaml build-docs

# То же, что гоняет раннер при слиянии. В шаблоне совпадает с check, а в
# проекте сюда добавляются тесты, типы и сборка кода.
ci: check

# Структура документации: frontmatter, ссылки, индексы, свежесть, язык
check-docs:
    python {{scripts}}/docs_lint.py --template

# Папки изменений и реестр техдолга в .work
check-work:
    python {{scripts}}/work_lint.py

# Разметка markdown. Через npx, чтобы не требовать глобальной установки.
check-markdown:
    npx --yes markdownlint-cli2 --config {{scripts}}/.markdownlint-cli2.jsonc "**/*.md"

# Стиль YAML
check-yaml:
    python -m yamllint -c {{scripts}}/.yamllint.yml .

# Полный разбор диаграмм mermaid, требует @mermaid-js/mermaid-cli
check-mermaid:
    python {{scripts}}/mermaid_check.py

# Пересобрать индексы, таблицы фаз и доску работ.
# Работы идут первыми: доска ссылается на папки изменений, и после удаления
# папки проверка ссылок упала бы на устаревшей доске, которую сама же чинит.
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
