#!/bin/bash
# Setup script for Executive Logger
# Run this on a fresh machine to set up the development environment

set -e

echo "Setting up Executive Logger..."

# Check Python version
python3 --version || { echo "Python 3 is required"; exit 1; }

# Create virtual environment
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
else
    echo "Virtual environment already exists"
fi

# Activate and install
echo "Installing dependencies..."
source venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"

# Create .env from example if it doesn't exist
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "Created .env from .env.example"
        echo "Please edit .env and add your ANTHROPIC_API_KEY"
    fi
fi

# Create default directories
mkdir -p ~/.executive-logger/data
mkdir -p ~/.executive-logger/plugins
mkdir -p ~/.executive-logger/output
mkdir -p ~/.executive-logger/backups

echo ""
echo "Setup complete!"
echo ""
echo "To activate the environment:"
echo "  source venv/bin/activate"
echo ""
echo "To start using:"
echo "  exlog --help"
echo ""
echo "Don't forget to set ANTHROPIC_API_KEY in .env for report generation"
