"""安全中心规则引擎（secmon 移植 P1：Windows H4-H14 十条 + Linux L1-L9）

源参照 D:/adaudit/deploy/secmon.py.txt host_rules/linux_rules，逐规则同构移植：
- 纯函数：parse_*(探针文本) → *_rules(r, cfg, bl, emit)，不碰 DB/网络，便于合成数据对拍单测
- bl: 基线存取接口 get(kind)/set(kind, value)（引擎侧落 sec_baselines，单测用 dict 假实现）
- emit(level, rule, obj, detail, evidence=""): 事件出口（引擎侧落 sec_events+去重+通知）
- 首轮只建基线不告警；seen 集合去重；白名单铁律：内网/环回/云元数据段永不告警（设计§6.4）
- P1 全只读：H7/L7 只做封禁台账识别告警，实际封禁/解封动作在 P3 sec_response
"""
import ipaddress
import re
DEFAULT_THRESHOLDS = {'h6_win_count': 10, 'h6_win_window_min': 5, 'h6_win_red_count': 100, 'h6_lookback_min': 5, 'h8_lookback_min': 15, 'h11_lookback_min': 15, 'l6_count': 5, 'l6_window_min': 10, 'l_fail_lookback_min': 16, 'l_recent_win_min': 6, 'h1_yellow_pct': 10, 'h1_red_pct': 5, 'h5_task_whitelist': [], 'h9_red_procs': ['powershell', 'pwsh', 'cmd', 'wscript', 'cscript', 'mshta', 'nc', 'ncat', 'netcat', 'bash', 'certutil', 'bitsadmin', 'installutil', 'msbuild', 'regasm', 'regsvcs'], 'h10_sys_procs': ['svchost', 'lsass', 'services', 'spoolsv', 'wininit', 'system', 'dns', 'msdtc', 'vmms']}
_SYS_ACCTS = ('SYSTEM', 'LOCAL SERVICE', 'NETWORK SERVICE', 'ANONYMOUS LOGON', 'UMFD-0', 'UMFD-1', 'DWM-1', 'DWM-2')

def ip_in_whitelist(ip: str, wl: list) -> bool:
    """白名单命中：CIDR 网段包含 或 前缀/精确匹配（兼容 secmon 旧式 '172.22.' 前缀写法）。"""
    if not ip or ip in ('-', ''):
        return True
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for w in wl or []:
        w = str(w).strip()
        if not w:
            continue
        if '/' in w:
            try:
                if a in ipaddress.ip_network(w, strict=False):
                    return True
                continue
            except ValueError:
                pass
        if w.endswith('.'):
            if ip.startswith(w):
                return True
        elif ip == w:
            return True
    return False

def _defender_ver_norm(s: str) -> str:
    return re.sub('(windows defender\\\\platform\\\\)[0-9][0-9.]*-[0-9]+(\\\\)', '\\1VER\\2', s.lower())

