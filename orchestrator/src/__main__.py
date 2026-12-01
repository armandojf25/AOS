"""CLI entry point: uv run python -m src 'your query here'"""

from __future__ import annotations

import asyncio
import logging
import sys

from src.config import settings
from src.graph import compile_graph


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def run_with_checkpointer(query: str) -> str:
    """Run with PostgreSQL checkpointer if available, otherwise in-memory."""
    try:
        if not settings.mock_mode and settings.database_url:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
                await saver.setup()
                app = compile_graph(checkpointer=saver)
                result = await app.ainvoke(
                    {
                        "query": query,
                        "task_results": [],
                        "iteration": 0,
                        "max_iterations": 3,
                        "status": "planning",
                    },
                    config={"configurable": {"thread_id": f"cli-{query[:32]}"}},
                )
                return result.get("final_output", "No output produced.")
    except Exception as e:
        logging.getLogger(__name__).warning(
            "PostgreSQL checkpointer unavailable (%s), running without persistence", e
        )

    app = compile_graph()
    result = await app.ainvoke(
        {
            "query": query,
            "task_results": [],
            "iteration": 0,
            "max_iterations": 3,
            "status": "planning",
        },
    )
    return result.get("final_output", "No output produced.")


def main() -> None:
    setup_logging()
    logger = logging.getLogger("aos")

    if len(sys.argv) < 2:
        print("Usage: uv run python -m src '<your query>'")
        sys.exit(1)

    query = " ".join(sys.argv[1:])
    mode = "mock" if (settings.mock_mode or not settings.openai_api_key) else "live"
    logger.info("AOS Orchestrator — mode: %s", mode)
    logger.info("Query: %s", query)

    output = asyncio.run(run_with_checkpointer(query))

    print("\n" + "=" * 60)
    print("AOS — Agent Orchestration System")
    print("=" * 60)
    print(f"\nQuery: {query}\n")
    print(output)
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
