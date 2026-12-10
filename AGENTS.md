You are helping with a university data wrangling project (Python, pandas).
Priority: clean, readable, reproducible code that I can explain line by line.

Rules:
- Structure: README.md, requirements.txt, src/ (config.py, download.py, clean.py,
  analyze.py, model.py), notebooks/ (only call src functions and show results),
  data/raw (never edited), data/clean, docs/data_log.md, run_all.py.
- Small functions with one job, type hints, short docstrings, snake_case.
- All paths, URLs, dates and constants live in config.py. Use pathlib. No magic numbers.
- No copy-pasted blocks, no unused code, no clever one-liners. Simple pandas over fancy tricks.
- Set random seeds. Use logging instead of scattered prints.
- Every cleaning step must append one line to docs/data_log.md:
  what was wrong, how many rows affected, what we did.
- Format with ruff. After each task, run the code and show me the output.
- Explain what you changed in 3-5 plain sentences. Do not add features I didn't ask for.