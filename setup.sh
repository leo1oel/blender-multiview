#!/bin/bash
set -e

echo "=========================================="
echo "Blender-Multiview Setup Script"
echo "=========================================="

# 1. Install dependencies with uv
echo "Installing Python dependencies with uv..."
if command -v uv &> /dev/null; then
    uv sync
else
    echo "uv not found, please install it first: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi

# 3. Compile sdf_from_mesh.so (required for enable_ocmesh_room)
echo "Compiling sdf_from_mesh.so..."
SDF_SRC="infinigen/terrain/source/cpu/sdf_from_mesh/sdf_from_mesh.cpp"
SDF_OUT="infinigen/terrain/lib/cpu/sdf_from_mesh/sdf_from_mesh.so"

mkdir -p "$(dirname "$SDF_OUT")"

if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    if ! brew list libomp &>/dev/null; then
        echo "Installing libomp via Homebrew..."
        brew install libomp
    fi
    clang++ -shared -fPIC -O3 -Xpreprocessor -fopenmp \
        -I/opt/homebrew/opt/libomp/include \
        -L/opt/homebrew/opt/libomp/lib -lomp \
        -I./infinigen/terrain/source \
        -o "$SDF_OUT" "$SDF_SRC"
else
    # Linux
    g++ -shared -fPIC -O3 -fopenmp \
        -I./infinigen/terrain/source \
        -o "$SDF_OUT" "$SDF_SRC"
fi

if [ -f "$SDF_OUT" ]; then
    echo "✅ sdf_from_mesh.so compiled successfully!"
else
    echo "❌ Failed to compile sdf_from_mesh.so"
    echo "   You can disable it by setting: compose_indoors.enable_ocmesh_room = False"
fi

echo ""
echo "=========================================="
echo "✅ Setup complete!"
echo "=========================================="
echo ""
echo "To generate scenes, run:"
echo "  uv run bash scene_generation.sh"
echo "  # or: source .venv/bin/activate && bash scene_generation.sh"
echo ""
echo "To render images, run:"
echo "  uv run bash render.sh"
