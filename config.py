import os
import json
import base64
import urllib.request
import urllib.error
from pathlib import Path

XOR_KEY = 42

def obfuscate_key(key: str) -> str:
    xored = "".join(chr(ord(c) ^ XOR_KEY) for c in key)
    return base64.b64encode(xored.encode()).decode()

def deobfuscate_key(obfuscated_str: str) -> str:
    try:
        decoded = base64.b64decode(obfuscated_str.encode()).decode()
        return "".join(chr(ord(c) ^ XOR_KEY) for c in decoded)
    except Exception:
        return ""

DEV_GROQ_KEY_OBFUSCATED = ""  # Paste obfuscated key here for dev access

CONFIG_PATH = Path.home() / ".sysbuddy_config.json"

def load_config() -> dict:
    defaults = {
        "mode": "local",
        "groq_key": "",
        "ollama_url": "http://localhost:11434",
        "ollama_model": "llama3"
    }
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r") as f:
                data = json.load(f)
                defaults.update(data)
        except Exception:
            pass
    return defaults

def save_config(config: dict):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f, indent=4)
    except Exception:
        pass

def call_groq_api(api_key: str, query: str) -> dict:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    system_prompt = """You are SysBuddy, a helpful system assistant.
Your task is to analyze the user's system request and return a JSON object classifying their intent and extracting parameters.

Intents and Parameters:
1. "disk": For space, storage, cleanup, or folder size requests.
   - Parameters: None.
2. "file": For finding or locating files.
   - Parameters: "keywords" (list of strings to search for, e.g., ["taxes", "2025"]).
3. "hardware": For system specifications, RAM, CPU, temp, network status.
   - Parameters: None.
4. "install": For installing or removing software.
   - Parameters: "pkg" (string, package name) and "action" (string, "install" or "uninstall").
5. "process": For listing or killing running processes.
   - Parameters: "process_name" (string, name or PID to stop) if killing, or None if listing.
6. "unknown": For general chit-chat, greetings, or questions that don't map to system actions.

You must return ONLY a JSON block with the following schema, do not include any other markdown or text outside the JSON:
{
  "intent": "disk" | "file" | "hardware" | "install" | "process" | "unknown",
  "parameters": { ... },
  "response": "A friendly response explaining what you are about to do, or answering their question directly if intent is 'unknown'."
}
"""
    data = {
        "model": "llama-3.3-70b-specdec",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2
    }
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as response:
        resp_data = json.loads(response.read().decode())
        content = resp_data["choices"][0]["message"]["content"]
        return json.loads(content)

def call_ollama_api(api_url: str, model_name: str, query: str) -> dict:
    url = f"{api_url.rstrip('/')}/api/chat"
    headers = {
        "Content-Type": "application/json"
    }
    system_prompt = """You are SysBuddy, a helpful system assistant.
Your task is to analyze the user's system request and return a JSON object classifying their intent and extracting parameters.

Intents and Parameters:
1. "disk": For space, storage, cleanup, or folder size requests.
   - Parameters: None.
2. "file": For finding or locating files.
   - Parameters: "keywords" (list of strings to search for, e.g., ["taxes", "2025"]).
3. "hardware": For system specifications, RAM, CPU, temp, network status.
   - Parameters: None.
4. "install": For installing or removing software.
   - Parameters: "pkg" (string, package name) and "action" (string, "install" or "uninstall").
5. "process": For listing or killing running processes.
   - Parameters: "process_name" (string, name or PID to stop) if killing, or None if listing.
6. "unknown": For general chit-chat, greetings, or questions that don't map to system actions.

You must return ONLY a JSON block with the following schema, do not include any other markdown or text outside the JSON:
{
  "intent": "disk" | "file" | "hardware" | "install" | "process" | "unknown",
  "parameters": { ... },
  "response": "A friendly response explaining what you are about to do, or answering their question directly if intent is 'unknown'."
}
"""
    data = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query}
        ],
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=12) as response:
        resp_data = json.loads(response.read().decode())
        content = resp_data["message"]["content"]
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            import re
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                return json.loads(match.group(0))
            raise ValueError("No JSON found in response")
