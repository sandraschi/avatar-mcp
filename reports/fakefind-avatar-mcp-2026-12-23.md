# FakeFind Audit: avatar-mcp
**Date**: 2026-12-23 (main at 7461c87). Read-only audit, nothing fixed.

## Summary
- Total issues: 15
- CRITICAL: 5, HIGH: 3, MEDIUM: 3, LOW: 4
- Files affected: 13
- Not audited line by line: pipeline.tsx, workflow.tsx, digital-human.tsx, tools.tsx, status.tsx, Logging.tsx, help.tsx, and the 18 portmanteau tools behind them.

## Findings

### CRITICAL: web_sota/src/pages/vrchat.tsx (whole page)
**What**: Shows Heartbeat "Active / Last seen: Just now", Latency 12ms, 128 parameters, 8/32 expressions, a green OSC:9000 -> 9001 badge and a "Live OSC Monitor" log.
**Actually**: No fetch at all. Every value is a literal. The log is five fixed lines dated 2026-02-15. The four Expression Macro buttons (lines 102-117) have no onClick.

### CRITICAL: web_sota/src/pages/unity.tsx (whole page)
**What**: "LINK ESTABLISHED" badge, "Virtual Viewport Active", plugin v1.2.0-SOTA, PhysX 5.0.
**Actually**: `useState(true)` at line 8, marked [MOCK] in the source. No fetch. Capture Frame, Focus Window, Launch Virtual Environment and Terminate Instance (lines 31-69) have no onClick.

### CRITICAL: web_sota/src/pages/loops.tsx:26-30
**What**: EXECUTE LOOP shows RUNNING... with a spinner for three seconds.
**Actually**: `setTimeout(() => setActiveLoop(null), 3000)`. Nothing is called. "3 Agents Sampling" (line 49) and "Stability Index: 0.98" (line 112) are literals. The loop list itself is a hardcoded dict in src/avatarmcp/http_server.py:336-363.

### CRITICAL: web_sota/src/pages/intelligence.tsx + src/avatarmcp/http_server.py:366-387
**What**: Status of OpenFang, Avatar-MCP connectors and BlackFang agents, plus an "Intelligence Matrix".
**Actually**: The endpoint returns constants: latency 12, 16 portmanteaus (the repo has 18 tool files), 3 connected agents. The page adds its own literals: "4 ACTIVE" landfalls, "SOTA HIGH", watchdog "12ms", "HAWK-MODE ACTIVE", a bar fixed at 85%.

### CRITICAL: src/avatarmcp/handlers/speech_handler.py:364-379 and 426-433
**What**: Speech recognition and text to speech.
**Actually**: Recognition returns the text "This is a placeholder for recognized speech." with confidence 0.9. speak() sleeps 0.5 s and generates one second of silence. The web Audio page does not depend on this (it uses the browser voice on the Avatar page).

### HIGH: web_sota/src/pages/registry.tsx:91-102
**What**: Edit, Export and Set as Active buttons on every avatar card.
**Actually**: None has an onClick.

### HIGH: web_sota/src/pages/dashboard.tsx
**What**: "Neural Load ... NVIDIA RTX 4090 Utilization" (line 82), "FastMCP 2.14.3 SOTA / VERIFIED" (144-146), "STABLE" bridge badge (153), version "v2026.2.17.SOTA" (53), "Live Telemetry Feed" (118).
**Actually**: system_load_pct is a hardcoded 0 marked "Placeholder" in src/avatarmcp/api/v1/endpoints/proxy.py:44. The version, protocol and badges are literals (the repo targets FastMCP 3.4+). The telemetry panel is a permanent "Awaiting Robotic Sync".

### HIGH: src/avatarmcp/chat_tools/web_search_tool.py:64-85 and knowledge_base_tool.py:77-102
**What**: Web search and knowledge base lookup for the chatbot.
**Actually**: Both sleep, then return generated mock results. Not traced whether anything reachable calls them.

### MEDIUM: web_sota/src/pages/animation.tsx:22-35, 55, 71
**What**: Clip library.
**Actually**: Starts from MOCK_CLIPS and keeps them silently if the backend call fails, so a dead backend looks like a working library.

### MEDIUM: src/avatarmcp/avatar_controls/export.py:104-115
**What**: Export.
**Actually**: Returns a "simulated export" when blender-mcp is unreachable. It says so in the result, so it is labelled, but no file is written.

### MEDIUM: src/avatarmcp/avatar_controls/bone_control.py:78, morph_control.py:107, chat_tools/bone_control_tool.py:62, export_tool.py:68, morph_control_tool.py:68
**What**: Bone, morph and export logic.
**Actually**: "TODO: Implement actual ..." comments. The web control path works through web_state (verified live on 2026-12-22); these older modules were not traced.

### LOW
- apps.tsx:16 "Fleet Sync Active" and :32 "More apps arriving soon..."
- intelligence.tsx:47 "SOTA Synchronized", :81 "Secure Bridge Active"
- loops.tsx:115 "BlackFang Compatible", :128 "Define New Loop" card that is not clickable
- handlers/chatbot_handler.py:221-307 simulated wake word, listening and reply

## Fixed Items
- none (read-only audit)

## Remaining Items (not fixed)
- everything above (reason: audit only, fixes need approval)
