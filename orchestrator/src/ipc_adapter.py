"""Python IPC adapter: listens on a Unix Domain Socket for tasks from the Rust sidecar.

Protocol: length-prefixed MsgPack over UDS.
  Request:  4-byte BE length + MsgPack(IpcTaskRequest)
  Response: 4-byte BE length + MsgPack(IpcTaskResponse)
"""

from __future__ import annotations

import asyncio
import logging
import struct

import msgpack

from src.graph import compile_graph
from src.tracing import RunTracer

logger = logging.getLogger(__name__)

DEFAULT_SOCKET_PATH = "/tmp/aos-sidecar.sock"


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Handle one connection from the Rust sidecar."""
    try:
        # Read length prefix (4 bytes, big-endian)
        len_data = await reader.readexactly(4)
        msg_len = struct.unpack(">I", len_data)[0]

        # Read MsgPack payload
        payload = await reader.readexactly(msg_len)
        request = msgpack.unpackb(payload, raw=False)

        task_id = request.get("task_id", "unknown")
        query = request.get("query", "")
        logger.info("Received task %s: %s", task_id, query[:80])

        # Execute the LangGraph pipeline with tracing for cost data
        try:
            tracer = RunTracer(trace_id=task_id)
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
            trace = tracer.finish()

            response = {
                "task_id": task_id,
                "success": result.get("status") == "completed",
                "output": result.get("final_output", ""),
                "error": None,
                "metadata": {
                    "agents_used": result.get("assigned_agents", []),
                    "iterations": result.get("iteration", 0),
                    "cost": {
                        "total_cost_usd": trace.total_cost_usd,
                        "input_tokens": trace.total_input_tokens,
                        "output_tokens": trace.total_output_tokens,
                        "agents": trace.cost_by_agent(),
                        "models": trace.cost_by_model(),
                    },
                },
            }
        except Exception as e:
            logger.error("Graph execution failed for task %s: %s", task_id, e)
            response = {
                "task_id": task_id,
                "success": False,
                "output": "",
                "error": str(e),
                "metadata": {},
            }

        # Serialize and send response
        resp_bytes = msgpack.packb(response, use_bin_type=True)
        writer.write(struct.pack(">I", len(resp_bytes)))
        writer.write(resp_bytes)
        await writer.drain()

        logger.info("Task %s completed: success=%s", task_id, response["success"])

    except asyncio.IncompleteReadError:
        logger.warning("Client disconnected before sending complete message")
    except Exception as e:
        logger.error("Error handling client: %s", e)
    finally:
        writer.close()
        await writer.wait_closed()


async def run_adapter(socket_path: str = DEFAULT_SOCKET_PATH) -> None:
    """Start the UDS server that listens for tasks from the Rust sidecar."""
    import os

    # Remove stale socket file
    if os.path.exists(socket_path):
        os.unlink(socket_path)

    server = await asyncio.start_unix_server(handle_client, path=socket_path)
    logger.info("Python IPC adapter listening on %s", socket_path)

    async with server:
        await server.serve_forever()


def main() -> None:
    """Entry point for the IPC adapter."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(run_adapter())


if __name__ == "__main__":
    main()
