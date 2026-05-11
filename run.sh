#!/bin/bash
echo "Starting Library Scraper..."
echo "Model: $LLM_MODEL"
uvicorn main:app --reload --host 0.0.0.0 --port 8000
