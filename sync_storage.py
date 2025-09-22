import json
import logging
import os
import threading
from datetime import datetime
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class SyncStorage:
    """Simple JSON-based storage for tracking GitHub to YouTrack mappings."""

    def __init__(self, storage_file: str = "sync_mappings.json"):
        self.storage_file = storage_file
        self.lock = threading.Lock()
        self.data = self._load_data()

    def _load_data(self) -> Dict:
        """Load data from JSON file."""
        if not os.path.exists(self.storage_file):
            return {
                "mappings": {},  # github_id -> youtrack_info
                "last_sync": None,
                "stats": {
                    "total_synced": 0,
                    "last_update": None
                }
            }

        try:
            with open(self.storage_file, 'r') as f:
                data = json.load(f)
                if "mappings" not in data:
                    data["mappings"] = {}
                if "stats" not in data:
                    data["stats"] = {"total_synced": 0, "last_update": None}
                return data
        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"Error loading storage file {self.storage_file}: {e}")
            logger.info("Starting with empty storage")
            return {
                "mappings": {},
                "last_sync": None,
                "stats": {
                    "total_synced": 0,
                    "last_update": None
                }
            }

    def _save_data(self):
        """Save data to JSON file."""
        try:
            # Update stats
            self.data["stats"]["last_update"] = datetime.now().isoformat()

            with open(self.storage_file, 'w') as f:
                json.dump(self.data, f, indent=2)
        except IOError as e:
            logger.error(f"Error saving storage file {self.storage_file}: {e}")
            raise

    def save_mapping(self, github_id: int, github_number: int, youtrack_id: str,
                     github_updated_at: str, repo_name: str = None):
        """
        Save a GitHub to YouTrack mapping.

        Args:
            github_id: GitHub issue ID
            github_number: GitHub issue number
            youtrack_id: YouTrack issue ID
            github_updated_at: GitHub issue last updated timestamp
            repo_name: Repository name (optional)
        """
        with self.lock:
            mapping_data = {
                "youtrack_id": youtrack_id,
                "github_number": github_number,
                "github_updated_at": github_updated_at,
                "synced_at": datetime.now().isoformat(),
                "repo_name": repo_name
            }

            self.data["mappings"][str(github_id)] = mapping_data
            self.data["stats"]["total_synced"] = len(self.data["mappings"])
            self._save_data()

            logger.info(f"Saved mapping: GitHub#{github_number} -> YouTrack#{youtrack_id}")

    def get_mapping(self, github_id: int) -> Optional[Dict]:
        """
        Get mapping for a GitHub issue.

        Args:
            github_id: GitHub issue ID

        Returns:
            Mapping data or None if not found
        """
        with self.lock:
            return self.data["mappings"].get(str(github_id))

    def get_youtrack_id(self, github_id: int) -> Optional[str]:
        """
        Get YouTrack ID for a GitHub issue.

        Args:
            github_id: GitHub issue ID

        Returns:
            YouTrack issue ID or None if not found
        """
        mapping = self.get_mapping(github_id)
        return mapping["youtrack_id"] if mapping else None

    def needs_update(self, github_id: int, github_updated_at: str) -> bool:
        """
        Check if a GitHub issue needs to be synced/updated.

        Args:
            github_id: GitHub issue ID
            github_updated_at: Current GitHub issue updated timestamp

        Returns:
            True if issue needs sync, False otherwise
        """
        mapping = self.get_mapping(github_id)

        if not mapping:
            return True  # New issue, needs to be created

        # Check if GitHub issue was updated since last sync
        stored_updated_at = mapping.get("github_updated_at", "")
        return github_updated_at > stored_updated_at

    def get_all_mappings(self) -> Dict[str, Dict]:
        """
        Get all mappings.

        Returns:
            Dictionary of all mappings (github_id -> mapping_data)
        """
        with self.lock:
            return self.data["mappings"].copy()

    def get_stats(self) -> Dict:
        """
        Get storage statistics.

        Returns:
            Statistics dictionary
        """
        with self.lock:
            return {
                "total_mappings": len(self.data["mappings"]),
                "last_update": self.data["stats"].get("last_update"),
                "last_sync": self.data.get("last_sync"),
                "storage_file": self.storage_file
            }

    def update_last_sync(self):
        """Update the last sync timestamp."""
        with self.lock:
            self.data["last_sync"] = datetime.now().isoformat()
            self._save_data()

    def remove_mapping(self, github_id: int):
        """
        Remove a mapping (useful for cleanup).

        Args:
            github_id: GitHub issue ID to remove
        """
        with self.lock:
            github_id_str = str(github_id)
            if github_id_str in self.data["mappings"]:
                del self.data["mappings"][github_id_str]
                self.data["stats"]["total_synced"] = len(self.data["mappings"])
                self._save_data()
                logger.info(f"Removed mapping for GitHub ID: {github_id}")

    def export_mappings(self) -> str:
        """
        Export all mappings as JSON string.

        Returns:
            JSON string of all data
        """
        with self.lock:
            return json.dumps(self.data, indent=2)

    def import_mappings(self, json_data: str):
        """
        Import mappings from JSON string.

        Args:
            json_data: JSON string containing mappings
        """
        with self.lock:
            try:
                imported_data = json.loads(json_data)

                # Merge mappings (imported data takes precedence)
                if "mappings" in imported_data:
                    self.data["mappings"].update(imported_data["mappings"])

                # Update stats
                self.data["stats"]["total_synced"] = len(self.data["mappings"])
                self._save_data()

                logger.info(f"Imported {len(imported_data.get('mappings', {}))} mappings")

            except json.JSONDecodeError as e:
                logger.error(f"Error importing mappings: {e}")
                raise

    def cleanup_old_mappings(self, days: int = 30):
        """
        Clean up old mappings (optional maintenance).

        Args:
            days: Remove mappings older than this many days
        """
        with self.lock:
            from datetime import datetime, timedelta

            cutoff_date = datetime.now() - timedelta(days=days)
            cutoff_iso = cutoff_date.isoformat()

            to_remove = []
            for github_id, mapping in self.data["mappings"].items():
                synced_at = mapping.get("synced_at", "")
                if synced_at < cutoff_iso:
                    to_remove.append(github_id)

            for github_id in to_remove:
                del self.data["mappings"][github_id]

            if to_remove:
                self.data["stats"]["total_synced"] = len(self.data["mappings"])
                self._save_data()
                logger.info(f"Cleaned up {len(to_remove)} old mappings")

    def backup(self, backup_file: str = None):
        """
        Create a backup of the current mappings.

        Args:
            backup_file: Backup file name (defaults to timestamped name)
        """
        if not backup_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = f"sync_mappings_backup_{timestamp}.json"

        try:
            with self.lock:
                with open(backup_file, 'w') as f:
                    json.dump(self.data, f, indent=2)

            logger.info(f"Created backup: {backup_file}")
            return backup_file

        except IOError as e:
            logger.error(f"Error creating backup {backup_file}: {e}")
            raise