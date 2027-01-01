"""监控采集器：SSH 无 Agent 轮询（复用 Phase1 paramiko 通道，被管机零安装）

一次 SSH 会话执行一条组合脚本，解析出 CPU/内存/磁盘/负载/网速。
脚本通过 base64 管道喂给 bash（`bash -s`+sendall 在部分服务器上 stdin 通道被关闭）。
生产环境可换 Go Agent 推送，接口不变。
"""
import base64
import re
import time
from .executor import _connect

def _run_script(c, script: str, timeout: int=60, max_bytes: int=300000) -> str:
    """在已连接的 SSH 会话上执行脚本，返回 stdout 文本"""
    b64 = base64.b64encode(script.encode('utf-8')).decode()
    _, out, _ = c.exec_command(f'echo {b64} | base64 -d | bash', timeout=timeout)
    return out.read(max_bytes).decode('utf-8', 'replace')
COLLECT_SCRIPT = '\necho "@CPU $(top -bn2 -d1 | grep \'%Cpu\' | tail -1 | awk \'{for(i=1;i<=NF;i++) if($i=="id" || $i=="id,") {v=$(i-1); sub(/.*,/,"",v); printf "%.1f", 100-v}}\')"\nfree -m | awk \'/^Mem:/ {printf "@MEM %.1f %d\\n", ($3/$2)*100, $2}\'\ndf -P / | awk \'NR==2 {gsub("%","",$5); printf "@DISK %s %s\\n", $5, $4}\'\ncat /proc/loadavg | awk \'{print "@LOAD", $1}\'\nR1=$(cat /sys/class/net/$(ip route | awk \'/default/ {print $5; exit}\')/statistics/rx_bytes 2>/dev/null || echo 0)\nT1=$(cat /sys/class/net/$(ip route | awk \'/default/ {print $5; exit}\')/statistics/tx_bytes 2>/dev/null || echo 0)\nsleep 2\nR2=$(cat /sys/class/net/$(ip route | awk \'/default/ {print $5; exit}\')/statistics/rx_bytes 2>/dev/null || echo 0)\nT2=$(cat /sys/class/net/$(ip route | awk \'/default/ {print $5; exit}\')/statistics/tx_bytes 2>/dev/null || echo 0)\necho "@NET $(( (R2-R1)/2048 )) $(( (T2-T1)/2048 ))"\nif command -v nvidia-smi >/dev/null 2>&1; then\n  nvidia-smi --query-gpu=index,utilization.gpu,memory.used,memory.total,temperature.gpu --format=csv,noheader,nounits 2>/dev/null | while IFS=, read -r gi gu gmu gmt gt; do\n    echo "@GPU $gi $gu $gmu $gmt $gt"\n  done\nfi\n'
DIAGNOSE_SCRIPT = '\necho "=== 主机概况 ==="\nuptime\necho "=== CPU TOP5 ==="\nps aux --sort=-%cpu | head -6\necho "=== 内存 TOP5 ==="\nps aux --sort=-%mem | head -6\necho "=== 内存详情 ==="\nfree -m\necho "=== 磁盘 ==="\ndf -h | grep -vE "tmpfs|overlay|udev"\necho "=== 大目录(根分区TOP) ==="\ndu -xh --max-depth=1 / 2>/dev/null | sort -rh | head -8\necho "=== 最近登录 ==="\nlast -n 5 2>/dev/null | head -6\necho "=== 系统日志错误(最近20条) ==="\njournalctl -p err -n 20 --no-pager 2>/dev/null || tail -30 /var/log/messages 2>/dev/null || echo "(无法读取系统日志)"\nif command -v nvidia-smi >/dev/null 2>&1; then\n  echo "=== GPU 状态 ==="\n  nvidia-smi 2>/dev/null | head -25\nfi\n'

