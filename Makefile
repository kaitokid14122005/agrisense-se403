.PHONY: help build up down logs test demo-offline qa-benchmark clean

help:
	@echo "======================================================================="
	@echo "               AGRISENSE SE-403 PROTOTYPE CLI"
	@echo "======================================================================="
	@echo "Available commands:"
	@echo "  make build         - Build all Docker container images"
	@echo "  make up            - Launch entire distributed prototype stack via Docker"
	@echo "  make down          - Stop and clean up running Docker containers"
	@echo "  make logs          - Follow live aggregated container logs"
	@echo "  make test          - Run all unit tests (Rule Engine, Outbox, Ed25519)"
	@echo "  make demo-offline  - Run 5-minute offline resilience & store-and-forward demo"
	@echo "  make qa-benchmark  - Execute automated QA test harness (Availability, Perf, Scale, Sec)"
	@echo "  make clean         - Don dep database tam va log test"
	@echo "======================================================================="

build:
	docker compose build

up:
	docker compose up -d
	@echo "AgriSense Prototype running!"
	@echo "Dashboard UI:        http://localhost:3000"
	@echo "Cloud Ingestion API: http://localhost:8081"
	@echo "Device Shadow API:   http://localhost:8082"
	@echo "Edge Gateway API:    http://localhost:5001"
	@echo "MQTT Broker:         localhost:1883"

down:
	docker compose down -v

logs:
	docker compose logs -f

test:
	python -m unittest discover -s tests -p "test_*.py"

demo-offline:
	python scripts/demo_offline.py --duration 30

demo-offline-full:
	python scripts/demo_offline.py --duration 300

qa-benchmark:
	python tests/qa/run_all_qa.py

clean:
	rm -rf data/*.db data/*.db-wal data/*.db-shm
