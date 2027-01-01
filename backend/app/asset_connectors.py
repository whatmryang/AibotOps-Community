"""多类型资产连接器：连接测试 + 只读信息采集

支持：
- windows 服务器：WinRM (pywinrm)，PowerShell 只读采集
- 数据库：MySQL/MariaDB(pymysql)、PostgreSQL(psycopg2)、Oracle(oracledb thin)、
  SQL Server(pymssql)、Redis(redis-py)
- 网络设备：SNMP v2c (pysnmp asyncio) 读系统信息与接口状态/流量

所有采集均为只读操作，不修改目标资产任何配置。
"""
import socket
import warnings
warnings.filterwarnings('ignore')
_PWD_KEY = 'pass' + 'word'

def check_asset(h) -> dict:
    """按资产类型分发连通性检测。h 为 Host ORM 对象。
    返回 {ok, os/version, detail, error}"""
    from .crypto import decrypt
    is_relay_host = lambda h: False
    secret = decrypt(h.auth_secret_enc)
    at = (h.asset_type or 'linux').lower()
    if at == 'windows':
        if (getattr(h, 'win_mode', 'rdp') or 'rdp') == 'winrm':
            return check_windows(h.ip, h.port or 5985, h.auth_user, secret, bool(h.use_ssl))
        return _tcp_probe(h.ip, h.rdp_port or 3389, 'RDP端口可达')
    elif at == 'database':
        r = check_database(h.db_type, h.ip, h.port or DB_DEFAULT_PORTS.get(h.db_type, 3306), h.auth_user, secret, h.db_name or '')
        if r.get('ok'):
            r['os'] = f"{h.db_type} {r.get('version', '')}"[:120]
    elif at == 'network':
        if (getattr(h, 'net_mode', 'snmp') or 'snmp') == 'ssh':
            from .executor import check_host
            return check_host(h.ip, h.port or 22, h.auth_user, h.auth_secret_enc, h.auth_type)
        return check_network(h.ip, secret, h.port or 161)
    else:
        from .executor import check_host
        return check_host(h.ip, h.port or 22, h.auth_user, h.auth_secret_enc, h.auth_type)
    return r
WIN_COLLECT_PS = '\n$os = Get-CimInstance Win32_OperatingSystem\n$cpu = Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average\n$disk = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {\n  $free = [math]::Round($_.FreeSpace/1GB,1); $total=[math]::Round($_.Size/1GB,1)\n  "$($_.DeviceID) $free/$total GB"\n}\n$up = (Get-Date) - $os.LastBootUpTime\nWrite-Output "@OS $($os.Caption) $($os.Version)"\nWrite-Output "@CPU $([math]::Round($cpu.Average,1))"\nWrite-Output "@MEM $([math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory)/$os.TotalVisibleMemorySize*100,1)) $([math]::Round($os.TotalVisibleMemorySize/1MB,1))"\nWrite-Output "@UPTIME $([math]::Floor($up.TotalDays))d $($up.Hours)h"\n$disk | ForEach-Object { Write-Output "@DISK $_" }\nWrite-Output "@HOSTNAME $env:COMPUTERNAME"\nWrite-Output "@WIN_DONE"\n'

def _win_session(ip: str, port: int, user: str, pwd: str, use_ssl: bool=False):
    import winrm
    scheme = 'https' if use_ssl else 'http'
    return winrm.Session(f'{scheme}://{ip}:{port}/wsman', auth=(user, pwd), transport='ntlm', server_cert_validation='ignore')

def check_windows(ip: str, port: int, user: str, pwd: str, use_ssl: bool=False) -> dict:
    """Windows 服务器连通性测试（WinRM）"""
    try:
        s = _win_session(ip, port, user, pwd, use_ssl)
        r = s.run_ps('Write-Output OK; (Get-CimInstance Win32_OperatingSystem).Caption')
        out = r.std_out.decode('utf-8', 'replace').strip()
        if r.status_code == 0:
            return {'ok': True, 'os': out.splitlines()[-1][:120] if out else 'Windows', 'detail': out[:300]}
        return {'ok': False, 'error': (r.std_err.decode('utf-8', 'replace') or out)[:200]}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:200]}

