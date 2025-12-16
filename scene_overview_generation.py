# === 场景概览图生成脚本 ===
# 从场景的前后左右和俯视角度渲染整个场景
import argparse
import csv
import json
import math
import os

import bpy
from mathutils import Matrix, Vector

# === 默认配置 ===
default_config = {
    "samples": 128,
    "resolution_x": 1920,
    "resolution_y": 1080,
    "camera_height": 1.6,  # 侧视图相机高度（人眼高度）
    "cam_offset_factor": 0.15,  # 相机退后比例（相对于房间对角线）
    "top_view_height_factor": 1.5,  # 俯视图高度 = 场景高度 * factor
    "hide_ceiling": True,  # 俯视图时隐藏天花板
    "alpha_walls": 1.0,  # 墙壁透明度 (1.0=不透明, 0.0=完全透明)
    "fov_deg": 100,  # 广角视野角度（度）
    "normal_fov_deg": 60,  # 普通视野角度（度）
    "top_fov_deg": 90,  # 俯视图视野角度（度）
    "render_device": "GPU",  # "CPU" 或 "GPU"
}


def get_scene_bounds(exclude_keywords=None, include_keywords=None):
    """获取场景中网格对象的边界框

    Args:
        exclude_keywords: 排除包含这些关键词的对象
        include_keywords: 只包含这些关键词的对象（如果指定）
    """
    if exclude_keywords is None:
        exclude_keywords = []
    if include_keywords is None:
        include_keywords = []

    min_coords = Vector((float("inf"), float("inf"), float("inf")))
    max_coords = Vector((float("-inf"), float("-inf"), float("-inf")))

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        # 排除指定关键词的对象
        if any(kw.lower() in obj.name.lower() for kw in exclude_keywords):
            continue
        # 如果指定了 include_keywords，只包含匹配的对象
        if include_keywords and not any(
            kw.lower() in obj.name.lower() for kw in include_keywords
        ):
            continue
        # 获取世界坐标系下的边界框
        for corner in obj.bound_box:
            world_corner = obj.matrix_world @ Vector(corner)
            min_coords.x = min(min_coords.x, world_corner.x)
            min_coords.y = min(min_coords.y, world_corner.y)
            min_coords.z = min(min_coords.z, world_corner.z)
            max_coords.x = max(max_coords.x, world_corner.x)
            max_coords.y = max(max_coords.y, world_corner.y)
            max_coords.z = max(max_coords.z, world_corner.z)

    center = (min_coords + max_coords) / 2
    size = max_coords - min_coords
    diagonal = size.length

    return center, size, diagonal


def get_room_bounds(room_type):
    """获取指定房间类型的边界框

    Args:
        room_type: 房间类型关键词，如 "dining-room", "bedroom" 等
    """
    # 房间相关的对象通常包含房间名称
    room_keywords = [room_type, room_type.replace("-", "_"), room_type.replace("-", "")]

    return get_scene_bounds(
        exclude_keywords=["ceiling", "exterior"], include_keywords=room_keywords
    )


def hide_ceiling_objects(hide=True):
    """让天花板对相机不可见，但仍影响光照

    Args:
        hide: True = 对相机不可见（但仍影响光照）
              False = 恢复正常可见
    """
    ceiling_keywords = ["ceiling", "exterior"]
    affected_objects = []

    for obj in bpy.data.objects:
        if any(kw.lower() in obj.name.lower() for kw in ceiling_keywords):
            # 使用 Cycles 可见性属性
            # visible_camera=False: 对相机不可见
            # 其他保持 True: 仍然影响光照、阴影等
            obj.visible_camera = not hide
            # 保持光照影响
            obj.visible_diffuse = True
            obj.visible_glossy = True
            obj.visible_transmission = True
            obj.visible_volume_scatter = True
            obj.visible_shadow = True

            if hide:
                affected_objects.append(obj.name)

    if hide and affected_objects:
        print(f"🙈 天花板对相机不可见（仍影响光照）: {len(affected_objects)} 个对象")
    elif not hide and affected_objects:
        print("👁️ 恢复天花板可见")

    return affected_objects


