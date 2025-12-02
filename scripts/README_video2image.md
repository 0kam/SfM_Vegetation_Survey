# video2image.py - GoPro動画フレーム抽出ツール（フレーム別GPS対応）

## 概要

`video2image.py`は、GoPro Hero9で撮影された動画から画像を抽出し、**フレームごとに異なるGPS位置情報**を各画像のExifデータに埋め込む高機能ツールです。GoProのGPMFメタデータから時系列GPS座標を抽出し、線形補間により任意のフレームの正確な位置を算出します。

## 主な機能

### 1. **フレーム別GPS位置情報**
- **手動GPMF解析**: バイナリレベルでのGPS時系列データ抽出
- **線形補間**: 1Hz GPS記録から任意フレームの位置算出
- **GPS座標ジャンプ検出**: 10m以上の座標ジャンプを自動検出・フィルタリング
- **高精度位置情報**: 各画像に個別のGPS座標を埋め込み

### 2. **高品質画像抽出**
- FFmpegを使用した高効率な動画処理
- カスタマイズ可能な抽出レート（FPS指定）
- 高品質JPEG出力（qscale=2）

### 3. **包括的GPS抽出**
- **GPMF時系列解析**: GPS5フォーマットの直接解析
- **ExifTool**: 全メタデータフィールドの包括的検索  
- **FFprobe**: フォーマット・ストリームレベルのメタデータ解析
- **複数形式対応**: 度分秒、decimal degrees、GoPro location形式

### 4. **自動GPS Exif埋め込み**
- Piexifライブラリによる標準GPS Exif対応
- 自動的な座標変換（度分秒 ⇔ decimal degrees）
- フォールバック機能（テキストファイル保存）

## インストール

```bash
# 基本依存関係（pyproject.tomlに含まれる）
# - ffmpeg-python
# - PIL (Pillow)

# 推奨追加パッケージ
uv add piexif  # GPS Exif埋め込み

# システムレベルツール（推奨）
brew install exiftool  # macOS
```

## 使用方法

### 基本的な使用法

```bash
# デフォルト設定（4 FPS）
python scripts/video2image.py video.MP4 ./output

# カスタム抽出レート
python scripts/video2image.py video.MP4 ./output --fps 2

# GPS機能無効
python scripts/video2image.py video.MP4 ./output --no-gps

# 詳細出力
python scripts/video2image.py video.MP4 ./output --verbose
```

### 実際のテスト例

#### 通常の動画（GPS安定）
```bash
# 木曽駒ヶ岳の動画（GPS付き）
python scripts/video2image.py data/2025_0725_木曽駒/1_2/GX011789.MP4 ./output --fps 0.3
```

**実行結果:**
```
動画処理開始: data/2025_0725_木曽駒/1_2/GX011789.MP4
出力先: ./output
抽出FPS: 0.3
動画情報: 1493 フレーム, 23.98 FPS, 62.3秒

GPS情報抽出中...
手動GPMF: 73 GPSサンプル抽出
GPS抽出結果: 73 サンプル, 73 有効エントリ
フレーム別GPS座標: 73 サンプル

画像抽出中...
ffmpegによる画像抽出完了

GPS情報を画像に追加中...
  GPS EXIF追加: 35.790299, 137.809431
  GPS EXIF追加: 35.790299, 137.809432
  GPS EXIF追加: 35.790299, 137.809432
  ...（各フレームで微妙に異なる座標）
19 個の画像にGPS情報を追加しました

抽出完了: 19 個の画像
```

#### GPS座標ジャンプがある動画
```bash
# GPS受信不良によるジャンプがある動画
python scripts/video2image.py data/2025_0725_木曽駒/2_4/GX011796.MP4 ./output --fps 2.5 --verbose
```

**実行結果:**
```
動画処理開始: data/2025_0725_木曽駒/2_4/GX011796.MP4
出力先: ./output
抽出FPS: 2.5
動画情報: 2406 フレーム, 23.98 FPS, 100.4秒

GPS情報抽出中...
手動GPMF: 24654 GPSサンプル抽出
GPS座標ジャンプ検出: インデックス23356→23357, 距離6096854.2m
GPS座標ジャンプ検出: 23357番目以降の1297サンプルのみ使用
GPS抽出結果: 24654 サンプル, 1297 有効エントリ
フレーム別GPS座標: 24654 サンプル

画像抽出中...
ffmpegによる画像抽出完了

GPS情報を画像に追加中...
GPS座標ジャンプのため、フレーム0には位置情報を付与しません
GPS座標ジャンプのため、フレーム1には位置情報を付与しません
GPS座標ジャンプのため、フレーム2には位置情報を付与しません
  GPS EXIF追加: 35.787194, 137.805902
  GPS EXIF追加: 35.787188, 137.805905
  ...（動画後半の正確な座標のみ）
14 個の画像にGPS情報を追加しました

抽出完了: 251 個の画像
```