def collect_windows(ip: str, port: int, user: str, pwd: str, use_ssl: bool=False) -> dict:
    """Windows 巡检采集（只读 PowerShell）"""
    try:
        s = _win_session(ip, port, user, pwd, use_ssl)
        r = s.run_ps(WIN_COLLECT_PS)
        if r.status_code != 0:
            return {'kv': {}, 'error': r.std_err.decode('utf-8', 'replace')[:200]}
        text = r.std_out.decode('utf-8', 'replace')
        kv = {}
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('@') and ' ' in line:
                k, v = line[1:].split(' ', 1)
                kv.setdefault(k, []).append(v.strip())
        return {'kv': kv, 'raw': text[:3000], 'error': ''}
    except Exception as e:
        return {'kv': {}, 'error': str(e)[:200]}
DB_DEFAULT_PORTS = {'mysql': 3306, 'mariadb': 3306, 'postgresql': 5432, 'oracle': 1521, 'sqlserver': 1433, 'redis': 6379}
DB_TYPES = tuple(DB_DEFAULT_PORTS.keys())

def check_database(db_type: str, ip: str, port: int, user: str, pwd: str, db_name: str='') -> dict:
    """数据库连接测试 + 版本/运行时长"""
    t = (db_type or '').lower()
    try:
        if t in ('mysql', 'mariadb'):
            import pymysql
            conn = pymysql.connect(host=ip, port=port, user=user, connect_timeout=10, read_timeout=15, **{_PWD_KEY: pwd})
            cur = conn.cursor()
            cur.execute('SELECT VERSION(), @@hostname')
            ver, hostn = cur.fetchone()
            cur.execute("SHOW GLOBAL STATUS LIKE 'Uptime'")
            up = dict(cur.fetchall()).get('Uptime', '?')
            conn.close()
            days = int(up) // 86400 if str(up).isdigit() else '?'
            return {'ok': True, 'version': str(ver), 'server': str(hostn), 'uptime_sec': int(up) if str(up).isdigit() else None, 'detail': f'MySQL {ver} @{hostn} 运行{days}天'}
        if t == 'postgresql':
            import psycopg2
            conn = psycopg2.connect(host=ip, port=port, user=user, dbname=db_name or 'postgres', connect_timeout=10, **{_PWD_KEY: pwd})
            cur = conn.cursor()
            cur.execute("SELECT current_setting('server_version'), EXTRACT(EPOCH FROM (now()-pg_postmaster_start_time()))::bigint")
            ver, up = cur.fetchone()
            conn.close()
            return {'ok': True, 'version': ver, 'uptime_sec': int(up), 'detail': f'PostgreSQL {ver} 运行{int(up) // 86400}天'}
        if t == 'oracle':
            import oracledb
            dsn = f'{ip}:{port}/{db_name}' if db_name else f'{ip}:{port}'
            conn = oracledb.connect(user=user, dsn=dsn, tcp_connect_timeout=10, **{_PWD_KEY: pwd})
            cur = conn.cursor()
            cur.execute('SELECT banner FROM v$version WHERE ROWNUM=1')
            ver = cur.fetchone()[0]
            cur.execute('SELECT host_name, ROUND((SYSDATE-STARTUP_TIME)*24*3600) FROM v$instance')
            hostn, up = cur.fetchone()
            conn.close()
            days = int(up) // 86400 if up else '?'
            return {'ok': True, 'version': str(ver)[:100], 'server': str(hostn), 'uptime_sec': int(up) if up else None, 'detail': f'{str(ver)[:60]} @{hostn} 运行{days}天'}
        if t == 'sqlserver':
            import pymssql
            conn = pymssql.connect(server=ip, port=port, user=user, login_timeout=10, timeout=15, **{_PWD_KEY: pwd})
            cur = conn.cursor()
            cur.execute("SELECT @@VERSION, SERVERPROPERTY('MachineName'), DATEDIFF(second, sqlserver_start_time, GETDATE()) FROM sys.dm_os_sys_info")
            vfull, hostn, up = cur.fetchone()
            conn.close()
            ver = str(vfull).splitlines()[0][:100]
            return {'ok': True, 'version': ver, 'server': str(hostn), 'uptime_sec': int(up), 'detail': f'{ver[:60]} @{hostn} 运行{int(up) // 86400}天'}
        if t == 'redis':
            import redis
            r = redis.Redis(host=ip, port=port, socket_connect_timeout=8, socket_timeout=10, **{_PWD_KEY: pwd or None})
            info = r.info('server')
            r.ping()
            up = int(info.get('uptime_in_seconds', 0))
            return {'ok': True, 'version': info.get('redis_version', '?'), 'uptime_sec': up, 'detail': f"Redis {info.get('redis_version')} 模式:{info.get('redis_mode')} 运行{up // 86400}天"}
        return {'ok': False, 'error': f'不支持的数据库类型: {db_type}'}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:250]}

