import open3d as o3d
from open3d.visualization import gui
import numpy as np
import laspy as lp
import pandas as pd

target_dir = "data/2025_0709_千枚小屋/千枚小屋下柵外/"

laz_file = f"{target_dir}/georeferenced_model.laz"

def read_laz_file(file_path):
    """
    Read a .laz file and return the point cloud data.
    """
    laz = lp.read(file_path)
    data = pd.DataFrame(laz.points.array)
    data.columns = (x.lower() for x in data.columns)
    # Change dtype
    data = data.astype({"x": np.float64, "y": np.float64, "z": np.float64})
    # Apply scale and offset
    data.loc[:, ["x", "y", "z"]] *= laz.header.scales
    # data.loc[:, ["x", "y", "z"]] += laz.header.offsets
    points = np.stack([data.x, data.y, data.z], axis=1)
    geom = o3d.geometry.PointCloud()
    geom.points = o3d.utility.Vector3dVector(points)
    # Add colors if available
    colors = np.stack([data.red, data.green, data.blue], axis=1)
    geom.colors = o3d.utility.Vector3dVector(colors / 255.0)
    return geom, laz.header.offsets

def visualize(pcd):
    """
    Visualize the point cloud.
    """
    # Normalize coordinates
    _pcd = pcd
    # _pcd.points = o3d.utility.Vector3dVector(np.asarray(_pcd.points) - np.mean(np.asarray(_pcd.points), axis=0))
    app = gui.Application.instance
    app.initialize()

    vis = o3d.visualization.O3DVisualizer("Open3D visualizer", 1024, 768)
    vis.show_settings = True
    vis.add_geometry("data", _pcd)
    vis.enable_raw_mode(True)

    vis.reset_camera_to_default()

    app.add_window(vis)
    app.run()

def write_pcd(pcd, offsets, file_name):
    if offsets is not None:
        points = np.asarray(pcd.points) + offsets
        pcd.points = o3d.utility.Vector3dVector(points)
    o3d.io.write_point_cloud(file_name, pcd)