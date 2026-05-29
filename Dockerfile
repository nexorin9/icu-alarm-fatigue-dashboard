# ICU Alarm Fatigue Dashboard - Docker Configuration
# Multi-stage build: Python FastAPI (engine) + Node.js Web (frontend/API)

# ============================================
# Stage 1: Python FastAPI Engine
# ============================================
FROM python:3.10-slim AS python-stage

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy Python source code
COPY src/ ./src/
COPY data/ ./data/

# Expose port for FastAPI
EXPOSE 8001

# Environment variables
ENV PYTHON_API_PORT=8001
ENV DATA_DIR=/app/data

# Run FastAPI server
CMD ["python", "-m", "uvicorn", "src.api_server:app", "--host", "0.0.0.0", "--port", "8001"]

# ============================================
# Stage 2: Node.js Web Service
# ============================================
FROM node:20-slim AS node-stage

WORKDIR /app

# Install Node.js dependencies
COPY package*.json ./
RUN npm install --production

# Copy TypeScript source
COPY web/ ./web/
COPY tsconfig.json ./

# Build TypeScript (if needed)
# RUN npm run build

# Expose port for Express
EXPOSE 3000

# Environment variables
ENV NODE_API_PORT=3000
ENV PYTHON_API_URL=http://localhost:8001

# Run Node.js server
CMD ["node", "web/index.js"]

# ============================================
# Development / Combined Stage (optional)
# ============================================
FROM python:3.10-slim AS dev-stage

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Node.js for development
RUN apt-get update && apt-get install -y curl \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# Copy source code
COPY src/ ./src/
COPY web/ ./web/
COPY data/ ./data/
COPY package*.json ./
COPY tsconfig.json ./

# Install Node.js dependencies
RUN npm install

# Expose ports
EXPOSE 8001 3000

# Default: run both services (for development)
CMD ["sh", "-c", "python -m uvicorn src.api_server:app --host 0.0.0.0 --port 8001 & node web/index.js"]