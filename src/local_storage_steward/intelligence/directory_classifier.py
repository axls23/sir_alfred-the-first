from __future__ import annotations

import os
from pathlib import Path
from .llm_harness import LLMHarness
from ..domain import SemanticKind, SemanticLabel, StorageItem, FileKind
from ..repositories import SQLiteDirectoryCache

class DirectoryClassifier:
    def __init__(self, cache: SQLiteDirectoryCache, harness: LLMHarness):
        self.cache = cache
        self.harness = harness

    def classify_batch(self, items: list[StorageItem]) -> list[SemanticLabel]:
        results: dict[Path, SemanticLabel] = {}
        to_infer: dict[Path, str] = {}

        # 1. Resolve Target Directories and Apply Fast Paths
        for item in items:
            target_dir = item.path if item.kind == FileKind.directory else item.path.parent
            
            if target_dir in results or target_dir in to_infer:
                continue

            cached_label = self.cache.get(target_dir)
            if cached_label is not None:
                results[target_dir] = cached_label
                continue

            # Heuristics bypassed for MVP demo: force LLM inference

            to_infer[target_dir] = item.metadata.get("directory_summary", "")

        # 2. Batch LLM Inference
        if to_infer:
            paths = list(to_infer.keys())
            batch_size = 20
            
            system_prompt = (
                "You are an intelligent directory classifier. Your job is to classify the "
                "semantic kind of multiple directories based on their path structure. "
                'You MUST output valid JSON with a single key "classifications" containing an array of objects.\n'
                "Each object must have three fields:\n"
                '1. "path": the exact directory path provided.\n'
                '2. "kind": one of ["cache", "temp", "installer", "log", "duplicate", "model_weight", "project", "archive", "media", "protected", "unknown"]\n'
                '3. "reasoning": a short explanation of why this kind was chosen.\n'
                "Respond ONLY with JSON."
            )
            
            for i in range(0, len(paths), batch_size):
                chunk_paths = paths[i:i + batch_size]
                user_prompt = "Classify these directories:\n"
                for p in chunk_paths:
                    summary = to_infer[p]
                    user_prompt += f'- "{p}"'
                    if summary:
                        user_prompt += f" (Contents: {summary})"
                    user_prompt += "\n"
                    
                response = self.harness.prompt_json(system_prompt, user_prompt)
                
                # Parse response
                classifications = []
                if isinstance(response, dict) and "classifications" in response:
                    classifications = response["classifications"]
                
                # Map results or fallback
                for p in chunk_paths:
                    match = next((c for c in classifications if isinstance(c, dict) and c.get("path") == str(p)), None)
                    if match:
                        kind_str = str(match.get("kind", "unknown")).lower().replace("-", "_")
                        try:
                            kind_enum = SemanticKind(kind_str)
                        except ValueError:
                            kind_enum = SemanticKind.unknown
                            
                        label = SemanticLabel(
                            kind=kind_enum,
                            confidence=0.9,
                            reasoning=str(match.get("reasoning", "LLM inference")),
                            detection_path="llm_inference"
                        )
                    else:
                        label = SemanticLabel(
                            kind=SemanticKind.unknown,
                            confidence=0.1,
                            reasoning="LLM failed to classify this path in batch",
                            detection_path="llm_error"
                        )
                        
                    self.cache.set(p, label)
                    results[p] = label

        # 3. Reconstruct ordered list
        final_labels: list[SemanticLabel] = []
        for item in items:
            target_dir = item.path if item.kind == FileKind.directory else item.path.parent
            final_labels.append(results[target_dir])
            
        return final_labels
