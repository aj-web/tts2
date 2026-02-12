"""
检查音频文件时长的工具脚本
"""
import subprocess
import os
import json
from pathlib import Path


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
    except Exception:
        return None


def main():
    """主函数"""
    import sys
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    
    # output_dir = "mavoutput"
    output_dir = "mavfile"
    
    if not os.path.exists(output_dir):
        print(f"✗ 目录不存在: {output_dir}")
        return
    
    print("=" * 80)
    print(f"音频文件时长检查 - {output_dir}")
    print("=" * 80)
    
    # 获取所有wav文件
    wav_files = list(Path(output_dir).glob("*.wav"))
    
    if len(wav_files) == 0:
        print("✗ 未找到任何wav文件")
        return
    
    # 排序（按文件名）
    wav_files.sort(key=lambda x: x.name)
    
    print(f"\n找到 {len(wav_files)} 个音频文件：\n")
    
    # 表格表头
    print(f"{'序号':<6} {'文件名':<40} {'时长(秒)':<12} {'时长(ms)':<12} {'文件大小':<12}")
    print("-" * 80)
    
    total_duration = 0
    total_size = 0
    
    for i, wav_file in enumerate(wav_files, 1):
        duration = get_audio_duration(str(wav_file))
        file_size = wav_file.stat().st_size
        
        if duration is not None:
            duration_ms = duration * 1000
            total_duration += duration
            total_size += file_size
            
            # 格式化输出
            print(f"{i:<6} {wav_file.name:<40} {duration:>10.2f}s {duration_ms:>10.0f}ms {file_size/1024:>9.1f}KB")
        else:
            print(f"{i:<6} {wav_file.name:<40} {'ERROR':<12} {'ERROR':<12} {file_size/1024:>9.1f}KB")
    
    print("-" * 80)
    print(f"{'总计':<6} {len(wav_files)} 个文件 {' '*26} {total_duration:>10.2f}s {total_duration*1000:>10.0f}ms {total_size/1024:>9.1f}KB")
    print("=" * 80)
    
    # 额外统计信息
    print("\n详细统计：")
    print(f"  总时长: {total_duration:.2f}秒 = {total_duration/60:.2f}分钟")
    print(f"  总大小: {total_size/1024:.2f}KB = {total_size/1024/1024:.2f}MB")
    print(f"  平均时长: {total_duration/len(wav_files):.2f}秒/文件")
    print(f"  平均大小: {total_size/1024/len(wav_files):.2f}KB/文件")
    
    # 按类型分组统计
    print("\n按类型分组：")
    type_stats = {}
    
    for wav_file in wav_files:
        if 'narrative' in wav_file.name:
            file_type = 'narrative'
        elif 'original_sound' in wav_file.name:
            file_type = 'original_sound'
        elif 'gap' in wav_file.name:
            file_type = 'gap'
        else:
            file_type = 'other'
        
        if file_type not in type_stats:
            type_stats[file_type] = {'count': 0, 'duration': 0, 'size': 0}
        
        duration = get_audio_duration(str(wav_file))
        if duration:
            type_stats[file_type]['count'] += 1
            type_stats[file_type]['duration'] += duration
            type_stats[file_type]['size'] += wav_file.stat().st_size
    
    for file_type, stats in sorted(type_stats.items()):
        print(f"  {file_type:15}: {stats['count']:2}个, "
              f"{stats['duration']:6.2f}秒, "
              f"{stats['size']/1024:7.1f}KB")


if __name__ == "__main__":
    main()

