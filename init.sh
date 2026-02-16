#!/bin/bash
# init.sh - The "One-Touch" EFTA Harvester Setup

echo "🛡️ EFTA Distributed Harvester - Mission Initializer"

# Check for state.json
if [ ! -f "state.json" ]; then
    echo "❌ Error: state.json missing. Run setup_auth.py first."
    exit 1
fi

# Ask for alias if not in .env
if ! grep -q "VOLUNTEER_ALIAS" .env 2>/dev/null; then
    read -p "Enter a Volunteer Alias (e.g. AnonHoarder): " ALIAS
    echo "VOLUNTEER_ALIAS=$ALIAS" >> .env
fi

echo "[*] Building environment..."
docker-compose build -q

echo "[*] Launching container..."
docker-compose up -d

echo "--------------------------------------------------------"
echo "✅ Harvester is active."
echo "To begin your assigned segment (Example: DS 11, Seg 5):"
echo "docker exec -it efta-hoarder python3 /app/app.py 11 100 5"
echo "--------------------------------------------------------"