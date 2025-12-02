# Scripts

## video2image.py

動画ファイルから指定したFPSで画像を抽出するスクリプトです。
GoPro(Hero9でテスト)で撮影された動画の場合、動画のメタデータに記録された位置情報を各フレームのExifに書き込むことができます。
実行するためには、`ffmpeg`、`exiftool`をコンピュータにインストールしておく必要があります。詳しくは`scripts/README_video2image.md`を参照してください。

### 使い方
```
# サンプリングレートをFPSで指定
python scripts/video2image.py video.MP4 ./output --fps 2

# GPS機能無効（デフォルトでは有効）
python scripts/video2image.py video.MP4 ./output --no-gps

# 詳細出力
python scripts/video2image.py video.MP4 ./output --verbose
```

## detect_marker.py
コドラートの任意の場所（四隅など）の杭につけられた二つのARUCOマーカーを認識し、OpenDronMapが読み込み可能なGCPファイル（.txt）に書き出します。動画と同じディレクトリに`settings.toml`を作成し、マーカーに関する情報（設置高や各杭の位置）を記載する必要があります。詳細は`3_ソフトウェアの実行.md`を参照してください。

## plot_sfm_results.R
SfMの結果得られたオルソ画像、DSMを図にします。GR（Green Ratio）と表面高から無植生のエリアを抽出し、面積を算出します。また、表面高に関してはヒストグラムも作成します。詳しくは`3_ソフトウェアの実行.md`を参照してください。