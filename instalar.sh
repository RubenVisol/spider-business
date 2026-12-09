#!/usr/bin/env bash
# Instalador de Spider en un solo paso (Mac y Linux).
# Uso:  curl -fsSL https://raw.githubusercontent.com/RubenVisol/spider-negocio/main/instalar.sh | bash
set -euo pipefail
echo "🕷  Instalando Spider…"
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo "")"
if [ -z "$AQUI" ] || [ ! -f "$AQUI/skill/spider/SKILL.md" ]; then
  TMP="$(mktemp -d)"; git clone --depth 1 https://github.com/RubenVisol/spider-negocio "$TMP/spider" >/dev/null 2>&1
  AQUI="$TMP/spider"
fi

# 1) Graphify (el motor) con lector de Excel
if ! command -v uv >/dev/null 2>&1; then
  echo "· Instalando uv (gestor de Python)…"; curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "· Instalando el motor Graphify…"
uv tool install --force graphifyy --with openpyxl --with python-docx --with pypdf --with markdownify --with openai --with tiktoken >/dev/null 2>&1
uv tool update-shell >/dev/null 2>&1 || true
export PATH="$HOME/.local/bin:$PATH"
graphify install >/dev/null 2>&1 || true

# 2) La skill de Spider para Claude Code
mkdir -p "$HOME/.claude/skills"
rm -rf "$HOME/.claude/skills/spider"
cp -R "$AQUI/skill/spider" "$HOME/.claude/skills/spider"

# 3) La orden `spider`, con el mismo Python que Graphify
PY="$(uv tool dir)/graphifyy/bin/python"
[ -x "$PY" ] || PY="$(head -1 "$(command -v graphify)" | sed 's/^#!//')"
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/spider" <<EOS
#!/usr/bin/env bash
exec "$PY" "$HOME/.claude/skills/spider/scripts/spider.py" "\$@"
EOS
chmod +x "$HOME/.local/bin/spider"

echo ""
echo "✅ Listo. Abre Claude Code en la carpeta de tu negocio y escribe:  /spider"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "   (Si 'spider' no se encuentra, cierra y vuelve a abrir la Terminal.)";; esac
