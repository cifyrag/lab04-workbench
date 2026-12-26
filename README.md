# lab04-workbench

Робоче місце фахівця з безпеки (етап ЖЦ ПЗ 5 «Тестування»): чат з базою знань Obsidian (ЛР 2)
і команда агентів STRIDE (ЛР 3) у вебінтерфейсі Streamlit. Артефакт: модель загроз `.md`
і реєстр загроз `.csv`. Погоджену людиною модель зберігають в `Inbox/` сховища.

## Структура

```
app/            # ЛР 3: граф агентів + retrieve_context; kb_assistant.py - асистент бази знань
kb/             # ЛР 2: сховище, фрагменти, ембединги, Chroma, інструменти
workbench/      # runner.py, storage.py (SQLite), exporters.py, service.py
streamlit_app.py
eval/           # sus.py, sus_responses.csv (порожній), expert_review.md
results/        # runs.csv (журнал), screens/ (знімки вкладок)
report/         # звіт .docx і .pdf
tests/          # сервіс, експортери, журнал, AppTest, demo_app.py
```

## Запуск

```bash
cp .env.example .env               # вставити GEMINI_API_KEY; шляхи до сховища та індексу
uv sync
uv run streamlit run streamlit_app.py            # http://localhost:8501
PYTHONPATH=. uv run streamlit run tests/demo_app.py   # демо без ключа
uv run pytest -q
uv run python -m kb.indexer                       # після збереження в Inbox
uv run python -m eval.sus eval/sus_responses.csv
```

## Оцінювання

- 15 справжніх запусків: `results/runs.csv`.
- Юзабіліті-тест з учасниками і SUS не проведено. Експертна оцінка: `eval/expert_review.md`.
- Паспорт робочого місця: `WORKBENCH-CARD.md`.

## Перевірка з чистої копії

Відкрийте каталог kb-vault-lr04 із цього репозиторію в Obsidian. Для демо
виконайте `PYTHONPATH=. uv run --frozen streamlit run tests/demo_app.py`.
Кожен сеанс має власну копію сховища. Записи в Inbox тимчасові.
Для живого режиму спершу налаштуйте .env за прикладом і виконайте
`uv run python -m kb.indexer`. Після запису нотаток повторіть індексацію.
Результати демо не входять до журналу запусків Gemini.