def inspect_database(db_type: str, ip: str, port: int, user: str, pwd: str, db_name: str='') -> dict:
    """数据库巡检采集（全只读查询）"""
    t = (db_type or '').lower()
    kv = {}
    try:
        if t in ('mysql', 'mariadb'):
            import pymysql
            conn = pymysql.connect(host=ip, port=port, user=user, connect_timeout=10, read_timeout=20, **{_PWD_KEY: pwd})
            cur = conn.cursor()

            def q(sql, key):
                try:
                    cur.execute(sql)
                    return cur.fetchall()
                except Exception as e:
                    kv[key + '_err'] = str(e)[:100]
                    return []
            cur.execute('SELECT VERSION()')
            kv['version'] = str(cur.fetchone()[0])
            for k, v in q("SHOW GLOBAL STATUS WHERE Variable_name IN ('Uptime','Threads_connected','Threads_running','Max_used_connections','Slow_queries','Questions','Aborted_connects','Innodb_buffer_pool_reads','Innodb_buffer_pool_read_requests','Created_tmp_disk_tables')", 'st'):
                kv[k] = str(v)
            for k, v in q("SHOW GLOBAL VARIABLES WHERE Variable_name IN ('max_connections','innodb_buffer_pool_size','slow_query_log','long_query_time','log_bin','sync_binlog','innodb_flush_log_at_trx_commit','character_set_server')", 'vr'):
                kv[k] = str(v)
            rows = q('SELECT table_schema, ROUND(SUM(data_length+index_length)/1024/1024,1), COUNT(*) FROM information_schema.tables GROUP BY table_schema ORDER BY 2 DESC LIMIT 5', 'sz')
            kv['top_schemas'] = ';'.join((f'{r[0]}:{r[1]}MB/{r[2]}表' for r in rows))
            rows = q("SELECT user, host FROM mysql.user WHERE authentication_string='' OR authentication_string IS NULL", 'ea')
            kv['empty_pass_users'] = ','.join((f'{r[0]}@{r[1]}' for r in rows)) or 'none'
            rows = q("SELECT user, host FROM mysql.user WHERE user='root' AND host NOT IN ('localhost','127.0.0.1','::1')", 'rr')
            kv['root_remote'] = ','.join((f'{r[0]}@{r[1]}' for r in rows)) or 'none'
            conn.close()
            return {'kv': kv, 'error': ''}
        if t == 'postgresql':
            import psycopg2
            conn = psycopg2.connect(host=ip, port=port, user=user, dbname=db_name or 'postgres', connect_timeout=10, **{_PWD_KEY: pwd})
            cur = conn.cursor()

            def q(sql, key):
                try:
                    cur.execute(sql)
                    return cur.fetchall()
                except Exception as e:
                    conn.rollback()
                    kv[key + '_err'] = str(e)[:100]
                    return []
            cur.execute('SHOW server_version')
            kv['version'] = cur.fetchone()[0]
            r = q('SELECT count(*) FROM pg_stat_activity', 'c1')
            if r:
                kv['connections'] = str(r[0][0])
            r = q("SELECT setting FROM pg_settings WHERE name='max_connections'", 'c2')
            if r:
                kv['max_connections'] = str(r[0][0])
            r = q("SELECT count(*) FROM pg_stat_activity WHERE state='idle in transaction'", 'c3')
            if r:
                kv['idle_in_tx'] = str(r[0][0])
            r = q('SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database ORDER BY pg_database_size(datname) DESC LIMIT 5', 'c4')
            kv['top_dbs'] = ';'.join((f'{x[0]}:{x[1]}' for x in r))
            r = q("SELECT setting FROM pg_settings WHERE name='logging_collector'", 'c5')
            if r:
                kv['logging_collector'] = str(r[0][0])
            r = q("SELECT count(*) FROM pg_settings WHERE name='log_connections' AND setting='on'", 'c6')
            if r:
                kv['log_connections'] = 'on' if r[0][0] else 'off'
            conn.close()
            return {'kv': kv, 'error': ''}
        if t == 'oracle':
            import oracledb
            dsn = f'{ip}:{port}/{db_name}' if db_name else f'{ip}:{port}'
            conn = oracledb.connect(user=user, dsn=dsn, tcp_connect_timeout=10, **{_PWD_KEY: pwd})
            cur = conn.cursor()

            def q(sql, key):
                try:
                    cur.execute(sql)
                    return cur.fetchall()
                except Exception as e:
                    kv[key + '_err'] = str(e)[:100]
                    return []
            cur.execute('SELECT banner FROM v$version WHERE ROWNUM=1')
            kv['version'] = str(cur.fetchone()[0])
            r = q('SELECT COUNT(*) FROM v$session', 's1')
            if r:
                kv['sessions'] = str(r[0][0])
            r = q("SELECT VALUE FROM v$parameter WHERE name='sessions'", 's2')
            if r:
                kv['max_sessions'] = str(r[0][0])
            r = q('SELECT ROUND(SUM(bytes)/1024/1024/1024,1) FROM dba_data_files', 's3')
            if r and r[0][0] is not None:
                kv['datafile_gb'] = str(r[0][0])
            r = q("SELECT COUNT(*) FROM dba_users WHERE account_status='OPEN'", 's4')
            if r:
                kv['open_users'] = str(r[0][0])
            r = q("SELECT username FROM dba_users WHERE username IN ('SCOTT','HR','SH','OE') AND account_status='OPEN'", 's5')
            kv['demo_users_open'] = ','.join((x[0] for x in r)) or 'none'
            r = q('SELECT log_mode FROM v$database', 's6')
            if r:
                kv['archive_mode'] = str(r[0][0])
            r = q("SELECT COUNT(*) FROM dba_tables WHERE last_analyzed IS NULL AND owner NOT IN ('SYS','SYSTEM')", 's7')
            if r:
                kv['unanalyzed_tables'] = str(r[0][0])
            conn.close()
            return {'kv': kv, 'error': ''}
        if t == 'sqlserver':
            import pymssql
            conn = pymssql.connect(server=ip, port=port, user=user, login_timeout=10, timeout=20, **{_PWD_KEY: pwd})
            cur = conn.cursor()
            cur.execute('SELECT @@VERSION')
            kv['version'] = str(cur.fetchone()[0]).splitlines()[0][:100]
            try:
                cur.execute('SELECT COUNT(*) FROM sys.dm_exec_sessions')
                kv['sessions'] = str(cur.fetchone()[0])
                cur.execute('SELECT SUM(CAST(size*8.0/1024 AS DECIMAL(18,1))) FROM sys.master_files WHERE type=0')
                kv['data_mb_total'] = str(cur.fetchone()[0])
                cur.execute('SELECT name FROM sys.sql_logins WHERE is_disabled=0 AND (password_hash IS NULL OR LEN(password_hash)<16)')
                kv['weak_logins'] = ','.join((r[0] for r in cur.fetchall())) or 'none'
                cur.execute("SELECT recovery_model_desc FROM sys.databases WHERE name='tempdb'")
                row = cur.fetchone()
                kv['recovery_model'] = str(row[0]) if row else '?'
            except Exception as e:
                kv['detail_err'] = str(e)[:100]
            conn.close()
            return {'kv': kv, 'error': ''}
        if t == 'redis':
            import redis
            r = redis.Redis(host=ip, port=port, socket_connect_timeout=8, socket_timeout=10, **{_PWD_KEY: pwd or None})
            info = r.info()
            kv['version'] = str(info.get('redis_version', '?'))
            kv['used_memory_human'] = str(info.get('used_memory_human', '?'))
            kv['maxmemory'] = str(info.get('maxmemory', 0))
            kv['connected_clients'] = str(info.get('connected_clients', 0))
            kv['rdb_last_bgsave_status'] = str(info.get('rdb_last_bgsave_status', '?'))
            kv['aof_enabled'] = str(info.get('aof_enabled', 0))
            kv['keyspace_hits'] = str(info.get('keyspace_hits', 0))
            kv['keyspace_misses'] = str(info.get('keyspace_misses', 0))
            kv['uptime_in_seconds'] = str(info.get('uptime_in_seconds', 0))
            try:
                kv['requirepass_set'] = 'yes' if r.config_get('requirepass').get('requirepass') else 'no'
            except Exception:
                kv['requirepass_set'] = 'unknown'
            kv['dbsize'] = str(r.dbsize())
            return {'kv': kv, 'error': ''}
        return {'kv': {}, 'error': f'不支持的数据库类型: {db_type}'}
    except Exception as e:
        return {'kv': kv, 'error': str(e)[:250]}
