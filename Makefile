SHELL := /bin/bash

BOT_CONTAINER_NAME := telegram-bot
DB_FILE_PATH := storage/db/bot.sqlite3

.PHONY: help build-downloader up down restart status logs downloader-logs dev dev-down dev-logs clean db-reset full-reset

help:
	@echo "Available automation commands:"
	@echo "  make up         - Build and start the bot in background mode"
	@echo "  make down       - Stop and remove the bot container"
	@echo "  make restart    - Restart the bot infrastructure"
	@echo "  make status     - Show Docker Compose container status"
	@echo "  make logs       - Follow bot runtime logs"
	@echo "  make downloader-logs - Show the latest downloader execution log"
	@echo "  make dev        - Start the development Compose stack"
	@echo "  make dev-down   - Stop the development Compose stack"
	@echo "  make dev-logs   - Follow development container logs"
	@echo "  make build-downloader - Build the NDJSON downloader image"
	@echo "  make clean      - Remove unused Docker build cache and images"
	@echo "  make db-reset   - Stop the bot, remove SQLite state, and rebuild"
	@echo "  make full-reset - Pull changes, reset SQLite state, and rebuild"

build-downloader:
	docker build -t yabook-downloader \
		https://github.com/Wadamir/YaBooks_downloader.git#feature/ndjson-progress

up: build-downloader
	docker compose up -d --build

down:
	docker compose down --remove-orphans

restart: down up

status:
	docker compose ps

logs:
	docker compose logs -f bot --tail 50

downloader-logs:
	@LOG_DIR="/opt/yabook/logs/downloader"; \
	if [ -f .env ]; then \
		YABOOK_VALUE=$$(grep -E '^YABOOK_DIR=' .env | cut -d= -f2- | tr -d '"'); \
		LOG_OVERRIDE=$$(grep -E '^DOWNLOADER_LOG_DIR=' .env | cut -d= -f2- | tr -d '"'); \
		if [ -n "$$YABOOK_VALUE" ]; then LOG_DIR="$$YABOOK_VALUE/logs/downloader"; fi; \
		if [ -n "$$LOG_OVERRIDE" ]; then LOG_DIR="$$LOG_OVERRIDE"; fi; \
	fi; \
	if [ ! -d "$$LOG_DIR" ] || [ -z "$$(find "$$LOG_DIR" -maxdepth 1 -type f \( -name '*.log' -o -name 'current.log' \) -print -quit)" ]; then \
		echo "No downloader logs found in $$LOG_DIR"; \
		exit 1; \
	fi; \
	LATEST=$$(find "$$LOG_DIR" -maxdepth 1 -type f \( -name '*.log' -o -name 'current.log' \) -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-); \
	echo "Latest downloader log: $$LATEST"; \
	cat "$$LATEST"

dev: build-downloader
	docker compose -f docker-compose.dev.yml up -d --build

dev-down:
	docker compose -f docker-compose.dev.yml down --remove-orphans

dev-logs:
	docker compose -f docker-compose.dev.yml logs -f bot --tail 50

clean:
	@echo "Pruning unused Docker build cache and dangling images..."
	docker builder prune -f
	docker image prune -f

db-reset: clean
	docker compose down --remove-orphans
	@if [ -f $(DB_FILE_PATH) ]; then \
		rm -f $(DB_FILE_PATH) $(DB_FILE_PATH)-wal $(DB_FILE_PATH)-shm; \
		echo "Database file $(DB_FILE_PATH) successfully removed."; \
	else \
		echo "Database file $(DB_FILE_PATH) does not exist."; \
	fi
	docker compose build --no-cache
	docker compose up -d

full-reset: clean
	git pull --rebase
	docker compose down --remove-orphans
	@if [ -f $(DB_FILE_PATH) ]; then \
		rm -f $(DB_FILE_PATH) $(DB_FILE_PATH)-wal $(DB_FILE_PATH)-shm; \
		echo "Database state storage dropped successfully."; \
	fi
	$(MAKE) build-downloader
	docker compose build --no-cache
	docker compose up -d

# Pull latest code and recreate containers without touching the database
update:
	git pull --rebase
	$(MAKE) build-downloader
	docker compose up -d --build --force-recreate

# Recreate a single container so it re-reads .env
restart-bot:
	docker compose up -d --force-recreate bot