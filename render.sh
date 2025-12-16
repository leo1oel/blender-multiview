# Exit immediately on error
set -e

# Define seeds and room types to iterate over
SEEDS=(0)

SCENE_ROOM_TYPES=("DiningRoom" "Bedroom" "Kitchen" "LivingRoom" "Bathroom")
VIEW_ROOM_TYPES=("dining-room" "bedroom" "kitchen" "living-room" "bathroom")

TERRAIN_SETTINGS="False"

# ============================================================
# Step 1: 渲染场景概览图（前后左右 + 俯视）
# ============================================================
echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║       Step 1: 渲染场景概览图                      ║"
echo "╚══════════════════════════════════════════════════╝"

for i in "${!SEEDS[@]}"; do
    SEED=${SEEDS[$i]}
    for j in "${!SCENE_ROOM_TYPES[@]}"; do
        ROOM=${SCENE_ROOM_TYPES[$j]}
        SCENE_OUTPUT_FOLDER="outputs/indoors/${ROOM}_${SEED}"
        OVERVIEW_OUTPUT_FOLDER="scene_overview_outputs/${ROOM}/${ROOM}_${SEED}"

        echo "================================================"
        echo "📷 渲染场景概览: seed=$SEED room=$ROOM"
        echo "================================================"

        python scene_overview_generation.py \
            --config scene_overview_config.json \
            --output_dir "$OVERVIEW_OUTPUT_FOLDER" \
            --room_type "${VIEW_ROOM_TYPES[$j]}" \
            --scene_path "$SCENE_OUTPUT_FOLDER/scene.blend"
    done
done

# ============================================================
# Step 2: 渲染物体视角图像
# ============================================================
echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║       Step 2: 渲染物体相关视角                    ║"
echo "╚══════════════════════════════════════════════════╝"

for i in "${!SEEDS[@]}"; do
    SEED=${SEEDS[$i]}
    for j in "${!SCENE_ROOM_TYPES[@]}"; do
        ROOM=${SCENE_ROOM_TYPES[$j]}
        TERRAIN=${TERRAIN_SETTINGS}
        SCENE_OUTPUT_FOLDER="outputs/indoors/${ROOM}_${SEED}"
        OBJECT_CENTRIC_VIEW_OUTPUT_FOLDER="object_centric_view_frame_outputs/${ROOM}/${ROOM}_${SEED}"
        VIEW_CENTRIC_VIEW_OUTPUT_FOLDER="view_centric_view_frame_outputs/${ROOM}/${ROOM}_${SEED}"

        echo "================================================"
        echo "📷 渲染物体视角: seed=$SEED room=$ROOM"
        echo "================================================"

        # Object-centric: 从外部多距离、多方向看向物体 + 从物体视角看四周
        python object_centric_view_frame_generation.py \
            --config object_centric_view_frame_generation_config.json \
            --output_dir "$OBJECT_CENTRIC_VIEW_OUTPUT_FOLDER" \
            --room_type "${VIEW_ROOM_TYPES[$j]}" \
            --scene_path "$SCENE_OUTPUT_FOLDER/scene.blend"

        # View-centric: 从某位置原地转动拍摄
        python view_centric_view_frame_generation.py \
            --config view_centric_view_frame_generation_config.json \
            --output_dir "$VIEW_CENTRIC_VIEW_OUTPUT_FOLDER" \
            --room_type "${VIEW_ROOM_TYPES[$j]}" \
            --scene_path "$SCENE_OUTPUT_FOLDER/scene.blend"
    done
done

echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║       ✅ 渲染完成！                               ║"
echo "╚══════════════════════════════════════════════════╝"
echo ""
echo "输出目录:"
echo "  - scene_overview_outputs/          场景概览图（前后左右+俯视）"
echo "  - object_centric_view_frame_outputs/  物体中心视角"
echo "  - view_centric_view_frame_outputs/    视点中心视角"
