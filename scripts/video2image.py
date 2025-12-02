#!/usr/bin/env python3
"""
video2image.py - GoPro動画フレーム抽出ツール（フレーム別GPS対応）

GoPro Hero9で撮影された動画から画像を抽出し、フレームごとに異なるGPS位置情報を
各画像のExifデータに埋め込む高機能ツール。
"""

import argparse
import math
import os
import struct
import sys
from pathlib import Path
from typing import List, Optional, Tuple
import xml.etree.ElementTree as ET
from datetime import datetime

import ffmpeg
from PIL import Image


class GPSExtractor:
    """GPS情報抽出クラス"""
    
    def __init__(self, video_path: str, verbose: bool = False):
        self.video_path = video_path
        self.verbose = verbose
        self.gps_samples = []
        self.valid_gps_start_index = 0
    
    def _extract_gpmf_timeseries(self) -> List[Tuple[float, float]]:
        """GPMF時系列GPS抽出（メイン機能）"""
        try:
            return self._manual_gpmf_parse()
        except Exception as e:
            if self.verbose:
                print(f"GPMF解析エラー: {e}")
            return []
    
    def _manual_gpmf_parse(self) -> List[Tuple[float, float]]:
        """手動バイナリGPMF解析"""
        gps_data = []
        
        try:
            with open(self.video_path, 'rb') as f:
                data = f.read()
            
            gps5_marker = b'GPS5'
            pos = 0
            
            while True:
                pos = data.find(gps5_marker, pos)
                if pos == -1:
                    break
                
                try:
                    # GPS5ヘッダ解析
                    header_pos = pos + 4
                    if header_pos + 4 > len(data):
                        break
                    
                    # type_byte = data[header_pos]
                    # size_byte = data[header_pos + 1]
                    repeat_bytes = data[header_pos + 2:header_pos + 4]
                    repeat = struct.unpack('>H', repeat_bytes)[0]
                    
                    # GPS5ペイロード解析
                    payload_start = header_pos + 4
                    entry_size = 20  # GPS5エントリサイズ
                    
                    for i in range(repeat):
                        entry_pos = payload_start + (i * entry_size)
                        if entry_pos + entry_size > len(data):
                            break
                        
                        entry = data[entry_pos:entry_pos + entry_size]
                        if len(entry) >= 8:
                            # 緯度・経度を抽出（最初の8バイト）
                            lat_raw, lon_raw = struct.unpack('>ii', entry[:8])
                            lat = lat_raw / 10_000_000.0
                            lon = lon_raw / 10_000_000.0
                            
                            # 有効な座標かチェック
                            if -90 <= lat <= 90 and -180 <= lon <= 180:
                                gps_data.append((lat, lon))
                
                except (struct.error, IndexError):
                    pass
                
                pos += 1
            
            if self.verbose:
                print(f"手動GPMF: {len(gps_data)} GPSサンプル抽出")
            
            return gps_data
            
        except Exception as e:
            if self.verbose:
                print(f"手動GPMF解析エラー: {e}")
            return []
    
    def _calculate_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """2点間の距離を計算（メートル単位）"""
        # Haversine公式を使用
        R = 6371000  # 地球の半径（メートル）
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lon = math.radians(lon2 - lon1)
        
        a = (math.sin(delta_lat/2) * math.sin(delta_lat/2) + 
             math.cos(lat1_rad) * math.cos(lat2_rad) * 
             math.sin(delta_lon/2) * math.sin(delta_lon/2))
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        
        return R * c
    
    def _detect_gps_jumps(self, threshold_meters: float = 10.0) -> int:
        """GPS座標のジャンプを検出し、有効な開始インデックスを返す"""
        if len(self.gps_samples) < 2:
            return 0
        
        # 最後のフレームから逆向きに検証
        for i in range(len(self.gps_samples) - 1, 0, -1):
            lat1, lon1 = self.gps_samples[i-1]
            lat2, lon2 = self.gps_samples[i]
            
            distance = self._calculate_distance(lat1, lon1, lat2, lon2)
            
            if distance > threshold_meters:
                if self.verbose:
                    print(f"GPS座標ジャンプ検出: インデックス{i-1}→{i}, 距離{distance:.1f}m")
                return i  # ジャンプ後の位置から有効
        
        return 0  # ジャンプが検出されなかった場合
    
    def get_gps_for_frame(self, frame_index: int, total_frames: int) -> Optional[Tuple[float, float]]:
        """フレーム別GPS座標算出（ジャンプフィルタリング対応）"""
        if not self.gps_samples:
            return None
        
        # 有効なGPSサンプルが存在しない場合
        valid_samples_count = len(self.gps_samples) - self.valid_gps_start_index
        if valid_samples_count <= 0:
            return None
            
        if valid_samples_count == 1:
            return self.gps_samples[self.valid_gps_start_index]
        
        # フレームが有効なGPS範囲に対応するかを判定
        # 動画全体の中で有効なGPS範囲の開始位置を計算
        valid_gps_start_ratio = self.valid_gps_start_index / (len(self.gps_samples) - 1) if len(self.gps_samples) > 1 else 0
        frame_position = frame_index / (total_frames - 1) if total_frames > 1 else 0
        
        # フレームが有効GPS範囲より前の場合
        if frame_position < valid_gps_start_ratio:
            if self.verbose and frame_index < 3:  # 最初の数フレームでのみメッセージ表示
                print(f"GPS座標ジャンプのため、フレーム{frame_index}には位置情報を付与しません")
            return None
        
        # 有効範囲内での補間計算
        # フレーム位置を有効GPS範囲にマッピング
        adjusted_frame_position = (frame_position - valid_gps_start_ratio) / (1.0 - valid_gps_start_ratio) if valid_gps_start_ratio < 1.0 else 0
        sample_index = adjusted_frame_position * (valid_samples_count - 1)
        
        # インデックス範囲チェック
        if sample_index <= 0:
            return self.gps_samples[self.valid_gps_start_index]
        if sample_index >= valid_samples_count - 1:
            return self.gps_samples[-1]
        
        # 線形補間
        lower_idx = int(sample_index) + self.valid_gps_start_index
        upper_idx = lower_idx + 1
        t = sample_index - int(sample_index)
        
        lat1, lon1 = self.gps_samples[lower_idx]
        lat2, lon2 = self.gps_samples[upper_idx]
        
        interpolated_lat = lat1 + (lat2 - lat1) * t
        interpolated_lon = lon1 + (lon2 - lon1) * t
        
        return (interpolated_lat, interpolated_lon)
    
    def _extract_exiftool(self) -> Optional[Tuple[float, float]]:
        """ExifTool抽出（フォールバック）"""
        try:
            import subprocess
            result = subprocess.run([
                'exiftool', '-GPSLatitude', '-GPSLongitude', '-GPSCoordinates', 
                '-GPSPosition', self.video_path
            ], capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                return self.parse_gps_string(result.stdout)
        except Exception as e:
            if self.verbose:
                print(f"ExifTool抽出エラー: {e}")
        return None
    
    def _extract_ffprobe_format(self) -> Optional[Tuple[float, float]]:
        """FFprobe format-level"""
        try:
            probe = ffmpeg.probe(self.video_path)
            format_data = probe.get('format', {})
            tags = format_data.get('tags', {})
            
            for key, value in tags.items():
                if 'location' in key.lower() and value:
                    return self.parse_gps_string(value)
        except Exception as e:
            if self.verbose:
                print(f"FFprobe format抽出エラー: {e}")
        return None
    
    def _extract_ffprobe_streams(self) -> Optional[Tuple[float, float]]:
        """FFprobe stream-level"""
        try:
            probe = ffmpeg.probe(self.video_path)
            streams = probe.get('streams', [])
            
            for stream in streams:
                tags = stream.get('tags', {})
                for key, value in tags.items():
                    if any(x in key.lower() for x in ['gps', 'location']) and value:
                        return self.parse_gps_string(value)
        except Exception as e:
            if self.verbose:
                print(f"FFprobe streams抽出エラー: {e}")
        return None
    
    def parse_gps_string(self, gps_string: str) -> Optional[Tuple[float, float]]:
        """GPS文字列解析"""
        if not gps_string:
            return None
        
        # GoPro location形式: +35.7903+137.8094/
        if '+' in gps_string and gps_string.endswith('/'):
            try:
                parts = gps_string.strip('/').split('+')[1:]
                if len(parts) >= 2:
                    lat = float(parts[0])
                    lon = float(parts[1])
                    return (lat, lon)
            except ValueError:
                pass
        
        # 度分秒形式
        if 'deg' in gps_string:
            try:
                import re
                pattern = r"(\d+) deg (\d+)' ([\d.]+)\" ([NS]), (\d+) deg (\d+)' ([\d.]+)\" ([EW])"
                match = re.search(pattern, gps_string)
                if match:
                    lat_deg, lat_min, lat_sec, lat_ref = match.groups()[:4]
                    lon_deg, lon_min, lon_sec, lon_ref = match.groups()[4:]
                    
                    lat = float(lat_deg) + float(lat_min)/60 + float(lat_sec)/3600
                    lon = float(lon_deg) + float(lon_min)/60 + float(lon_sec)/3600
                    
                    if lat_ref == 'S':
                        lat = -lat
                    if lon_ref == 'W':
                        lon = -lon
                    
                    return (lat, lon)
            except (ValueError, AttributeError):
                pass
        
        # Decimal degrees
        try:
            import re
            pattern = r"([-+]?\d+\.?\d*),\s*([-+]?\d+\.?\d*)"
            match = re.search(pattern, gps_string)
            if match:
                lat, lon = map(float, match.groups())
                return (lat, lon)
        except ValueError:
            pass
        
        return None
    
    def get_single_gps_coordinate(self) -> Optional[Tuple[float, float]]:
        """固定座標取得"""
        # 抽出メソッド優先順位
        methods = [
            self._extract_exiftool,
            self._extract_ffprobe_format,
            self._extract_ffprobe_streams
        ]
        
        for method in methods:
            try:
                result = method()
                if result:
                    return result
            except Exception as e:
                if self.verbose:
                    print(f"GPS抽出エラー ({method.__name__}): {e}")
        
        return None
    
    def extract_gps_data(self) -> int:
        """GPS情報抽出"""
        # 1. フレーム別GPS（最優先）
        self.gps_samples = self._extract_gpmf_timeseries()
        
        # 2. GPS座標ジャンプ検出とフィルタリング
        if len(self.gps_samples) > 1:
            self.valid_gps_start_index = self._detect_gps_jumps()
            if self.valid_gps_start_index > 0:
                valid_samples = len(self.gps_samples) - self.valid_gps_start_index
                if self.verbose:
                    print(f"GPS座標ジャンプ検出: {self.valid_gps_start_index}番目以降の{valid_samples}サンプルのみ使用")
        
        if self.verbose:
            print(f"GPS抽出結果: {len(self.gps_samples)} サンプル, {len(self.gps_samples) - self.valid_gps_start_index if self.gps_samples else 0} 有効エントリ")
        
        return len(self.gps_samples)


class KMLExporter:
    """KMLファイル出力クラス"""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
    
    def export_to_kml(self, gps_samples: List[Tuple[float, float]], output_path: str, video_name: str) -> bool:
        """GPS座標をKMLファイルに出力"""
        if not gps_samples:
            if self.verbose:
                print("GPS座標がないためKMLファイルを作成できません")
            return False
        
        try:
            # KMLルート要素作成
            kml = ET.Element('kml', xmlns='http://www.opengis.net/kml/2.2')
            document = ET.SubElement(kml, 'Document')
            
            # ドキュメント情報
            name = ET.SubElement(document, 'name')
            name.text = f'{video_name} - GPS Track'
            
            description = ET.SubElement(document, 'description')
            description.text = f'Generated from {video_name} on {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
            
            # プレースマーク作成（各GPS座標）
            for i, (lat, lon) in enumerate(gps_samples):
                placemark = ET.SubElement(document, 'Placemark')
                
                placemark_name = ET.SubElement(placemark, 'name')
                placemark_name.text = f'Point {i+1}'
                
                placemark_desc = ET.SubElement(placemark, 'description')
                placemark_desc.text = f'Latitude: {lat:.6f}, Longitude: {lon:.6f}'
                
                point = ET.SubElement(placemark, 'Point')
                coordinates = ET.SubElement(point, 'coordinates')
                coordinates.text = f'{lon:.6f},{lat:.6f},0'
            
            # ラインストリング作成（GPS軌跡）
            if len(gps_samples) > 1:
                placemark = ET.SubElement(document, 'Placemark')
                
                placemark_name = ET.SubElement(placemark, 'name')
                placemark_name.text = 'GPS Track'
                
                placemark_desc = ET.SubElement(placemark, 'description')
                placemark_desc.text = f'GPS track from {video_name}'
                
                linestring = ET.SubElement(placemark, 'LineString')
                tessellate = ET.SubElement(linestring, 'tessellate')
                tessellate.text = '1'
                
                coordinates = ET.SubElement(linestring, 'coordinates')
                coord_text = ' '.join([f'{lon:.6f},{lat:.6f},0' for lat, lon in gps_samples])
                coordinates.text = coord_text
            
            # KMLファイル保存
            tree = ET.ElementTree(kml)
            ET.indent(tree, space="  ", level=0)
            tree.write(output_path, encoding='utf-8', xml_declaration=True)
            
            if self.verbose:
                print(f"KMLファイル保存: {output_path}")
            
            return True
            
        except Exception as e:
            if self.verbose:
                print(f"KMLファイル作成エラー: {e}")
            return False


class VideoProcessor:
    """動画処理クラス"""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
    
    def extract_video_info(self, video_path: str) -> dict:
        """動画情報取得"""
        try:
            probe = ffmpeg.probe(video_path)
            video_stream = next(s for s in probe['streams'] if s['codec_type'] == 'video')
            
            fps = eval(video_stream['r_frame_rate'])
            frame_count = int(video_stream['nb_frames'])
            duration = float(video_stream['duration'])
            
            return {
                'fps': fps,
                'frame_count': frame_count,
                'duration': duration
            }
        except Exception as e:
            if self.verbose:
                print(f"動画情報取得エラー: {e}")
            return {'fps': 30, 'frame_count': 0, 'duration': 0}
    
    def extract_frames(self, video_path: str, output_dir: str, fps: float) -> List[str]:
        """フレーム抽出"""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        output_pattern = str(output_dir / "image-%04d.jpg")
        
        try:
            (
                ffmpeg
                .input(video_path)
                .filter('fps', fps=fps)
                .output(output_pattern, vcodec='mjpeg', qscale=2)
                .overwrite_output()
                .run(quiet=not self.verbose)
            )
            
            if self.verbose:
                print("ffmpegによる画像抽出完了")
            
            # 抽出された画像ファイル一覧を取得
            image_files = sorted(output_dir.glob("image-*.jpg"))
            return [str(f) for f in image_files]
            
        except Exception as e:
            print(f"フレーム抽出エラー: {e}")
            return []
    
    def degrees_to_dms(self, degrees: float) -> Tuple[int, int, float]:
        """座標変換（度分秒）"""
        degrees = abs(degrees)
        d = int(degrees)
        m = int((degrees - d) * 60)
        s = ((degrees - d) * 60 - m) * 60
        return d, m, s
    
    def add_gps_to_image(self, image_path: str, lat: float, lon: float) -> bool:
        """フレーム別GPS Exif埋め込み"""
        try:
            import piexif
            
            # GPS座標変換
            lat_dms = self.degrees_to_dms(lat)
            lon_dms = self.degrees_to_dms(lon)
            
            # GPS Exifデータ作成
            gps_dict = {
                piexif.GPSIFD.GPSVersionID: (2, 0, 0, 0),
                piexif.GPSIFD.GPSLatitudeRef: 'N' if lat >= 0 else 'S',
                piexif.GPSIFD.GPSLatitude: [(lat_dms[0], 1), (lat_dms[1], 1), (int(lat_dms[2] * 100), 100)],
                piexif.GPSIFD.GPSLongitudeRef: 'E' if lon >= 0 else 'W',
                piexif.GPSIFD.GPSLongitude: [(lon_dms[0], 1), (lon_dms[1], 1), (int(lon_dms[2] * 100), 100)]
            }
            
            # 既存のExifデータを読み込み
            try:
                exif_dict = piexif.load(image_path)
            except:
                exif_dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}, "thumbnail": None}
            
            # GPS情報を追加
            exif_dict["GPS"] = gps_dict
            
            # Exifデータを埋め込み
            exif_bytes = piexif.dump(exif_dict)
            
            with Image.open(image_path) as img:
                img.save(image_path, exif=exif_bytes)
            
            if self.verbose:
                print(f"  GPS EXIF追加: {lat:.6f}, {lon:.6f}")
            
            return True
            
        except ImportError:
            if self.verbose:
                print("  piexifが利用できません。GPS情報をテキストファイルに保存します。")
            
            # フォールバック: テキストファイルに保存
            gps_file = image_path.replace('.jpg', '_gps.txt')
            with open(gps_file, 'w') as f:
                f.write(f"{lat:.6f},{lon:.6f}\n")
            
            return True
            
        except Exception as e:
            if self.verbose:
                print(f"  GPS EXIF埋め込みエラー: {e}")
            return False


