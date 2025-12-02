#!/usr/bin/env python3
import argparse
from datetime import datetime, timedelta
import re
from pathlib import Path
import subprocess


def get_video_creation_time(video_path):
    """Extract video creation time using ffprobe."""
    try:
        cmd = [
            'ffprobe', 
            '-v', 'quiet',
            '-show_entries', 'format_tags=creation_time',
            '-of', 'csv=p=0',
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        creation_time_str = result.stdout.strip()
        
        if creation_time_str:
            # Parse ISO format timestamp
            return datetime.fromisoformat(creation_time_str.replace('Z', '+00:00'))
    except Exception as e:
        print(f"Warning: Could not extract creation time from video metadata: {e}")
    
    return None


def get_video_duration(video_path):
    """Extract video duration using ffprobe."""
    try:
        cmd = [
            'ffprobe',
            '-v', 'quiet',
            '-show_entries', 'format=duration',
            '-of', 'csv=p=0',
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        duration_str = result.stdout.strip()
        
        if duration_str:
            return float(duration_str)
    except Exception as e:
        print(f"Warning: Could not extract duration from video: {e}")
    
    return None


def parse_nmea_timestamp(nmea_line):
    """Parse timestamp from NMEA line."""
    # Look for RMC or GGA sentences with time information
    if nmea_line.startswith('$GPRMC') or nmea_line.startswith('$GNGGA') or nmea_line.startswith('$GPGGA'):
        parts = nmea_line.split(',')
        if len(parts) > 1 and parts[1]:
            time_str = parts[1]
            if len(time_str) >= 6:
                try:
                    # Handle decimal seconds (e.g., 041903.00)
                    if '.' in time_str:
                        time_float = float(time_str)
                        hour = int(time_float // 10000)
                        minute = int((time_float % 10000) // 100)
                        second = int(time_float % 100)
                    else:
                        hour = int(time_str[:2])
                        minute = int(time_str[2:4])
                        second = int(time_str[4:6])
                    return hour, minute, second
                except ValueError:
                    pass
    return None


def parse_nmea_filename(nmea_file):
    """Parse date and time from NMEA filename (e.g., 2025-08-04_13-19-02.nmea.txt)."""
    filename = Path(nmea_file).name
    match = re.match(r'(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2})\.nmea\.txt', filename)
    if match:
        date_str, time_str = match.groups()
        return datetime.strptime(f"{date_str} {time_str.replace('-', ':')}", "%Y-%m-%d %H:%M:%S")
    return None


def get_nmea_time_range(nmea_file):
    """Get time range from NMEA file using filename and content."""
    # Get start time from filename (JST)
    file_start_time = parse_nmea_filename(nmea_file)
    if not file_start_time:
        return None, None
    
    first_time = None
    last_time = None
    
    try:
        with open(nmea_file, 'r') as f:
            for line in f:
                line = line.strip()
                timestamp = parse_nmea_timestamp(line)
                if timestamp:
                    if first_time is None:
                        first_time = timestamp
                    last_time = timestamp
    except Exception as e:
        print(f"Error reading NMEA file {nmea_file}: {e}")
        return None, None
    
    if not first_time or not last_time:
        return None, None
    
    # Convert UTC times to JST datetime objects
    # Use the file date as base, but adjust if UTC+9 conversion changes the date
    first_utc_dt = datetime.combine(file_start_time.date(), 
                                   datetime.min.time().replace(hour=first_time[0], 
                                                              minute=first_time[1], 
                                                              second=first_time[2]))
    last_utc_dt = datetime.combine(file_start_time.date(), 
                                  datetime.min.time().replace(hour=last_time[0], 
                                                             minute=last_time[1], 
                                                             second=last_time[2]))
    
    # Convert to JST by adding 9 hours
    first_jst_dt = first_utc_dt + timedelta(hours=9)
    last_jst_dt = last_utc_dt + timedelta(hours=9)
    
    # If the converted JST time is on a different date than the filename date,
    # it means the UTC time was from the previous day
    if first_jst_dt.date() != file_start_time.date():
        # Adjust the UTC base date
        first_utc_dt = first_utc_dt.replace(year=file_start_time.year,
                                           month=file_start_time.month,
                                           day=file_start_time.day) - timedelta(days=1)
        first_jst_dt = first_utc_dt + timedelta(hours=9)
    
    if last_jst_dt.date() != file_start_time.date():
        last_utc_dt = last_utc_dt.replace(year=file_start_time.year,
                                         month=file_start_time.month,
                                         day=file_start_time.day) - timedelta(days=1)
        last_jst_dt = last_utc_dt + timedelta(hours=9)
    
    return first_jst_dt, last_jst_dt


def time_overlaps(video_start, video_duration, nmea_start_dt, nmea_end_dt):
    """Check if video time overlaps with NMEA time range."""
    if not all([video_start, video_duration, nmea_start_dt, nmea_end_dt]):
        return False
    
    video_end = video_start + timedelta(seconds=video_duration)
    
    # Convert video time to naive datetime for comparison (assume JST)
    if video_start.tzinfo is not None:
        video_start = video_start.replace(tzinfo=None)
        video_end = video_start + timedelta(seconds=video_duration)
    
    # Check for overlap
    return not (video_end < nmea_start_dt or video_start > nmea_end_dt)


def find_matching_nmea(video_file, nmea_dir):
    """Find NMEA file that overlaps with video timing."""
    video_path = Path(video_file)
    nmea_path = Path(nmea_dir)
    
    if not video_path.exists():
        raise FileNotFoundError(f"Video file {video_file} does not exist")
    
    if not nmea_path.exists():
        raise FileNotFoundError(f"NMEA directory {nmea_dir} does not exist")
    
    # Get video timing information
    video_start = get_video_creation_time(video_file)
    video_duration = get_video_duration(video_file)
    
    if not video_start:
        print("Could not determine video creation time")
        return None
    
    if not video_duration:
        print("Could not determine video duration")
        return None
    
    print(f"Video start time: {video_start}")
    print(f"Video duration: {video_duration} seconds")
    
    # Find matching NMEA files
    nmea_files = list(nmea_path.glob("*.nmea.txt"))
    
    if not nmea_files:
        print(f"No .nmea.txt files found in {nmea_dir}")
        return None
    
    matching_files = []
    
    for nmea_file in nmea_files:
        nmea_start_dt, nmea_end_dt = get_nmea_time_range(nmea_file)
        
        if nmea_start_dt and nmea_end_dt:
            print(f"Checking {nmea_file.name}: {nmea_start_dt} - {nmea_end_dt}")
            if time_overlaps(video_start, video_duration, nmea_start_dt, nmea_end_dt):
                matching_files.append(nmea_file)
                print(f"Found matching NMEA file: {nmea_file.name}")
        else:
            print(f"Could not parse time range for {nmea_file.name}")
    
    return matching_files


def process_single_video(video_file, nmea_dir):
    """Process a single video file."""
    print(f"\nProcessing video: {video_file}")
    
    matching_files = find_matching_nmea(video_file, nmea_dir)
    
    if not matching_files:
        print(f"No matching NMEA files found for {video_file}")
        return False
    
    # Combine matching files if multiple found
    video_path = Path(video_file)
    output_file = video_path.parent / f"{video_path.stem}.nmea.txt"
    
    print(f"Writing combined NMEA data to: {output_file}")
    
    with open(output_file, 'w') as outfile:
        for nmea_file in matching_files:
            print(f"Adding data from: {nmea_file.name}")
            with open(nmea_file, 'r') as infile:
                outfile.write(infile.read())
    
    print(f"Successfully created NMEA file for {video_path.name}")
    return True


def main():
    parser = argparse.ArgumentParser(description="Find NMEA file overlapping with video timestamp")
    parser.add_argument("video_path", help="Path to video file or directory containing video files")
    parser.add_argument("nmea_dir", help="Directory containing .nmea.txt files")
    
    args = parser.parse_args()
    
    try:
        video_path = Path(args.video_path)
        
        if not video_path.exists():
            print(f"Error: {args.video_path} does not exist")
            return 1
        
        video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.m4v', '.MP4', '.MOV', '.AVI', '.MKV', '.M4V'}
        
        if video_path.is_file():
            # Single video file
            if video_path.suffix not in video_extensions:
                print(f"Error: {video_path} is not a supported video file")
                return 1
            
            success = process_single_video(args.video_path, args.nmea_dir)
            return 0 if success else 1
            
        elif video_path.is_dir():
            # Directory containing video files
            video_files = []
            for ext in video_extensions:
                video_files.extend(video_path.glob(f"*{ext}"))
            
            if not video_files:
                print(f"No video files found in {args.video_path}")
                return 1
            
            print(f"Found {len(video_files)} video files to process")
            
            success_count = 0
            for video_file in sorted(video_files):
                try:
                    if process_single_video(str(video_file), args.nmea_dir):
                        success_count += 1
                except Exception as e:
                    print(f"Error processing {video_file}: {e}")
            
            print(f"\nProcessed {success_count}/{len(video_files)} video files successfully")
            return 0 if success_count > 0 else 1
        
        else:
            print(f"Error: {args.video_path} is neither a file nor a directory")
            return 1
            
    except Exception as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    exit(main())