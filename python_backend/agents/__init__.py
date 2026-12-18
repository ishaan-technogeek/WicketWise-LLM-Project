"""The agent layer: the public surface the API composes.

``python_backend/agents`` is a real package now. It was previously a directory
with no ``__init__.py``, which is why three import styles coexisted - absolute
``from agents.x import``, relative ``from .x import``, and a bare
``from database import create_connection`` hidden inside a function body - and
why the server only started from inside ``python_backend/``. Every import in the
package is absolute ``python_backend.*``, so the app runs as
``uvicorn python_backend.main:app`` from the repository root and the working
directory stops being load-bearing.

Importing this package is free of side effects: no client, index, connection or
network call is created until something is explicitly constructed, which is also
what lets the composition root build everything once in the application lifespan
and hand tests a seam to substitute fakes.
"""

from python_backend.agents.budget import Deadline
from python_backend.agents.dataset_selection import DatasetSelectionAgent
from python_backend.agents.h2h_planner import H2HPlanner
from python_backend.agents.hypothetical_analysis import HypotheticalAnalysisAgent
from python_backend.agents.planner import Planner, PlanResult, SqlPipeline
from python_backend.agents.query_planner import QueryPlanner
from python_backend.agents.result_formatting import ResultFormattingAgent
from python_backend.agents.schema_cleaning import SchemaCleaningAgent
from python_backend.agents.sql_debugging import ExecutedQuery, SQLDebuggingAgent
from python_backend.agents.summary_planner import SummaryPlanner
from python_backend.agents.text_to_sql import TextToSQLAgent
from python_backend.agents.what_if_planner import WhatIfPlanner

__all__ = [
    "DatasetSelectionAgent",
    "Deadline",
    "ExecutedQuery",
    "H2HPlanner",
    "HypotheticalAnalysisAgent",
    "PlanResult",
    "Planner",
    "QueryPlanner",
    "ResultFormattingAgent",
    "SQLDebuggingAgent",
    "SchemaCleaningAgent",
    "SqlPipeline",
    "SummaryPlanner",
    "TextToSQLAgent",
    "WhatIfPlanner",
]
