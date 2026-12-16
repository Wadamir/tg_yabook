SHELL := /bin/bash

DB_FILE_PATH := storage/db/bot.sqlite3

.PHONY: help up down restart status logs dev dev-down dev-logs clean db-reset full-reset update restart-bot

help:
	@echo "Available automation commands:"
	@echo "  make up         - Build and start the bot in background mode"
	@echo "  make down       - Stop and remove the bot container"
	@echo "  make restart    - Restart the bot infrastructure"
	@echo "  make status     - Show Docker Compose container status"
	@echo "  make logs       - Follow bot runtime logs"
	@echo "  make restart-bot - Restart the bot after restarting the downloader"
	@echo "  make update     - Pull changes and rebuild the bot"
	@echo "  make dev        - Start the development Compose stack"
	@echo "  make dev-down   - Stop the development Compose stack"
	@echo "  make dev-logs   - Follow development container logs"
	@echo "  make clean      - Remove unused Docker build cache and images"
	@echo "  make db-reset   - Stop the bot, remove SQLite state, and rebuild"
	@echo "  make full-reset - Pull changes, reset SQLite state, and rebuild"

up:
	docker compose up -d --build

down:
	docker compose down --remove-orphans

restart: down up

status:
	docker compose ps

logs:
	docker compose logs -f bot --tail 50

dev:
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
	docker compose build --no-cache
	docker compose up -d

# Pull latest code and recreate containers without touching the database
update:
	git pull --rebase
	docker compose up -d --build --force-recreate

# Recreate a single container so it re-reads .env
restart-bot:
	docker compose up -d --force-recreate bot
