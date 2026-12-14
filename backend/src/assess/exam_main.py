"""Exam API deployment (section 4.4): only the /exam routes, scaled separately for exam peaks and
reachable from the lab network. Same code, same database, no staff routes."""
from __future__ import annotations

from assess.main import build_app

app = build_app("AssessPro exam API", include_staff=False, include_exam=True, scheduler=False)
