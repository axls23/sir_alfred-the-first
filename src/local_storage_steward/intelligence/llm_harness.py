import json
import urllib.request
from typing import Any

class LLMHarness:
    """
    A harness for communicating with a local Gemma 4b (efficient4b) model 
    running on vLLM via its OpenAI-compatible API.
    """
    def __init__(self, endpoint: str = "http://localhost:8080/v1/chat/completions", model: str = "gemma-4-E2B-it-Q4_K_M.gguf"):
        self.endpoint = endpoint
        self.model = model

    def prompt_json(self, system_prompt: str, user_prompt: str, max_tokens: int = 1000) -> dict[str, Any]:
        """
        Sends a prompt to the local LLM and attempts to parse the response as JSON.
        """
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode("utf-8"))
                content = result["choices"][0]["message"]["content"]
                return json.loads(content)
        except Exception as e:
            # Fallback in case of failure or timeout
            return {"error": str(e)}

