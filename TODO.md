# avatar-mcp — TODO

## In progress
- [x] three.js VRM viewer in webapp (Viewer page, @pixiv/three-vrm)
- [x] VRM serving endpoint (GET /api/v1/avatars/files, /api/v1/avatars/files/{id})
- [x] VRM depot at ~/.avatarmcp/models/ (shared with resonite-mcp, vrchat-mcp)

## Next
- [ ] WebSocket stream for real-time blendshape mirroring from learnbot-mcp emotion tags
- [ ] Lip-sync: Gemini TTS phonemes → VRM mouth blendshapes
- [ ] Viewport streaming: Unity render → WebRTC to browser
- [ ] VRoid Hub integration for model discovery
