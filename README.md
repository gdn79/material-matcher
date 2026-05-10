# KSR Material Matcher

Локальный web-сервис для сопоставления сметных материалов с фактическими закупками на базе КСР ФГИС ЦС.

## Возможности

- загрузка сметы и закупки из `.xlsx`, `.csv`, `.tsv`;
- подбор нормативной позиции КСР и фактического материала;
- оптимизированный матчинг: TF-IDF взвешивание токенов, нечёткое совпадение (Левенштейн), числовая близость, категорийная фильтрация;
- many-to-one: одной сметной позиции можно сопоставить несколько фактических;
- количественное покрытие с конвертацией единиц (`partial / full / overflow / incompatible_unit`);
- quantity guidance — beam search комбинаций кандидатов, закрывающих сметную потребность;
- сохранение статусов `confirmed / review / rejected` и повторное использование решений;
- обучаемый ranker (baseline, без внешних ML-зависимостей);
- экспорт pairwise-датасета с train/test сплитом и evaluation;
- рабочие пространства (workspaces) с PIN-доступом;
- CLI для быстрого тестирования.

## Быстрый старт

```powershell
cd D:\CODEX\Build
pip install openpyxl
python -m material_matcher.cli --estimate examples/estimate_sample.csv --purchase examples/purchase_sample.csv
```

```powershell
python -m material_matcher.web
# открыть http://127.0.0.1:8000
```

## Основные модули

| Модуль | Назначение |
|---|---|
| `matcher.py` | Ядро матчинга: инвертированный индекс, TF-IDF, fuzzy match, числовая близость |
| `extractors.py` | Извлечение признаков: категория, бренд, ГОСТ, размер, диаметр, сечение |
| `normalization.py` | Нормализация текста: нижний регистр, синонимы, стоп-слова, размерности |
| `filters.py` | Фильтрация: только material-строки, исключение work/labor/machine |
| `importers.py` | Импорт CSV/TSV/XLSX с автоопределением заголовков и разделителей |
| `ksr.py` | Импорт иерархии КСР (Книга → Часть → Раздел → Группа → ресурс) |
| `quantities.py` | Количественное покрытие, конвертация единиц, allocation |
| `ranker.py` | Baseline ranker: pairwise features, train/eval, group split |
| `service.py` | Оркестрация: матчинг (фоновый с прогрессом), решения, training queue, batch guidance |
| `storage.py` | JSON-файловое хранение: KSR, сметы, закупки, решения, workspace registry, shared KSR cache |
| `training.py` | Построение alignment report для обучения |
| `corpus.py` | Сборка унифицированного корпуса из нескольких источников |
| `cli.py` | CLI: `--estimate --purchase --top --min-score --json-out` |
| `web.py` | HTTP-сервер + REST API (ThreadingHTTPServer) |
| `web_static/` | SPA-интерфейс (HTML + CSS + JS) |

## Установка зависимостей

```powershell
pip install openpyxl
```

Проект не требует внешних ML-библиотек — ranker работает на чистом Python.

## Производительность

- **Shared KSR cache**: 81K нормативных позиций парсятся один раз при первом запросе и кешируются в памяти процесса; последующие запросы используют кеш (модульный `_ksr_cache_data` + `threading.Lock`)
- **Фоновый матчинг**: `POST /api/match/run` запускает сопоставление в daemon-потоке и возвращает управление мгновенно; прогресс отслеживается через `GET /api/state` (`matching_progress`)
- **Оптимизированные counts**: `counts()` читает количество записей из `meta.json` (332 байта) вместо парсинга 80MB KSR-файла
- **Windows-safe запись**: `_write_json` использует tmp + rename с каскадным падбэком на `unlink+rename` и прямой `write_text` для обхода гонок `PermissionError`

## CLI

```powershell
python -m material_matcher.cli --estimate examples/estimate_sample.csv --purchase examples/purchase_sample.csv --top 5

# Дополнительно:
--min-score 0.3          # скрыть кандидатов ниже порога
--json-out results.json   # сохранить результат в JSON
--estimate-sheet Лист1    # имя листа для XLSX
--purchase-sheet Лист1
```

