#!/bin/bash
# Snapshot the source (no venv, node_modules or build output) to project files.
cd /home/user && tar czf /tmp/assesspro-wip.tar.gz --exclude=node_modules --exclude=.venv --exclude=dist --exclude=__pycache__ --exclude=.turbo --exclude=.mypy_cache --exclude=.ruff_cache --exclude=.pytest_cache assesspro && cp /tmp/assesspro-wip.tar.gz /mnt/project-files/assesspro/assesspro-wip.tar.gz && ls -la /mnt/project-files/assesspro/assesspro-wip.tar.gz
