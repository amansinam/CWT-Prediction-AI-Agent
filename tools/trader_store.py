"""
tools/trader_store.py
Persistent trader storage with merge, backup, and validation.
Handles loading/saving traders to JSON with data integrity checks.
"""
from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any

from tools.trader_schema import Trader, normalize_traders

logger = logging.getLogger(__name__)


class TraderStore:
    """Persistent storage for trader data with merge and backup capabilities."""
    
    def __init__(self, data_dir: str = "./data") -> None:
        self.data_dir = Path(data_dir)
        self.traders_path = self.data_dir / "traders.json"
        self.backup_path = self.data_dir / "traders_backup.json"
        self.feedback_path = self.data_dir / "feedback_loop.jsonl"
        
    def load(self) -> list[dict]:
        """
        Load existing traders from disk.
        Returns empty list if no file exists or on error.
        """
        if not self.traders_path.exists():
            logger.info("No existing traders file found at %s", self.traders_path)
            return []
        
        try:
            with open(self.traders_path, "r") as f:
                data = json.load(f)
            
            if not isinstance(data, list):
                logger.warning("Traders file not a list, treating as empty")
                return []
            
            # Normalize to standard schema
            traders = normalize_traders(data)
            logger.info("Loaded %d traders from %s", len(traders), self.traders_path)
            return [t.to_dict() if isinstance(t, Trader) else t for t in traders]
        
        except json.JSONDecodeError as e:
            logger.error("Invalid JSON in traders file: %s", e)
            return []
        except Exception as e:
            logger.error("Failed to load traders: %s", e)
            return []
    
    def save(self, traders: list[dict], mode: str = "merge") -> bool:
        """
        Save traders to disk with optional merging.
        
        Args:
            traders: List of trader dicts to save
            mode: "overwrite" - replace file, "merge" - merge with existing
        
        Returns:
            True if successful, False otherwise
        """
        # Validate input
        if not traders:
            logger.warning("Refusing to save empty trader list")
            return False
        
        if not isinstance(traders, list):
            logger.error("Traders must be a list, got %s", type(traders))
            return False
        
        # Prepare directory
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Get traders to save
        traders_to_save = traders
        
        if mode == "merge" and self.traders_path.exists():
            existing = self.load()
            if existing and len(existing) > 0:
                # Merge: update existing by ID, keep unchanged ones
                traders_to_save = self._merge_traders(existing, traders)
                logger.info("Merged %d existing + %d new traders = %d total",
                           len(existing), len(traders), len(traders_to_save))
        
        # Create backup before saving
        if self.traders_path.exists():
            try:
                shutil.copy(self.traders_path, self.backup_path)
                logger.info("Created backup at %s", self.backup_path)
            except Exception as e:
                logger.warning("Failed to create backup: %s", e)
        
        # Validate JSON before saving
        try:
            validation_str = json.dumps(traders_to_save, default=str)
            json.loads(validation_str)  # Validate it parses back
        except json.JSONDecodeError as e:
            logger.error("Invalid traders JSON format: %s", e)
            return False
        
        # Save to disk
        try:
            with open(self.traders_path, "w") as f:
                json.dump(traders_to_save, f, indent=2, default=str)
            logger.info("Saved %d traders to %s", len(traders_to_save), self.traders_path)
            return True
        except Exception as e:
            logger.error("Failed to save traders: %s", e)
            return False
    
    @staticmethod
    def _merge_traders(existing: list[dict], new: list[dict]) -> list[dict]:
        """
        Merge new traders with existing ones.
        New traders with same ID overwrite existing.
        """
        # Create map of existing traders by ID
        existing_map = {
            t.get("id", t.get("address", t.get("trader_id", ""))): t
            for t in existing
        }
        
        # Update with new traders
        for trader in new:
            tid = trader.get("id", trader.get("address", trader.get("trader_id", "")))
            if tid:
                existing_map[tid] = trader
        
        return list(existing_map.values())
    
    def append_feedback(self, feedback: dict) -> bool:
        """
        Append feedback record to feedback log.
        
        Args:
            feedback: Dict with keys like trader_id, outcome, event, etc.
        
        Returns:
            True if successful
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            with open(self.feedback_path, "a") as f:
                feedback["ts"] = time.time()
                f.write(json.dumps(feedback, default=str) + "\n")
            logger.debug("Appended feedback for trader %s", feedback.get("trader"))
            return True
        except Exception as e:
            logger.error("Failed to append feedback: %s", e)
            return False
    
    def load_feedback(self, limit: int = 100) -> list[dict]:
        """
        Load recent feedback records.
        
        Args:
            limit: Maximum number to load
        
        Returns:
            List of feedback dicts, most recent last
        """
        if not self.feedback_path.exists():
            return []
        
        try:
            records = []
            with open(self.feedback_path, "r") as f:
                for line in f:
                    if line.strip():
                        records.append(json.loads(line))
            return records[-limit:]
        except Exception as e:
            logger.warning("Failed to load feedback: %s", e)
            return []
    
    def stats(self) -> dict:
        """Get statistics about stored data."""
        traders = self.load()
        feedback = self.load_feedback(limit=1000)
        
        return {
            "traders_count": len(traders),
            "feedback_records": len(feedback),
            "traders_file": str(self.traders_path),
            "backup_file": str(self.backup_path),
            "backup_exists": self.backup_path.exists(),
        }
