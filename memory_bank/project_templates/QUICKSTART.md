# Быстрый старт

## 1. Поставить core-инструменты

```bash
just docs-setup-core
```

Эта команда создаёт `.venv` и ставит базовые зависимости memory bank. Node/npm нужны только для
optional site layer.

## 2. Развернуть выбранный размер

```bash
just docs-init medium
```

Размеры:

| Размер | Когда использовать |
| ------ | ------------------ |
| `minimal` | маленькая библиотека или утилита |
| `medium` | обычный проект 1-4 человек |
| `maximum` | зрелый проект с полной документацией и CI |

## 3. Заполнить AGENTS.md

`AGENTS.md` - главный роутер для агента: команды, правила, что читать первым.

## 4. Проверить

```bash
just docs-fix
just docs-check
```

Опционально:

```bash
just docs-hooks-install
just docs-setup-site
just docs-check-site
```
