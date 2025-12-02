# ARUCOマーカーを生成するスクリプト
# OpenCVのarucoモジュールを使用して、指定されたIDのマーカーを生成し、指定されたピクセルサイズとオフセットで画像として保存します。

import cv2
import numpy as np
aruco = cv2.aruco
import os

dictionary = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
pixel = 220
offset = 20
out_d = "hardware/markers/image"

def genrate_marker(id, pixel, offset):
    marker = aruco.generateImageMarker(dictionary, id, pixel)
    marker = cv2.copyMakeBorder(marker, offset, offset, offset, offset, cv2.BORDER_CONSTANT, value=[255, 255, 255])
    return marker

os.makedirs(out_d, exist_ok=True)
for i in range(12):
    m = genrate_marker(i, pixel, offset)
    cv2.imwrite(out_d + "/marker" + str(i) + ".png", m)