from __future__ import annotations

import os
from .llm_harness import LLMHarness
from ..domain import SemanticKind, SemanticLabel, StorageItem

class IntelligentSemanticClassifier:
    def __init__(self, harness: LLMHarness):
        self.harness = harness

    def classify(self, item: StorageItem) -> SemanticLabel:
        path_text = str(item.path)
        file_size = item.size_bytes
        
        system_prompt = (
            "You are an intelligent file system analyst. Your job is to classify the "
            "semantic kind of a file based on its path, extension, and size. "
            "You MUST output valid JSON with exactly two fields:\n"
            '1. "kind": one of ["cache", "temp", "installer", "log", "duplicate", "model_weight", "project", "archive", "media", "protected", "unknown"]\n'
            '2. "reasoning": a short explanation of why this kind was chosen.\n'
            "Respond ONLY with JSON."
        )
        
        user_prompt = f"File Path: {path_text}\nSize (bytes): {file_size}\nWhat is its semantic kind?"
        
        response = self.harness.prompt_json(system_prompt, user_prompt)
        
        if "error" in response:
            # Fallback to unknown if the local LLM fails
            return SemanticLabel(
                kind=SemanticKind.unknown,
                confidence=0.1,
                reasoning=f"LLM failure: {response['error']}",
                detection_path="llm_fallback"
            )
            
        try:
            kind_str = response.get("kind", "unknown").lower().replace("-", "_")
            reasoning = response.get("reasoning", "LLM inference")
            
            # Map string back to SemanticKind enum safely
            try:
                kind_enum = SemanticKind(kind_str)
            except ValueError:
                kind_enum = SemanticKind.unknown
                
            return SemanticLabel(
                kind=kind_enum,
                confidence=0.9, # Assuming high confidence from LLM
                reasoning=reasoning,
                detection_path="llm_inference"
            )
        except Exception as e:
            return SemanticLabel(
                kind=SemanticKind.unknown,
                confidence=0.1,
                reasoning=f"JSON parsing error: {e}",
                detection_path="llm_error"
            )
