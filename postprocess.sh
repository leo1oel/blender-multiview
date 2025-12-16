# Exit immediately on error
set -e

SCENE_ROOM_TYPES=("DiningRoom" "Bedroom" "Kitchen" "LivingRoom" "Bathroom")

# ============================================================
# Step 2: 生成物体可见性列表
# ============================================================
echo "================================================"
echo "Generating object visibility lists..."
echo "================================================"

for i in "${!SCENE_ROOM_TYPES[@]}"; do
    python -m generate_object_list \
        --input_dir "view_centric_view_frame_outputs" \
        --room_dir "${SCENE_ROOM_TYPES[$i]}"

    python -m generate_object_list \
        --input_dir "object_centric_view_frame_outputs" \
        --room_dir "${SCENE_ROOM_TYPES[$i]}"
done

# ============================================================
# Step 3: 清理视觉数据
# ============================================================
echo "================================================"
echo "Cleaning visual data..."
echo "================================================"

python clean_visual_data.py \
    --dir_path object_centric_view_frame_outputs

python clean_visual_data.py \
    --dir_path view_centric_view_frame_outputs

echo "✅ 后处理完成！"