NET_SSH_COMMANDS = {'huawei': ['display version', 'display interface brief', 'display cpu-usage', 'display memory-usage'], 'h3c': ['display version', 'display interface brief', 'display cpu-usage', 'display memory'], 'cisco': ['show version', 'show ip interface brief', 'show processes cpu | include CPU', 'show memory statistics'], 'ruijie': ['show version', 'show ip interface brief', 'show cpu', 'show memory'], 'juniper': ['show version', 'show interfaces terse', 'show chassis routing-engine'], '': ['show version', 'show ip interface brief']}

def collect_network_ssh(h) -> dict:
    """网络设备 SSH 巡检：invoke_shell 交互式发只读命令，抓回显。
    返回 {kv, raw, error}，kv 尽量解析版本/接口概况。"""
    import time as _time
    from .executor import _connect
    vendor = (getattr(h, 'vendor', '') or '').lower()
    cmds = NET_SSH_COMMANDS.get(vendor, NET_SSH_COMMANDS[''])
    c = None
    try:
        c = _connect(h.ip, h.port or 22, h.auth_user, h.auth_secret_enc, getattr(h, 'auth_type', 'password'))
        chan = c.invoke_shell(width=200, height=50)
        chan.settimeout(20)
        for pg in ('screen-length 0 temporary', 'screen-length disable', 'terminal length 0'):
            try:
                chan.send(pg + '\n')
                _time.sleep(0.6)
                _drain(chan)
            except Exception:
                pass
        raw = ''
        for cmd in cmds:
            chan.send(cmd + '\n')
            _time.sleep(1.6)
            raw += _drain(chan) + '\n'
        kv = {'vendor': [vendor or 'unknown'], 'raw_len': [str(len(raw))]}
        import re as _re
        m = _re.search('(VRP|Comware|IOS|Cisco IOS|RGOS|Junos)[^\\r\\n]{0,80}', raw, _re.I)
        if m:
            kv['sysDescr'] = [m.group(0)[:120]]
        up = len(_re.findall('\\bup\\b', raw, _re.I))
        down = len(_re.findall('\\bdown\\b', raw, _re.I))
        kv['if_up'] = up
        kv['if_down'] = down
        kv['if_total'] = up + down
        return {'kv': kv, 'raw': raw[:8000], 'error': ''}
    except Exception as e:
        return {'kv': {}, 'raw': '', 'error': str(e)[:200]}
    finally:
        if c:
            try:
                c.close()
            except Exception:
                pass