def parse_windows(out: str) -> dict:
    r = {'evt': [], 'evt_err': '', 'ipsec': None, 'ban': [], 'logon': [], 'users': {}, 'user_err': '', 'admins': [], 'tasks': {}, 'net': {'ok': False, 'listen': [], 'conn': []}, 'clean': [], 'clean_ok': False, 'guard': {'ok': False, 'mp': None, 'avp': [], 'devt': []}, 'persist': {'ok': False, 'hosts': '', 'run': []}, 'proc': {'ok': False, 'ev': [], 'n': 0}, 'done': False}
    sec = None
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.fullmatch('##([A-Z0-9]+)##', line)
        if m:
            sec = m.group(1)
            if sec == 'DONE':
                r['done'] = True
            continue
        p = line.split('|')
        if sec == 'EVT':
            if p[0] == 'ERR':
                r['evt_err'] = line[4:120]
            elif len(p) == 3:
                r['evt'].append((p[0], p[1], p[2]))
        elif sec == 'IPSEC':
            if line == 'IPSEC-OK':
                r['ipsec'] = r.get('_ipsec_tmp', [])
            elif re.fullmatch('\\d{1,3}(\\.\\d{1,3}){3}', line):
                r.setdefault('_ipsec_tmp', []).append(line)
        elif sec == 'BAN':
            r['ban'].append(line)
        elif sec == 'LOGON':
            if len(p) == 4:
                r['logon'].append((p[0], p[1], p[2], p[3]))
        elif sec == 'USER':
            if p[0] == 'USERERR':
                r['user_err'] = line[8:120]
            elif len(p) == 2:
                r['users'][p[0]] = p[1]
        elif sec == 'ADM':
            if len(p) == 2:
                r['admins'].append(line)
        elif sec == 'TASK':
            if len(p) >= 3:
                r['tasks'][p[0]] = (p[1], '|'.join(p[2:]))
        elif sec == 'NET':
            if line == 'NET-OK':
                r['net']['ok'] = True
            elif p[0] == 'LISTEN' and len(p) == 5:
                r['net']['listen'].append((p[1], p[2], p[3], p[4]))
            elif p[0] == 'CONN' and len(p) == 5:
                r['net']['conn'].append((p[1], p[2], p[3], p[4]))
        elif sec == 'CLEAN':
            if line == 'CLEAN-OK':
                r['clean_ok'] = True
            elif len(p) >= 3:
                r['clean'].append((p[0], p[1], '|'.join(p[2:])))
        elif sec == 'GUARD':
            if line == 'GUARD-OK':
                r['guard']['ok'] = True
            elif p[0] == 'MP' and len(p) == 5:
                r['guard']['mp'] = (p[1] == 'True', p[2] == 'True', p[3] == 'True', p[4])
            elif p[0] == 'AVP' and len(p) == 3:
                r['guard']['avp'].append((p[1], p[2]))
            elif p[0] == 'DEVT' and len(p) >= 4:
                r['guard']['devt'].append((p[1], p[2], '|'.join(p[3:])))
        elif sec == 'PERSIST':
            if line == 'PERSIST-OK':
                r['persist']['ok'] = True
            elif p[0] == 'HOSTS':
                r['persist']['hosts'] = '|'.join(p[1:])
            elif p[0] == 'RUN' and len(p) >= 4:
                r['persist']['run'].append((p[1], p[2], '|'.join(p[3:])))
        elif sec == 'PROC':
            if p[0] == 'PROC-OK':
                r['proc']['ok'] = True
                try:
                    r['proc']['n'] = int(p[1])
                except (ValueError, IndexError):
                    pass
            elif p[0] == 'P4688' and len(p) >= 6:
                r['proc']['ev'].append((p[1], p[2], p[3], p[4], '|'.join(p[5:])))
    r.pop('_ipsec_tmp', None)
    return r

def parse_linux(out: str) -> dict:
    r = {'disk': {}, 'svc': {}, 'fail': [], 'ok': [], 'smbusers': [], 'uid0': [], 'cron': [], 'shares': '', 'recent': [], 'ban': [], 'persist': [], 'iptdrop': None, 'done': False}
    sec = None
    ipt_tmp = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith('==') and line.endswith('=='):
            sec = line.strip('=')
            if sec == 'DONE':
                r['done'] = True
            continue
        if not line:
            continue
        if sec == 'DISK':
            p = line.split('|')
            if len(p) == 3:
                try:
                    r['disk'][p[0]] = [int(p[1]), int(p[2]) * 1024]
                except ValueError:
                    pass
        elif sec == 'SVC':
            p = line.split('|')
            if len(p) >= 2:
                r['svc'][p[0]] = p[1]
        elif sec == 'FAIL':
            m = re.search('(\\d{1,3}(?:\\.\\d{1,3}){3})', line)
            tm = re.match('(\\w{3}\\s+\\d+\\s+[\\d:]+)', line)
            if m:
                r['fail'].append([tm.group(1) if tm else '', m.group(1), line[:150]])
        elif sec == 'OK':
            m = re.search('Accepted (\\w+) for (\\S+) from (\\d{1,3}(?:\\.\\d{1,3}){3})', line)
            tm = re.match('(\\w{3}\\s+\\d+\\s+[\\d:]+)', line)
            if m:
                r['ok'].append([tm.group(1) if tm else '', m.group(2), m.group(3), m.group(1)])
        elif sec == 'SMBUSERS':
            if ':' in line and (not line.startswith('WARNING')):
                r['smbusers'].append(line)
        elif sec == 'NEWUID0':
            r['uid0'].append(line)
        elif sec == 'CRON':
            r['cron'].append(line)
        elif sec == 'SHARES':
            r['shares'] += line + '\n'
        elif sec == 'RECENT':
            r['recent'].append(line)
        elif sec == 'BAN':
            r['ban'].append(line)
        elif sec == 'IPTDROP':
            if line == 'IPT-OK':
                r['iptdrop'] = ipt_tmp
            else:
                m = re.fullmatch('-A INPUT -s (\\d{1,3}(?:\\.\\d{1,3}){3})(?:/32)? -j DROP', line)
                if m:
                    ipt_tmp.append(m.group(1))
        elif sec == 'PERSIST':
            r['persist'].append(line)
    return r