## Web-сервис

```powershell
python -m material_matcher.web --host 127.0.0.1 --port 8000
```

1. Создать workspace
2. Загрузить KSR (необязательно), смету и закупку
3. Запустить сопоставление — появляется overlay с прогрессом `N / M`, polling `/api/state` каждые 3с
4. Подтверждать / отклонять решения, смотреть quantity coverage
5. Выгрузить датасет, обучить ranker

## Тесты

```powershell
python -m pytest tests/ -v
python -m unittest discover -s tests -v
```

## API v1

### Импорт
- `POST /api/import/ksr` — загрузка КСР (path или file)
- `POST /api/import/estimate` — загрузка сметы
- `POST /api/import/purchase` — загрузка закупки

### Сессия
- `GET /api/workspaces` — список workspace
- `POST /api/workspaces` — создать workspace
- `POST /api/session/login` — вход по workspace_id + PIN
- `DELETE /api/workspaces/{id}` — удалить workspace

### Матчинг
- `POST /api/match/run` — запустить фоновое сопоставление (возвращает `{"started": true}`)
- `GET /api/match/results?status=&confidence=` — результаты (без quantity_summary в списке)
- `POST /api/match/{id}/select` — выбрать/убрать кандидата
- `POST /api/match/{id}/status` — подтвердить/отклонить

### Решения
- `GET /api/decisions` — справочник решений
- `POST /api/decisions/delete` — удалить решение
- `POST /api/decisions/replace` — заменить номенклатуру
- `GET /api/decisions/suggestions?ksr_code=&search=&limit=` — рекомендованные кандидаты

### Обучение
- `GET /api/training/queue?status=&confidence=&search=&limit=` — очередь обучения
- `GET /api/training/metrics` — метрики разметки
- `POST /api/training/export` — выгрузить датасет
- `POST /api/training/preview-clean-guidance` — preview batch
- `POST /api/training/apply-clean-guidance` — batch clean guidance

### Ranker
- `POST /api/ranker/train` — обучить ranker

### Система
- `GET /api/state` — состояние workspace (включает `matching_progress: {done, processed, total, error}`)
- `GET /api/purchases` — список закупок

Файлы можно передавать:
- JSON-ом с полем `path` и опционально `sheet_name`
- `multipart/form-data` с файлом

## Алгоритм матчинга

1. **Предфильтрация** — по категории (cable/pipe/cement/…) и инвертированному индексу токенов
2. **TF-IDF взвешивание** — редкие токены ("ввгнг", "ct17") весомее частых ("кабель", "труба")
3. **Нечёткое совпадение** — Левенштейн до 1 правки для токенов ≥5 символов
4. **Числовая близость** — числа в названиях сравниваются по пропорции (±20%)
5. **Блокеры** — несовместимые категории, сечение кабеля, диаметр, толщина
6. **Ручные решения** — ранее подтверждённые пары получают приоритет

## Поддерживаемые колонки в файлах

| Поле | Заголовки |
|---|---|
| код | `Код`, `Код ресурса`, `Артикул`, `SKU`, `Номенклатурный номер` |
| наименование | `Наименование`, `Материал`, `Номенклатура`, `Товар`, `Name` |
| единица | `Ед.`, `Ед. изм.`, `Единица измерения`, `Unit`, `UOM` |
| количество | `Количество`, `Кол-во`, `Объём`, `Qty` |
| цена | `Цена`, `Стоимость`, `Price` |

## Ограничения

- только материалы (labor/machine/summary/work отфильтровываются);
- локальное хранение (JSON-файлы), без многопользовательской БД;
- без стоимостной аналитики и расчёта экономии/перерасхода;
- на Windows возможны гонки `PermissionError` при одновременном чтении/записи JSON — обрабатываются каскадным падбэком в `_write_json`.
