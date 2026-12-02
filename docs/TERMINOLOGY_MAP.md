# Terminology Mapping (Internal Reference)

## Project Identity
- OLD: "Reverse THIS!" / "Reverse-This" → NEW: "Binary Analysis Workbench" / "BAW"
- OLD: "reverse-this" (repo) → KEEP: "reverse-this" (repo name unchanged)
- OLD: "reverse-this" (owner pointer dir) → KEEP: `%LOCALAPPDATA%\ReverseThis` (path unchanged)

## Core Terminology
- "reverse engineering" / "reverse-engineering" → "binary analysis" / "binary-analysis"
- "reverse-engineering add-on" → "binary analysis add-on"
- "reverse-engineering layer" → "binary analysis layer"
- "RE workbench" / "RE/modding workbench" → "binary analysis workbench"
- "RE/modding" → "binary analysis"
- "modding workbench" → "analysis workbench"

## Tool/Feature Names (KEEP - these are tool names)
- "re-triage" → KEEP (tool name)
- "REA" → KEEP (tool name, stands for "Runtime Engine Analysis" now)
- "rea" → KEEP (shim name)
- "re-triage" → KEEP (shim name)

## Phrasing Replacements
- "reverse engineering and modding workbench" → "binary analysis and inspection workbench"
- "reverse engineering bench" → "binary analysis bench"
- "REA first, Craft Anything" → "REA first, Craft Anything" (KEEP)
- "Agent-driven static/runtime analysis (REA)" → "Agent-driven static/runtime analysis (REA)" (KEEP)
- "REA MCP" → "REA MCP" (KEEP)

## GitHub/Release
- Release asset: "Reverse-This-{version}.zip" → "Binary-Analysis-Workbench-{version}.zip"
- GitHub repo: "SenjuWoo/reverse-this" → KEEP (cannot change)
- Workflow names: "Publish release" → KEEP (generic)

## Companion Contracts (MUST UPDATE - these are checked by check_companions.py)
- Bundle catalog entry "reverse-this" → KEEP (component ID)
- Bundle asset template "Reverse-This-{version}.zip" → "Binary-Analysis-Workbench-{version}.zip"
- Bundle README mention "Reverse THIS!" → "Binary Analysis Workbench"
- Skyrim Forge README mention "Reverse THIS!" → "Binary Analysis Workbench"