def set_wall_alpha(alpha=1.0):
    """设置墙壁透明度"""
    wall_keywords = ["wall", "floor"]
    modified_count = 0

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if not any(kw.lower() in obj.name.lower() for kw in wall_keywords):
            continue

        for mat in obj.data.materials:
            if mat is None or mat.node_tree is None:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    node.inputs["Alpha"].default_value = alpha
                    modified_count += 1

    if modified_count > 0 and alpha < 1.0:
        print(f"🔍 设置了 {modified_count} 个材质的透明度为 {alpha}")


def find_camera_distance_for_full_view(
    camera, target_points, initial_distance, max_iterations=50
):
    """迭代调整相机距离，确保所有目标点都在视野内

    类似 Infinigen 的实现，通过迭代找到合适的距离
    注意：这是一个简化版本，目前未被调用
    """
    import numpy as np

    # 从初始距离开始，逐步增加
    for factor in np.linspace(1.0, 3.0, max_iterations):
        distance = initial_distance * factor

        # 检查所有点是否在视野内
        bpy.context.view_layer.update()

        all_in_view = True
        for pt in target_points:
            # 将点转换到相机空间
            pt_cam = camera.matrix_world.inverted() @ Vector(pt)

            # 检查是否在相机前方（z < 0 表示在相机前方）
            if pt_cam.z > 0:  # 在相机后面
                all_in_view = False
                break

        if all_in_view:
            return distance

    return initial_distance * 3.0  # 如果迭代失败，返回较大距离


def look_at_matrix(camera_pos, target_pos, global_up=Vector((0, 0, 1))):
    """生成相机朝向目标的变换矩阵"""
    forward = (target_pos - camera_pos).normalized()
    if abs(forward.dot(global_up)) > 0.999:
        global_up = Vector((0, 1, 0))
    right = forward.cross(global_up).normalized()
    up = right.cross(forward).normalized()
    rot = Matrix((right, up, -forward)).transposed()
    return Matrix.Translation(camera_pos) @ rot.to_4x4()


def clear_camera_and_data(name):
    """清理相机对象和数据"""
    obj = bpy.data.objects.get(name)
    if obj:
        if obj.type == "CAMERA":
            cam_data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if cam_data.users == 0:
                bpy.data.cameras.remove(cam_data)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)


def create_camera(name, fov_deg=90):
    """创建新相机

    Args:
        name: 相机名称
        fov_deg: 视野角度（度），默认 90 度（广角）
    """
    cam_data = bpy.data.cameras.new(name)
    # 设置视野角度（FOV）
    cam_data.angle = math.radians(fov_deg)
    cam_obj = bpy.data.objects.new(name, cam_data)
    bpy.context.collection.objects.link(cam_obj)
    return cam_obj


def setup_render_device(device="CPU"):
    """设置渲染设备 (CPU 或 GPU)

    Args:
        device: "CPU" 或 "GPU"
    """
    bpy.context.scene.render.engine = "CYCLES"

    if device.upper() == "GPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences

            for compute_type in ["METAL", "CUDA", "OPTIX", "HIP", "ONEAPI"]:
                try:
                    prefs.compute_device_type = compute_type
                    prefs.get_devices()

                    for device_entry in prefs.devices:
                        if device_entry.type != "CPU":
                            device_entry.use = True
                            print(
                                f"✅ 启用 GPU 设备: {device_entry.name} ({compute_type})"
                            )

                    bpy.context.scene.cycles.device = "GPU"
                    print(f"🚀 使用 GPU 渲染 ({compute_type})")
                    return
                except Exception:
                    continue

            print("⚠️ 无法启用 GPU，回退到 CPU 渲染")
            bpy.context.scene.cycles.device = "CPU"

        except Exception as e:
            print(f"⚠️ GPU 设置失败: {e}，使用 CPU 渲染")
            bpy.context.scene.cycles.device = "CPU"
    else:
        bpy.context.scene.cycles.device = "CPU"
        print("🖥️ 使用 CPU 渲染")


