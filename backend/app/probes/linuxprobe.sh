#!/bin/bash
# AibotOps 安全中心 Linux 探针（P1 入侵面 L1-L9）— 全只读，分节输出
# 由 sec_engine 每轮下发执行（SSH base64 管道 / relay），不装 agent、不落盘、不改任何文件。
# 占位符：__FAIL_WIN__=SSH日志回看分钟 __RECENT_WIN__=新文件回看分钟
#         __RECENT_DIRS__=业务共享目录(空格分隔) __SVCS__=关键服务(空格分隔)
echo ==OS==
hostname; head -1 /etc/redhat-release 2>/dev/null || head -2 /etc/os-release | tail -1
echo ==DISK==
df -P | awk 'NR>1 && $1!~/tmpfs|devtmpfs/ && $6!~/^\/var\/lib\/docker|^\/sys|^\/run|^\/boot/ {gsub(/%/,"",$5); print $6"|"$5"|"$2}'
echo ==SVC==
for s in __SVCS__; do printf "%s|%s\n" "$s" "$(systemctl is-active $s 2>/dev/null)"; done
echo ==FAIL==
if command -v journalctl >/dev/null 2>&1; then
  journalctl -u ssh -u sshd --since "-__FAIL_WIN__ min" --no-pager -o short 2>/dev/null | grep -E 'Failed password|Invalid user|Connection closed by authenticating user|authentication failure' | tail -200
fi
find /var/log -maxdepth 1 \( -name 'secure*' -o -name 'auth.log*' \) -mmin -__FAIL_WIN__ -exec cat {} + 2>/dev/null | grep -E 'Failed password|Invalid user|authentication failure' | tail -200
echo ==OK==
if command -v journalctl >/dev/null 2>&1; then
  journalctl -u ssh -u sshd --since "-__FAIL_WIN__ min" --no-pager -o short 2>/dev/null | grep 'Accepted' | tail -60
fi
find /var/log -maxdepth 1 \( -name 'secure*' -o -name 'auth.log*' \) -mmin -__FAIL_WIN__ -exec cat {} + 2>/dev/null | grep 'Accepted' | tail -60
echo ==SMBUSERS==
pdbedit -L 2>/dev/null | awk -F: '{print $1":"$2}' | cut -d: -f1,2
echo ==NEWUID0==
awk -F: '$3==0 {print $1}' /etc/passwd
echo ==CRON==
crontab -l 2>/dev/null | grep -v '^#' | grep -v '^$'
for f in /etc/cron.d/*; do [ -f "$f" ] && echo "CRONDFILE $f $(md5sum "$f" | cut -d' ' -f1)"; done
echo ==SHARES==
grep -E '^\[|guest ok|writable|public|path *=' /etc/samba/smb.conf 2>/dev/null | grep -vE '^\s*[#;]'
echo ==BAN==
tail -30 /var/log/autoban.log 2>/dev/null
echo ==IPTDROP==
# P3对账真值：实际防火墙DROP规则（autoban.log缺失/轮转时防台账误标lifted；只读）
if iptables -S INPUT 2>/dev/null; then echo IPT-OK; fi
echo ==RECENT==
for d in __RECENT_DIRS__; do
  [ -d "$d" ] && find "$d" -maxdepth 3 -type f -mmin -__RECENT_WIN__ \( -iname '*.php' -o -iname '*.jsp' -o -iname '*.asp' -o -iname '*.aspx' -o -iname '*.exe' -o -iname '*.dll' -o -iname '*.sh' -o -iname '*.bat' -o -iname '*.ps1' -o -iname '*.war' \) 2>/dev/null | head -40
done
echo ==PERSIST==
for f in /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys; do [ -f "$f" ] && echo "AK $f $(md5sum "$f" | cut -d' ' -f1)"; done
awk -F: '$7 ~ /(bash|sh|zsh|ksh)$/ && $1 != "root" {print $1":"$3":"$7}' /etc/passwd | sort
for f in /etc/systemd/system/*.service /usr/lib/systemd/system/*.service; do [ -f "$f" ] && echo "UNIT $f $(md5sum "$f" | cut -d' ' -f1)"; done 2>/dev/null | head -200
echo ==DONE==