def windows_rules(r: dict, cfg: dict, bl, emit, rule_on):
    wl = cfg.get('whitelist', [])
    T = DEFAULT_THRESHOLDS

    def C(k):
        v = cfg.get(k)
        return v if v is not None else T[k]
    banned = set()
    for line in r.get('ban', []):
        pp = line.split()
        if len(pp) >= 4:
            banned.add(pp[3])
    cnt = {}
    for ipaddr, acct, lt in r['evt']:
        if acct.endswith('$'):
            continue
        k = ipaddr or '(本机)'
        if k != '(本机)' and ip_in_whitelist(k, wl):
            continue
        cnt[k] = cnt.get(k, 0) + 1
    for k, n in cnt.items():
        if k in banned:
            continue
        if n >= C('h6_win_red_count'):
            emit('red', 'H6', k, '%d分钟内Windows登录失败(4625)%d次 来源%s — 疑似暴破' % (C('h6_win_window_min'), n, k))
        elif n >= C('h6_win_count'):
            emit('yellow', 'H6', k, '%d分钟内Windows登录失败(4625)%d次 来源%s' % (C('h6_win_window_min'), n, k))
    seen = set((bl.get('bans') or '').split('\n'))
    newbans = []
    for line in r.get('ban', []):
        if line in seen:
            continue
        seen.add(line)
        newbans.append(line)
        parts = line.split()
        bip = parts[3] if len(parts) >= 4 else '?'
        fails = parts[-1].split('=')[-1] if '=' in parts[-1] else '?'
        emit('red', 'H7', bip, '暴破IP已自动拉黑: %s (10分钟失败%s次) 防火墙规则AutoBan-%s' % (bip, fails, bip), evidence=line)
    if newbans:
        bl.set('bans', '\n'.join(sorted(seen)))
    if r.get('ipsec') is not None:
        cur = set(r['ipsec'])
        prev = bl.get('ipsecdeny')
        if prev is None:
            bl.set('ipsecdeny', sorted(cur))
        else:
            prevset = set(prev)
            for bip in sorted(cur - prevset):
                if ip_in_whitelist(bip, wl):
                    continue
                bline = 'IPSEC-MANUAL BAN ' + bip
                seen.add(bline)
                bl.set('bans', '\n'.join(sorted(seen)))
                emit('red', 'H7', bip, 'IPsec手动封禁已识别: %s 已入deny列表(当前%d条)' % (bip, len(cur)))
            gone = prevset - cur
            if gone:
                emit('yellow', 'H7', 'unban:' + ','.join(sorted(gone))[:60], 'IPsec deny列表有IP被移除(解封): %s' % ', '.join(sorted(gone)))
            bl.set('ipsecdeny', sorted(cur))
    seen8 = set(bl.get('h8seen') or [])
    newseen8 = set()
    for t, lip, acct, lt in r.get('logon', []):
        if acct.endswith('$') or acct.upper() in _SYS_ACCTS:
            continue
        if lt != '10':
            continue
        key = t + '|' + lip + '|' + acct
        newseen8.add(key)
        if key in seen8:
            continue
        if not lip or lip in ('-', '::1', '127.0.0.1') or ip_in_whitelist(lip, wl):
            continue
        emit('red', 'H8', lip, '非白名单IP远程桌面登录成功! 来源%s 账号%s 时间%s (LogonType=10, 立即核实是否本人)' % (lip, acct, t))
    if newseen8:
        bl.set('h8seen', sorted(seen8 | newseen8)[-500:])
    if r.get('users'):
        prevu = bl.get('users')
        if prevu is not None:
            for name, en in r['users'].items():
                if name not in prevu:
                    emit('red', 'H4', 'newuser:' + name, '新建本地账号 %s (Enabled=%s)' % (name, en))
                elif prevu[name] != en and en == 'True':
                    emit('red', 'H4', 'enable:' + name, '禁用账号被启用 %s' % name)
            for name in prevu:
                if name not in r['users']:
                    emit('yellow', 'H4', 'deluser:' + name, '本地账号被删除 %s' % name)
        bl.set('users', r['users'])
    if r.get('admins'):
        preva = bl.get('admins')
        cur = sorted(set(r['admins']))
        if preva is not None:
            for x in set(cur) - set(preva):
                emit('red', 'H4', 'adm+:' + x, '管理员/远程桌面组新增成员 %s' % x)
            for x in set(preva) - set(cur):
                emit('yellow', 'H4', 'adm-:' + x, '管理员/远程桌面组移除成员 %s' % x)
        bl.set('admins', cur)
    if r.get('tasks'):
        prevt = bl.get('tasks')
        twl = [w.lower() for w in C('h5_task_whitelist')]

        def task_wl(name):
            return any((w in name.lower() for w in twl))
        if prevt is not None:
            for name, (state, action) in r['tasks'].items():
                if task_wl(name):
                    continue
                if name not in prevt:
                    emit('yellow', 'H5', 'new:' + name, '新建计划任务 %s → %s' % (name, action[:120]))
                elif prevt[name][1] != action:
                    old_a, new_a = (prevt[name][1], action)
                    if 'windows defender' in name.lower() and _defender_ver_norm(old_a) == _defender_ver_norm(new_a) and ('mpcmdrun.exe' in new_a.lower()):
                        continue
                    emit('yellow', 'H5', 'chg:' + name, '计划任务动作被改 %s → %s' % (name, action[:120]))
            for name in prevt:
                if name not in r['tasks'] and (not task_wl(name)):
                    emit('yellow', 'H5', 'del:' + name, '计划任务被删除 %s' % name)
        bl.set('tasks', r['tasks'])
    if rule_on('H10') and r.get('net', {}).get('ok'):
        sysp = set((x.lower() for x in C('h10_sys_procs')))
        redp10 = set((x.lower() for x in C('h9_red_procs')))
        cur = {}
        for addr, port, pid, pname in r['net']['listen']:
            try:
                pt = int(port)
            except ValueError:
                continue
            pn = (pname or '').lower()
            if pt >= 49152 and pn in sysp:
                continue
            ac = 'loop' if addr.startswith(('127.', '::1')) else 'any' if addr in ('0.0.0.0', '::') else 'ip'
            cur['%s|%d|%s' % (ac, pt, pn)] = addr
        prev = bl.get('ports')
        if prev is None:
            bl.set('ports', cur)
        else:
            prevmap = {}
            _rank = {'loop': 2, 'ip': 1, 'any': 0}
            for k in prev:
                ac, pt, pn = k.split('|')
                key = (pt, pn)
                if key not in prevmap or _rank[ac] > _rank[prevmap[key]]:
                    prevmap[key] = ac
            for k in sorted(set(cur) - set(prev)):
                ac, pt, pn = k.split('|')
                pa = prevmap.get((pt, pn))
                if pa == 'loop' and ac in ('any', 'ip'):
                    emit('red', 'H10', k, '服务暴露面扩大! 端口%s(%s)原仅本机监听, 现绑定%s — 核实是否意外暴露' % (pt, pn, cur[k]))
                    continue
                lvl = 'red' if pn in redp10 else 'yellow'
                emit(lvl, 'H10', k, '新增监听端口! 端口%s 进程%s 绑定%s(%s) — 核实是否后门/新服务' % (pt, pn, cur[k], ac))
            bl.set('ports', cur)
    if rule_on('H11') and r.get('clean_ok'):
        seen11 = set(bl.get('h11seen') or [])
        new11 = set()
        for eid, t, extra in r.get('clean', []):
            key = eid + '|' + t + '|' + extra[:60]
            new11.add(key)
            if key in seen11:
                continue
            if eid == '1102':
                emit('red', 'H11', '1102', '安全日志被清除! 时间%s (事件1102, 入侵灭迹特征, 立即排查)' % t)
            elif eid == '104':
                emit('red', 'H11', '104', '事件日志被清除! 时间%s %s (事件104)' % (t, extra[:80]))
            elif eid == '4719':
                emit('yellow', 'H11', '4719', '审计策略被修改! 时间%s 账号/变更:%s (事件4719, 核实是否本人操作)' % (t, extra[:100]))
        if new11:
            bl.set('h11seen', sorted(seen11 | new11)[-300:])
    if rule_on('H12') and r.get('guard', {}).get('ok'):
        g = r['guard']
        mp = g.get('mp')
        third = [a for a in g.get('avp', []) if 'defender' not in a[0].lower()]
        if mp and (not mp[0]) and (not third):
            emit('red', 'H12', 'Defender', 'Defender实时保护已关闭且无第三方杀软! (AntivirusEnabled=%s 病毒库龄%s天) — 入侵者常先关杀软, 立即核实' % (mp[1], mp[3]))
        if not g.get('avp') and (not mp):
            emit('yellow', 'H12', 'AV', '未检测到任何注册杀毒产品(SecurityCenter2空) — 核实杀软是否被卸载')
        seen12 = set(bl.get('h12seen') or [])
        new12 = set()
        for eid, t, extra in g.get('devt', []):
            key = eid + '|' + t + '|' + extra[:60]
            new12.add(key)
            if key in seen12:
                continue
            emit('red', 'H12', 'Defender', 'Defender检出威胁! 事件%s 时间%s %s — 立即核实是否已清除' % (eid, t, extra[:100]))
        if new12:
            bl.set('h12seen', sorted(seen12 | new12)[-300:])
    if rule_on('H13') and r.get('persist', {}).get('ok'):
        pe = r['persist']
        prevh = bl.get('hosts')
        if prevh is not None and prevh != pe['hosts']:
            emit('red', 'H13', 'hosts', 'hosts文件被修改! 当前有效条目: %s (DNS劫持/更新屏蔽手法, 立即核实)' % pe['hosts'][:200])
        bl.set('hosts', pe['hosts'])
        cur13 = sorted(set((k + '|' + n + '|' + v for k, n, v in pe['run'])))
        prev13 = bl.get('run')
        if prev13 is not None:
            badpat = ('\\temp\\', '\\tmp\\', 'appdata\\local\\temp', 'programdata\\', '\\users\\public\\', 'powershell -enc', 'frombase64', 'downloadstring', 'mshta http', 'rundll32 javascript')
            for x in sorted(set(cur13) - set(prev13)):
                xl = x.lower()
                lvl = 'red' if any((b in xl for b in badpat)) else 'yellow'
                emit(lvl, 'H13', 'run+:' + x.split('|')[1][:40], '新增自启动项! %s (核实是否本人安装; 可疑路径/编码命令=红)' % x[:200])
        bl.set('run', cur13)
    if rule_on('H14') and r.get('proc', {}).get('ok'):
        seen14 = set(bl.get('h14seen') or [])
        new14 = set()
        shell_parents = ('w3wp.exe', 'httpd.exe', 'nginx.exe', 'php-cgi.exe', 'tomcat')
        bad_cmd = ('-enc ', '-encodedcommand', 'frombase64string', 'downloadstring', 'downloadfile', 'iex(', 'iex (', 'invoke-expression', 'certutil -urlcache', 'certutil -verifyctl', 'bitsadmin /transfer', 'mshta http', 'rundll32 javascript', 'regsvr32 /i:http', 'vssadmin delete', 'wbadmin delete', 'bcdedit /set', 'wevtutil cl', 'net user /add', 'net localgroup administrators', 'schtasks /create', 'add-mppreference', 'set-mppreference', 'stop-computer', 'invoke-mimikatz', 'sekurlsa', 'procdump', 'comsvcs.dll', 'lsass')
        bad_dirs = ('\\users\\public\\', '\\programdata\\', '\\windows\\temp\\', '\\appdata\\local\\temp\\', '\\inetpub\\', '\\wwwroot\\', '\\perflogs\\')
        for t, np, pp, su, cl in r['proc']['ev']:
            npl = np.lower()
            ppl = pp.lower()
            cll = cl.lower()
            key = t + '|' + np + '|' + cl[:80]
            lvl = None
            why = ''
            if any((ppl.endswith(x) or x in ppl for x in shell_parents)) and npl.endswith(('cmd.exe', 'powershell.exe', 'pwsh.exe', 'wscript.exe', 'cscript.exe', 'mshta.exe', 'bash.exe')):
                lvl, why = ('red', 'Web服务进程(%s)启动了shell(%s) — 疑似webshell执行命令!' % (pp.split('\\')[-1], np.split('\\')[-1]))
            elif any((b in cll for b in bad_cmd)):
                lvl, why = ('red', '可疑命令行特征')
            elif any((b in npl for b in bad_dirs)) and npl.endswith(('.exe', '.dll', '.bat', '.ps1', '.vbs')) and (su not in ('SYSTEM', 'LOCAL SERVICE', 'NETWORK SERVICE')) and (not any((w in npl for w in ('setup', 'install', 'update', 'unins')))) and ('windows defender\\platform\\' not in npl):
                lvl, why = ('yellow', '可疑目录启动程序')
            if not lvl:
                continue
            new14.add(key)
            if key in seen14:
                continue
            emit(lvl, 'H14', np.split('\\')[-1][:40], '%s 时间%s 用户%s\n进程: %s\n父进程: %s\n命令行: %s' % (why, t, su, np, pp, cl[:180]))
        if new14:
            bl.set('h14seen', sorted(seen14 | new14)[-500:])

