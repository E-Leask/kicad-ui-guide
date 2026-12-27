#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN_DST="${HOME}/.gemini/config/plugins/kicad-guide"

mkdir -p "${PLUGIN_DST}/skills/kicad-guide"
cp "${REPO_DIR}/antigravity-plugin/plugin.json" "${PLUGIN_DST}/plugin.json"
cp "${REPO_DIR}/antigravity-plugin/skills/kicad-guide/SKILL.md" "${PLUGIN_DST}/skills/kicad-guide/SKILL.md"

cat > "${PLUGIN_DST}/mcp_config.json" <<EOF
{
  "mcpServers": {
    "kicad": {
      "command": "/usr/bin/python3",
      "args": ["-m", "kicad_ui_guide.mcp_server"],
      "env": {
        "PYTHONPATH": "${REPO_DIR}",
        "DISPLAY": "${DISPLAY:-:0}"
      }
    }
  }
}
EOF

echo "Installed Antigravity CLI plugin to: ${PLUGIN_DST}"
echo "Run 'agy plugin list' or '/mcp' inside agy to verify."
