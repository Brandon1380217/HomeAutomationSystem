#!/bin/bash

# Backup script for Elderly Home Automation System
# Run this script to backup your system data

echo "=========================================="
echo "Home Automation System Backup"
echo "=========================================="

# Create backup directory with timestamp
BACKUP_DIR="backups/backup_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

echo "Creating backup in: $BACKUP_DIR"

# Backup database
echo "Backing up database..."
if [ -f "home_automation.db" ]; then
    cp home_automation.db "$BACKUP_DIR/"
    echo "✓ Database backed up"
else
    echo "⚠️  Database file not found"
fi

# Backup configuration
echo "Backing up configuration..."
if [ -f ".env" ]; then
    cp .env "$BACKUP_DIR/"
    echo "✓ Environment configuration backed up"
else
    echo "⚠️  Environment file not found"
fi

# Backup logs
echo "Backing up logs..."
if [ -d "logs" ]; then
    cp -r logs "$BACKUP_DIR/"
    echo "✓ Logs backed up"
else
    echo "⚠️  Logs directory not found"
fi

# Backup user preferences and data
echo "Backing up user data..."
if [ -d "data" ]; then
    cp -r data "$BACKUP_DIR/"
    echo "✓ User data backed up"
else
    echo "⚠️  User data directory not found"
fi

# Create backup info file
cat > "$BACKUP_DIR/backup_info.txt" << EOF
Backup created: $(date)
System version: Elderly Home Automation v1.0
Backup contents:
- Database: home_automation.db
- Configuration: .env
- Logs: logs/
- User data: data/
EOF

echo "✓ Backup info file created"

# Compress backup
echo "Compressing backup..."
cd backups
tar -czf "backup_$(date +%Y%m%d_%H%M%S).tar.gz" "backup_$(date +%Y%m%d_%H%M%S)"
rm -rf "backup_$(date +%Y%m%d_%H%M%S)"
cd ..

echo "=========================================="
echo "Backup completed successfully!"
echo "Backup file: backups/backup_$(date +%Y%m%d_%H%M%S).tar.gz"
echo "=========================================="

