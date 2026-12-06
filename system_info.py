import os
import time
import platform
import socket

import psutil


def bytes_to_gb(value):
    return round(value / (1024 ** 3), 2)


def get_system_info():
    """Collect information about the machine running the bot."""

    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage("/")

    cpu_times = psutil.cpu_times_percent(interval=1)

    boot_time = psutil.boot_time()
    uptime = int(time.time() - boot_time)

    load = (
        os.getloadavg()
        if hasattr(os, "getloadavg")
        else None
    )

    network = psutil.net_io_counters()

    return {
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "python_version": platform.python_version(),

        "cpu": {
            "cores_logical": psutil.cpu_count(logical=True),
            "cores_physical": psutil.cpu_count(logical=False),
            "usage_percent": psutil.cpu_percent(interval=None),
            "user_percent": cpu_times.user,
            "system_percent": cpu_times.system,
            "idle_percent": cpu_times.idle,
            "load_average": load,
        },

        "memory": {
            "total_gb": bytes_to_gb(memory.total),
            "available_gb": bytes_to_gb(memory.available),
            "used_gb": bytes_to_gb(memory.used),
            "usage_percent": memory.percent,
        },

        "swap": {
            "total_gb": bytes_to_gb(swap.total),
            "used_gb": bytes_to_gb(swap.used),
            "usage_percent": swap.percent,
        },

        "disk": {
            "total_gb": bytes_to_gb(disk.total),
            "used_gb": bytes_to_gb(disk.used),
            "free_gb": bytes_to_gb(disk.free),
            "usage_percent": disk.percent,
        },

        "network": {
            "bytes_sent_gb": bytes_to_gb(network.bytes_sent),
            "bytes_received_gb": bytes_to_gb(network.bytes_recv),
        },

        "uptime_seconds": uptime,
    }



def progress_bar(percent, width=20):
    percent = max(0, min(100, percent))

    filled = round(width * percent / 100)
    empty = width - filled

    return (
        "█" * filled +
        "░" * empty +
        f" {percent:.1f}%"
    )


def format_uptime(seconds):
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)

    return f"{days}d {hours}h {minutes}m"



def format_system_info(info):
    cpu = info["cpu"]
    memory = info["memory"]
    swap = info["swap"]
    disk = info["disk"]
    network = info["network"]

    load = cpu["load_average"]

    load_text = (
        ", ".join(f"{v:.2f}" for v in load)
        if load is not None else "N/A"
    )

    return (
        f"# System Information: {info['hostname']}\n\n"

        f"**CPU:** `{progress_bar(cpu['usage_percent'])}`\n"
        "| Metric | Value |\n"
        "|:--|--:|\n"
        f"| Usage | {cpu['usage_percent']:.1f}% |\n"
        f"| Logical cores | {cpu['cores_logical']} |\n"
        f"| Physical cores | {cpu['cores_physical']} |\n"
        f"| Load average | {load_text} |\n\n"

        f"**RAM:** `{progress_bar(memory['usage_percent'])}`\n"
        "| Metric | Value |\n"
        "|:--|--:|\n"
        f"| Total | {memory['total_gb']} GB |\n"
        f"| Used | {memory['used_gb']} GB |\n"
        f"| Available | {memory['available_gb']} GB |\n"
        f"| Usage | {memory['usage_percent']}% |\n\n"

        f"**Swap:** `{progress_bar(swap['usage_percent'])}`\n"
        "| Metric | Value |\n"
        "|:--|--:|\n"
        f"| Total | {swap['total_gb']} GB |\n"
        f"| Used | {swap['used_gb']} GB |\n"
        f"| Usage | {swap['usage_percent']}% |\n\n"

        f"**Disk:** `{progress_bar(disk['usage_percent'])}`\n"
        "| Metric | Value |\n"
        "|:--|--:|\n"
        f"| Total | {disk['total_gb']} GB |\n"
        f"| Used | {disk['used_gb']} GB |\n"
        f"| Free | {disk['free_gb']} GB |\n"
        f"| Usage | {disk['usage_percent']}% |\n\n"

        "### Network (since boot)\n"
        "| Direction | Transferred |\n"
        "|:--|--:|\n"
        f"| Sent | {network['bytes_sent_gb']} GB |\n"
        f"| Received | {network['bytes_received_gb']} GB |\n\n"

        f"**Uptime:** {format_uptime(info['uptime_seconds'])}"
    )
