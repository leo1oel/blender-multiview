set -e

# Define seeds and room types to iterate over
SEEDS=(0)

SCENE_ROOM_TYPES=("DiningRoom" "Bedroom" "Kitchen" "LivingRoom" "Bathroom")
TERRAIN_SETTINGS="False"

# Quality mode: "fast" for quick testing, "realistic" for better results
# fast: ~2-5 min per scene, lower quality
# realistic: ~10-20 min per scene, higher quality with better constraint satisfaction
QUALITY_MODE="${QUALITY_MODE:-realistic}"

# Select config based on quality mode
if [ "$QUALITY_MODE" = "fast" ]; then
    SOLVE_CONFIG="fast_solve.gin"
    echo "Using FAST mode - quicker generation but may have placement issues"
else
    SOLVE_CONFIG="realistic_solve.gin"
    echo "Using REALISTIC mode - slower but better constraint satisfaction"
fi

# Generate visual data
for i in "${!SEEDS[@]}"; do
    SEED=${SEEDS[$i]}

    for j in "${!SCENE_ROOM_TYPES[@]}"; do
        ROOM=${SCENE_ROOM_TYPES[$j]}
        TERRAIN=${TERRAIN_SETTINGS}
        SCENE_OUTPUT_FOLDER="outputs/indoors/${ROOM}_${SEED}"

        echo "------------------------------------------------"
        echo "Running seed=$SEED room=$ROOM (mode=$QUALITY_MODE)"
        echo "------------------------------------------------"

        python -m infinigen_examples.generate_indoors \
            --seed "$SEED" \
            --task coarse \
            --output_folder "$SCENE_OUTPUT_FOLDER" \
            -g "$SOLVE_CONFIG" singleroom.gin \
            -p compose_indoors.terrain_enabled=$TERRAIN \
               restrict_solving.restrict_parent_rooms="[\"$ROOM\"]"
    done
done