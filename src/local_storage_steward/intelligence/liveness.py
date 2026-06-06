from __future__ import annotations

import math
from datetime import datetime, timezone
from ..domain import StorageItem

class DecayLivenessEvaluator:
    def __init__(self, half_life_days: float = 30.0):
        self.half_life_days = half_life_days
        # lambda = ln(2) / half_life
        self.decay_constant = math.log(2.0) / max(half_life_days, 1.0)

    def evaluate(self, item: StorageItem) -> float:
        """
        Returns a liveness score between 0.0 (dead/stale) and 1.0 (highly active/live).
        """
        now = datetime.now(tz=timezone.utc)
        
        # Determine the most recent timestamp between modified and accessed
        timestamps = []
        if item.modified_time:
            timestamps.append(item.modified_time)
        if item.last_accessed_time:
            timestamps.append(item.last_accessed_time)
            
        if not timestamps:
            # If no timestamps are available, assume neutral/low-ish liveness
            return 0.5
            
        most_recent = max(timestamps)
        
        # Calculate age in days
        age_delta = now - most_recent
        age_days = max(age_delta.total_seconds() / 86400.0, 0.0)
        
        # Exponential decay: L = e^(-decay_constant * age_days)
        liveness = math.exp(-self.decay_constant * age_days)
        
        return max(0.0, min(1.0, liveness))
