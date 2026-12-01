# MCP service: tools, the permission guard, and event logging.
# Build from the repo root so the image gets db/ too:
#   docker build -f mcp_server/Dockerfile -t mcp .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY mcp_server/requirements.txt mcp_server/requirements.txt
RUN pip install -r mcp_server/requirements.txt

COPY db/ db/
COPY mcp_server/ mcp_server/

RUN useradd --create-home --uid 10001 app
USER app

# Listen on all interfaces (this also turns off the MCP library's localhost-only Host check,
# which would reject Cloud Run's hostname). Cloud Run sets PORT; locally it defaults to 8001.
ENV MCP_HOST=0.0.0.0
EXPOSE 8001
CMD ["python", "-m", "mcp_server.server"]