def main():
    parser = argparse.ArgumentParser(
        description="GoPro動画フレーム抽出ツール（フレーム別GPS対応）",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument("input_video", help="入力動画ファイルのパス")
    parser.add_argument("output_dir", help="出力ディレクトリのパス")
    parser.add_argument("--fps", type=float, default=4, help="抽出するFPS (デフォルト: 4)")
    parser.add_argument("--no-gps", action="store_true", help="GPS情報抽出を無効にする")
    parser.add_argument("--no-kml", action="store_true", help="KMLファイル出力を無効にする")
    parser.add_argument("--verbose", "-v", action="store_true", help="詳細出力を有効にする")
    
    args = parser.parse_args()
    
    # 入力ファイル確認
    if not os.path.exists(args.input_video):
        print(f"エラー: 入力ファイルが見つかりません: {args.input_video}")
        sys.exit(1)
    
    print(f"動画処理開始: {args.input_video}")
    print(f"出力先: {args.output_dir}")
    print(f"抽出FPS: {args.fps}")
    
    # 動画情報取得
    processor = VideoProcessor(verbose=args.verbose)
    kml_exporter = KMLExporter(verbose=args.verbose)
    video_info = processor.extract_video_info(args.input_video)
    
    # 動画ファイル名取得（拡張子なし）
    video_name = Path(args.input_video).stem
    
    print(f"動画情報: {video_info['frame_count']} フレーム, {video_info['fps']:.2f} FPS, {video_info['duration']:.1f}秒")
    
    # GPS情報抽出
    gps_extractor = None
    if not args.no_gps:
        print("\nGPS情報抽出中...")
        gps_extractor = GPSExtractor(args.input_video, verbose=args.verbose)
        gps_count = gps_extractor.extract_gps_data()
        
        if gps_count > 0:
            print(f"フレーム別GPS座標: {gps_count} サンプル")
        else:
            print("GPS座標が見つかりませんでした")
            # フォールバック: 固定座標取得
            single_gps = gps_extractor.get_single_gps_coordinate()
            if single_gps:
                print(f"固定GPS座標を使用: {single_gps[0]:.6f}, {single_gps[1]:.6f}")
                gps_extractor.gps_samples = [single_gps]
    
    # 画像抽出
    print("\n画像抽出中...")
    image_files = processor.extract_frames(args.input_video, args.output_dir, args.fps)
    
    if not image_files:
        print("画像抽出に失敗しました")
        sys.exit(1)
    
    # GPS情報を画像に追加
    if gps_extractor and gps_extractor.gps_samples:
        print("\nGPS情報を画像に追加中...")
        success_count = 0
        
        for i, image_file in enumerate(image_files):
            gps_coord = gps_extractor.get_gps_for_frame(i, len(image_files))
            if gps_coord:
                if processor.add_gps_to_image(image_file, gps_coord[0], gps_coord[1]):
                    success_count += 1
            elif args.verbose:
                print(f"  フレーム{i}: GPS座標なし")
        
        print(f"{success_count} 個の画像にGPS情報を追加しました")
        
        # KMLファイル出力
        if not args.no_kml:
            print("\nKMLファイル出力中...")
            kml_output_path = str(Path(args.output_dir) / f"{video_name}.kml")
            
            # フレーム別GPS座標リスト作成
            frame_gps_coords = []
            for i in range(len(image_files)):
                gps_coord = gps_extractor.get_gps_for_frame(i, len(image_files))
                if gps_coord:
                    frame_gps_coords.append(gps_coord)
            
            if kml_exporter.export_to_kml(frame_gps_coords, kml_output_path, video_name):
                print(f"KMLファイル保存完了: {kml_output_path}")
            else:
                print("KMLファイル保存に失敗しました")
    
    print(f"\n抽出完了: {len(image_files)} 個の画像")


if __name__ == "__main__":
    main()