def linux_rules(r: dict, cfg: dict, bl, emit, rule_on):
    wl = cfg.get('whitelist', [])
    T = DEFAULT_THRESHOLDS

    def C(k):
        v = cfg.get(k)
        return v if v is not None else T[k]
    for mp, (pct, total_b) in r['disk'].items():
        gb = total_b // 1073741824
        if pct >= 100 - C('h1_red_pct'):
            emit('red', 'L1', mp, '磁盘%s已用%d%%(剩余不足%d%%) 总%dGB' % (mp, pct, C('h1_red_pct'), gb))
        elif pct >= 100 - C('h1_yellow_pct'):
            emit('yellow', 'L1', mp, '磁盘%s已用%d%%(剩余不足%d%%) 总%dGB' % (mp, pct, C('h1_yellow_pct'), gb))
    prevsvc = bl.get('lsvc') or {}
    seen2 = set(bl.get('l2seen') or [])
    new2 = set()
    for s, st in r['svc'].items():
        if st in ('not-found', 'unknown', ''):
            continue
        key = s + '|' + st
        if st == 'failed':
            if key not in seen2:
                new2.add(key)
                emit('red', 'L2', s, '核心服务%s状态=failed' % s)
        elif prevsvc.get(s) == 'active' and st != 'active':
            if key not in seen2:
                new2.add(key)
                emit('red', 'L2', s, '核心服务%s状态劣化: active→%s' % (s, st))
    bl.set('lsvc', {s: st for s, st in r['svc'].items() if st not in ('not-found', 'unknown', '')})
    if new2:
        bl.set('l2seen', sorted(seen2 | new2)[-200:])
    prevu = bl.get('lusers')
    curu = sorted(r['smbusers'])
    if prevu is not None:
        for x in set(curu) - set(prevu):
            emit('red', 'L4', 'smb+:' + x.split(':')[0], '新增Samba账号 %s (文件服务器账号=可读写共享, 立即核实)' % x)
        for x in set(prevu) - set(curu):
            emit('yellow', 'L4', 'smb-:' + x.split(':')[0], 'Samba账号被删除 %s' % x)
    bl.set('lusers', curu)
    prev0 = bl.get('luid0')
    cur0 = sorted(set(r['uid0']))
    if prev0 is not None:
        for x in set(cur0) - set(prev0):
            emit('red', 'L4', 'uid0+:' + x, '新增UID=0账号 %s (root等价权限!)' % x)
    bl.set('luid0', cur0)
    prevc = bl.get('lcron')
    curc = sorted(set(r['cron']))
    if prevc is not None:
        for x in set(curc) - set(prevc):
            emit('yellow', 'L4', 'cron+:' + x[:40], '新增/变更计划任务: %s' % x[:160])
        for x in set(prevc) - set(curc):
            emit('yellow', 'L4', 'cron-:' + x[:40], '计划任务被删除: %s' % x[:160])
    bl.set('lcron', curc)
    prevs = bl.get('lshares')
    curs = r['shares']
    if prevs is not None and prevs != curs:
        emit('red', 'L5', 'smb.conf', 'Samba共享配置被修改! 当前配置摘要:\n%s' % curs[:400])
    bl.set('lshares', curs)
    cnt = {}
    seen_fail = set()
    for t, sip, raw in r['fail']:
        if raw in seen_fail:
            continue
        seen_fail.add(raw)
        if ip_in_whitelist(sip, wl):
            continue
        cnt[sip] = cnt.get(sip, 0) + 1
    for sip, n in cnt.items():
        if n >= C('l6_count'):
            emit('red', 'L6', sip, '%d分钟内SSH登录失败%d次 来源%s (建议核实来源, 必要时封禁)' % (C('l_fail_lookback_min'), n, sip))
    seenb = set((bl.get('bans') or '').split('\n'))
    newb = []
    for line in r.get('ban', []):
        if line in seenb:
            continue
        seenb.add(line)
        newb.append(line)
        parts = line.split()
        bip = parts[3] if len(parts) >= 4 else '?'
        fails = parts[-1].split('=')[-1] if '=' in parts[-1] else '?'
        emit('red', 'L7', bip, 'SSH暴破IP已自动拉黑: %s (10分钟失败%s次) iptables DROP' % (bip, fails), evidence=line)
    if newb:
        bl.set('bans', '\n'.join(sorted(seenb)))
    seen = set(bl.get('l8seen') or [])
    newseen = set()
    for t, acct, lip, how in r['ok']:
        key = t + '|' + acct + '|' + lip
        newseen.add(key)
        if key in seen:
            continue
        if ip_in_whitelist(lip, wl):
            continue
        emit('red', 'L8', lip, '非白名单IP SSH登录成功! 账号%s 来源%s 方式%s 时间%s (立即核实是否本人)' % (acct, lip, how, t))
    if newseen:
        bl.set('l8seen', sorted(seen | newseen)[-500:])
    seen3 = set(bl.get('l3seen') or [])
    new3 = set()
    for f in r['recent']:
        if f in seen3:
            continue
        new3.add(f)
        emit('red', 'L3', f[-60:], '共享目录出现新可执行/脚本文件: %s (核实是否业务正常上传, 警惕webshell/勒索载荷)' % f)
    if new3:
        bl.set('l3seen', sorted(seen3 | new3)[-800:])
    if rule_on('L9'):
        prev9 = bl.get('lpersist')
        cur9 = sorted(set(r.get('persist', [])))
        if prev9 is not None:
            for x in sorted(set(cur9) - set(prev9)):
                if x.startswith('AK '):
                    lvl, msg = ('red', 'SSH授权公钥新增/变更! %s (后门密钥=免密登录, 立即核实)' % x[:160])
                elif x.startswith('UNIT '):
                    lvl, msg = ('yellow', 'systemd服务单元新增/变更! %s (核实是否本人部署)' % x[:160])
                else:
                    lvl, msg = ('red', '新增可登录shell账号! %s (非root却有bash/sh, 立即核实)' % x[:120])
                emit(lvl, 'L9', x.split(' ')[0] + ':' + x[:40], msg)
            for x in sorted(set(prev9) - set(cur9)):
                if x.startswith('AK '):
                    emit('yellow', 'L9', 'ak-:' + x[:40], 'SSH授权公钥被删除/变更: %s' % x[:160])
        bl.set('lpersist', cur9)
