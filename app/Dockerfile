# Dashboard image for Hamburgarkartan
# Start from the repo root with:  docker compose up --build

# 1. Start from a small image that already has Python 3.13
FROM python:3.13-slim

# 2. Work inside the folder /app in the container
WORKDIR /app

# 3. Install uv (the same tool we use on the laptop)
RUN pip install uv

# 4. Copy the dependency files and install only the dashboard packages
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --only-group dashboard --no-install-project

# 5. Copy the dashboard code and its data
COPY app/ ./app

# 6. Streamlit runs on port 8501
EXPOSE 8501

# 7. Start the dashboard when the container starts
CMD [".venv/bin/streamlit", "run", "app/app.py", "--server.address=0.0.0.0"]
