# Stacker Stash — Mac operator helpers
#
# Typical web release:
#   make colima-check
#   make build TAG=0.1.39
#   make bump-chart TAG=0.1.39
#   # commit HomeLab-Redo/stackerstash/values.yaml, then:
#   make deploy
#
# Typical iOS release:
#   make ios-build
#   make ios-submit
#   make ios-update   # OTA JS/assets only (no native rebuild)
#
# Override paths if your Mac layout differs:
#   make build TAG=0.1.39 HOMELAB_CHART=$$HOME/Projects/Personal/HomeLab-Redo/stackerstash

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
REGISTRY ?= registry.maddscientist.com
BUILDER ?= default
HOMELAB_CHART ?= $(HOME)/Projects/Personal/HomeLab-Redo/stackerstash
VALUES ?= $(HOMELAB_CHART)/values.yaml
NAMESPACE ?= stackerstash
RELEASE ?= stackerstash
HELM_TIMEOUT ?= 10m

BACKEND_IMAGE := $(REGISTRY)/stackerstash-backend
FRONTEND_IMAGE := $(REGISTRY)/stackerstash-frontend

# Optional per-image tags; default to TAG when set.
BACKEND_TAG ?= $(TAG)
FRONTEND_TAG ?= $(TAG)

EAS := npx --yes eas-cli@latest
MOBILE_DIR := $(ROOT)/mobile

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show targets
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make <target> [VAR=value]\n\nTargets:\n"} \
		/^[a-zA-Z0-9_.-]+:.*##/ { printf "  %-22s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
	@printf "\nCommon vars:\n  TAG=0.1.39  BACKEND_TAG=  FRONTEND_TAG=  HOMELAB_CHART=\n\n"

# ---------------------------------------------------------------------------
# Repo / status
# ---------------------------------------------------------------------------

.PHONY: pull
pull: ## git pull --ff-only in this product repo
	git -C "$(ROOT)" pull --ff-only

.PHONY: status
status: ## Cluster + live chart image pins
	@echo "==> Colima"
	@colima status 2>/dev/null || echo "colima not running (or not installed)"
	@echo "==> Helm release"
	helm status "$(RELEASE)" -n "$(NAMESPACE)" || true
	@echo "==> Deployments"
	kubectl get deploy -n "$(NAMESPACE)"
	@echo "==> Chart image pins ($(VALUES))"
	@grep -E 'image: registry\.maddscientist\.com/stackerstash-(backend|frontend):' "$(VALUES)" || true

.PHONY: colima-check
colima-check: ## Require Colima default profile before image builds
	@command -v colima >/dev/null || { echo "colima not found"; exit 1; }
	@colima list
	@colima status
	@echo "OK: Colima reports running. Use --builder $(BUILDER) for amd64 (Rosetta)."

# ---------------------------------------------------------------------------
# Container builds → registry.maddscientist.com
# ---------------------------------------------------------------------------

.PHONY: _require-backend-tag
_require-backend-tag:
	@test -n "$(BACKEND_TAG)" || { echo "Set TAG=... or BACKEND_TAG=..."; exit 1; }

.PHONY: _require-frontend-tag
_require-frontend-tag:
	@test -n "$(FRONTEND_TAG)" || { echo "Set TAG=... or FRONTEND_TAG=..."; exit 1; }

.PHONY: build-backend
build-backend: _require-backend-tag colima-check ## Multi-arch push backend (TAG or BACKEND_TAG)
	docker buildx build --builder "$(BUILDER)" --platform linux/arm64 --push \
		-t "$(BACKEND_IMAGE):$(BACKEND_TAG)-arm64" \
		-f "$(ROOT)/backend/Dockerfile" "$(ROOT)/backend"
	docker buildx build --builder "$(BUILDER)" --platform linux/amd64 --push \
		-t "$(BACKEND_IMAGE):$(BACKEND_TAG)-amd64" \
		-f "$(ROOT)/backend/Dockerfile" "$(ROOT)/backend"
	docker buildx imagetools create \
		-t "$(BACKEND_IMAGE):$(BACKEND_TAG)" \
		"$(BACKEND_IMAGE):$(BACKEND_TAG)-arm64" \
		"$(BACKEND_IMAGE):$(BACKEND_TAG)-amd64"
	@echo "Pushed $(BACKEND_IMAGE):$(BACKEND_TAG)"

