#!/usr/bin/env bash
# Instalador de Spider en un solo paso (Mac y Linux). No necesita git.
# Uso:  curl -fsSL https://raw.githubusercontent.com/RubenVisol/spider-business/main/instalar.sh | bash
set -uo pipefail

VERSION_GRAPHIFY="0.9.129"   # versión probada; Spider usa piezas internas de Graphify
REPO="RubenVisol/spider-business"
RAMA="main"

fallo() {
  echo ""
  echo "❌ $1"
  [ -n "${2:-}" ] && echo "   Qué puedes hacer: $2"
  echo "   Si no lo consigues, escribe a @rubenvisol con una captura de esta ventana."
  exit 1
}

echo "🕷  Instalando Spider…"

# 0) Sistema
case "$(uname -s)" in
  Darwin|Linux) ;;
  *) fallo "Este instalador es para Mac y Linux." "En Windows, instala WSL (Linux dentro de Windows) o pide ayuda." ;;
esac
command -v curl >/dev/null 2>&1 || fallo "Falta la orden curl." "Instálala y vuelve a intentarlo."

# 1) Descargar Spider (sin git)
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -z "$AQUI" ] || [ ! -f "$AQUI/skill/spider/SKILL.md" ]; then
  TMP="$(mktemp -d)"
  echo "· Descargando Spider…"
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/$RAMA.tar.gz" -o "$TMP/spider.tar.gz" \
    || fallo "No he podido descargar Spider." "Comprueba tu conexión a internet. Si funciona, puede que Spider no esté disponible en este momento: prueba dentro de un rato."
  tar xzf "$TMP/spider.tar.gz" -C "$TMP" || fallo "El archivo descargado está dañado." "Vuelve a ejecutar el instalador."
  AQUI="$(find "$TMP" -maxdepth 1 -type d -name 'spider-business-*' | head -1)"
  [ -f "$AQUI/skill/spider/SKILL.md" ] || fallo "La descarga no contiene Spider."
fi

# 2) uv (gestor de Python) y Graphify con versión fija
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "· Instalando uv (gestor de Python, de Astral)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh >/tmp/spider-uv.log 2>&1 \
    || fallo "No he podido instalar uv." "Mira el detalle en /tmp/spider-uv.log."
  export PATH="$HOME/.local/bin:$PATH"
fi
YA="$(uv tool list 2>/dev/null | awk '/^graphifyy /{print $2}' | tr -d v)"
if [ -n "$YA" ] && [ "$YA" != "$VERSION_GRAPHIFY" ] && [ "${SPIDER_FORZAR:-0}" != "1" ]; then
  echo "⚠  Ya tienes Graphify $YA. Spider está probado con la $VERSION_GRAPHIFY y no voy a cambiar tu versión sin permiso."
  echo "   Si quieres usar la versión probada, vuelve a ejecutar el instalador con SPIDER_FORZAR=1 delante."
  VERSION_GRAPHIFY="$YA"
fi
echo "· Instalando el motor Graphify $VERSION_GRAPHIFY (puede tardar un par de minutos la primera vez)…"
uv tool install --force "graphifyy==$VERSION_GRAPHIFY" --with openpyxl --with python-docx --with pypdf --with openai --with tiktoken \
  >/tmp/spider-graphify.log 2>&1 || fallo "No he podido instalar Graphify." "Mira el detalle en /tmp/spider-graphify.log."
uv tool update-shell >/dev/null 2>&1 || true
PY="$(uv tool dir)/graphifyy/bin/python"
[ -x "$PY" ] || fallo "No encuentro el Python de Graphify." "Vuelve a ejecutar el instalador."

# 3) La skill de Spider para Claude Code (no tocamos tu CLAUDE.md global)
mkdir -p "$HOME/.claude/skills"
rm -rf "$HOME/.claude/skills/spider"
cp -R "$AQUI/skill/spider" "$HOME/.claude/skills/spider" || fallo "No he podido copiar la skill."

# 4) La orden `spider`
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/spider" <<EOS
#!/usr/bin/env bash
exec "$PY" "$HOME/.claude/skills/spider/scripts/spider.py" "\$@"
EOS
chmod +x "$HOME/.local/bin/spider"

# 5) Negocio de ejemplo en una carpeta visible
if [ ! -d "$HOME/Spider-ejemplo" ]; then
  cp -R "$AQUI/ejemplo-negocio" "$HOME/Spider-ejemplo" 2>/dev/null || true
fi

# 6) Comprobación final
echo ""
"$HOME/.local/bin/spider" diagnostico "$HOME/Spider-ejemplo" || fallo "La comprobación final ha fallado."
echo ""
echo "✅ Spider instalado."
if ! command -v claude >/dev/null 2>&1; then
  echo "⚠  No encuentro Claude Code en este ordenador. Spider funciona dentro de Claude Code:"
  echo "   instálalo desde https://claude.com/claude-code y vuelve aquí."
fi
echo "   Para probarlo con datos de ejemplo:  cd ~/Spider-ejemplo && claude \"/spider\""
echo "   Para tu negocio: abre Claude Code en la carpeta de tu negocio y escribe /spider"
echo "   (Si la orden 'spider' no se encuentra, cierra y vuelve a abrir la Terminal.)"
