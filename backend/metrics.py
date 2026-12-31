"""AibotOps Linux 采样字段解析。"""
import re

def parse_metrics(output: str) -> dict:
    m = {"cpu_percent": 0.0, "mem_percent": 0.0, "mem_total_mb": 0,
         "disk_percent": 0.0, "disk_free_gb": 0.0, "load1": 0.0,
         "net_rx_kb": 0.0, "net_tx_kb": 0.0,
         "gpu_count": 0, "gpu_percent": 0.0, "gpu_mem_percent": 0.0,
         "gpu_mem_used_mb": 0, "gpu_mem_total_mb": 0, "gpu_temp": 0.0}
    try:
        g = re.search(r"@CPU\s+([\d.]+)", output)
        if g:
            m["cpu_percent"] = round(float(g.group(1)), 1)
        g = re.search(r"@MEM\s+([\d.]+)\s+(\d+)", output)
        if g:
            m["mem_percent"] = round(float(g.group(1)), 1)
            m["mem_total_mb"] = int(g.group(2))
        g = re.search(r"@DISK\s+(\d+)\s+(\d+)", output)
        if g:
            m["disk_percent"] = float(g.group(1))
            m["disk_free_gb"] = round(int(g.group(2)) / 1048576, 1)
        g = re.search(r"@LOAD\s+([\d.]+)", output)
        if g:
            m["load1"] = float(g.group(1))
        g = re.search(r"@NET\s+(-?\d+)\s+(-?\d+)", output)
        if g:
            m["net_rx_kb"] = max(0.0, float(g.group(1)))
            m["net_tx_kb"] = max(0.0, float(g.group(2)))
        gpus = re.findall(r"@GPU\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", output)
        if gpus:
            m["gpu_count"] = len(gpus)
            m["gpu_percent"] = round(max(float(x[1]) for x in gpus), 1)
            m["gpu_mem_used_mb"] = sum(int(x[2]) for x in gpus)
            m["gpu_mem_total_mb"] = sum(int(x[3]) for x in gpus)
            m["gpu_mem_percent"] = (round(m["gpu_mem_used_mb"] * 100.0 / m["gpu_mem_total_mb"], 1)
                                    if m["gpu_mem_total_mb"] else 0.0)
            m["gpu_temp"] = round(max(float(x[4]) for x in gpus), 1)
    except Exception:
        pass
    return m