.PHONY: build-frontend
build-frontend: _require-frontend-tag colima-check ## Multi-arch push frontend (TAG or FRONTEND_TAG)
	docker buildx build --builder "$(BUILDER)" --platform linux/arm64 --push \
		-t "$(FRONTEND_IMAGE):$(FRONTEND_TAG)-arm64" \
		-f "$(ROOT)/frontend/Dockerfile" "$(ROOT)/frontend"
	docker buildx build --builder "$(BUILDER)" --platform linux/amd64 --push \
		-t "$(FRONTEND_IMAGE):$(FRONTEND_TAG)-amd64" \
		-f "$(ROOT)/frontend/Dockerfile" "$(ROOT)/frontend"
	docker buildx imagetools create \
		-t "$(FRONTEND_IMAGE):$(FRONTEND_TAG)" \
		"$(FRONTEND_IMAGE):$(FRONTEND_TAG)-arm64" \
		"$(FRONTEND_IMAGE):$(FRONTEND_TAG)-amd64"
	@echo "Pushed $(FRONTEND_IMAGE):$(FRONTEND_TAG)"

.PHONY: build
build: build-backend build-frontend ## Build + push backend and frontend for TAG

.PHONY: bump-chart
bump-chart: ## Write image tags into HomeLab values.yaml (commit that repo yourself)
	@test -n "$(BACKEND_TAG)$(FRONTEND_TAG)" || { echo "Set TAG=... (or BACKEND_TAG=/FRONTEND_TAG=)"; exit 1; }
	@test -f "$(VALUES)" || { echo "Missing chart values: $(VALUES)"; exit 1; }
	python3 "$(ROOT)/scripts/bump_homelab_chart_tags.py" "$(VALUES)" \
		$(if $(BACKEND_TAG),--backend-tag "$(BACKEND_TAG)",) \
		$(if $(FRONTEND_TAG),--frontend-tag "$(FRONTEND_TAG)",)
.PHONY: deploy
deploy: ## helm upgrade live chart + wait for backend/frontend rollouts
	@test -d "$(HOMELAB_CHART)" || { echo "Missing chart: $(HOMELAB_CHART)"; exit 1; }
	helm upgrade --install "$(RELEASE)" "$(HOMELAB_CHART)" -n "$(NAMESPACE)" \
		--rollback-on-failure --timeout "$(HELM_TIMEOUT)"
	kubectl rollout status deployment/stackerstash-backend -n "$(NAMESPACE)"
	kubectl rollout status deployment/stackerstash-frontend -n "$(NAMESPACE)"
	kubectl rollout status deployment/stackerstash-worker -n "$(NAMESPACE)"
	kubectl rollout status deployment/stackerstash-beat -n "$(NAMESPACE)"

.PHONY: release
release: ## build TAG, bump chart, deploy (still commit values.yaml before deploy if you want it in git)
	@test -n "$(TAG)" || { echo "Usage: make release TAG=0.1.39"; exit 1; }
	$(MAKE) build TAG="$(TAG)"
	$(MAKE) bump-chart TAG="$(TAG)"
	@echo ""
	@echo "Chart values updated. Commit HomeLab-Redo if you track tags in git."
	@echo "Deploying now..."
	$(MAKE) deploy

# ---------------------------------------------------------------------------
# Mobile (EAS) — run from Mac; credentials live in Expo / App Store Connect
# ---------------------------------------------------------------------------

.PHONY: ios-build
ios-build: ## EAS production iOS build (TestFlight-ready)
	cd "$(MOBILE_DIR)" && $(EAS) build --profile production --platform ios

.PHONY: ios-submit
ios-submit: ## Submit latest production iOS build to App Store Connect / TestFlight
	cd "$(MOBILE_DIR)" && $(EAS) submit --platform ios --profile production --latest

.PHONY: ios-update
ios-update: ## OTA JS/asset update on production channel (no native rebuild)
	cd "$(MOBILE_DIR)" && $(EAS) update --channel production --environment production --non-interactive --auto

.PHONY: ios-preview
ios-preview: ## Internal preview iOS build
	cd "$(MOBILE_DIR)" && $(EAS) build --profile preview --platform ios

.PHONY: android-build
android-build: ## EAS production Android AAB
	cd "$(MOBILE_DIR)" && $(EAS) build --profile production --platform android

.PHONY: android-submit
android-submit: ## Submit latest production Android build to Play Console
	cd "$(MOBILE_DIR)" && $(EAS) submit --platform android --profile production --latest

.PHONY: mobile-whoami
mobile-whoami: ## Show EAS login
	cd "$(MOBILE_DIR)" && $(EAS) whoami

# ---------------------------------------------------------------------------
# Local checks (optional)
# ---------------------------------------------------------------------------

.PHONY: check
check: ## Run security + coverage gate (long)
	bash "$(ROOT)/scripts/security_and_coverage.sh"

.PHONY: helm-lint
helm-lint: ## Lint sketch chart in this repo (not the live chart)
	helm lint "$(ROOT)/deploy/chart"
	helm lint "$(HOMELAB_CHART)"
