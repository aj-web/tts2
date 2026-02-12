"""
完整版音频批量处理工具
处理所有的wav文件，并生成包含完整时间线的最终音频
"""
import subprocess
import os
import json
from pathlib import Path
import re

def get_audio_duration(input_file):
    """获取音频文件的时长（秒）"""
    cmd = [
        'ffprobe',
        '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'json',
        input_file
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if result.returncode == 0:
            data = json.loads(result.stdout)
            duration = float(data['format']['duration'])
            return duration
        else:
            return None
    except Exception as e:
        print(f"获取时长失败: {str(e)}")
        return None


def extract_timestamp_from_filename(filename):
    """从文件名中提取时间戳"""
    match = re.search(r'(\d{14})', filename)
    if match:
        return match.group(1)
    return None


def get_sorted_wav_files(wav_dir):
    """获取wav目录中的文件并按时间戳排序（从旧到新）"""
    wav_files = []
    for file in Path(wav_dir).glob("*.wav"):
        timestamp = extract_timestamp_from_filename(file.name)
        if timestamp:
            wav_files.append({
                'path': str(file),
                'name': file.name,
                'timestamp': timestamp
            })
    
    wav_files.sort(key=lambda x: x['timestamp'])
    return wav_files


def extract_complete_timeline(json_file):
    """从JSON文件中提取完整时间线"""
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    timeline = []
    narration_index = 0
    
    for seq_item in data['tts_script']:
        seq = seq_item['seq']
        for entry in seq_item['entries']:
            start_ms = entry.get('start_ms', 0)
            end_ms = entry.get('end_ms', 0)
            duration_ms = end_ms - start_ms
            entry_type = entry.get('type', '')
            
            if entry_type == 'narrative' and duration_ms > 0:
                timeline.append({
                    'type': 'narrative',
                    'start_ms': start_ms,
                    'end_ms': end_ms,
                    'duration_ms': duration_ms,
                    'content': entry.get('content', ''),
                    'narration_index': narration_index,
                    'seq': seq
                })
                narration_index += 1
            
            elif entry_type == 'original_sound':
                timeline.append({
                    'type': 'original_sound',
                    'start_ms': start_ms,
                    'end_ms': end_ms,
                    'duration_ms': duration_ms,
                    'content': entry.get('content', ''),
                    'narration_index': -1,
                    'seq': seq
                })
    
    # 按开始时间排序
    timeline.sort(key=lambda x: x['start_ms'])
    
    # 检测并填充时间间隙
    timeline_with_gaps = []
    last_end_ms = 0
    
    for item in timeline:
        if item['start_ms'] > last_end_ms:
            gap_duration = item['start_ms'] - last_end_ms
            timeline_with_gaps.append({
                'type': 'gap',
                'start_ms': last_end_ms,
                'end_ms': item['start_ms'],
                'duration_ms': gap_duration,
                'content': f'[间隙 {gap_duration}ms]',
                'narration_index': -1,
                'seq': 0
            })
        
        timeline_with_gaps.append(item)
        last_end_ms = item['end_ms']
    
    return timeline_with_gaps, narration_index


def generate_silence(output_file, duration_ms):
    """生成指定时长的静音文件"""
    duration_s = duration_ms / 1000.0
    
    cmd = [
        'ffmpeg',
        '-f', 'lavfi',
        '-i', f'anullsrc=r=44100:cl=stereo',
        '-t', f'{duration_s:.3f}',
        '-c:a', 'pcm_s16le',
        '-ar', '44100',
        '-y',
        output_file
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        return result.returncode == 0
    except Exception:
        return False


def adjust_audio_duration(input_file, output_file, target_duration_ms):
    """调整音频到目标时长"""
    target_duration_s = target_duration_ms / 1000.0
    original_duration = get_audio_duration(input_file)
    
    if original_duration is None:
        return False
    
    original_duration_ms = original_duration * 1000
    diff_ms = abs(original_duration_ms - target_duration_ms)
    
    # 如果差异在100ms以内，使用静音填充或裁剪
    if diff_ms <= 100:
        if original_duration_ms < target_duration_ms:
            silence_duration = (target_duration_ms - original_duration_ms) / 1000.0
            cmd = [
                'ffmpeg',
                '-i', input_file,
                '-f', 'lavfi',
                '-i', f'anullsrc=r=44100:cl=stereo:d={silence_duration:.3f}',
                '-filter_complex', '[0:a][1:a]concat=n=2:v=0:a=1[out]',
                '-map', '[out]',
                '-c:a', 'pcm_s16le',
                '-ar', '44100',
                '-y',
                output_file
            ]
        else:
            cmd = [
                'ffmpeg',
                '-i', input_file,
                '-t', f'{target_duration_s:.3f}',
                '-c:a', 'pcm_s16le',
                '-ar', '44100',
                '-y',
                output_file
            ]
    else:
        # 使用atempo调速
        speed_factor = original_duration / target_duration_s
        atempo_filters = []
        remaining_factor = speed_factor
        
        while remaining_factor > 2.0:
            atempo_filters.append("atempo=2.0")
            remaining_factor /= 2.0
        
        while remaining_factor < 0.5:
            atempo_filters.append("atempo=0.5")
            remaining_factor /= 0.5
        
        if 0.5 <= remaining_factor <= 2.0:
            atempo_filters.append(f"atempo={remaining_factor:.8f}")
        
        filter_string = ",".join(atempo_filters)
        
        cmd = [
            'ffmpeg',
            '-i', input_file,
            '-af', filter_string,
            '-c:a', 'pcm_s16le',
            '-ar', '44100',
            '-y',
            output_file
        ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        return result.returncode == 0
    except Exception:
        return False


def concat_audio_files(file_list, output_file):
    """使用ffmpeg拼接多个音频文件"""
    list_file = 'concat_list.txt'
    
    try:
        with open(list_file, 'w', encoding='utf-8') as f:
            for audio_file in file_list:
                abs_path = os.path.abspath(audio_file).replace('\\', '/')
                f.write(f"file '{abs_path}'\n")
        
        cmd = [
            'ffmpeg',
            '-f', 'concat',
            '-safe', '0',
            '-i', list_file,
            '-c', 'copy',
            '-y',
            output_file
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        
        if os.path.exists(list_file):
            os.remove(list_file)
        
        return result.returncode == 0
    except Exception:
        if os.path.exists(list_file):
            os.remove(list_file)
        return False


def main():
    """主处理流程"""
    import sys
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    
    wav_dir = "mavfile"
    json_file = "txtfile/抢亲变送亲_解说文案_tts_srt.json"
    output_dir = "mavoutput"
    final_output = os.path.join(output_dir, "final_complete.wav")
    
    os.makedirs(output_dir, exist_ok=True)
    
    print("=" * 70)
    print("完整版音频批量处理工具")
    print("=" * 70)
    
    # 1. 读取所有wav文件
    print("\n[1/5] 读取wav文件...")
    wav_files = get_sorted_wav_files(wav_dir)
    print(f"✓ 找到 {len(wav_files)} 个wav文件")
    
    # 2. 提取完整时间线
    print(f"\n[2/5] 从JSON提取完整时间线...")
    timeline, total_narrations = extract_complete_timeline(json_file)
    print(f"✓ 共有 {total_narrations} 条旁白")
    print(f"✓ 时间线共 {len(timeline)} 个片段")
    
    narrative_count = sum(1 for item in timeline if item['type'] == 'narrative')
    original_sound_count = sum(1 for item in timeline if item['type'] == 'original_sound')
    gap_count = sum(1 for item in timeline if item['type'] == 'gap')
    
    print(f"  - 旁白: {narrative_count}")
    print(f"  - 原声: {original_sound_count}")
    print(f"  - 间隙: {gap_count}")
    
    if len(wav_files) < total_narrations:
        print(f"\n⚠ 警告: wav文件({len(wav_files)})少于旁白数量({total_narrations})")
        print(f"  将只处理前 {len(wav_files)} 条旁白对应的时间线")
        # 只保留前N条旁白的时间线
        max_end_ms = 0
        for item in timeline:
            if item['type'] == 'narrative' and item['narration_index'] == len(wav_files) - 1:
                max_end_ms = item['end_ms']
                break
        timeline = [item for item in timeline if item['start_ms'] < max_end_ms]
        print(f"  时间线截止到: {max_end_ms}ms ({max_end_ms/1000:.1f}秒)")
    
    # 3. 建立对应关系
    print(f"\n[3/5] 建立对应关系...")
    narration_wav_map = {i: wav_files[i] for i in range(len(wav_files))}
    print(f"✓ 完成")
    
    # 4. 处理所有片段
    print(f"\n[4/5] 处理 {len(timeline)} 个时间线片段...")
    print("-" * 70)
    
    processed_files = []
    success_count = 0
    
    for i, item in enumerate(timeline, 1):
        item_type = item['type']
        duration_ms = item['duration_ms']
        
        # 简化输出
        if i % 10 == 1 or item_type in ['original_sound', 'gap']:
            print(f"\n[{i}/{len(timeline)}] {item_type} - {duration_ms}ms")
            if item_type == 'narrative':
                print(f"  {item['content'][:40]}...")
        
        output_filename = f"{i:03d}_{item_type}_{duration_ms}ms.wav"
        output_path = os.path.join(output_dir, output_filename)
        
        success = False
        
        if item_type == 'narrative':
            narration_idx = item['narration_index']
            if narration_idx in narration_wav_map:
                wav_file = narration_wav_map[narration_idx]
                success = adjust_audio_duration(wav_file['path'], output_path, duration_ms)
        
        elif item_type in ['original_sound', 'gap']:
            success = generate_silence(output_path, duration_ms)
        
        if success:
            processed_files.append(output_path)
            success_count += 1
    
    print(f"\n" + "-" * 70)
    print(f"✓ 处理完成: {success_count}/{len(timeline)}")
    
    # 5. 拼接
    print(f"\n[5/5] 拼接音频...")
    if concat_audio_files(processed_files, final_output):
        duration = get_audio_duration(final_output)
        print(f"✓ 拼接成功！")
        print(f"✓ 最终时长: {duration:.2f}秒 ({duration*1000:.0f}ms)")
    else:
        print(f"✗ 拼接失败")
    
    print("\n" + "=" * 70)
    print(f"完成！输出: {final_output}")
    print("=" * 70)


if __name__ == "__main__":
    main()

