# HIGHGRAVITY API Makefile

.PHONY: help install test lint format clean build docs

# Default target
help:
	@echo "HIGHGRAVITY API - Available targets:"
	@echo ""
	@echo "  install     Install package and dependencies"
	@echo "  test        Run all tests"
	@echo "  test-unit   Run unit tests only"
	@echo "  test-integration Run integration tests"
	@echo "  lint        Run code linting"
	@echo "  format      Format code with black"
	@echo "  clean       Clean build artifacts"
	@echo "  build       Build package"
	@echo "  docs        Generate documentation"
	@echo "  smoke       Run smoke tests"
	@echo "  check       Run all quality checks"

# Installation
install:
	@echo "Installing HIGHGRAVITY API..."
	pip install -e .
	pip install -e .[test,dev]

# Testing
test:
	@echo "Running all tests..."
	python3 test_runner.py test --test-type all -v

test-unit:
	@echo "Running unit tests..."
	python3 test_runner.py test --test-type unit -v

test-integration:
	@echo "Running integration tests..."
	python3 test_runner.py test --test-type integration -v

test-coverage:
	@echo "Running tests with coverage..."
	python3 test_runner.py test --coverage

# Code quality
lint:
	@echo "Running linting..."
	python3 test_runner.py lint

format:
	@echo "Formatting code..."
	black highgravity_api/

format-check:
	@echo "Checking code format..."
	python3 test_runner.py format-check

type-check:
	@echo "Running type checking..."
	python3 test_runner.py type-check

# Quality checks
check: smoke test-unit lint type-check
	@echo "All quality checks completed!"

# Smoke tests
smoke:
	@echo "Running smoke tests..."
	python3 test_runner.py smoke

# Build and distribution
clean:
	@echo "Cleaning build artifacts..."
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .coverage
	rm -rf htmlcov/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

build: clean
	@echo "Building package..."
	python3 setup.py sdist bdist_wheel

docs:
	@echo "Generating documentation..."
	@echo "Documentation available in:"
	@echo "  - README.md"
	@echo "  - API_DOCUMENTATION.md"
	@echo "  - STANDALONE_README.md"

# Development helpers
dev-setup: install
	@echo "Development environment setup complete!"

dev-test:
	@echo "Running development tests..."
	python3 test_runner.py test --test-type all -v --coverage

# Quick checks
quick-check: smoke test-unit
	@echo "Quick checks completed!"

# Full test suite
full-test: test lint type-check
	@echo "Full test suite completed!"

# CI/CD helpers
ci-test:
	@echo "Running CI tests..."
	python3 test_runner.py test --test-type all
	python3 test_runner.py lint
	python3 test_runner.py format-check

ci-build:
	@echo "Building for CI..."
	python3 setup.py check
	python3 setup.py sdist bdist_wheel

# Examples
run-examples:
	@echo "Running examples..."
	cd examples && python3 standalone_basic.py
	cd examples && python3 direct_backend.py
	cd examples && python3 oauth_flow_demo.py

# Package verification
verify:
	@echo "Verifying package..."
	python3 -c "import highgravity_api; print('✓ Package imports successfully')"
	python3 -c "from highgravity_api import StandaloneHighGravityAPI; print('✓ Standalone API imports successfully')"
	python3 test_runner.py smoke

# Release helpers
version:
	@echo "Current version:"
	@python3 -c "import highgravity_api; print(highgravity_api.__version__)"

tag:
	@echo "Creating git tag..."
	git tag -a v$(shell python3 -c "import highgravity_api; print(highgravity_api.__version__)") -m "Release v$(shell python3 -c "import highgravity_api; print(highgravity_api.__version__)")"

# Documentation generation
serve-docs:
	@echo "Serving documentation locally..."
	@echo "Use a web server to serve the docs directory:"
	@echo "  python3 -m http.server 8000 --directory docs"

# Performance testing
benchmark:
	@echo "Running benchmarks..."
	@echo "Benchmark script not implemented yet"

# Security scanning
security:
	@echo "Running security scan..."
	@echo "Security scanning not implemented yet"

# Dependency management
deps-update:
	@echo "Updating dependencies..."
	pip install --upgrade pip setuptools wheel
	pip install --upgrade -r requirements.txt

deps-check:
	@echo "Checking dependencies..."
	pip check
	pip list --outdated

# Project statistics
stats:
	@echo "Project statistics:"
	@echo "  Lines of code: $$(find highgravity_api -name '*.py' | xargs wc -l | tail -1)"
	@echo "  Number of files: $$(find highgravity_api -name '*.py' | wc -l)"
	@echo "  Test files: $$(find tests -name '*.py' | wc -l)"
	@echo "  Documentation files: $$(find . -name '*.md' | wc -l)"

# Help for specific modules
help-config:
	@echo "Configuration modules:"
	@echo "  - config.py: Core API configuration"
	@echo "  - standalone_config.py: Standalone API configuration"
	@echo "  - oauth_token_manager.py: OAuth token management"

help-api:
	@echo "API modules:"
	@echo "  - api.py: Regular HIGHGRAVITY API"
	@echo "  - standalone_api.py: Standalone HIGHGRAVITY API"
	@echo "  - direct_backend.py: Direct backend client"
	@echo "  - local_lsp.py: Local LSP server"

help-features:
	@echo "Feature modules:"
	@echo "  - evasion.py: Evasion tactics engine"
	@echo "  - telemetry.py: Telemetry system"
	@echo "  - monitor.py: Rate limit monitoring"
	@echo "  - routing.py: Routing proof generation"
	@echo "  - connection.py: Connection management"
