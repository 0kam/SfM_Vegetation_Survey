import cv2
import numpy as np
from cv2 import aruco
import os
from pathlib import Path
import pandas as pd
import tomllib
import argparse
from glob import glob
from tqdm import tqdm

# Load the predefined dictionary
dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)

def get_marker_centers(image_path):
    # Load the image
    image = cv2.imread(image_path)
    # Convert the image to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # Detect the markers
    parameters = cv2.aruco.DetectorParameters()
    parameters.adaptiveThreshWinSizeMax = 23 # 23
    parameters.adaptiveThreshWinSizeMin = 3
    parameters. minDistanceToBorder = 5
    parameters.polygonalApproxAccuracyRate = 0.05 # 0.05
    parameters.perspectiveRemovePixelPerCell = 8 # 4
    parameters.perspectiveRemoveIgnoredMarginPerCell = 0.4 #0.13
    parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_APRILTAG
    detector = aruco.ArucoDetector(dictionary, parameters)
    corners, ids, _ = detector.detectMarkers(gray)
    corners = np.array(corners)
    if ids is not None:
        ids = ids.flatten()
    return image, corners, ids
    

def get_stake_position(ids, corners, marker_corner_positions, image, image_path):
    if ids is None:
        return None, None
    elif len(ids) < 2:
        return None, None
    elif len(ids) != len(np.unique(ids)):
        return None, None
    else:
        if 0 in ids and 1 in ids:
            corner1 = corners[np.where(ids == 0)].squeeze()
            corner2 = corners[np.where(ids == 1)].squeeze()
            stake = 1
        elif 2 in ids and 3 in ids:
            corner1 = corners[np.where(ids == 2)].squeeze()
            corner2 = corners[np.where(ids == 3)].squeeze()
            stake = 2
        elif 4 in ids and 5 in ids:
            corner1 = corners[np.where(ids == 4)].squeeze()
            corner2 = corners[np.where(ids == 5)].squeeze()
            stake = 3
        else:
            return None, None
    # Image coordinates of the corners of the markers
    corners_image = np.array([corner1, corner2])
    # Find homography matrix
    homography, _ = cv2.findHomography(marker_corner_positions.reshape(-1, 2), corners_image.reshape(-1,2))
    # 杭の根本の座標を計算
    stake_position =  cv2.perspectiveTransform(np.array([[[0,0]]]).astype(float), homography).flatten()
    # Assert the stake position is in the image
    if stake_position[0] < 0 or stake_position[1] < 0:
        return None, None
    elif stake_position[0] > image.shape[1] or stake_position[1] > image.shape[0]:
        return None, None
    # Draw the detected markers
    cv2.aruco.drawDetectedMarkers(image, corners, ids)
    # Draw the stake position
    cv2.circle(image, (int(stake_position[0]), int(stake_position[1])), 15, (0, 0, 255), -1)
    # Draw the stake number
    cv2.putText(image, f"stake {stake}", (int(stake_position[0]), int(stake_position[1])), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
    # Save the image
    out_path = Path(image_path.replace("images/", "detected_markers/"))
    os.makedirs(out_path.parent, exist_ok=True)
    cv2.imwrite(out_path, image)
    return stake_position, stake

def main(data_dir):
    images_dir = f"{data_dir}/images"
    settings_file = f"{data_dir}/settings.toml"
    with open(settings_file, mode="rb") as f:
        s = tomllib.load(f)

    w = s["marker_width"] / 2 # マーカーの幅/2
    # 各マーカーの高さ
    ## 下のマーカー
    h_b = s["dist_ground"] + s["marker_setting_height"] + \
        s["marker_margin"] + w
    ## 上のマーカー
    h_t = h_b + s["dist_marker"]

    # 各マーカーの座標
    marker_corner_positions = np.array([
        [[-w, h_t+w],
        [w, h_t+w],
        [w, h_t-w],
        [-w, h_t-w]],
        [[-w, h_b+w],
        [w, h_b+w],
        [w, h_b-w],
        [-w, h_b-w]]
    ])

    stakes = np.array(s["stake_positions"])

    # UTMでは原点のx座標が500kmなので、GISなどで表示できるようにオフセットを加える
    # stakesの座標はあくまで原点からの相対座標であることに注意
    xy_offset = np.array([500 * 1000 * 1000, 0]) 

    stakes = stakes + xy_offset

    images = sorted(glob(images_dir + "/*.jpg"))
    image_paths = []
    x, y, z, u, v = [], [], [], [], []
    for image_path in tqdm(images):
        image, corners, ids = get_marker_centers(image_path)
        stake_position, stake = get_stake_position(ids, corners, marker_corner_positions, image, image_path)
        if stake_position is not None:
            print(f"stake {stake} position: {stake_position}")
            image_paths.append(Path(image_path).name)
            u.append(stake_position[0])
            v.append(stake_position[1])
            x.append(stakes[stake-1][0] / 1000)
            y.append(stakes[stake-1][1] / 1000)
            z.append(0)
        else:
            print("No stake detected")

    df = pd.DataFrame({
        "x": x,
        "y": y,
        "z": z,
        "u": u,
        "v": v,
        "image_path": image_paths
    })

    df.to_csv(f"{data_dir}/images/gcps.txt", index=False, sep="\t", header=False)
    # Delete the first line and put 
    # "+proj=utm +zone=54 +datum=WGS84 +units=m +no_defs +type=crs"
    # at the beginning of the file

    with open(f"{data_dir}/images/gcps.txt", "r+") as f:
        # Add the CRS definition at the top of the file
        content = f.read()
        f.seek(0, 0)
        f.write("+proj=utm +zone=54 +datum=WGS84 +units=m +no_defs +type=crs\n" + content)

if __name__ == "__main__":
    argparse = argparse.ArgumentParser(description="マーカーを検出し、杭の位置を計算してGCPを出力するスクリプト")
    argparse.add_argument("data_dir", type=str, help="データディレクトリ（images/とsettings.tomlが含まれる）のパス")
    args = argparse.parse_args()
    if not Path(args.data_dir).exists():
        raise FileNotFoundError(f"Data directory {args.data_dir} does not exist.")
    main(Path(args.data_dir))