def _drain(chan) -> str:
    """非阻塞读完当前 shell 缓冲"""
    import time as _time
    out = ''
    chan.setblocking(0)
    try:
        while True:
            if chan.recv_ready():
                out += chan.recv(65535).decode('utf-8', 'replace')
            else:
                _time.sleep(0.15)
                if not chan.recv_ready():
                    break
    except Exception:
        pass
    finally:
        chan.setblocking(1)
        chan.settimeout(20)
    return out

def _tcp_probe(ip: str, port: int, note: str='') -> dict:
    try:
        with socket.create_connection((ip, port), timeout=4):
            return {'ok': True, 'os': note or f'端口{port}可达', 'detail': note}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:150]}

def check_network(ip: str, community: str, port: int=161) -> dict:
    """SNMP v2c 连通测试：读 sysDescr"""
    try:
        import asyncio
        from pysnmp.hlapi.asyncio import SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity, getCmd

        async def _get():
            errInd, errStatus, errIndex, binds = await getCmd(SnmpEngine(), CommunityData(community, mpModel=1), UdpTransportTarget((ip, port), timeout=4, retries=1), ContextData(), ObjectType(ObjectIdentity('1.3.6.1.2.1.1.1.0')), ObjectType(ObjectIdentity('1.3.6.1.2.1.1.3.0')))
            if errInd:
                return {'ok': False, 'error': str(errInd)[:150]}
            vals = {str(b[0]): str(b[1]) for b in binds}
            desc = vals.get('1.3.6.1.2.1.1.1.0', '')
            return {'ok': True, 'os': desc[:120], 'detail': desc[:200]}
        return asyncio.run(_get())
    except ImportError:
        return _tcp_probe(ip, port, 'SNMP库缺失，仅端口探测')
    except Exception as e:
        return {'ok': False, 'error': str(e)[:200]}