def render_scene_overview(scene_path, output_dir, room_type, config):
    """渲染场景的前后左右和俯视图

    Args:
        scene_path: .blend 文件路径
        output_dir: 输出目录
        room_type: 目标房间类型（如 "dining-room"），用于聚焦渲染
        config: 配置字典
    """
    bpy.ops.wm.open_mainfile(filepath=scene_path)

    os.makedirs(output_dir, exist_ok=True)

    # 获取目标房间的边界（不删除其他房间，只是相机放在目标房间中）
    if room_type:
        print(f"\n🏠 目标房间: {room_type}")
        center, size, diagonal = get_room_bounds(room_type)
    else:
        # 获取整个场景的边界
        center, size, diagonal = get_scene_bounds()

    print(f"📐 渲染区域中心: {center}")
    print(f"📐 渲染区域尺寸: {size}")
    print(f"📐 渲染区域对角线: {diagonal:.2f}")

    # 相机高度（模拟人眼高度，约 1.6 米）
    camera_height = config.get("camera_height", 1.6)

    # 相机退后距离（类似 view_centric，根据房间大小计算）
    # 退后房间对角线的一定比例，这样能看到更多内容
    cam_offset_factor = config.get("cam_offset_factor", 0.15)
    cam_offset = diagonal * cam_offset_factor

    # 8 个方向（每 45 度）
    # 相机位置 = 房间中心 - 看向方向 * offset（向后退）
    directions_8 = [
        ("north", Vector((0, 1, 0))),  # 0°
        ("northeast", Vector((1, 1, 0)).normalized()),  # 45°
        ("east", Vector((1, 0, 0))),  # 90°
        ("southeast", Vector((1, -1, 0)).normalized()),  # 135°
        ("south", Vector((0, -1, 0))),  # 180°
        ("southwest", Vector((-1, -1, 0)).normalized()),  # 225°
        ("west", Vector((-1, 0, 0))),  # 270°
        ("northwest", Vector((-1, 1, 0)).normalized()),  # 315°
    ]

    # 两种 FOV 模式
    fov_modes = [
        ("wide", config.get("fov_deg", 100)),  # 广角
        ("normal", config.get("normal_fov_deg", 60)),  # 普通视角
    ]

    log_entry = []

    # 清理可能存在的旧相机
    for cam_name in ["overview_cam", "camera_0", "camera_1", "camrig.0"]:
        clear_camera_and_data(cam_name)

    # === 渲染侧视图（8 方向 x 2 FOV 模式）===
    for dir_name, direction in directions_8:
        for fov_mode, fov_value in fov_modes:
            # 相机位置：房间中心向后退一点（沿着看向方向的反方向）
            cam_pos = Vector(
                (
                    center.x - direction.x * cam_offset,
                    center.y - direction.y * cam_offset,
                    camera_height,
                )
            )

            # 看向远处（沿着方向）
            look_target = cam_pos + direction.normalized() * 10.0

            view_name = f"{dir_name}_{fov_mode}"
            print(f"\n📷 渲染 {view_name} 视图 (FOV={fov_value}°)")
            print(f"   相机位置: {cam_pos}")
            print(f"   看向方向: {direction}")

            # 创建相机
            cam = create_camera("overview_cam", fov_deg=fov_value)
            cam.matrix_world = look_at_matrix(cam_pos, look_target)
            cam.scale = Vector((1, 1, 1))

            # 设置渲染参数
            bpy.context.scene.camera = cam
            setup_render_device(config.get("render_device", "CPU"))
            bpy.context.scene.cycles.samples = config["samples"]
            bpy.context.scene.cycles.use_denoising = True
            bpy.context.scene.render.resolution_x = config["resolution_x"]
            bpy.context.scene.render.resolution_y = config["resolution_y"]
            bpy.context.scene.render.resolution_percentage = 100
            bpy.context.scene.use_nodes = False
            bpy.context.scene.render.image_settings.file_format = "PNG"
            bpy.context.scene.render.filepath = os.path.join(
                output_dir, f"scene_{view_name}.png"
            )

            try:
                bpy.ops.render.render(write_still=True)
                print(f"✅ {view_name} 视图渲染完成")
            except Exception as e:
                print(f"❌ {view_name} 视图渲染失败: {e}")

            # 记录相机位姿
            cam_rot_quat = cam.matrix_world.to_quaternion()
            log_entry.append(
                {
                    "view": view_name,
                    "fov_mode": fov_mode,
                    "fov_deg": fov_value,
                    "pose": list(cam_pos),
                    "rot": list(cam_rot_quat),
                    "direction": list(direction),
                }
            )

            clear_camera_and_data("overview_cam")

    # === 渲染俯视图 ===
    print("\n📷 渲染俯视图...")

    # 隐藏天花板（避免遮挡俯视图）
    if config.get("hide_ceiling", True):
        hide_ceiling_objects(hide=True)

    # 设置墙壁透明度（可选）
    alpha = config.get("alpha_walls", 1.0)
    if alpha < 1.0:
        set_wall_alpha(alpha)

    # 计算俯视图相机位置
    # 基于房间高度计算，不再加 diagonal，避免相机太远
    top_height = center.z + size.z * config["top_view_height_factor"]
    cam_pos_top = Vector((center.x, center.y, top_height))

    # 俯视图使用更大的 FOV 以覆盖整个房间
    top_fov = config.get("top_fov_deg", 90)
    cam = create_camera("overview_cam", fov_deg=top_fov)
    # 俯视图：相机朝下看
    cam.matrix_world = look_at_matrix(
        cam_pos_top,
        center,
        global_up=Vector((0, 1, 0)),  # 用Y作为"上"方向，避免万向锁
    )
    cam.scale = Vector((1, 1, 1))

    bpy.context.scene.camera = cam
    bpy.context.scene.render.filepath = os.path.join(output_dir, "scene_top.png")

    try:
        bpy.ops.render.render(write_still=True)
        print("✅ 俯视图渲染完成")
    except Exception as e:
        print(f"❌ 俯视图渲染失败: {e}")

    cam_rot_quat = cam.matrix_world.to_quaternion()
    log_entry.append(
        {
            "view": "top",
            "pose": list(cam_pos_top),
            "rot": list(cam_rot_quat),
            "direction": [0, 0, -1],  # 向下看
        }
    )

    clear_camera_and_data("overview_cam")

    # 恢复天花板显示（如果之前隐藏了）
    if config.get("hide_ceiling", True):
        hide_ceiling_objects(hide=False)

    # 恢复墙壁透明度
    if alpha < 1.0:
        set_wall_alpha(1.0)

    # === 保存相机位姿 CSV ===
    csv_path = os.path.join(output_dir, "overview_camera_poses.csv")
    with open(csv_path, mode="w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(
            [
                "view",
                "fov_mode",
                "fov_deg",
                "x",
                "y",
                "z",
                "rot_w",
                "rot_x",
                "rot_y",
                "rot_z",
                "dir_x",
                "dir_y",
                "dir_z",
            ]
        )
        for view in log_entry:
            pose = view["pose"]
            rotation = view["rot"]
            direction = view.get("direction", [0, 0, -1])
            fov_mode = view.get("fov_mode", "")
            fov_deg = view.get("fov_deg", "")
            writer.writerow(
                [view["view"], fov_mode, fov_deg, *pose, *rotation, *direction]
            )

    print(f"\n✅ 场景概览图已保存到: {output_dir}")
    print("   侧视图（8方向 x 2种FOV = 16张）:")
    print("   - scene_north_wide.png / scene_north_normal.png")
    print("   - scene_northeast_wide.png / scene_northeast_normal.png")
    print("   - ... (共8个方向)")
    print("   俯视图:")
    print("   - scene_top.png")


def main():
    parser = argparse.ArgumentParser(description="渲染场景的前后左右和俯视图")
    parser.add_argument("--scene_path", required=True, help="场景 .blend 文件路径")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument(
        "--room_type", default=None, help="目标房间类型（如 dining-room），用于聚焦渲染"
    )
    parser.add_argument("--config", default=None, type=str, help="JSON 配置文件路径")
    args = parser.parse_args()

    my_cwd = os.getcwd()
    scene_path = os.path.join(my_cwd, args.scene_path)
    output_dir = os.path.join(my_cwd, args.output_dir)

    config = default_config.copy()
    if args.config:
        with open(args.config) as f:
            user_config = json.load(f)
        config.update(user_config)

    render_scene_overview(scene_path, output_dir, args.room_type, config)


if __name__ == "__main__":
    main()
