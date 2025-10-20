#!/bin/bash
echo "=== Testing Application ==="

# Test 1: Local access
echo "1. Testing local access..."
curl -fsS http://localhost:8000/health && echo " ✅" || echo " ❌"

# Test 2: Private IP access  
echo "2. Testing private IP access..."
curl -fsS http://10.123.231.162:8000/health && echo " ✅" || echo " ❌"

# Test 3: Public IP access
echo "3. Testing public IP access..."
curl -fsS http://178.178.91.133:8000/health && echo " ✅" || echo " ❌"

# Test 4: Check Docker status
echo "4. Docker status:"
docker compose ps

echo "=== Test Complete ==="