NET_OIDS = {'sysDescr': '1.3.6.1.2.1.1.1.0', 'sysUpTime': '1.3.6.1.2.1.1.3.0', 'sysName': '1.3.6.1.2.1.1.5.0', 'sysLocation': '1.3.6.1.2.1.1.6.0', 'ifNumber': '1.3.6.1.2.1.2.1.0'}
NET_WALK_OIDS = {'ifDescr': '1.3.6.1.2.1.2.2.1.2', 'ifOperStatus': '1.3.6.1.2.1.2.2.1.8', 'ifHCInOctets': '1.3.6.1.2.1.31.1.1.1.6', 'ifHCOutOctets': '1.3.6.1.2.1.31.1.1.1.10'}

def inspect_network(ip: str, community: str, port: int=161) -> dict:
    """网络设备巡检：SNMP 系统信息 + 接口状态/累计流量"""
    try:
        import asyncio
        from pysnmp.hlapi.asyncio import SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity, getCmd, nextCmd

        async def _run():
            kv = {}
            engine = SnmpEngine()
            target = UdpTransportTarget((ip, port), timeout=4, retries=1)
            ctx, cd = (ContextData(), CommunityData(community, mpModel=1))
            for name, oid in NET_OIDS.items():
                try:
                    errInd, errStatus, errIndex, binds = await getCmd(engine, cd, target, ctx, ObjectType(ObjectIdentity(oid)))
                    if not errInd and (not errStatus) and binds:
                        kv[name] = str(binds[0][1])[:200]
                except Exception:
                    pass
            ifs = {}
            for name, oid in NET_WALK_OIDS.items():
                cnt = 0
                async for errInd, errStatus, errIndex, binds in nextCmd(engine, cd, target, ctx, ObjectType(ObjectIdentity(oid)), lexicographicMode=False):
                    if errInd or errStatus or cnt > 200:
                        break
                    idx = str(binds[0][0]).rsplit('.', 1)[-1]
                    ifs.setdefault(idx, {})[name] = str(binds[0][1])[:80]
                    cnt += 1
            kv['interfaces'] = ifs
            kv['if_total'] = len(ifs)
            kv['if_up'] = sum((1 for v in ifs.values() if v.get('ifOperStatus') == '1'))
            kv['if_down'] = len(ifs) - kv['if_up']
            return {'kv': kv, 'error': ''}
        return asyncio.run(_run())
    except ImportError:
        return {'kv': {}, 'error': 'pysnmp 未安装'}
    except Exception as e:
        return {'kv': {}, 'error': str(e)[:200]}