この例では、約6000kmのGPS座標ジャンプが検出され、動画の94.7%地点以降の正確な座標のみが使用されています。

## GPS抽出の仕組み

### フレーム別GPS位置算出

1. **GPMFバイナリ解析**: GPS5チャンクから時系列GPS座標を直接抽出
2. **GPS座標ジャンプ検出**: Haversine公式による距離計算で10m以上のジャンプを検出
3. **フィルタリング**: 最後のフレームから逆向きに検証し、ジャンプ以前の不正確な座標を除外
4. **線形補間**: 1Hz GPS記録から任意フレームの位置を算出（有効範囲内のみ）
5. **座標変換**: GPMF内部形式（整数）からDecimal degrees形式へ変換

### 抽出メソッド優先順位

1. **手動GPMF解析**（最優先）- フレーム別GPS対応
2. **gopro-overlay**（フォールバック）- ライブラリ経由
3. **ExifTool**（固定座標）- 単一GPS座標
4. **FFprobe**（固定座標）- メタデータレベル

### 対応するGPS形式

1. **GPMF GPS5**: バイナリ時系列データ（フレーム別対応）
2. **GoPro location形式**: `+35.7903+137.8094/`
3. **度分秒形式**: `35 deg 47' 25.08" N, 137 deg 48' 33.84" E`
4. **Decimal degrees**: `35.790300, 137.809400`

### 実際の抽出例

テストした木曽駒ヶ岳動画から抽出されたGPS情報：

```
1. exiftool: GPSCoordinates = 35 deg 47' 25.08" N, 137 deg 48' 33.84" E
2. exiftool: GPSLatitude = 35 deg 47' 25.08" N
3. exiftool: GPSLongitude = 137 deg 48' 33.84" E
4. exiftool: GPSPosition = 35 deg 47' 25.08" N, 137 deg 48' 33.84" E
5. ffprobe_format: location = +35.7903+137.8094/
6. ffprobe_format: location-eng = +35.7903+137.8094/

→ 最終座標: 35.790300, 137.809400 (木曽駒ヶ岳付近)
```

## 出力形式

### 画像ファイル
- **ファイル名**: `image-XXXX.jpg` (連番)
- **形式**: JPEG（高品質）
- **GPS情報**: Exifデータに埋め込み

### GPS Exifデータ
抽出された画像には以下のGPS Exifタグが埋め込まれます：

```
GPSVersionID: (2, 0, 0, 0)
GPSLatitudeRef: N/S
GPSLatitude: 度分秒形式
GPSLongitudeRef: E/W  
GPSLongitude: 度分秒形式
```

## パフォーマンス設定

### FPS（抽出レート）推奨値

- **`fps=4`**: デフォルト、約6秒間隔（24fps動画の場合）
- **`fps=2`**: 約12秒間隔（低密度）
- **`fps=0.5`**: 約48秒間隔（最低密度）
- **`fps=0.3`**: 約80秒間隔（長時間動画用）

### 処理時間目安

- **60秒動画、fps=0.3**: 約19枚、処理時間10-20秒
- **60秒動画、fps=2**: 約120枚、処理時間30-60秒

## コマンドライン引数

```bash
python scripts/video2image.py [動画ファイル] [出力ディレクトリ] [オプション]

必須引数:
  input_video     入力動画ファイルのパス
  output_dir      出力ディレクトリのパス

オプション:
  --fps FLOAT     抽出するFPS (デフォルト: 4)
  --no-gps        GPS情報抽出を無効にする  
  --verbose, -v   詳細出力を有効にする
  --help, -h      ヘルプを表示
```

## エラー対処

### GPS情報が見つからない場合

```bash
GPS抽出結果: 0 エントリ
GPS座標が見つかりませんでした
```

**原因と対処:**
1. 撮影時のGPS設定確認: `Settings > Preferences > GPS > On`
2. 屋外でのGPS信号受信確認
3. `--verbose`オプションで詳細確認

### GPS座標ジャンプが検出される場合

```bash
GPS座標ジャンプ検出: インデックス23356→23357, 距離6096854.2m
GPS座標ジャンプ検出: 23357番目以降の1297サンプルのみ使用
```

**これは正常動作です:**
1. **自動フィルタリング**: 10m以上のジャンプを自動検出
2. **信頼性向上**: 動画後半の正確な座標のみを使用
3. **品質保証**: GPS受信不良による不正確な座標を除外

**対処法:**
- 通常は何もする必要がありません（自動処理）
- より多くのフレームにGPS情報が必要な場合は、GPS受信環境の良い場所での再撮影を推奨

### 依存関係エラー

```bash
# piexif インストール
uv add piexif

# exiftool インストール  
brew install exiftool  # macOS
```

### ファイルアクセスエラー

- 動画ファイルパスの確認
- 出力ディレクトリの書き込み権限確認
- 十分なディスク容量の確保

