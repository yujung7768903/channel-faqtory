---
name: check-venv-python
enabled: true
event: bash
action: warn
pattern: (?s)^(?!.*\.venv)(?!.*pyenv install)(?!.*pyenv versions).*\b(python3|pip3)\b
---

🐍 **This project has a `.venv`.**

Before concluding a package is "not installed" (e.g. `ModuleNotFoundError`), re-run with the project venv instead of bare `python3`/`pip3`:

```
./.venv/bin/python3 ...
./.venv/bin/pip3 ...
```

Bare `python3`/`pip3` resolve to the pyenv system interpreter here, which does NOT have this project's dependencies (e.g. `faster-whisper`).
