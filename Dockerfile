FROM node:22-bookworm-slim AS lab
WORKDIR /src/vaidyai-web
COPY vaidyai-web/package*.json ./
RUN npm ci
COPY medical-receptionist/static /src/medical-receptionist/static
COPY vaidyai-web/app ./app
COPY vaidyai-web/next.config.mjs ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app/medical-receptionist
COPY medical-receptionist/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY medical-receptionist/ ./
COPY --from=lab /src/vaidyai-web/out /app/vaidyai-web/out
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh","-c","alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"]