## 技術的詳細

### アーキテクチャ

```python
GPSExtractor クラス:
├── _extract_gpmf_timeseries()   # GPMF時系列GPS抽出（メイン機能）
├── _manual_gpmf_parse()         # 手動バイナリGPMF解析
├── _calculate_distance()        # Haversine公式による距離計算
├── _detect_gps_jumps()          # GPS座標ジャンプ検出（10m以上）
├── get_gps_for_frame()          # フレーム別GPS座標算出（ジャンプフィルタリング対応）
├── _extract_exiftool()          # ExifTool抽出（フォールバック）
├── _extract_ffprobe_format()    # FFprobe format-level
├── _extract_ffprobe_streams()   # FFprobe stream-level  
├── parse_gps_string()           # GPS文字列解析
└── get_single_gps_coordinate()  # 固定座標取得

VideoProcessor クラス:
├── extract_video_info()         # 動画情報取得
├── degrees_to_dms()             # 座標変換
└── add_gps_to_image()           # フレーム別GPS Exif埋め込み

KMLExporter クラス:
└── export_to_kml()              # GPS軌跡のKMLファイル出力
```

### GPMF時系列解析

GoProバイナリ形式のGPS時系列データを直接解析：

```python
# GPS5チャンク構造
GPS5ヘッダ (4bytes) + Type (1byte) + Size (1byte) + Repeat (2bytes)
GPS5ペイロード: 20byte×Repeat回数
  - Latitude  (4bytes, signed int, /10^7)
  - Longitude (4bytes, signed int, /10^7) 
  - Altitude  (4bytes, signed int, /1000)
  - Speed2D   (4bytes, signed int, /100)
  - Speed3D   (4bytes, signed int, /100)

# GPS座標ジャンプ検出（Haversine公式）
def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371000  # 地球の半径（メートル）
    lat1_rad, lat2_rad = radians(lat1), radians(lat2)
    delta_lat, delta_lon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(delta_lat/2)**2 + cos(lat1_rad)*cos(lat2_rad)*sin(delta_lon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c

# ジャンプ検出（最後のフレームから逆向きに検証）
for i in range(len(gps_samples)-1, 0, -1):
    distance = calculate_distance(gps_samples[i-1], gps_samples[i])
    if distance > 10.0:  # 10m以上のジャンプ
        valid_start_index = i  # ジャンプ後の位置から有効

# 線形補間計算（有効範囲内のみ）
frame_position = frame_index / (total_frames - 1)
if frame_position >= valid_gps_start_ratio:
    adjusted_position = (frame_position - valid_ratio) / (1.0 - valid_ratio)
    sample_index = adjusted_position * (valid_samples - 1)
    interpolated_gps = linear_interpolate(sample_index + valid_start_index)
```

### GPS文字列パーサー

フォールバック用の複数形式対応パーサー：

```python
# 対応形式例
"GPMF GPS5 binary"            → [(lat1,lon1), (lat2,lon2), ...]  # フレーム別
"+35.7903+137.8094/"          → (35.7903, 137.8094)             # 固定座標
"35 deg 47' 25.08\" N, ..."   → (35.790300, 137.809400)         # 固定座標
"35.790300, 137.809400"       → (35.790300, 137.809400)         # 固定座標
```

## 制限事項

1. **GPS精度**: 撮影時のGPS受信状況に依存
2. **GPMF依存**: GoProのGPMFメタデータが必要（GPS記録ONが前提）
3. **ファイル形式**: GoPro MP4形式に特化
4. **依存関係**: ExifTool推奨（オプション）
5. **ジャンプ検出**: 10m以上の座標ジャンプを検出（より小さなジャンプは検出されない）
6. **フィルタリング**: GPS座標ジャンプがある場合、動画前半のフレームでは位置情報が取得できない可能性がある

## 使用例集

### 基本的な使用例

```bash
# 標準的な使用（植生調査用）
python scripts/video2image.py survey_video.MP4 ./survey_images --fps 1

# 高密度抽出（詳細解析用）  
python scripts/video2image.py detailed_video.MP4 ./detailed_images --fps 8

# GPS無効（室内撮影用）
python scripts/video2image.py indoor_video.MP4 ./indoor_images --no-gps
```

### SfM（Structure from Motion）用途

```bash
# SfM用の最適設定
python scripts/video2image.py drone_survey.MP4 ./sfm_images --fps 2
```

---

**作成日**: 2025-07-27  
**更新日**: 2025-08-18  
**バージョン**: 2.1  
**ベースファイル**: video2image.py (GPS座標ジャンプ検出対応版)  
**テスト済み**: 
- GX011789.MP4 (木曽駒ヶ岳, GPS座標: 35.790300, 137.809400) - GPS安定
- GX011796.MP4 (木曽駒ヶ岳, GPS座標ジャンプあり) - ジャンプ検出機能確認済み