def parse_metrics(output: str) -> dict:
    m = {'cpu_percent': 0.0, 'mem_percent': 0.0, 'mem_total_mb': 0, 'disk_percent': 0.0, 'disk_free_gb': 0.0, 'load1': 0.0, 'net_rx_kb': 0.0, 'net_tx_kb': 0.0, 'gpu_count': 0, 'gpu_percent': 0.0, 'gpu_mem_percent': 0.0, 'gpu_mem_used_mb': 0, 'gpu_mem_total_mb': 0, 'gpu_temp': 0.0}
    try:
        g = re.search('@CPU\\s+([\\d.]+)', output)
        if g:
            m['cpu_percent'] = round(float(g.group(1)), 1)
        g = re.search('@MEM\\s+([\\d.]+)\\s+(\\d+)', output)
        if g:
            m['mem_percent'] = round(float(g.group(1)), 1)
            m['mem_total_mb'] = int(g.group(2))
        g = re.search('@DISK\\s+(\\d+)\\s+(\\d+)', output)
        if g:
            m['disk_percent'] = float(g.group(1))
            m['disk_free_gb'] = round(int(g.group(2)) / 1048576, 1)
        g = re.search('@LOAD\\s+([\\d.]+)', output)
        if g:
            m['load1'] = float(g.group(1))
        g = re.search('@NET\\s+(-?\\d+)\\s+(-?\\d+)', output)
        if g:
            m['net_rx_kb'] = max(0.0, float(g.group(1)))
            m['net_tx_kb'] = max(0.0, float(g.group(2)))
        gpus = re.findall('@GPU\\s+(\\d+)\\s+(\\d+)\\s+(\\d+)\\s+(\\d+)\\s+(\\d+)', output)
        if gpus:
            m['gpu_count'] = len(gpus)
            m['gpu_percent'] = round(max((float(x[1]) for x in gpus)), 1)
            m['gpu_mem_used_mb'] = sum((int(x[2]) for x in gpus))
            m['gpu_mem_total_mb'] = sum((int(x[3]) for x in gpus))
            m['gpu_mem_percent'] = round(m['gpu_mem_used_mb'] * 100.0 / m['gpu_mem_total_mb'], 1) if m['gpu_mem_total_mb'] else 0.0
            m['gpu_temp'] = round(max((float(x[4]) for x in gpus)), 1)
    except Exception:
        pass
    return m

def collect_host(host) -> dict:
    """采集单台主机指标，返回 parse 后的 dict（含 error 键）"""
    c = None
    try:
        c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
        text = _run_script(c, COLLECT_SCRIPT, timeout=40, max_bytes=200000)
        m = parse_metrics(text)
        m['error'] = ''
        return m
    except Exception as e:
        return {'error': str(e)[:200], 'cpu_percent': 0, 'mem_percent': 0, 'mem_total_mb': 0, 'disk_percent': 0, 'disk_free_gb': 0, 'load1': 0, 'net_rx_kb': 0, 'net_tx_kb': 0, 'gpu_count': 0, 'gpu_percent': 0.0, 'gpu_mem_percent': 0.0, 'gpu_mem_used_mb': 0, 'gpu_mem_total_mb': 0, 'gpu_temp': 0.0}
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass

def collect_hw_info(host) -> str:
    """采集硬件配置摘要：CPU核数/型号 + 内存 + 根磁盘，返回一行字符串（失败返回空）"""
    script = '\nCORES=$(nproc 2>/dev/null || grep -c ^processor /proc/cpuinfo 2>/dev/null || echo \'?\')\nMODEL=$(grep -m1 \'model name\' /proc/cpuinfo 2>/dev/null | sed \'s/.*: //;s/(R)//g;s/(TM)//g;s/ CPU.*//;s/ @.*//\' | cut -c1-24)\nMEMG=$(free -g 2>/dev/null | awk \'/^Mem:/{print $2}\')\nDISKG=$(df -BG --total -x tmpfs -x devtmpfs -x overlay 2>/dev/null | awk \'/^total/{gsub("G","",$2);print $2}\')\n[ -z "$DISKG" ] && DISKG=$(df -BG / 2>/dev/null | awk \'NR==2{gsub("G","",$2);print $2}\')\nGPU=$(command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1 | cut -c1-20 || true)\necho "$CORES|$MODEL|$MEMG|$DISKG|$GPU"\n'
    c = None
    try:
        c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
        out = _run_script(c, script, timeout=30, max_bytes=4000).strip().splitlines()
        line = out[-1] if out else ''
        parts = line.split('|')
        if len(parts) < 4 or parts[0] in ('', '?'):
            return ''
        cores, model, memg, diskg = (parts[0], parts[1].strip(), parts[2], parts[3])
        gpu = parts[4].strip() if len(parts) > 4 else ''
        s = f'CPU {cores}核'
        if model:
            s += f' {model}'
        if memg and memg != '0':
            s += f' · 内存 {memg}G'
        if diskg and diskg != '0':
            s += f' · 磁盘 {diskg}G'
        if gpu:
            s += f' · GPU {gpu}'
        return s[:250]
    except Exception:
        return ''
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass

def collect_diagnose(host) -> str:
    """告警初诊采集：返回原始文本（喂给 AI 分析）。带一次重试。"""
    last_err = ''
    for attempt in range(2):
        c = None
        try:
            c = _connect(host.ip, host.port, host.auth_user, host.auth_secret_enc, host.auth_type)
            text = _run_script(c, DIAGNOSE_SCRIPT, timeout=60)
            return text[:12000]
        except Exception as e:
            last_err = str(e)[:200]
            time.sleep(3)
        finally:
            if c:
                try:
                    c.close()
                except Exception:
                    pass
    return f'(初诊采集失败: {last_err})'
