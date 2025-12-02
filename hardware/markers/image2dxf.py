# 3D CADにマーカーの形状を読み込むために、マーカーの画像をDXF形式に変換するスクリプト
# このスクリプトは、白黒PNG画像から輪郭を抽出し、DXFファイルとして保存します。
# 画像の寸法は、指定された正方形の辺の長さ（マーカーのサイズ（mm）に基づいてスケーリングされます。

import cv2
import numpy as np
import ezdxf
import argparse
from pathlib import Path
import os

def png_to_dxf(input_path: str, output_path: str, square_size_mm: float) -> None:
    """
    白黒PNGファイルから輪郭を抽出し、DXFファイルとして保存する

    Args:
        input_path (str): 入力PNGファイルのパス
        output_path (str): 出力DXFファイルのパス
        square_size_mm (float): 出力する正方形の辺の長さ（mm）
    """
    # 画像を読み込み
    img = cv2.imread(input_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"画像を読み込めませんでした: {input_path}")

    # 2値化（大津の方法で閾値を自動決定）
    _, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # 輪郭を検出（内部の輪郭も含める）
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

    # DXFファイルを新規作成
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # 画像の寸法を取得
    img_height, img_width = img.shape
    scale_factor = square_size_mm / max(img_height, img_width)

    # 輪郭をDXFに変換
    for contour in contours:
        # 小さすぎる輪郭は無視
        if cv2.contourArea(contour) < 10:
            continue
            
        # 輪郭の点をスケーリング
        points = [(p[0][0] * scale_factor, -p[0][1] * scale_factor) for p in contour]
        
        # ポリラインとして描画
        if len(points) > 2:  # 最低3点必要
            msp.add_lwpolyline(points, close=True)

    # 出力ディレクトリが存在しない場合は作成
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # DXFファイルを保存
    doc.saveas(output_path)

def process_directory(input_dir: str, output_dir: str, square_size_mm: float) -> None:
    """
    ディレクトリ内の全てのPNGファイルをDXFに変換する

    Args:
        input_dir (str): 入力PNGファイルのディレクトリ
        output_dir (str): 出力DXFファイルのディレクトリ
        square_size_mm (float): 出力する正方形の辺の長さ（mm）
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)

    # 出力ディレクトリが存在しない場合は作成
    output_path.mkdir(parents=True, exist_ok=True)

    # 全てのPNGファイルを処理
    for png_file in input_path.glob("*.png"):
        # 出力ファイル名を生成（.pngを.dxfに置換）
        dxf_file = output_path / png_file.name.replace('.png', '.dxf')
        
        try:
            png_to_dxf(str(png_file), str(dxf_file), square_size_mm)
            print(f"変換完了: {png_file.name} -> {dxf_file.name}")
        except Exception as e:
            print(f"エラー ({png_file.name}): {str(e)}")

def main():
    parser = argparse.ArgumentParser(description='PNGファイルからDXFファイルを生成します')
    parser.add_argument('input_dir', help='入力PNGファイルのディレクトリ')
    parser.add_argument('output_dir', help='出力DXFファイルのディレクトリ')
    parser.add_argument('--size', type=float, default=100.0,
                      help='出力する正方形の辺の長さ（mm）(デフォルト: 100.0)')

    args = parser.parse_args()

    try:
        process_directory(args.input_dir, args.output_dir, args.size)
        print("全ての処理が完了しました")
    except Exception as e:
        print(f"エラーが発生しました: {str(e)}")
        return 1

    return 0

if __name__ == "__main__":
    main()