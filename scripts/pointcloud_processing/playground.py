import open3d as o3d
import numpy as np
import matplotlib.pyplot as plt
from scripts.pointcloud_processing.region_growing import RegionGrowing
from scripts.pointcloud_processing.utils import read_laz_file, visualize, write_pcd

target_dir = "data/2025_0709_千枚小屋/千枚小屋下柵外/"
downsample_size = 0.005 # (meters)

pcd, offsets = read_laz_file(f"{target_dir}/georeferenced_model.laz")
pcd = pcd.voxel_down_sample(voxel_size=downsample_size)
pcd = pcd.select_by_index(pcd.remove_statistical_outlier(nb_neighbors=20, std_ratio=2.0)[1])

# save as .ply
write_pcd(pcd, offsets, f"{target_dir}/georeferenced_model.ply")
visualize(pcd)

# Region Growing
rg = RegionGrowing()
rg.SetDataThresholds(pcd, t_a=45.0, t_d = 0.01)
rg.RGKnn()

labels = rg.ReLabeles()
max_label = len(rg.Clusters)
print(f"point cloud has {max_label} clusters")
colors = plt.get_cmap("jet")(labels / (max_label if max_label > 0 else 1))
colors[labels < 1] = 1         # set to white for small clusters (label - 0 )
pcd.colors = o3d.utility.Vector3dVector(colors[:, :3])
visualize(pcd)
## Save the clustered point cloud
o3d.io.write_point_cloud(f"{target_dir}/georeferenced_model_clustered.ply", pcd)

# Separate labels and save as .ply files
for label in range(max_label):
    cluster_points = np.asarray(pcd.points)[labels == label]
    if len(cluster_points) < rg.minCluster:
        continue  # Skip small clusters
    cluster_pcd = o3d.geometry.PointCloud()
    cluster_pcd.points = o3d.utility.Vector3dVector(cluster_points)
    cluster_pcd.colors = o3d.utility.Vector3dVector(np.asarray(pcd.colors)[labels == label])
    o3d.io.write_point_cloud(f"{target_dir}/labels/cluster_{label}.ply", cluster_pcd)